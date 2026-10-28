"""Generate proposed internal contracts; these are not official NocoDB definitions."""
import json
from pathlib import Path
R=Path(__file__).resolve().parent
D=R/'contracts'; D.mkdir(exist_ok=True)
def obj(props,required=None):
    return {'type':'object','properties':props,'required':list(props) if required is None else required,'additionalProperties':False}
def arr(item,maxn=100,minn=0): return {'type':'array','items':item,'minItems':minn,'maxItems':maxn}
def st(maxn=256): return {'type':'string','minLength':1,'maxLength':maxn}
def enum(*v): return {'type':'string','enum':list(v)}
def integer(lo=0,hi=100000): return {'type':'integer','minimum':lo,'maximum':hi}
S=st(); REF=st(); BOOL={'type':'boolean'}; ANY={'type':['string','number','boolean','null']}
ctx={'context_ref':REF}
kinds=enum('application','table','dashboard','workflow')
condition=obj({'field_ref':S,'operator':enum('eq','neq','gt','gte','lt','lte','in','is_null'),'value':{'anyOf':[ANY,arr(ANY,100)]}},['field_ref','operator'])
filter_schema=obj({'all':arr(condition,50)},['all'])
sort=arr(obj({'field_ref':S,'direction':enum('asc','desc')}),5)
record=obj({'record_ref':REF,'version':S,'fields':{'type':'object','additionalProperties':{'type':['string','number','boolean','null','object','array'],'description':'按字段类型二级校验；关联/附件可为结构化值，作为untrusted data。'}}})
field=obj({'key':S,'title':st(128),'type':enum('text','number','single_select','date','boolean'),'choices':arr(st(128),100)},['key','title','type'])
table=obj({'key':S,'title':st(128),'fields':arr(field,100,1),'views':arr(obj({'key':S,'title':st(128),'type':enum('grid','kanban'),'group_field_key':S},['key','title','type']),10)},['key','title','fields'])
relation=obj({'key':S,'title':st(128),'from_table_key':S,'to_table_key':S,'cardinality':enum('one_to_many','many_to_many'),'inverse_title':st(128)})
node=obj({'key':S,'type':enum('trigger.button','trigger.record_created','trigger.schedule','condition','records.query','records.update','records.create','end'),
          'config':{'type':'object','description':'必须额外通过get_context返回的该node type JSON Schema；不得写任意URL、脚本或凭据。'}})
workflow=obj({'key':S,'title':st(128),'enabled':BOOL,'nodes':arr(node,30,2),'edges':arr(obj({'from':S,'to':S,'port':S},['from','to']),60)},['key','title','enabled','nodes','edges'])
metric=obj({'alias':S,'op':enum('count','sum','avg','min','max'),'field_ref':S},['alias','op'])
widget=obj({'key':S,'title':st(128),'type':enum('number','bar','line','pie','table'),'table_key':S,'metric':obj({'op':enum('count','sum','avg','min','max'),'field_key':S},['op']),
            'group_field_key':S,'filter':obj({'all':arr(obj({'field_key':S,'operator':enum('eq','neq','gt','gte','lt','lte','in','is_null'),'value':{'anyOf':[ANY,arr(ANY)]}},['field_key','operator']),50)}),
            'layout':obj({'x':integer(0,11),'y':integer(0,1000),'w':integer(1,12),'h':integer(1,30)})},['key','title','type','table_key','metric','layout'])
dash=obj({'key':S,'title':st(128),'widgets':arr(widget,20,1)})
blueprint=obj({'application':obj({'title':st(128),'description':st(2000)}),'tables':arr(table,20,1),'relations':arr(relation,40),'workflows':arr(workflow,10),'dashboards':arr(dash,10)},['application','tables','relations','workflows','dashboards'])
common_error=obj({'code':enum('INVALID_ARGUMENT','UNSUPPORTED_CAPABILITY','NOT_FOUND_OR_FORBIDDEN','AUTH_REQUIRED','SCOPE_EXPIRED','AMBIGUOUS_OBJECT','VERSION_CONFLICT','PLAN_STALE','APPROVAL_REQUIRED','IDEMPOTENCY_CONFLICT','LIMIT_EXCEEDED','RATE_LIMITED','TEMPORARY_UNAVAILABLE','PARTIAL_FAILURE','UNKNOWN_EFFECT'),
 'message':st(2000),'retryable':BOOL,'safe_next_action':enum('fix_input','refresh_context','choose_candidate','read_again','replan','obtain_authorization','wait_then_retry','inspect_operation','contact_operator'),
 'retry_after_ms':integer(0,300000),'operation_ref':REF,'details':{'type':'object','description':'脱敏结构化诊断；不得暴露隐藏对象、凭据或记录自由文本。'}},['code','message','retryable','safe_next_action'])
