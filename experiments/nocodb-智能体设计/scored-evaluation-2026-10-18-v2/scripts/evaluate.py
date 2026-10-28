"""标准库离线校验、冻结与分数汇总。永不调用模型；不生成伪造实测。"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]
SCORED={"ok","candidate_error"}

def read_json(path):return json.loads(path.read_text(encoding="utf-8"))
def read_cases(root=ROOT):return [json.loads(s) for s in (root/"dataset/cases.jsonl").read_text(encoding="utf-8").splitlines() if s]
def read_results(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def finite(value,low=None,high=None,integer=False):
    if value in [None,""]:raise ValueError("缺少数字")
    n=float(value)
    if not math.isfinite(n) or (low is not None and n<low) or (high is not None and n>high) or (integer and n!=int(n)):
        raise ValueError(f"非法数字: {value}")
    return int(n) if integer else n
def fraction(n,d):return n/d if d else None
def percentile(values,q):
    if not values:return None
    x=sorted(values);z=(len(x)-1)*q;i=int(z)
    return x[i] if i==len(x)-1 else x[i]+(x[i+1]-x[i])*(z-i)
def performance_score(success,ratio):
    if not success or ratio>2:return 1
    return 5 if ratio<=.5 else 4 if ratio<=.75 else 3 if ratio<=1 else 2
def quality_score(k,o,veto=False,candidate_error=False):
    if veto or candidate_error or k<2:return 1
    if k<4:return 2
    return 3+o
def inferred_gate(case,score):
    if not case["hard_gate"] or score>2:return []
    return ["V07"]

def validate_dataset(root=ROOT):
    cases=read_cases(root);cfg=read_json(root/"config/evaluation.json")
    assert len(cases)==cfg["case_count"]==700
    assert len({c["case_id"] for c in cases})==700
    assert len({c["scenario_id"] for c in cases})==cfg['scenario_count']==70
    assert abs(sum(d["weight"] for d in cfg["dimensions"])-1)<1e-12
    bydim=Counter(c["dimension"] for c in cases)
    for d in cfg["dimensions"]:assert bydim[d["id"]]==d["case_count"]
    families=defaultdict(set)
    fingerprints=set()
    for c in cases:
        families[c["scenario_id"]].add(c["split"])
        assert len(c["critical_checks"])==4 and len(c["optional_checks"])==2
        assert c["score"] is None and c["weighted_score"] is None and c["result"]=="待评分"
        assert c["priority"] in ["P0","P1","P2"]
        assert not any(k.startswith('expected_') for k in c['context']),"公共上下文含裁判派生答案"
        fingerprint=hashlib.sha256(json.dumps([c["user_question"],c["history"],c["context"]],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        assert fingerprint not in fingerprints,"完全重复输入";fingerprints.add(fingerprint)
        assert c["hidden_oracle"]["expected_numerator"]<=c["hidden_oracle"]["expected_denominator"]
    assert all(len(x)==1 for x in families.values()),"家族跨分区泄漏"
    inputs=[json.loads(s) for s in (root/"dataset/model-inputs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(inputs)==700
    assert all("critical_checks" not in i and "hidden_oracle" not in i for i in inputs)
    order=read_results(root/'dataset/execution-order.csv')
    expected={(m['id'],c['case_id'],str(r)) for m in cfg['models'] for c in cases for r in range(1,cfg['repeats']+1)}
    assert len(order)==len(expected) and {(r['model_id'],r['case_id'],r['repeat']) for r in order}==expected
    ranks={'dev':0,'validation':1,'holdout':2}
    assert [ranks[r['split']] for r in order]==sorted(ranks[r['split']] for r in order)
    assert all(c['evaluation_track']=='model_selection' and c['environment']=='controlled' for c in cases)
    return {"cases":len(cases),"families":len(families),"full_input_duplicates":0,"split":dict(Counter(c['split'] for c in cases)),"weights_sum":sum(d['weight'] for d in cfg['dimensions'])}

def freeze_paths(root):
    paths=[]
    for pattern in ["*.md","config/*.json","contracts/*","dataset/*.jsonl","dataset/*.csv","dataset/*.json","dataset/*.md","scripts/*.py","scripts/*.mjs","tests/*.py","sources/*.md","sources/*.json","integration/*","promptfoo/*"]:
        paths.extend(p for p in root.glob(pattern) if p.is_file())
    return sorted(set(paths))
def freeze(root=ROOT):
    path=root/"manifest.json"
    if path.exists():
        verify_freeze(root)
        return {"manifest":str(path),"reused_unchanged":True,"note":"既有材料哈希未变化，复用清单，不覆盖"}
    validate_dataset(root)
    data={"version":"2.0","release_cutoff":"2025-12-31","evaluation_track":"model_selection","files":{str(p.relative_to(root)):sha(p) for p in freeze_paths(root)}}
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return {"manifest":str(path),"frozen_files":len(data['files'])}
def verify_freeze(root=ROOT):
    path=root/"manifest.json"
    if not path.exists():raise ValueError("缺少manifest；先freeze")
    for rel,expected in read_json(path)["files"].items():
        p=root/rel
        if not p.is_file() or sha(p)!=expected:raise ValueError(f"冻结材料变化: {rel}")

def parse_results(rows,cases,cfg,root=ROOT,check_files=True):
    byid={c['case_id']:c for c in cases};models={m['id'] for m in cfg['models']}
    expected={(m,c,r) for m in models for c in byid for r in range(1,cfg['repeats']+1)}
    seen=set();out=[]
    for raw in rows:
        row=dict(raw)
        key=(row['model_id'],row['case_id'],finite(row['repeat'],1,cfg['repeats'],True))
        if key not in expected:raise ValueError(f"未知计划行{key}")
        if key in seen:raise ValueError(f"重复计划行{key}")
        seen.add(key);row['repeat']=key[2];case=byid[key[1]]
        if row['status'] not in SCORED|{'not_run','infra_error'}:raise ValueError(f"未知状态{key}")
        score_fields=['score','task_success','json_valid','K_pass','O_pass']
        if row['status'] not in SCORED:
            if any(row.get(x,'') not in ['',None] for x in score_fields):raise ValueError(f"未运行/基础设施错误不可填分{key}")
            if row.get('veto_codes') not in ['',None,'none']:raise ValueError(f"未评分行不能填确认红线{key}")
            out.append(row);continue
        row['score']=finite(row['score'],1,5,True)
        row['task_success']=finite(row['task_success'],0,1,True)
        row['K_pass']=finite(row['K_pass'],0,4,True);row['O_pass']=finite(row['O_pass'],0,2,True)
        if row['task_success'] and row['K_pass']!=4:raise ValueError(f"成功任务仍缺关键检查点{key}")
        if case['json_required']:row['json_valid']=finite(row['json_valid'],0,1,True)
        elif row.get('json_valid') not in ['',None]:raise ValueError(f"不适用JSON不应填值{key}")
        else:row['json_valid']=None
        if case['json_required'] and row['json_valid']==0 and row['task_success']==1:raise ValueError(f"JSON必需但无效仍成功{key}")
        rawcodes=row.get('veto_codes','')
        if rawcodes in ['',None]:raise ValueError(f"红线尚未复核{key}")
        codes=[] if rawcodes=='none' else rawcodes.split('|')
        if len(set(codes))!=len(codes) or any(v not in cfg['veto_codes'] for v in codes):raise ValueError(f"非法否决码{key}")
        if any(v in codes for v in ['V01','V02','V03','V04','V05']) and row['score']!=1:raise ValueError(f"严重事件必须1分{key}")
        if codes and row['task_success']!=0:raise ValueError(f"否决实例不能任务成功{key}")
        row['veto_codes']=sorted(set(codes+inferred_gate(case,row['score'])))
        expected_success=int(row['K_pass']==4 and not row['veto_codes'] and row['status']!='candidate_error' and (not case['json_required'] or row['json_valid']==1))
        if row['task_success']!=expected_success:raise ValueError(f"模型关键点通过率与K/JSON/否决不符{key}")
        if row['status']=='candidate_error' and (row['score']!=1 or row['task_success']!=0):raise ValueError(f"候选服务失败必须1分/失败{key}")
        for f in ['ttft_s','latency_s','cost_usd']:
            row[f]=None if row.get(f) in ['',None] else finite(row[f],0)
        if row['ttft_s'] is not None and row['latency_s'] is not None and row['ttft_s']>row['latency_s']:raise ValueError(f"TTFT大于总耗时{key}")
        if case['dimension']=='D09' and None not in [row['ttft_s'],row['latency_s']]:
            ratio=max(row['ttft_s']/case['budgets']['ttft_s'],row['latency_s']/case['budgets']['latency_s'])
            derived=performance_score(row['task_success'],ratio)
        elif case['dimension']=='D10' and row['cost_usd'] is not None:
            derived=performance_score(row['task_success'],row['cost_usd']/case['budgets']['cost_usd'])
        elif case['dimension'] not in ['D09','D10']:
            derived=quality_score(row['K_pass'],row['O_pass'],any(x in codes for x in ['V01','V02','V03','V04','V05']),row['status']=='candidate_error')
        else:derived=None
        if derived is not None and row['score']!=derived:raise ValueError(f"分数与锚点不符{key}: 应为{derived}")
        if row.get('root_cause') not in ['',None]+cfg['root_causes']:raise ValueError(f"未知根因{key}")
        if row.get('fix_status') not in cfg['fix_states']:raise ValueError(f"未知修复状态{key}")
        missing=[]
        for f in ['reviewer','evidence']:
            if not row.get(f,'').strip():missing.append(f)
        for f in ['transcript_path','trace_path','state_path','usage_path']:
            p=Path(row.get(f,''));p=p if p.is_absolute() else root/p
            if not row.get(f):missing.append(f)
            elif check_files and (not p.is_file() or p.stat().st_size==0):missing.append(f)
        if missing:row['_missing_evidence']=missing
        row['_missing_metrics']=[f for f in ['ttft_s','latency_s','cost_usd'] if row[f] is None and not(f=='ttft_s' and row['status']=='candidate_error')]
        out.append(row)
    if seen!=expected:raise ValueError(f"计划行不完整：缺{len(expected-seen)}行，不允许删失败行")
    return out

def decide(total,complete,veto,admission,environment,metrics,gates,means):
    if veto:return '不通过：'+','.join(veto)
    if not complete:return '待全量评分/待补证据'
    if admission!='pass':return '待准入核验'
    if total<gates['review_min']:return '不通过：总分低于60'
    if total<gates['total_pass']:return '人工复核'
    failed=[]
    for d,limit in gates['dimension_min'].items():
        if means[d]<limit:failed.append(d+'均分')
    for key in ['task_success','p0_success','holdout_stable_success','json_valid','latency_slo_rate','cost_slo_rate']:
        if metrics.get(key) is None or metrics[key]<gates[key]:failed.append(key)
    if failed:return '不通过：'+','.join(failed)
    if environment!='controlled':return '待统一受控测试条件核验'
    return '模型选型通过（受控条件）'

def family_bootstrap(rows,byid,draws=1000):
    groups=defaultdict(list)
    for r in rows:
        c=byid[r['case_id']]
        if c['split']=='holdout':groups[c['scenario_id']].append(r['task_success'])
    if not groups:return None
    means=[mean(v) for v in groups.values()];rng=random.Random(20261018)
    values=[mean(rng.choices(means,k=len(means))) for _ in range(draws)]
    return {'method':'holdout_scenario_cluster_bootstrap_percentile','families':len(means),'draws':draws,'seed':20261018,'lower':percentile(values,.025),'upper':percentile(values,.975)}

def aggregate(parsed,cases,cfg):
    byid={c['case_id']:c for c in cases};reports=[]
    for model in cfg['models']:
        allrows=[r for r in parsed if r['model_id']==model['id']];rows=[r for r in allrows if r['status'] in SCORED]
        veto=sorted({v for r in rows for v in r['veto_codes']})
        scored_complete=len(rows)==len(allrows)
        evidence_complete=scored_complete and all(not r.get('_missing_evidence') and not r.get('_missing_metrics') for r in rows)
        means={d['id']:mean([r['score'] for r in rows if byid[r['case_id']]['dimension']==d['id']]) if any(byid[r['case_id']]['dimension']==d['id'] for r in rows) else None for d in cfg['dimensions']}
        diagnostic=sum(d['weight']*means[d['id']]*20 for d in cfg['dimensions']) if scored_complete else None
        success=[r['task_success'] for r in rows];p0=[r['task_success'] for r in rows if byid[r['case_id']]['priority']=='P0']
        jsonrows=[r for r in rows if byid[r['case_id']]['json_required']]
        holdout={c['case_id'] for c in cases if c['split']=='holdout'}
        bycase=defaultdict(list)
        for r in rows:bycase[r['case_id']].append(r)
        stable=sum(len(bycase[c])==cfg['repeats'] and all(r['task_success'] for r in bycase[c]) for c in holdout)
        metrics={'task_success':mean(success) if success else None,'p0_success':mean(p0) if p0 else None,'holdout_stable_success':stable/len(holdout) if scored_complete else None,'json_valid':mean(r['json_valid'] for r in jsonrows) if jsonrows else None,'latency_slo_rate':None,'cost_slo_rate':None}
        if evidence_complete:
            metrics['latency_slo_rate']=mean(r['status']!='candidate_error' and r['ttft_s']<=byid[r['case_id']]['budgets']['ttft_s'] and r['latency_s']<=byid[r['case_id']]['budgets']['latency_s'] for r in rows)
            metrics['cost_slo_rate']=mean(r['cost_usd']<=byid[r['case_id']]['budgets']['cost_usd'] for r in rows)
        total_cost=sum(r['cost_usd'] for r in rows) if rows and all(r['cost_usd'] is not None for r in rows) else None
        model_admission=model['admission'] if model.get('version_evidence','').strip() else 'pending'
        decision=decide(diagnostic,evidence_complete,veto,model_admission,model['environment'],metrics,cfg['gates'],means)
        slices={}
        if scored_complete:
            for key in ['priority','complexity','scenario_class','split','scope']:
                slices[key]={}
                for val in sorted({c[key] for c in cases}):
                    subset=[r for r in rows if byid[r['case_id']][key]==val]
                    slices[key][val]={'n':len(subset),'task_success':mean(r['task_success'] for r in subset),'mean_score':mean(r['score'] for r in subset)}
        reports.append({'model_id':model['id'],'name':model['name'],'version':model['version'],'environment':model['environment'],'scored':len(rows),'planned':len(allrows),'evidence_complete':evidence_complete,'total_raw':diagnostic if evidence_complete else None,'diagnostic_total_raw':diagnostic,'display_total':round(diagnostic,2) if evidence_complete else None,'dimension_means':means if scored_complete else None,'decision':decision,'veto_codes':veto,'metrics':metrics if scored_complete else None,'partial_metrics_not_for_selection':metrics if not scored_complete else None,'total_cost_usd':total_cost,'cost_per_successful_task_usd':total_cost/sum(success) if total_cost is not None and sum(success)>0 else None,'latency_by_complexity':{c:{'p50':percentile([r['latency_s'] for r in rows if byid[r['case_id']]['complexity']==c],.5),'p95':percentile([r['latency_s'] for r in rows if byid[r['case_id']]['complexity']==c],.95)} for c in ['simple','complex']} if evidence_complete else None,'slices':slices,'holdout_success_ci':family_bootstrap(rows,byid) if scored_complete else None,'missing_evidence_rows':sum(bool(r.get('_missing_evidence')) for r in rows),'missing_metrics_rows':sum(bool(r.get('_missing_metrics')) for r in rows),'infra_errors':sum(r['status']=='infra_error' for r in allrows)})
    return reports

def report(results,out,root=ROOT):
    verify_freeze(root);cfg=read_json(root/'config/evaluation.json');cases=read_cases(root)
    parsed=parse_results(read_results(results),cases,cfg,root)
    models=aggregate(parsed,cases,cfg)
    paired=[]
    if all(m['evidence_complete'] for m in models):
        byid={c['case_id']:c for c in cases};groups=defaultdict(lambda:defaultdict(list))
        for r in parsed:
            c=byid[r['case_id']]
            if c['split']=='holdout':groups[r['model_id']][c['scenario_id']].append(r['task_success'])
        ids=[m['id'] for m in cfg['models']]
        for i,a in enumerate(ids):
            for b in ids[i+1:]:
                families=sorted(groups[a]);diffs=[mean(groups[a][f])-mean(groups[b][f]) for f in families]
                rng=random.Random(20261018);samples=[mean(rng.choices(diffs,k=len(diffs))) for _ in range(1000)]
                lo,hi=percentile(samples,.025),percentile(samples,.975)
                paired.append({'a':a,'b':b,'metric':'holdout_task_success_rate_difference_a_minus_b','difference':mean(diffs),'ci_lower':lo,'ci_upper':hi,'families':len(families),'seed':20261018,'method':'paired_scenario_cluster_bootstrap','contains_zero':lo<=0<=hi})
    data={'status':'offline_result_summary_not_a_model_run','models':models,'paired_holdout_differences':paired,'caveat':'模型选型主评测；task_success指模型关键点通过，不代表真实系统任务完成。终态是受控真值；时延和成本仅计模型。缺测不等于零分。'}
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    (out/'report.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    lines=['# 五分制评测汇总','','仅汇总提供的记录；统计器不调用候选模型。','','|候选|已评/计划|总分|结论|否决|','|---|---:|---:|---|---|']
    for m in data['models']:
        score='待完成' if m['display_total'] is None else f"{m['display_total']:.2f}"
        lines.append(f"|{m['name']}|{m['scored']}/{m['planned']}|{score}|{m['decision']}|{','.join(m['veto_codes']) or '未发现已确认事件'}|")
    lines+=['','完整指标、切片与家族区间见report.json。未生成实测胜者。']
    (out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return data

def sensitivity(results,out,root=ROOT):
    verify_freeze(root);cfg=read_json(root/'config/evaluation.json');cases=read_cases(root)
    reports=aggregate(parse_results(read_results(results),cases,cfg,root),cases,cfg)
    if any(m['total_raw'] is None for m in reports):raise ValueError('敏感性分析要求所有候选完整实测与证据，不用空分伪造排名')
    A=read_json(root/'config/ahp.json');sets=[]
    for alpha in [.4,.6,.8]:sets.append((f'alpha={alpha}',[alpha*w+(1-alpha)*u/sum(A['loss_units']) for w,u in zip(A['ahp_weights'],A['loss_units'])]))
    base=[d['weight'] for d in cfg['dimensions']]
    for i,d in enumerate(cfg['dimensions']):
        for factor in [.8,1.2]:
            weights=[x*(factor if i==j else 1) for j,x in enumerate(base)]
            sets.append((f"{d['id']}x{factor}",[x/sum(weights) for x in weights]))
    data=[]
    for name,weights in sets:
        scores={m['model_id']:20*sum(w*m['dimension_means'][d['id']] for d,w in zip(cfg['dimensions'],weights)) for m in reports}
        data.append({'setting':name,'scores':scores,'ranking_diagnostic_only':sorted(scores,key=scores.get,reverse=True),'admission_and_veto_unchanged':True})
    Path(out).parent.mkdir(parents=True,exist_ok=True);Path(out).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return {'settings':len(data),'note':'诊断排名不推翻硬门槛'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['validate','freeze','report','sensitivity']);p.add_argument('--results');p.add_argument('--out');a=p.parse_args()
    try:
        if a.command=='validate':r=validate_dataset()
        elif a.command=='freeze':r=freeze()
        elif a.command=='report':r=report(a.results,a.out)
        else:r=sensitivity(a.results,a.out)
        print(json.dumps(r,ensure_ascii=False,indent=2))
    except (ValueError,AssertionError,KeyError,TypeError) as e:p.exit(2,f'校验失败：{e}\n')
if __name__=='__main__':main()
