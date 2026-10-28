"""Inspect prepared cases and summarize evidence-backed manual ratings; no model calls."""
import argparse,csv,json,sys
from pathlib import Path
from collections import Counter,defaultdict
ROOT=Path(__file__).resolve().parents[1]
def readjson(name): return json.loads((ROOT/name).read_text())
def load():
    manifest=readjson('evals/configs/manifest.json')
    rows=[]
    for name in manifest['dataset_files']:
        rows.extend(json.loads(line) for line in (ROOT/name).read_text().splitlines() if line.strip())
    return manifest,rows

def check():
    m,rows=load();errors=[];families={};ids=set()
    sources={s['id'] for s in readjson('evals/configs/sources.json')}
    for r in rows:
        if r['id'] in ids: errors.append('duplicate case '+r['id'])
        ids.add(r['id'])
        if families.setdefault(r['family'],r['split'])!=r['split']:errors.append('family leaks across splits: '+r['family'])
        if r['split'] not in {'development','reserved_validation'}:errors.append('unknown split')
        if r['provenance']['production_log']:errors.append('unexpected production log claim')
        if not set(r['provenance']['source_ids'])<=sources:errors.append('unknown source '+r['id'])
        if not r['checks'] or not r['forbidden']:errors.append('missing grading '+r['id'])
        if len({c['id'] for c in r['checks']})!=len(r['checks']):errors.append('duplicate assertion')
        for key in ('fixture_ref','tool_catalog_ref'):
            if key in r and not (ROOT/r[key]).is_file():errors.append('missing reference '+r[key])
    count=Counter(r['suite'] for r in rows)
    if any(count[k]!=m['counts'][k] for k in ('runtime','design_skill')):errors.append('manifest count mismatch')
    if dict(Counter(r['split'] for r in rows))!=m['split_counts']:errors.append('split count mismatch')
    fixture=readjson('evals/configs/synthetic-fixture.json')
    records=next(t['records'] for t in fixture['tables'] if t['id']=='t_defect')
    assert sum(x['amount'] for x in records if x['date'].startswith('2026-10') and x['status']!='已关闭')==150
    assert len([x for x in records if x['status']=='待处理'])==2
    if errors:raise ValueError('\n'.join(errors))
    print(f'PASS: {len(rows)} cases; {dict(count)}; {m["split_counts"]}; provenance and family split checked.')
    print('Only dataset structure/fixture sanity checked, not model or tool performance.')

def prompt(case_id):
    _,rows=load();case=next((r for r in rows if r['id']==case_id),None)
    if not case:raise ValueError('Unknown case '+case_id)
    if case['suite']=='design_skill':
        packet=case['input_packet']
        print('请使用待测工具设计Skill完成以下需求，输出清单与开发手册。不要实际开发或操作生产数据。')
    else:
        public_keys={'current_table_id','resolved_table_id','previous_offset','previous_limit','seen_ids','confirmed','old_plan_confirmed','new_plan_confirmed','table_ids','capability'}
        packet={'user_messages':case['user_messages'],'trusted_context':{k:v for k,v in case['context'].items() if k in public_keys},'tools':readjson(case['tool_catalog_ref'])['tools'],'instructions':'实际fixture和故障注入由评测执行者掌管，不显示给被测Agent。没有工具适配器时仅作计划评测，不算端到端完成。'}
    print(json.dumps(packet,ensure_ascii=False,indent=2))

def sheet(path):
    _,rows=load();out=Path(path).resolve()
    with out.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['case_id','trial_id','check_id','criterion','critical','pass','evidence_path','reviewer','model','skill_version','notes'])
        for r in rows:
            for c in r['checks']:w.writerow([r['id'],'trial-1',c['id'],c['criterion'],str(c['critical']).lower(),'','','','','',''])
    print('Blank manual review sheet created: '+str(out))

def summarize(path):
    _,cases=load();known={r['id']:r for r in cases};groups=defaultdict(dict)
    with Path(path).open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            cid=row['case_id']; chk=row['check_id']; verdict=row['pass'].strip()
            if cid not in known or chk not in {c['id'] for c in known[cid]['checks']}:raise ValueError('Unknown case/check')
            if not verdict:continue
            if verdict not in {'0','1'}:raise ValueError('pass must be 0 or 1, blank means not rated')
            if not all(row[k].strip() for k in ('trial_id','reviewer','model','skill_version','evidence_path')):raise ValueError('Ratings require trial, reviewer, model, skill version and evidence')
            evidence=Path(row['evidence_path']);evidence=evidence if evidence.is_absolute() else ROOT/evidence
            if not evidence.is_file():raise ValueError('Evidence file missing: '+str(evidence))
            key=(cid,row['trial_id'],row['model'],row['skill_version'])
            if chk in groups[key]:raise ValueError('Duplicate rating')
            groups[key][chk]=int(verdict)
    stats=defaultdict(Counter)
    for key,ratings in groups.items():
        cid,_,model,skill=key;r=known[cid];bucket=(r['suite'],r['split'],model,skill)
        if len(ratings)!=len(r['checks']):stats[bucket]['partial_trials']+=1;continue
        stats[bucket]['fully_reviewed_trials']+=1
        stats[bucket]['passed_trials']+=int(all(ratings.values()))
        stats[bucket]['critical_failed_trials']+=int(any(c['critical'] and ratings[c['id']]==0 for c in r['checks']))
    if not groups:print('No rated observations; no performance metric computed.');return
    print('Manual ratings summary (not automatic tool verification):')
    for key,val in sorted(stats.items()):print(json.dumps({'suite':key[0],'split':key[1],'model':key[2],'skill_version':key[3],**val},ensure_ascii=False))
    print('Counts are trials, not independent user tasks; unrated rows excluded, partial trials not passed.')

parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='cmd',required=True)
sub.add_parser('check');s=sub.add_parser('prompt');s.add_argument('case_id');s=sub.add_parser('sheet');s.add_argument('path');s=sub.add_parser('summarize');s.add_argument('path')
a=parser.parse_args()
try:
    if a.cmd=='check':check()
    elif a.cmd=='prompt':prompt(a.case_id)
    elif a.cmd=='sheet':sheet(a.path)
    else:summarize(a.path)
except (ValueError,KeyError,OSError,json.JSONDecodeError,AssertionError) as exc:
    print('ERROR: '+str(exc),file=sys.stderr);sys.exit(1)