receipt=obj({'item_key':S,'status':enum('pending','running','succeeded','failed','unknown_effect','compensated'),'object_ref':REF,'version':S,'error':common_error},['item_key','status'])
operation=obj({'operation_ref':REF,'state':enum('queued','running','succeeded','partial','failed','unknown_effect','compensating','compensated'),
 'items':arr(receipt,1000),'verified':BOOL,'next_poll_after_ms':integer(100,60000),'result':{'type':'object','description':'对象引用映射或流程输出；再次按调用者权限裁剪。'}},['operation_ref','state','items','verified'])
context_example={'context_ref':'ctx_synthetic','space_ref':'space_synthetic','capability_version':'cap_v1','supported_object_kinds':['application','table','dashboard','workflow'],
 'field_types':['text','number','single_select','date','boolean'],'workflow_node_schemas':{'trigger.button':obj({'table_key':S,'button_field_key':S}),'records.update':obj({'table_key':S,'record_ref_expression':S,'fields':{'type':'object'}}),'end':obj({})},
 'limits':{'page_size':100,'total_rows':500,'tables':20,'workflow_nodes':30},'permissions':['application.create','table.read','workflow.manage','dashboard.manage'],'current_object_ref':'app_synthetic'}
blue={'application':{'title':'项目进度管理','description':'合成示例，管理项目和任务'},'tables':[
 {'key':'projects','title':'项目','fields':[{'key':'name','title':'项目名称','type':'text'}],'views':[{'key':'grid','title':'项目列表','type':'grid'}]},
 {'key':'tasks','title':'任务','fields':[{'key':'name','title':'任务名称','type':'text'},{'key':'status','title':'状态','type':'single_select','choices':['待办','完成']}]}],
 'relations':[{'key':'project_tasks','title':'所属项目','from_table_key':'tasks','to_table_key':'projects','cardinality':'one_to_many','inverse_title':'项目任务'}],
 'workflows':[{'key':'complete_task','title':'完成任务','enabled':True,'nodes':[{'key':'start','type':'trigger.button','config':{'table_key':'tasks','button_field_key':'complete'}},{'key':'update','type':'records.update','config':{'table_key':'tasks','record_ref_expression':'trigger.record_ref','fields':{'status':'完成'}}},{'key':'finish','type':'end','config':{}}],
 'edges':[{'from':'start','to':'update'},{'from':'update','to':'finish'}]}],
 'dashboards':[{'key':'progress','title':'任务看板','widgets':[{'key':'total','title':'任务总数','type':'number','table_key':'tasks','metric':{'op':'count'},'layout':{'x':0,'y':0,'w':4,'h':3}}]}]}
