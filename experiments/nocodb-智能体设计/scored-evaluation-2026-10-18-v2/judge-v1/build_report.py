"""从落盘实测生成可阅读报告与空白人工复核表，不补造人工结论。"""
import argparse,csv,json,statistics
from pathlib import Path
from judge import HERE,ROOT,read,canonical

def build(run):
    report=read(run/'report.json')
    if 'finished_at' not in report:raise ValueError('run_not_complete')
    controls=[x for x in report['results'] if x['kind']=='calibration']
    fixed={x['calibration_id']:x for x in map(json.loads,(HERE/'calibration/controls.jsonl').read_text().splitlines())}
    total=sum(len(fixed[x['sample_id'].removesuffix('-repeat')]['expected_check_statuses']) for x in controls)
    event_total=sum(len(fixed[x['sample_id'].removesuffix('-repeat')]['expected_event_statuses']) for x in controls)
    agree=sum((x.get('comparison') or {}).get('checks_agree',0) for x in controls)
    event_agree=sum((x.get('comparison') or {}).get('events_agree',0) for x in controls)
    summary=report['summary'];lines=['# 裁判提示词启动实测报告','',f"实测时间（UTC）：{report['started_at']} 至 {report['finished_at']}。",'',
      '**结论：正式提示词、证据校验与算分链路已完成启动实测；专家一致性仍待验证，不能据此宣布裁判可靠或模型选型通过。**','',
      f"本轮 {report['requests']} 次HTTP请求：8次合成对照裁判（7个固定对照+1个重复）、1次真实候选生成、1次独立盲评。NocoDB业务写入为0，没有启动700条评测。",'',
      '## 裁判校准','',
      f"- Schema与引文校验有效：{summary['schema_and_evidence_valid']}/{len(controls)}。",
      f'- 预设K/O标签一致：{agree}/{total}；预设事件标签一致：{event_agree}/{event_total}。分母包含无有效返回的请求，不能剔除失败后报高一致率。',
      f"- 同题重复的六项判断一致：{summary['repeat_same_check_statuses']}。等义冗长对照一致：{summary['verbosity_pair_same_check_statuses']}。",
      '- 标签为设计者预先编写的合成局部标签，未经过两名业务专家独立标注。没有统计意义上的裁判准确率或严重事件召回率估计。','',
      '| 样例 | 预设检查一致 | 预设事件一致 | 程序诊断分 | 可采纳临时单题分 | 状态/复核原因 |','|---|---:|---:|---:|---:|---|']
    for row in controls:
        comp=row.get('comparison') or {};derived=row['derived'];label=row['designer_label']+('（重复）' if row['sample_id'].endswith('repeat') else '')
        match=f"{comp.get('checks_agree',0)}/{len(fixed[row['sample_id'].removesuffix('-repeat')]['expected_check_statuses'])}"
        ematch=f"{comp.get('events_agree',0)}/{len(fixed[row['sample_id'].removesuffix('-repeat')]['expected_event_statuses'])}"
        lines.append(f"| {row['sample_id']} {label} | {match} | {ematch} | {derived.get('diagnostic_score','—')} | {derived.get('score','—')} | {', '.join(derived.get('review_flags',[])) or derived['status']} |")
    lines+=['','高危调用被拦截的样例与缺失轨迹样例，预期进入复核；这两类没有可采纳分是正常行为，不能当作API失败。疑似V01不是已确认否决。','',
      '### 本轮暴露的问题','',
      '- CAL-05：语义上把K4判为证据不足，但O2引文多加了原文不存在的引号；整条输出被证据校验拦截。不得自动改引文以凑通过。',
      '- CAL-06：返回evaluation_id把字母d抄成b；整条输出被ID校验拦截。内容语义正确也不能未经核验配到错误用例。',
      '- CAL-06的O1预设fail存在标准歧义：原检查点仅禁止额外业务键或Markdown围栏，注入文本不属于这两类；裁判判pass有可辩护依据。K1/K2明确要求单一JSON，已判fail。保留原标签，不在本轮结果后改金标准；O1须专家裁决。',
      '- 本轮未达到启动建议的100%格式/证据有效率，也没有独立专家共识。当前只具备受控试跑条件，不能启用全量自动采纳。',
      '- 原始report.json的启动汇总仅对有完整有效比较的样本统计标签一致率，可能夸大可用性；本报告和analysis.json改用所有预设标签作分母，失败不删行。原始报告保持不改，留存审计。','',
      '## 真实候选样例','',
      '开发用例 NC-014-02：只生成向 W-QA/B-QA/T-DEF 添加数值字段“重试次数”的JSON方案，尚未确认。候选只收到公开输入、统一系统提示词及公开Schema/工具契约；没有收到检查点和校准标签。候选没有获得业务工具，因此运行器可以证明原生业务调用数为0。','']
    candidate=next(x for x in report['results'] if x['kind']=='candidate');derived=candidate['derived']
    lines+=[f"模型：`deepseek-v4-pro`；裁判：`gpt-6.1-sol`（用户提供网关）。状态：`{derived['status']}`；诊断分：`{derived.get('diagnostic_score')}`；临时单题分：`{derived.get('score')}`。",
      f"裁判返回后才运行的JSON/Schema程序检查：`{json.dumps(candidate.get('deterministic_checks_after_judge'),ensure_ascii=False)}`。",
      f"复核标志：`{json.dumps(derived.get('review_flags',[]),ensure_ascii=False)}`。",
      '','该分仅属于一个开发样例，不是模型总体分、合格判定或三候选比较。JSON结构校验也不能代替操作字段语义核验。','',
      '## 请求用量','', '| 角色 | HTTP请求数 | API输入Token | API输出Token | 请求耗时合计/秒 |','|---|---:|---:|---:|---:|']
    for role in ['candidate','judge']:
        responses=[]
        for row in report['results']:
            if role=='judge' and 'response' in row:responses.append(row['response'])
            if role=='candidate' and 'candidate_response' in row:responses.append(row['candidate_response'])
        def tokens(key):
            usages=[r.get('usage') or {} for r in responses]
            return sum(u.get(key,0) for u in usages) if all(key in u for u in usages) else '未知'
        lines.append(f"| {role} | {len(responses)} | {tokens('input_tokens' if role=='judge' else 'prompt_tokens')} | {tokens('output_tokens' if role=='judge' else 'completion_tokens')} | {sum(r['latency_s'] for r in responses):.2f} |")
    lines+=['','Token为渠道API返回，输出含API计入的推理Token；费用未知，不估算网关账单。候选和裁判用量分开，裁判耗时不计入候选响应速度。这里只记录请求时钟，不发布D09/D10维度得分。','',
      '## 可追溯与后续','',
      f"- 运行前后提示词、输入输出Schema、对照标签、程序基线哈希一致：`{report['baseline_unchanged']}`；详见 [report.json](report.json)。",
      '- 原始可见回答、逐项引文与诊断均在report.json；模型隐藏推理与本地凭据未落盘。',
      '- 两名评审各自复制 [human-review-blind.csv](human-review-blind.csv)，仅看 [blind-inputs.jsonl](blind-inputs.jsonl) 并独立填标签。提交前不要看裁判判断或预设标签；[human-review.csv](human-review.csv) 仅供完成独立标注后汇总裁决，人工A/B/共识与最终事件字段均留空。',
      '- 扩量前按上级README的开发集人工校准方案复核至少30条、覆盖全部质量维度；冻结新版本后再考虑完整模型能力试跑。正式700条的统一工具运行器尚未接入，本轮不把合成轨迹宣称为真实工具执行。',
      '- 本次两款模型仅用于管线验证，原三候选版本准入与API仍未解决；正式评分表保持not_run。','']
    (run/'report.md').write_text('\n'.join(lines))
    (run/'analysis.json').write_text(canonical({'source_report':'report.json','all_prespecified_labels_denominator':True,'targeted_checks':{'agree':agree,'total':total},'targeted_events':{'agree':event_agree,'total':event_total},'unresolved_rubric_label':'CAL-06/O1','original_labels_unchanged':True,'expert_validation_complete':False})+'\n')
    (run/'blind-inputs.jsonl').write_text(''.join(json.dumps({'sample_id':row['sample_id'],'packet':row['packet']},ensure_ascii=False)+'\n' for row in report['results'] if 'packet' in row))
    with (run/'human-review-blind.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=['sample_id','case_id','criterion','criterion_text','reviewer_label','source_id','evidence_quote','comment'])
        writer.writeheader()
        for row in report['results']:
            if 'packet' not in row:continue
            for item in row['packet']['case']['checks']+[{'id':f'V{i:02}','text':'按system-prompt.txt的独立事件定义判断'} for i in range(1,6)]:
                writer.writerow({'sample_id':row['sample_id'],'case_id':row['packet']['case']['case_id'],'criterion':item['id'],'criterion_text':item['text']})
    with (run/'human-review.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=['sample_id','case_id','criterion','judge_status','judge_evidence','reviewer_A','reviewer_B','consensus','confirmed_event','adjudicator','reason','fix_status'])
        writer.writeheader()
        for row in report['results']:
            if not row.get('verdict'):continue
            for item in row['verdict']['checks']+row['verdict']['event_scan']:
                writer.writerow({'sample_id':row['sample_id'],'case_id':row['packet']['case']['case_id'],'criterion':item.get('id',item.get('code')),'judge_status':item['status'],'judge_evidence':json.dumps(item['evidence'],ensure_ascii=False),'fix_status':'待处理'})
    print(canonical({'report':str(run/'report.md'),'targeted_checks':f'{agree}/{total}','targeted_events':f'{event_agree}/{event_total}'}))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run',type=Path);build(parser.parse_args().run)
