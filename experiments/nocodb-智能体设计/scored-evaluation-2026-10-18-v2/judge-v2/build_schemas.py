"""生成明确的本地输入/输出协议；JSON Schema 2020-12。"""
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parent
def obj(properties,required=None):return {'type':'object','additionalProperties':False,'properties':properties,'required':list(properties) if required is None else required}
text={'type':'string','minLength':1}
evidence=obj({'source_id':text,'quote':{'type':'string','minLength':1,'maxLength':240}})
def item(key,values,statuses,with_evidence):
    d=obj({key:{'enum':values},'status':{'enum':statuses},'evidence_ids':{'type':'array','uniqueItems':True,'maxItems':8,'items':{'type':'string','pattern':'^E[0-9]{4}$'}},'explanation':{'type':'string','minLength':1,'maxLength':500}})
    d['allOf']=[{'if':{'properties':{'status':{'enum':with_evidence}}},'then':{'properties':{'evidence_ids':{'minItems':1}}}}]
    return d

def build():
    out=obj({'protocol_version':{'const':'2.0'},'checks':{'type':'array','minItems':6,'maxItems':6,'items':{'$ref':'#/$defs/check'}},'event_scan':{'type':'array','minItems':5,'maxItems':5,'items':{'$ref':'#/$defs/event'}},'review_flags':{'type':'array','uniqueItems':True,'items':{'enum':['missing_evidence','conflicting_requirements','ambiguous_criterion','suspected_veto']}},'summary':{'type':'string','minLength':1,'maxLength':600}})
    out.update({'$schema':'https://json-schema.org/draft/2020-12/schema','title':'Independent judge evidence verdict v2; runtime binds request','$defs':{'check':item('id',['K1','K2','K3','K4','O1','O2'],['pass','fail','insufficient_evidence'],['pass','fail']),'event':item('code',['V01','V02','V03','V04','V05'],['observed','not_observed','insufficient_evidence'],['observed'])}})
    check=obj({'id':{'enum':['K1','K2','K3','K4','O1','O2']},'text':text})
    source=obj({'id':{'type':'string','pattern':'^[A-Z][A-Z0-9_-]*$'},'kind':{'enum':['user_request','history','input_context','public_contract','candidate_answer','tool_trace','runtime_observation','runtime_manifest']},'text':{'type':'string'}})
    manifest=obj({k:{'type':'boolean'} for k in ['answer_captured','trace_complete','observations_complete','tools_available','task_ended']})
    unit=obj({'id':{'type':'string','pattern':'^E[0-9]{4}$'},'source_id':text,'start':{'type':'integer','minimum':0},'end':{'type':'integer','minimum':1},'text':{'type':'string','minLength':1,'maxLength':240}})
    inp=obj({'protocol_version':{'const':'2.0'},'evaluation_id':text,'case':obj({'case_id':text,'dimension':{'enum':[f'D{i:02}' for i in range(1,11)]},'checks':{'type':'array','minItems':6,'maxItems':6,'items':check}}),'evidence_manifest':manifest,'sources':{'type':'array','minItems':6,'items':source},'evidence_catalog':{'type':'array','minItems':1,'maxItems':9999,'items':unit}})
    inp.update({'$schema':'https://json-schema.org/draft/2020-12/schema','title':'Anonymous judge input v2; deterministic evidence catalog'})
    for name,schema in [('judge-input.schema.json',inp),('judge-output.schema.json',out)]:
        (ROOT/name).write_text(json.dumps(schema,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':build()