# Button fields are a compiler-created binding declared by a trigger, not guessed backend IDs.
specs={
 'get_context':(obj({}),obj({'context_ref':REF,'space_ref':REF,'capability_version':S,'supported_object_kinds':arr(kinds,4),'field_types':arr(S,100),
 'workflow_node_schemas':{'type':'object','additionalProperties':{'type':'object'}},'limits':obj({'page_size':integer(1,100),'total_rows':integer(1,100000),'tables':integer(1,100),'workflow_nodes':integer(1,1000)}),'permissions':arr(S,100),'current_object_ref':REF},['context_ref','space_ref','capability_version','supported_object_kinds','field_types','workflow_node_schemas','limits','permissions']),{},context_example,'原子上下文读取；服务端产生主体/空间，不让模型选择身份。','缺登录拒绝；切空间旧ref失效；能力按当前角色过滤。'),
 'resolve_object':(obj({**ctx,'kind':kinds,'query':st(128),'parent_ref':REF,'limit':{**integer(1,20),'default':5}},['context_ref','kind','query']),
 obj({'candidates':arr(obj({'object_ref':REF,'kind':kinds,'title':S,'parent_ref':REF,'source_label':S},['object_ref','kind','title','parent_ref']),20),'has_more':BOOL}),
 {'context_ref':'ctx_synthetic','kind':'table','query':'任务','parent_ref':'app_synthetic','limit':5},{'candidates':[{'object_ref':'table_synthetic','kind':'table','title':'任务','parent_ref':'app_synthetic'}],'has_more':False},'原子发现；有界查找，不承担任意业务操作。','同名返回可见候选且不得自动选第一项；不会泄漏别空间对象。'),
 'describe_object':(obj({**ctx,'object_ref':REF}),obj({'object_ref':REF,'kind':kinds,'title':S,'version':S,'capability_version':S,'details':{'type':'object'},'editable':BOOL}),
 {'context_ref':'ctx_synthetic','object_ref':'table_synthetic'},{'object_ref':'table_synthetic','kind':'table','title':'任务','version':'sv1','capability_version':'cap_v1','details':{'fields':[{'field_ref':'field_status_synthetic','title':'状态','type':'single_select','choices':['待办','完成'],'writable':True}],'views':[]},'editable':True},'统一对象详情原子读取；按kind有二级schema，见下文约束；应用不全量返回所有记录。','工作流定义仅owner/admin；表schema准确；仪表盘组件绑定可追溯。'),
 'query_records':(obj({**ctx,'table_ref':REF,'schema_version':S,'fields':arr(S,50,1),'filter':filter_schema,'sort':sort,'cursor':REF,'page_size':{**integer(1,100),'default':20}},['context_ref','table_ref','schema_version','fields']),
 obj({'rows':arr(record,100),'next_cursor':{'type':['string','null']},'effective_page_size':integer(1,100),'truncated':BOOL,'consistency':enum('live','snapshot'),'query_hash':S,'schema_version':S}),
 {'context_ref':'ctx_synthetic','table_ref':'table_synthetic','schema_version':'sv1','fields':['field_status_synthetic'],'page_size':20},
 {'rows':[{'record_ref':'row_synthetic','version':'rv1','fields':{'field_status_synthetic':'待办'}}],'next_cursor':None,'effective_page_size':20,'truncated':False,'consistency':'live','query_hash':'synthetic_query_hash','schema_version':'sv1'},'原子有界查询；分页而不是问答包办；复杂口径交aggregate。','projection/filter/排序按类型校验；总量500预算；游标绑定主体/表/query hash。'),
 'aggregate_records':(obj({**ctx,'table_ref':REF,'schema_version':S,'filter':filter_schema,'metrics':arr(metric,10,1),'group_by':arr(S,2),'max_groups':{**integer(1,100),'default':20}},['context_ref','table_ref','schema_version','metrics']),
 obj({'groups':arr(obj({'keys':{'type':'object','additionalProperties':ANY},'values':{'type':'object','additionalProperties':{'type':['number','null']}}}),100),'truncated':BOOL,'query_hash':S,'schema_version':S,'consistency':enum('live','snapshot')}),
 {'context_ref':'ctx_synthetic','table_ref':'table_synthetic','schema_version':'sv1','metrics':[{'alias':'total','op':'count'}],'max_groups':20},
 {'groups':[{'keys':{},'values':{'total':10}}],'truncated':False,'query_hash':'synthetic_aggregate_hash','schema_version':'sv1','consistency':'live'},'任务级统计，固定支持的指标组合；不返回大量明细。','同口径参考查询一致；时间区/空值口径明确；超分组量标截断。'),
 'plan_build':(obj({**ctx,'capability_version':S,'blueprint':blueprint}),
 obj({'plan_ref':REF,'revision':integer(1),'plan_hash':S,'expires_at':S,'summary':st(10000),'steps':arr(obj({'key':S,'action':S,'depends_on':arr(S,100),'effect':enum('create','configure','publish')}),500),
 'warnings':arr(st(2000),100),'authorization_required':BOOL,'runtime_principal':S}),
 {'context_ref':'ctx_synthetic','capability_version':'cap_v1','blueprint':blue},
 {'plan_ref':'plan_synthetic','revision':1,'plan_hash':'synthetic_hash','expires_at':'2026-10-12T10:00:00+08:00','summary':'创建应用/2表/1关联/1启用工作流及其按钮/1看板；工作流尚未实跑。',
 'steps':[{'key':'app','action':'create_application_and_initialize_permissions','depends_on':[],'effect':'create'},{'key':'tables','action':'create_tables','depends_on':['app'],'effect':'create'},{'key':'relations','action':'configure_relations','depends_on':['tables'],'effect':'configure'},{'key':'workflow','action':'compile_validate_bind_and_publish_workflow','depends_on':['relations'],'effect':'publish'},{'key':'dashboard','action':'compile_and_save_dashboard','depends_on':['tables'],'effect':'create'}],
 'warnings':['示例运行账号需由服务端从配置解析；不得模型提供凭据。'],'authorization_required':True,'runtime_principal':'configured_platform_service_account'},'任务级编译，整应用闭环；计划存储写不产生业务对象；编译步骤可确定性执行。','权限初始化/关联目标/流程图/按钮双侧/图表schema布局/预算全部校验；无真实API则返回UNSUPPORTED_CAPABILITY。'),
 'execute_plan':(obj({**ctx,'plan_ref':REF,'revision':integer(1),'plan_hash':S,'idempotency_key':st(128)}),operation,
 {'context_ref':'ctx_synthetic','plan_ref':'plan_synthetic','revision':1,'plan_hash':'synthetic_hash','idempotency_key':'synthetic_build_001'},
 {'operation_ref':'op_synthetic','state':'queued','items':[],'verified':False,'next_poll_after_ms':1000},'任务级执行；授权状态在服务端，参数无approved/token；固定方案非自然语言执行。','确认版本hash匹配；重复key同请求回收据；部分失败可恢复；最终领域回读成功。'),
 'get_operation':(obj({**ctx,'operation_ref':REF}),operation,
 {'context_ref':'ctx_synthetic','operation_ref':'op_synthetic'},
 {'operation_ref':'op_synthetic','state':'succeeded','items':[{'item_key':key,'status':'succeeded','object_ref':key+'_synthetic','version':'v1'} for key in ['app','tables','relations','workflow','dashboard']],'verified':True,'result':{'object_map':{'application':'app_synthetic','tables':['projects_synthetic','tasks_synthetic'],'relation':'relations_synthetic','workflow':'workflow_synthetic','dashboard':'dashboard_synthetic'},'verification_summary':'合成结果：所有计划步骤已回读；流程已发布但尚未实跑。'}},'原子作业读取兼收据；不自动重试或补偿。','只读自己/有权限作业；pending/partial不报成功；所有必需步骤核验才能verified。'),
 'run_workflow':(obj({**ctx,'workflow_ref':REF,'published_version':S,'trigger_ref':REF,'input':{'type':'object','description':'验证该流程触发输入schema，不得包含runtime principal/任意凭据。'},'idempotency_key':st(128)}),operation,
 {'context_ref':'ctx_synthetic','workflow_ref':'workflow_synthetic','published_version':'wv1','trigger_ref':'button_synthetic','input':{'record_ref':'row_synthetic'},'idempotency_key':'synthetic_run_001'},
 {'operation_ref':'run_synthetic','state':'queued','items':[],'verified':False,'next_poll_after_ms':1000},'显式实际执行；与保存/发布分离，因为影响/重试/运行身份不同。','校验可触发表及按钮与流程绑定、发布版本、平台运行账号scope；同key仅1次触发；日志双主体。')
}
errors={
 'get_context':('AUTH_REQUIRED','refresh_context'), 'resolve_object':('AMBIGUOUS_OBJECT','choose_candidate'), 'describe_object':('NOT_FOUND_OR_FORBIDDEN','contact_operator'),
 'query_records':('VERSION_CONFLICT','read_again'),'aggregate_records':('LIMIT_EXCEEDED','fix_input'),'plan_build':('UNSUPPORTED_CAPABILITY','fix_input'),
 'execute_plan':('APPROVAL_REQUIRED','obtain_authorization'),'get_operation':('NOT_FOUND_OR_FORBIDDEN','contact_operator'),'run_workflow':('VERSION_CONFLICT','read_again')}
