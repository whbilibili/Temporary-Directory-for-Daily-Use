from pathlib import Path
R=Path(__file__).resolve().parent
p=R/'04-internal-tool-system.md'; s=p.read_text()
s=s.replace('历史用户陈述；本轮仍待确认是否同一系统/现行规则。','本轮用户已确认同一系统且仍有效；尚未通过代码核验。')
s=s.replace('若I1被确认失效，按新资料重建权限矩阵。','用户已确认I1现行有效；以后发生规则变化须重新核对。')
s=s.replace('最小构建蓝图先表/字段/视图，再扩关联','首版蓝图包括多表/字段/关联/视图')
start=s.index('当前会话已确认研究/设计任务'); end=s.index('\nP0=',start)
s=s[:start]+'用户本轮已确认完整应用构建（多表关联、可执行工作流、仪表盘）以及对象读取、数据分析和问答为首版任务；确认ABS规则仍有效。正式P0为9个工具，见contracts/。用户无法提供内部源码/API，鉴权由研发实现，本报告给出可信会话委托建议。业务范围已冻结；内部接线位置仍待研发定位。'+s[end:]
s=s.replace('P0候选','P0').replace('describe_table','describe_object')
s=s.replace('| describe_object | 看字段/规则后查询或构建 | schema及可见读写能力，不返回记录 | context_ref/table_ref→schema/version |','| describe_object | 获取应用/表/看板/流程信息 | 按kind返回可见对象结构；表含schema，应用含子对象索引；不返回全记录 | context_ref/object_ref→kind/details/version |')
s=s.replace('v1新应用/基础表字段视图；不执行领域写/不启用流程','v1完整新应用/多表关联/可执行流程/看板蓝图；仅编译预检，不执行领域写')
s=s.replace('P1，若统计为核心则P0','P0').replace('常用效率；成本中','分析核心依赖；成本中')
lines=s.splitlines(); out=[]
for line in lines:
    if line.startswith('| draft_workflow |'):
        line=line.replace('| draft_workflow |','| compile_workflow（内部函数） |').replace('P1，若流程核心则P0','P0内部步骤').replace('禁止测试/发布隐式执行','发布作为已确认计划的显式步骤')
    if line.startswith('| publish_workflow |'):
        line=line.replace('| publish_workflow |','| publish_workflow（内部函数） |').replace('P2，首版草稿可替代','P0内部步骤').replace('执行身份风险高、证据弱；成本大','可执行流程核心；成本大/高风险，不因此延期控制')
    if line.startswith('| draft_dashboard |'):
        line=line.replace('| draft_dashboard |','| compile_dashboard（内部函数） |').replace('| P1 |','| P0内部步骤 |')
    out.append(line)
s='\n'.join(out)+'\n'
marker='| delete_or_change_schema |'
idx=s.index(marker)
s=s[:idx]+'| run_workflow | 实际执行业务流程 | 固定已发布版本，验证可触发权限与运行账号范围；不读取未经许可的流程定义 | workflow_ref/version/input/key→operation_ref | describe_object或按钮可触发引用 | 写/外联按流程实际影响；服务账号运行 | listExecutions/getExecution；非官方同名工具 | I1 F29/F31；[Bots触发/执行API] | P0 | 用户明确可执行流程；成本大高风险 | 重放仅一次运行、角色不读定义、触发与运行身份审计、作业结果可回读 | 发布版本/运行白名单/事件幂等 |\n'+s[idx:]
s=s.replace('新建基础业务应用','新建完整业务应用').replace('I1规则有效时用户确认固定版本','按现行规则用户确认固定版本')
s=s.replace('D. 看板/流程：复用发现+schema；新增有界draft工具。发布另立风险决策，不把自动启用塞进保存草稿。','D. 看板/流程：在同一plan_build蓝图里编译、校验、展示并按明确授权保存/发布；流程启用状态写入方案。运行调用run_workflow→get_operation；不会把发布当作实跑。\nE. 对象问答/分析：context→resolve→describe_object；数据问题再query_records/aggregate_records，回答标注应用/表/过滤/时间口径。工作流定义仅owner/admin可读。')
s=s.replace('阶段0：确认I1是否适用、首版2–3任务、上游commit与内部API/鉴权，建立真实任务样本与能力差异表。P0可在此冻结。','阶段0：业务范围已确认；研发定位上游commit/API/鉴权，建立真实任务样本与能力差异表，检查P0实现缺口。')
s=s.replace('阶段2：基础应用构建','阶段2：完整应用构建').replace('阶段3：数据编辑/统计/看板/流程草稿，依频率逐项加入。','阶段3：完成P0分析/看板/可执行流程并联调；通用数据编辑/同步为P1，依频率加入。')
s=s.replace('阶段4：结构变更/发布/管理工具','阶段4：破坏性结构变更/管理工具')
p.write_text(s)
p=R/'01-research-scope-and-findings.md'; s=p.read_text().replace('关联尚待用户确认','用户本轮已确认同系统且规则有效').replace('内部设计为待核验蓝图','内部业务范围已确认、代码接线为待核验蓝图'); p.write_text(s)
p=R/'08-open-questions-and-tasks.md'; s=p.read_text(); a=s.index('## 最少关键问题'); b=s.index('## 具体实施任务'); s=s[:a]+'''## 用户已确认与研发待定位
已确认ABS同系统且规则有效；首版完整应用构建、多表关联、可执行流程、看板与对象读取/分析/问答。用户已离开公司，无内部仓库/API可提供，不再向用户追问这些材料。身份由研发实现，推荐可信会话委托。
研发需定位：上游tag/commit与diff、对象/字段/graph/widget schema、权限初始化、查询/聚合/创建/发布/执行API、身份中间件、服务账号运行白名单与撤销、CAS/事务/幂等/作业库。数据量、批量/SLO/部署通过研发压测确定；这些是实施依赖，不阻塞设计交付。

'''+s[b:]; s=s.replace('7项P0候选','9项P0').replace('未确认任务不伪称已冻结P0','首版任务已确认；契约是建议，接线未验证').replace('确认I1/真实任务/版本/接口','已确认业务范围/版本/接口').replace('内部候选任务链明确但需首版确认/API','内部核心任务链明确，需研发API接线').replace('固定研究引用有日期/stamp','固定研究引用有日期/stamp'); p.write_text(s)
