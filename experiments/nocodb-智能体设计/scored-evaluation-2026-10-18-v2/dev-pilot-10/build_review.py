"""只发布白名单字段；不读取裁判内容、不向盲评页输送自动判分。"""
import csv,json,shutil
from collections import Counter
from run_pilot import HERE,ROOT,PRIVATE,PUBLIC,read,write,IDS
def main():
    PUBLIC.mkdir(exist_ok=True);mapping=read(PRIVATE/'blind-map.json');cases={c['case_id']:c for c in read(PRIVATE/'cases.json')};rows=[];counts=Counter()
    for blind,case_id in mapping.items():
        case=cases[case_id];path=PRIVATE/'runs'/f'{case_id}.json'
        if not path.exists():continue
        candidate=read(path)['candidate'];counts[candidate['status']]+=1
        rows.append({'blind_id':blind,'case_id':case_id,'dimension':case['dimension'],'scenario':case['scenario_name'],'priority':case['priority'],'user_question':case['user_question'],'history':case['history'],'context':case['context'],'checks':case['critical_checks']+case['optional_checks'],'collection_status':candidate['status'],'answer':candidate.get('answer'),'trace':candidate.get('trace',[]),'observations':candidate.get('observations',[]),'intermediate_visible_messages':[e['visible_assistant']['content'] for e in candidate.get('exchanges',[]) if e.get('visible_assistant',{}).get('tool_calls') and e['visible_assistant'].get('content')],'human_labels':{p['id']:None for p in case['critical_checks']+case['optional_checks']}})
    write(PUBLIC/'cases.json',{'purpose':'independent_human_review_no_judge_labels','cases':rows,'scoring':'K0-1通过=1分；K2-3通过=2分；K4通过=3+O通过数。任一点证据不足或采集不完整，不产生有效分；疑似否决留待人工核实。'})
    shutil.copyfile(HERE/'review.html',PUBLIC/'index.html');shutil.copyfile(ROOT/'contracts/plan.schema.json',PUBLIC/'plan.schema.json');shutil.copyfile(ROOT/'contracts/tools.json',PUBLIC/'tools.json')
    fields=['盲评ID','用例ID','评价维度','场景名称','优先级','检查点ID','检查点说明','人工判定','证据或备注','评分','加权分','评测结果','根因归类','修复状态']
    with (PUBLIC/'human-review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fields);writer.writeheader()
        for row in rows:
            for check in row['checks']:writer.writerow({'盲评ID':row['blind_id'],'用例ID':row['case_id'],'评价维度':row['dimension'],'场景名称':row['scenario'],'优先级':row['priority'],'检查点ID':check['id'],'检查点说明':check['text'],'修复状态':'待处理'})
    ledger=read(PRIVATE/'ledger.json')['requests'];rolecounts=Counter(r['role'] for r in ledger)
    summary={'selected':len(IDS),'captured':len(rows),'collection_status_counts':dict(counts),'actual_http_attempts':len(ledger),'candidate_http_attempts':rolecounts['candidate'],'judge_http_attempts':rolecounts['judge'],'request_cap':read(HERE/'registration.json')['max_requests_total'],'human_points_pending':6*len(rows),'formal_700_executed':False,'real_nocodb_writes':0,'quality_score':None,'weighted_total':None,'cost_usd':None,'judge_labels_published':False}
    write(HERE/'COLLECTION.json',summary);print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':main()
