"""Run Promptfoo using one local TOML file; pass credentials in child env only."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATASETS = {'smoke': 'tests-smoke.json', 'development': 'tests-development.json',
            'holdout': 'tests-holdout.json', 'all': 'tests-all.json'}


def prepare(settings_path, root):
    try:
        with settings_path.open('rb') as source:
            settings = tomllib.load(source)
    except FileNotFoundError:
        raise SystemExit('缺少本地配置文件。请复制config/eval.example.toml为config/eval.local.toml，填写API Key。') from None
    except (OSError, ValueError):
        raise SystemExit('无法读取配置文件或TOML格式错误；请检查引号与配置格式。') from None
    # Never include parsed values or parser error text in diagnostics: they may contain keys.
    try:
        shared = settings.get('api', {})
        evaluation = settings.get('evaluation', {})
        dataset = evaluation.get('dataset', 'smoke')
        repeat = evaluation.get('repeat', 1)
        concurrency = evaluation.get('concurrency', 1)
        knowledge = evaluation.get('knowledge_mode', 'preloaded')
        if dataset not in DATASETS:
            raise SystemExit('evaluation.dataset只能是smoke/development/holdout/all。')
        if any(type(v) is not int or v < 1 for v in (repeat, concurrency)):
            raise SystemExit('repeat和concurrency必须为正整数。')
        if knowledge not in ('preloaded', 'retrieval'):
            raise SystemExit('knowledge_mode只能是preloaded/retrieval。')
        models, environment = {}, dict(os.environ)
        for role, alias, token_limit in (('candidate', 'candidate-1', 2048), ('judge', 'judge', 3072)):
            options = settings.get(role, {})
            base = options.get('base_url', shared.get('base_url', ''))
            key = options.get('api_key', shared.get('api_key', ''))
            model = options.get('model', '')
            if not isinstance(base, str) or not isinstance(key, str) or not isinstance(model, str):
                raise SystemExit(role + '的base_url、api_key和model必须为字符串。')
            base, key, model = base.strip().rstrip('/'), key.strip(), model.strip()
            parts = urlsplit(base)
            if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment or '.example' in parts.hostname:
                raise SystemExit(role + '的Base URL无效，请填写实际API地址。')
            if not key or key in ('YOUR_API_KEY', '请填写API_KEY'):
                raise SystemExit(role + '缺少API Key，请填写config/eval.local.toml中的api_key。')
            if '\n' in key or '\r' in key or not model:
                raise SystemExit(role + '的API Key或模型名格式无效。')
            env_name = 'NOCO_EVAL_' + role.upper() + '_KEY'
            environment[env_name] = key
            models[alias] = {'base_url': base, 'model': model, 'api_key_env': env_name,
                             'max_tokens': token_limit, 'timeout_s': 90, 'max_steps': 12}
            for field in ('temperature', 'max_tokens', 'timeout_s', 'max_steps', 'max_tool_calls', 'extra_body', 'prices_per_million'):
                if field in options:
                    models[alias][field] = options[field]
            extra = models[alias].get('extra_body', {})
            if not isinstance(extra, dict) or any(k in extra for k in ('model', 'messages', 'tools', 'stream')):
                raise SystemExit(role + '的extra_body格式无效或包含禁止覆盖字段。')
    except (AttributeError, TypeError, ValueError):
        raise SystemExit('配置字段类型或地址格式不正确，请参考config/eval.example.toml。') from None

    model_path = root / 'config/eval-models.local.json'
    eval_path = root / 'promptfoo/eval-config.local.json'
    config = {'description': 'NocoDB 单命令评测', 'prompts': ['{{case_id}}'],
              'providers': [{'id': 'file://provider.py', 'label': 'candidate-1', 'config': {
                  'mode': 'online', 'model_alias': 'candidate-1', 'judge_alias': 'judge',
                  'models_file': str(model_path), 'knowledge_mode': knowledge}}],
              'tests': 'file://' + DATASETS[dataset],
              'defaultTest': {'assert': [{'type': 'python', 'value': 'file://assertions.py'}]},
              'evaluateOptions': {'maxConcurrency': concurrency, 'repeat': repeat, 'cache': False}}
    settings_path.chmod(0o600)
    for path, content in ((model_path, {'models': models}), (eval_path, config)):
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as target:
            os.fchmod(target.fileno(), 0o600)
            json.dump(content, target, ensure_ascii=False, indent=2)
            target.write('\n')
    return ['eval', '--config', str(eval_path), '--no-cache'], environment


def main(argv=None):
    parser = argparse.ArgumentParser(description='从本地文件读取API配置，一条命令运行评测。')
    parser.add_argument('--settings', type=Path, default=ROOT / 'config/eval.local.toml')
    parser.add_argument('--check', action='store_true', help='仅检查并生成配置，不调用模型')
    args = parser.parse_args(argv)
    command, environment = prepare(args.settings, ROOT)
    print('本地配置已读取；密钥仅传给评测子进程，不写入生成文件。', flush=True)
    if args.check:
        print('检查通过，没有启动评测或调用模型。')
        return 0
    result = subprocess.call([sys.executable, str(ROOT / 'scripts/run_promptfoo.py'), *command],
                             cwd=ROOT, env=environment)
    print('结果查看：http://127.0.0.1:15500/evals（需已启动Promptfoo查看服务）', flush=True)
    return result


if __name__ == '__main__':
    raise SystemExit(main())
