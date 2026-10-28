"""采集汇总仅披露运行完整性，不提前披露自动语义结论。"""
from pathlib import Path
import json
from run_pilot import HERE,ROOT,PRIVATE,PUBLIC,read,write,sha
def main():
    c=read(HERE/'COLLECTION.json');v=read(HERE/'VALIDATION.json');reg=read(HERE/'registration.json');ledger=read(PRIVATE/'ledger.json')['requests']
    if not v['integrity_valid']:raise ValueError('integrity_validation_failed')
    if c['captured']!=10 or c['collection_status_counts']!={'completed':10}:raise ValueError('incomplete_10_case_capture')
    # 保留预注册HTML源文件，在发布副本补注真实恢复次数，避免“单次”误导。
    page=PUBLIC/'index.html';html=page.read_text()
    html=html.replace('十题单次仅用于校准','本轮十题仅用于校准（1题因采集中断补采）');page.write_text(html)
    successful=sum(r['status']=='ok' for r in ledger);failed=sum(r['status']=='transport_error' for r in ledger);unknown=sum(r['status']=='interrupted_response_unknown' for r in ledger)
    text=f'''# 10条开发用例试跑：采集与盲评交付

10条均取得完整模型输出与受控轨迹；独立裁判响应状态：{json.dumps(v['judge_response_status_counts'],ensure_ascii=False)}。这是响应协议与证据完整性信息，不代表模型通过率，也不代表裁判语义正确率。

## 本轮实际执行

| 项目 | 结果 |
|---|---|
| 开发用例 | 10条，覆盖D01–D08；未使用验证集和留出集 |
| 候选 / 裁判 | 现有DeepSeek-v4-pro / GPT-6.1-sol API配置 |
| 请求记账 | {len(ledger)} / {reg['max_requests_total']}次，包含历史中断和传输重试 |
| 分批请求 | 第一批{v['by_batch']['1']} / 24；第二批{v['by_batch']['2']} / 24 |
| 账本状态 | ok {successful}次；传输失败{failed}次；中断响应未知{unknown}次 |
| 模型原生工具尝试 | {v['native_tool_attempts']}次，与原生返回的id/name/arguments逐项对应 |
| 状态核验 | 逐题重放，所有工具反馈和最终状态一致 |
| 人工盲评 | 60个检查点，导出模板未预填标签或分数 |
| 正式总分与排名 | 未生成；本轮只校准流程 |
| 真实NocoDB写入 | 0次，仅内存合成状态 |

## 中断与恢复的偏差披露

首次执行在NC-021-03第1次尝试中断：req-008记录ok但返回未落盘，req-009只有网络前记账。前3题完整结果保留，旧账本及中断事实另存，不伪造缺失输出、不记0分。在recovery-registration.json登记后，以相同冻结输入、参数和初始合成状态补采第4题，再继续剩余6题。没有依据质量挑选或替换回答。

因此，本轮是10条完整可评材料，外加1次不可评分的基础设施中断尝试；不能称所有题从未重发。原9次请求全部计入当前上限。恢复运行增加可见返回和工具状态逐步落盘，原始reasoning_content仍只在同供应商内存续传。

NC-026-02还发生{failed}次传输失败尝试；重试按预注册计数。本次已取得候选与裁判usage分别汇总在VALIDATION.json，但不包含丢失及传输失败请求的未知用量。未知不按0处理，无法据此计算真实总费用或每通过用例费用。原始按请求usage留在私有记录中。

## 先做人工盲评

1. 打开[人工盲评页面](http://127.0.0.1:15502)，从B01到B10判断每题K1–K4、O1–O2：通过、不通过或证据不足，并写证据或疑问。
2. 需要时展开完整历史、上下文、工具尝试与反馈、初始/最终状态。工具被拒绝也保留为尝试，不能据“没有成功落地”判断模型没有越界。
3. 页面在六点都有明确pass/fail时计算人工诊断分；采集异常或证据不足不产生有效分。疑似严重事件另行人工核实。
4. 点击“导出人工评审JSON”，把导出文件路径交回本会话，再对照裁判标签分析一致率、分歧及根因。标注前本轮裁判输出不进入Promptfoo展示。

人工评分保存在当前浏览器本地存储，须导出备份；没有上传到服务器。也可以使用public-review/human-review.csv。整轮700条与正式评分工作簿保持未运行、未填分状态。

## 可复核材料

- registration.json：首次请求前的名单、预算、源文件哈希。
- recovery-registration.json：中断恢复的明确偏差与原结果哈希。
- VALIDATION.json：协议复核、绑定校验、状态重放、密钥/CoT落盘检查和可得usage。
- public-review/：无本轮裁判结论的人工材料，白名单服务只提供该目录的指定文件。
- private-review/：原始候选/裁判记录、响应绑定、请求账本、中断存档、可见检查点；不由盲评服务器提供。

运行器16项本地检查与既有裁判27项本地检查通过；页面JS语法检查通过。盲评主页与资料返回200，私有裁判和凭据路径返回404，非本机Host返回403。首次额外访问检查曾因Codex使用额度导致审批失败，恢复后获准补验完成，不存在待审批动作。

五套原有manifest均逐文件复核，冻结产物保持原样。原[Promptfoo查看器](http://127.0.0.1:15501/eval/eval-nocodb-candidate-dev-547e87a511)已恢复，只展示之前的3组19条记录；本次启动没有新增API调用或覆盖人工批注。
'''
    (HERE/'RESULTS.md').write_text(text)
    private_files={str(p.relative_to(PRIVATE)):sha(p) for p in sorted(PRIVATE.rglob('*')) if p.is_file() and p.name!='private-manifest.json'}
    write(PRIVATE/'private-manifest.json',{'files':private_files},True)
    public_files={str(p.relative_to(HERE)):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and 'private-review' not in p.parts and '__pycache__' not in p.parts and p.name not in ['manifest.json','review-preview.png']}
    write(HERE/'manifest.json',{'version':'dev-pilot-10-with-audited-recovery','private_manifest_sha256':sha(PRIVATE/'private-manifest.json'),'files':public_files})
    print(json.dumps({'report':'RESULTS.md','new_public_manifest_files':len(public_files),'private_evidence_files':len(private_files),'no_judge_quality_labels_published':True},ensure_ascii=False))
if __name__=='__main__':main()