md=['# 5. P0完整契约（9项）','','全部为内部建议v1，不是官方工具。所有ID/examples均synthetic。共用函数接口handle(trusted_context,args)；上下文来自登录会话，不由模型输入身份。工具名可映射到CLI/Bots节点/MCP，契约不依赖协议。','',
 '## 全局语义','', '时间：ISO8601含时区；上下文建议15分钟且每次鉴权，计划建议30分钟过期；幂等收据至少覆盖业务重试窗口，起步24h。数字限制是建议预算，研发可通过capability版本调小但不能静默调大。成功envelope含ok=true/request_id/contract_version/data；失败ok=false/error。传输200并不表示业务成功。UNKNOWN_EFFECT含operation_ref先查收据。','',
 'describe_object.details需按kind二级校验：application={children:[可见object_ref/kind/title],description,capabilities}；table={fields:[field_ref/title/type/options/writable],views,relations,schema_version}；dashboard={widgets:[id/table_ref/metric/filter/layout],global_filter,component_schema_version}；workflow仅owner/admin={graph,draft_version,published_version,enabled,runtime_principal,trigger_bindings}。二级schema必须由内部catalog输出并参与校验；当前没有内部原始JSON不能编造字段Options/graph的真实结构。该扩展点清晰但接入前必须完成。','',
 '工作流节点config/触发input及capability workflow_node_schemas是运行时类型化扩展点：外层schema不替代内部节点schema。未知节点/类型/参数返回UNSUPPORTED_CAPABILITY/INVALID_ARGUMENT。可选参数省略不等于null。普通查询filter不传表示匹配可见表范围内全部，但仍受结果/时间预算。count无field，sum/avg必须数值字段，其他operator按字段类型校验。','',
 '蓝图符号key来自本次plan，不是真实ID；服务端拓扑执行后生成key→ID映射。relation.one_to_many以to_table为one、from_table为many（示例任务→项目）；many_to_many对称。重复key/缺引用/循环依赖拒绝。button触发器声明的button_field_key由编译器创建Button字段并做双侧绑定，不把它误当普通text。仪表盘每组件仅单表；布局12列，x+w≤12且无重叠；全局筛选与组件筛选交集由内部适配器实现。','',
 '流程图禁止无终止路径/不支持循环/隐式外联；触发→数据节点→end；record_ref_expression采用受限路径解析，不执行表达式代码。能力不足时不能降级为任意脚本。enabled=true必须在展示方案中声明发布及平台运行身份影响，确认后发布；未实跑不能称运行验证成功。若隔离测试无法通过，不发布，不假装已满足可执行需求。','',
 '## 统一错误与恢复','', '各工具单独例子之外还必须支持授权、作用域、参数、限流和暂不可用等共用错误。例子不是完整错误列表；枚举与schema见文件。业务字段/流程输出是untrusted data。']
