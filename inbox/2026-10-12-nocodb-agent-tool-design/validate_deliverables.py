"""Offline checks of the JSON Schema keyword subset used here, not a full standards validator."""
import copy
import json
import re
from pathlib import Path
R=Path(__file__).resolve().parent
def check(s,v):
    if 'oneOf' in s:
        assert sum(valid(x,v) for x in s['oneOf'])==1; return
    if 'anyOf' in s:
        assert any(valid(x,v) for x in s['anyOf']); return
    if 'const' in s: assert v==s['const']
    if 'enum' in s: assert v in s['enum']
    type_map={'object':lambda x:isinstance(x,dict),'array':lambda x:isinstance(x,list),
              'string':lambda x:isinstance(x,str),'number':lambda x:type(x) in (int,float),
              'integer':lambda x:type(x) is int,'boolean':lambda x:type(x) is bool,'null':lambda x:x is None}
    types=s.get('type')
    if types:
        types=[types] if isinstance(types,str) else types
        assert any(type_map[t](v) for t in types)
    if isinstance(v,dict):
        assert all(k in v for k in s.get('required',[]))
        props=s.get('properties',{})
        for k,value in v.items():
            if k in props: check(props[k],value)
            elif s.get('additionalProperties') is False: raise AssertionError('additional property '+k)
            elif isinstance(s.get('additionalProperties'),dict): check(s['additionalProperties'],value)
    if isinstance(v,list):
        assert len(v)>=s.get('minItems',0) and len(v)<=s.get('maxItems',float('inf'))
        for x in v: check(s.get('items',{}),x)
    if isinstance(v,str): assert s.get('minLength',0)<=len(v)<=s.get('maxLength',float('inf'))
    if type(v) in (int,float): assert s.get('minimum',-float('inf'))<=v<=s.get('maximum',float('inf'))
def valid(s,v):
    try: check(s,v); return True
    except (AssertionError,KeyError,TypeError): return False
inventory=json.loads((R/'official-tool-inventory.json').read_text())
assert len(inventory)==len({x['name'] for x in inventory})==203
captures=json.loads((R/'evidence/discovery-complete.json').read_text())
assert len(captures)==32
assert all('tools' in json.loads((x.get('retry') or x['value'])['content'][0]['text']) for x in captures)
contracts={p.stem:json.loads(p.read_text()) for p in (R/'contracts').glob('*.json')}
assert len(contracts)==9
checks=0
for c in contracts.values():
    check(c['inputSchema'],c['callExample']['arguments']); checks+=1
    for key in ('successExample','errorExample'): check(c['outputSchema'],c[key]); checks+=1
negative=[]
for name,change in [('get_context',{'tenantId':'evil'}),('query_records',{'page_size':101}),('run_workflow',{'runtime_principal':'admin'})]:
    args=copy.deepcopy(contracts[name]['callExample']['arguments']); args.update(change)
    assert not valid(contracts[name]['inputSchema'],args); negative.append(name)
args=copy.deepcopy(contracts['execute_plan']['callExample']['arguments']); del args['idempotency_key']
assert not valid(contracts['execute_plan']['inputSchema'],args); negative.append('execute_plan')
args=copy.deepcopy(contracts['plan_build']['callExample']['arguments']); args['blueprint']['workflows'][0]['nodes'][1]['type']='arbitrary_shell'
assert not valid(contracts['plan_build']['inputSchema'],args); negative.append('plan_build')
blue=contracts['plan_build']['callExample']['arguments']['blueprint']
keys={t['key'] for t in blue['tables']}; assert len(keys)==len(blue['tables'])
for relation in blue['relations']: assert relation['from_table_key'] in keys and relation['to_table_key'] in keys
for workflow in blue['workflows']:
    nodes={n['key'] for n in workflow['nodes']}
    assert len(nodes)==len(workflow['nodes'])
    for edge in workflow['edges']: assert edge['from'] in nodes and edge['to'] in nodes
for dashboard in blue['dashboards']:
    for widget in dashboard['widgets']: assert widget['table_key'] in keys and widget['layout']['x']+widget['layout']['w']<=12
skill=R/'skill/nocodb-tool-design'
entry=(skill/'SKILL.md').read_text(); front=entry.split('---',2)[1]
assert re.search(r'^name: nocodb-tool-design$',front,re.M)
assert re.search(r'^description: .+',front,re.M)
for p in skill.rglob('*.md'):
    for link in re.findall(r'\]\(([^)]+)\)',p.read_text()):
        if not re.match(r'https?://',link): assert (p.parent/link.split('#')[0]).exists(), (p,link)
result={'date':'2026-10-12','inventory':203,'categories':32,'p0_contracts':9,'positive_examples_checked':checks,'negative_contract_cases':negative,
        'blueprint_reference_and_layout_checks':'passed','skill_relative_links':'passed','skill_frontmatter_basic_check':'passed',
        'limitations':['Checks implement only JSON Schema keywords used by these examples, not full draft2020-12 certification.','Bundled skill-creator quick_validate could not run: python3.12 lacks PyYAML; jsonschema also unavailable. No dependencies installed globally.','No internal API, permission implementation, concurrency or write behavior tested.']}
(R/'validation-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps(result,ensure_ascii=False))
