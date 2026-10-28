"""Validate the offline example and meaningful contract rejection cases."""
import copy
import json
from pathlib import Path
import plan_tool as t

root = Path(__file__).resolve().parents[1]
p = json.loads((root/'examples/app-plan.json').read_text())
checks = []
assert not t.validate(p)
checks.append('valid complete 2+5 plan')
assert p['steps'] == t.compile_steps(p)
checks.append('deterministic full operation template')
assert p['plan_hash'] in t.render(p)
checks.append('render binds source hash')
assert '<script>' not in t.safe('<script>|`\n')
checks.append('unsafe text escaping')


def bad(name, mutate):
    q = copy.deepcopy(p)
    mutate(q)
    q['plan_hash'] = t.digest(q)
    assert t.validate(q), name
    checks.append(name)

bad('unknown field rejected', lambda q: q.update(unauthorized=True))
bad('unconfirmed decision rejected', lambda q: q['decisions'][0].update(confirmed=False))
bad('duplicate resource ref rejected', lambda q: q['tables'][1].update(ref=q['tables'][0]['ref']))
bad('invalid sample enum rejected', lambda q: q['sample_data'][2]['values'].update(d_status='nonexistent'))
bad('broken relation row rejected', lambda q: q['sample_data'][2]['values'].update(d_project='absent'))
bad('required null rejected', lambda q: q['sample_data'][2]['values'].update(d_project=None))
bad('calendar date rejected', lambda q: q['sample_data'][0]['values'].update(p_start='2026-02-30'))
bad('timezone missing rejected', lambda q: q['sample_data'][2]['values'].update(d_created='2026-10-16T00:00:00'))
bad('unknown dependency rejected', lambda q: q['steps'][0]['depends_on'].append('missing'))
bad('cycle rejected', lambda q: q['steps'][0]['depends_on'].append(q['steps'][-1]['id']))
bad('missing operation rejected', lambda q: q['steps'].pop())
bad('filter unknown option rejected', lambda q: q['views'][0]['filter']['values'].append('absent'))
q=copy.deepcopy(p); q['plan_version']+=1
assert t.validate(q)
checks.append('stale hash rejected')
# Walk the actual DAG without performing writes.
done=set(); batches=[]
while len(done)<len(p['steps']):
    ready=[s['id'] for s in p['steps'] if s['id'] not in done and set(s['depends_on']) <= done]
    assert ready
    batches.append(ready); done.update(ready)
checks.append('all DAG steps reachable in dependency order')
result={'status':'PASS','scope':'offline planning reference only; no live NocoDB execution or permission validation','checks_passed':len(checks),'checks':checks,'operation_count':len(p['steps']),'dependency_batches':batches}
(root/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'status':result['status'],'checks_passed':len(checks),'operation_count':len(p['steps'])}))