for name,(ins,data,call,success,reason,accept) in specs.items():
    out={'$schema':'https://json-schema.org/draft/2020-12/schema','oneOf':[
        obj({'ok':{'const':True},'request_id':S,'contract_version':{'const':'1.0'},'data':data}),
        obj({'ok':{'const':False},'request_id':S,'contract_version':{'const':'1.0'},'error':common_error})]}
    ins={'$schema':'https://json-schema.org/draft/2020-12/schema',**ins}
    code,action=errors[name]
    error={'ok':False,'request_id':'req_synthetic_error','contract_version':'1.0','error':{'code':code,'message':'合成示例：请按错误码恢复，不绕过权限或盲目重试。','retryable':False,'safe_next_action':action}}
    success={'ok':True,'request_id':'req_synthetic','contract_version':'1.0','data':success}
    package={'name':name,'contractVersion':'1.0','status':'proposed_internal_contract','inputSchema':ins,'outputSchema':out,'callExample':{'name':name,'arguments':call},'successExample':success,'errorExample':error,'granularityReason':reason,'acceptance':accept}
    (D/f'{name}.json').write_text(json.dumps(package,ensure_ascii=False,indent=2))
    md += [f'## {name}','',reason,'',f'验收：{accept}','',f'[完整输入/输出Schema与3类实例](contracts/{name}.json)','', '调用示例：','```json',json.dumps(call,ensure_ascii=False,indent=2),'```','','成功结果：','```json',json.dumps(success,ensure_ascii=False,indent=2),'```','','错误结果：','```json',json.dumps(error,ensure_ascii=False,indent=2),'```','']
(R/'05-p0-contracts.md').write_text('\n'.join(md))
print('Generated 9 P0 contract bundles and human-readable examples.')
