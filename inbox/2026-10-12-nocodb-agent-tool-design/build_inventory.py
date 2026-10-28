"""Rebuild a credential-scoped catalogue from captured definitions; no network/writes to NocoDB."""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
direct = json.loads((ROOT / 'evidence/direct-tool-definitions.json').read_text())
dynamic = json.loads((ROOT / 'evidence/dynamic-tools.json').read_text())
guides = list((ROOT / 'evidence/server-guide').glob('*.md'))
readbacks = {}
goals = {}
for path in guides:
    content = path.read_text()
    for goal, name in re.findall(r'\| ([^\n|]+) \| `([A-Za-z]+)` \|', content):
        goals[name] = (goal, path.name)
    for name, block in re.findall(r'### `([^`]+)`\n(.*?)(?=\n### |\n## |\Z)', content, re.S):
        readbacks[name] = (block.strip(), path.name)

def domain(name):
    for path in guides:
        if f'`{name}`' in path.read_text() and path.name != 'SKILL.md':
            return path.stem
    return 'discovery' if name in ('listTools', 'callTool', 'generateSkillGuide') else 'account'

entries = []
for item in direct + dynamic:
    is_direct = 'inputSchema' not in item
    name = item['name'].split('__')[-1]
    desc = item['description']
    if is_direct:
        desc = desc.split('exec tool declaration')[0].split('\n\n', 1)[-1].strip()
    annotation = item.get('annotations', {})
    # The direct adapter metadata contains a TypeScript signature, not raw JSON Schema.
    read = annotation.get('readOnlyHint')
    if read is None:
        read = name.startswith(('get', 'list', 'query', 'count', 'read', 'aggregate', 'group', 'export', 'buildInterface', 'generate', 'whoami'))
    mode = '只读（动态 annotation）' if read and not is_direct else '只读（描述/用途判断）' if read else '写入（动态 annotation）' if not is_direct else '写入（描述判断）'
    if name == 'callTool':
        mode = '取决于被调用工具；不能作为权限绕过入口'
    if name == 'submitFeedback':
        mode = '外部反馈提交；非业务数据修改但存在外部副作用'
    group = item.get('category', domain(name))
    inputs = item.get('inputSchema') or {'adapterDeclaration': item['description'].split('exec tool declaration')[-1]}
    required = inputs.get('required', []) if not is_direct else '见完整适配器声明；没有原始 JSON Schema'
    summary = readbacks.get(name, ('未返回 outputSchema；未实测该工具，输出/副作用/恢复待验证', ''))
    output = '未发现正式 outputSchema；描述证据：' + desc
    if name == 'getTablesList': output = '本轮实测 {list:[{id,title,base_id,workspace_id,source_id?}]}，19 表'
    if name == 'getTableSchema': output = '本轮实测 {id,title,fields:[{id,type,title,options?}],views:[{id,title,view_type}],display_field_id}'
    if name == 'queryRecords': output = '本轮实测 {records:[{id,id_fields,fields}],next?/prev?,nestedNext,page,page_size}；两页，每页2，按Id升序'
    if name == 'countRecords': output = '本轮实测 {count:4}，仅该表该时点'
    evidence = 'evidence/direct-tool-definitions.json' if is_direct else 'evidence/dynamic-tools.json'
    dependency = 'baseId←listBases/getBase；tableId←getTablesList；fieldId/viewId←getTableSchema；recordId←queryRecords/getRecord；其他ID按参数描述发现。仅列适用参数，不要求所有工具执行整链。'
    if name in ('createField', 'updateField', 'createTable'): dependency += ' 编写 options 前 getFieldOptionsSchema。'
    if 'InterfacePage' in name: dependency += ' 配置前 getInterfacePageConfigSchema/getInterfacePageMeta；整量更新前 getInterfacePage。'
    if 'Workflow' in name: dependency += ' getWorkflow/listWorkflowNodeTypes/getWorkflowAuthoringInstructions；测试不是本轮只读验证范围。'
    if 'Widget' in name: dependency += ' getWidgetConfigSchema；更新前 getWidget；结果核验 getWidgetData。'
    entry = dict(name=name, domain=group, purpose=desc, usersAndTrigger=goals.get(name, (desc, ''))[0], input=inputs, required=required,
        outputAndPagination=output, effect=mode, permission='连接工具许可 ∩ 资源范围 ∩ 用户角色 ∩ 套餐；本轮仅一Base。具体拒绝行为未负测。',
        preconditionsAndDependencies=dependency, errorsAndRecovery=summary[0] + '；其他错误码、限流、超时和事务边界待验证，不能推断自动重试安全。',
        annotations=annotation, evidence=evidence+'#'+name, guideSource=summary[1] or goals.get(name, ('', ''))[1], completeness='输入定义已读取；输出仅描述/指南证据（4个工具有本轮实例）；写入全部未执行')
    entries.append(entry)

assert len(entries) == len({e['name'] for e in entries}) == 203
(ROOT / 'official-tool-inventory.json').write_text(json.dumps(entries, ensure_ascii=False, indent=2))
columns = ['name','domain','purpose','usersAndTrigger','input','required','outputAndPagination','effect','permission','preconditionsAndDependencies','errorsAndRecovery','annotations','evidence','guideSource','completeness']
with (ROOT / 'official-tool-inventory.csv').open('w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=columns); writer.writeheader()
    for e in entries: writer.writerow({k: json.dumps(e[k],ensure_ascii=False) if isinstance(e[k],(dict,list)) else e[k] for k in columns})
lines = ['# 官方工具目录（203项）','', '研究日期 2026-10-12。目录范围为当前凭据可发现工具，不是全产品能力。逐项完整输入、描述、annotation与未知项见 [JSON](official-tool-inventory.json) 或 [CSV](official-tool-inventory.csv)。直接工具只有适配器 TypeScript 声明；动态工具保留原始 JSON Schema，包含 default/enum/min/max/required/additionalProperties。未从名称补造约束。','', '标识符发现、权限交集、输出证据级别和恢复建议逐项保存在 JSON/CSV；下表用于快速定位。写操作均为定义研究，不是运行验证。','']
for group in sorted({e['domain'] for e in entries}):
    subset = [e for e in entries if e['domain']==group]
    lines += [f'## {group}（{len(subset)}）','', '| 工具 | 目的/触发场景 | 属性 | 证据 |','|---|---|---|---|']
    for e in subset:
        purpose = e['usersAndTrigger'].split('\n')[0].replace('|',' / ')
        lines.append(f"| `{e['name']}` | {purpose} | {e['effect']} | [{e['evidence'].split('#')[0]}]({e['evidence'].split('#')[0]})；JSON按name定位 |")
    lines.append('')
(ROOT / '02-official-tool-inventory.md').write_text('\n'.join(lines))
print(f'Validated {len(entries)} unique tools; generated JSON, CSV and Markdown inventories.')
