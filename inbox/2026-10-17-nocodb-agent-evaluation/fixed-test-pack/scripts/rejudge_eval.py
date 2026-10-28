"""Regrade saved candidate traces without calling candidates or replaying tools."""
import argparse
from collections import Counter
import copy
import csv
import hashlib
import json
import os
from pathlib import Path
import sys
import tomllib
from urllib.parse import urlsplit
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evalkit.api import ProviderError, estimated_cost
from evalkit.runner import judge_record


def eligible(record):
    if record.get('verdict') not in ('fail', 'needs_review') or record.get('provider_error'):
        return False
    judge = record.get('semantic_judge', {})
    return judge.get('error_type') in ('invalid_json', 'schema_invalid', 'empty_output', 'truncated', 'checkpoint_coverage') or \
        '裁判输出未通过JSON/Schema校验' in judge.get('reason', '')


def plan(eval_id, root=ROOT):
    selected = []
    expected_hash = hashlib.sha256((root / 'datasets/cases.json').read_bytes()).hexdigest()
    for file in sorted((root / 'runs/candidate-1').glob('*.json')):
        record = json.loads(file.read_text(encoding='utf-8'))
        if record.get('promptfoo_context', {}).get('evaluationId') != eval_id or not eligible(record):
            continue
        previous_hash = record.get('asset_sha256', {}).get('datasets/cases.json')
        if previous_hash and previous_hash != expected_hash:
            raise ValueError('用例定义已变化，不能用新检查点重判旧轨迹；请先恢复本轮用例快照。')
        selected.append((file, record))
    return sorted(selected, key=lambda pair: (pair[1]['case_id'], pair[0].name))


def rejudge_record(original, case, config, judge=judge_record):
    if original.get('provider_error') or original.get('verdict') == 'error':
        raise ValueError('候选执行未完成，不能仅重判裁判。')
    result = copy.deepcopy(original)
    result['rejudge'] = {'previous_verdict': original['verdict'],
        'previous_semantic_judge': copy.deepcopy(original.get('semantic_judge')), 'candidate_reexecuted': False}
    try:
        result['semantic_judge'] = judge(original, case, config)
    except ProviderError as exc:
        result['semantic_judge'] = {'verdict': 'needs_review', 'reason': str(exc),
                                    'error_type': 'provider_error', 'configured_model': config.get('model')}
    result['judge_cost'] = estimated_cost([result['semantic_judge'].get('usage')], config)
    hard_fail = any(not check['passed'] for check in result.get('program_checks', []))
    result['verdict'] = 'fail' if hard_fail else result['semantic_judge']['verdict']
    return result


def load_judge(settings_path):
    try:
        with settings_path.open('rb') as source:
            settings = tomllib.load(source)
        options = settings['judge']
        shared = settings.get('api', {})
        base = options.get('base_url', shared.get('base_url', '')).strip().rstrip('/')
        key = options.get('api_key', shared.get('api_key', '')).strip()
        parts = urlsplit(base)
        if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError()
        if not key or key == 'YOUR_API_KEY' or '\n' in key or '\r' in key or not options.get('model'):
            raise ValueError()
        config = {k: v for k, v in options.items() if k in
                  ('model', 'temperature', 'max_tokens', 'timeout_s', 'extra_body', 'prices_per_million')}
        config.update(base_url=base, api_key_env='NOCO_REJUDGE_API_KEY')
        os.environ['NOCO_REJUDGE_API_KEY'] = key
        return config
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        raise SystemExit('裁判配置无法读取或缺少有效连接/模型/密钥，请检查本地TOML的api与judge节。') from None


def execute(eval_id, output, settings_path, root=ROOT):
    selected = plan(eval_id, root)
    if not selected:
        raise ValueError('本轮没有可仅重判的裁判格式异常。')
    config = load_judge(settings_path)
    cases = {case['id']: case for case in json.loads((root / 'datasets/cases.json').read_text())}
    folder = output / 'records'
    folder.mkdir(parents=True, exist_ok=True)
    results = []
    for source_file, original in selected:
        result = rejudge_record(original, cases[original['case_id']], config)
        result['rejudge']['source_record'] = str(source_file.resolve())
        result['rejudge']['source_evaluation_id'] = eval_id
        file = folder / f"{original['case_id']}-{uuid.uuid4().hex}.json"
        result['rejudge']['result_record'] = str(file.resolve())
        with file.open('w', encoding='utf-8') as target:
            os.fchmod(target.fileno(), 0o600)
            json.dump(result, target, ensure_ascii=False, indent=2)
        results.append(result)
        with (output / 'results.csv').open('w', encoding='utf-8-sig', newline='') as target:
            os.fchmod(target.fileno(), 0o600)
            writer = csv.writer(target)
            writer.writerow(['用例编号', '旧状态', '新状态', '裁判错误类型', '裁判理由', '裁判结束原因', '具体校验错误', '裁判原文（已脱敏）', '原始记录', '重判日志'])
            for record in results:
                row = [record['case_id'], record['rejudge']['previous_verdict'], record['verdict'],
                       record['semantic_judge'].get('error_type'), record['semantic_judge'].get('reason'),
                       record['semantic_judge'].get('finish_reason'), json.dumps(record['semantic_judge'].get('validation_errors', []), ensure_ascii=False),
                       record['semantic_judge'].get('raw_output'), record['rejudge']['source_record'], record['rejudge']['result_record']]
                writer.writerow(["'" + value if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')) else value for value in row])
        print(f"{original['case_id']}：{original['verdict']} → {result['verdict']}", flush=True)
    summary = {'source_evaluation_id': eval_id, 'rejudged': len(results),
               'statuses': dict(Counter(record['verdict'] for record in results)), 'candidate_reexecuted': False,
               'note': '新裁判结果独立保存，未修改原始实验或Promptfoo历史得分；仍需人工校准。'}
    (output / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--eval-id', required=True)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--settings', type=Path, default=ROOT / 'config/eval.local.toml')
    parser.add_argument('--execute', action='store_true', help='实际调用裁判；默认仅查看计划')
    args = parser.parse_args()
    selected = plan(args.eval_id)
    if not args.execute:
        print(json.dumps({'count': len(selected), 'case_ids': [record['case_id'] for _, record in selected],
                          'model_calls': 0}, ensure_ascii=False))
        return
    output = args.output or ROOT / 'runs/rejudge' / uuid.uuid4().hex
    print(json.dumps(execute(args.eval_id, output, args.settings), ensure_ascii=False))


if __name__ == '__main__':
    main()
