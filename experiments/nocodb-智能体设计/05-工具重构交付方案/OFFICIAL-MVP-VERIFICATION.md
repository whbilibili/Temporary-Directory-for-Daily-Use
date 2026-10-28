# 官方原样契约版：本轮核对记录

日期：2026-10-19 首版核对；2026-10-20 增补中文翻译与响应证据。当前要求：工具拆分、名称、参数与原始契约沿用官方；MVP 包含应用搭建、测试数据、测试用例、数据分析、仪表盘、工作流六类场景。用户确认六类属于实际 MVP，本轮不将其缩减为三类。

## 官方只读获取

- 使用用户授权的本机既有 NocoDB 官方 MCP 连接；未修改连接开关或配置，凭据未写入产物。
- 完成 initialize、notifications/initialized、tools/list；对 workspaces、links、tables、fields、records、dashboards、workflows、workflow-nodes 调用 listTools。
- 初始目录 73 项，合并这八类后 105 个不重复定义。本版从中选择 52 项，不声称105是官方全量，也不声称52是生产工具总数。
- 配置元数据读取：getWidgetConfigSchema 的 chart/metric/text/iframe；getFieldOptionsSchema 的 SingleSelect/MultiSelect/LinkToAnotherRecord/Decimal；getWorkflowAuthoringInstructions。
- 首版仅发现元数据；增补时按用户“调一下响应”的请求，在已有测试应用内有限只读读取身份、应用、结构、记录、分析、仪表盘与工作流响应。未创建/修改/删除业务实体，未校验真实工作流节点、发布、启用或触发工作流。

## 响应增补：分清实调、REST 与源码

- [official-description-zh.json](official-description-zh.json)：52项 description 完整中文翻译，英文原文不改。中文是阅读资料，不覆盖原定义。
- [official-response-reference.json](official-response-reference.json)：52项均有响应依据、边界说明；28项有成功实调样例，33项匹配到官方REST响应定义，两组重叠，不能相加。引用模型集中保存，避免把参考资料塞进工具对象。
- 只读证据：`readonly-response-samples.json`、`readonly-response-samples-lab.json`、`readonly-response-supplement.json`。仅保存脱敏结果，字符串/数字遮蔽、动态业务字段标题替换，数组最多保留2项；不落盘原始业务值和凭据。不从单次样例推定必填、枚举或数组限制。
- 官方REST定义来源：[OpenAPI v3](https://nocodb.com/apis/v3/swagger-v3.json)，离线响应参考保存在 `evidence/official-contract-reference/openapi-response-reference.json`。HTTP状态码、REST模型不等于MCP返回字段；MCP可能裁剪字段、添加分页或批量包装。
- `linkRecords` / `unlinkRecords`另列公开MCP源码中的`summary/results`，注明分支参考，并非部署版本写入实测；不能用REST单条关联的`{success:true}`替代MCP批量结果。
- 当前MCP目录仍是0份outputSchema。[MCP规范](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)允许该字段缺省；这不等于官方REST没有响应定义。
- 28/31只读工具有成功样例。未找到现成Widget与执行记录，`getWidget`、`getWidgetData`、`getExecution`没有成功实调样例；展示其REST定义，不为取样创建业务对象或触发运行。
- 另用不存在的表标识做1次只读错误探测，观察到`isError:true`。文本已脱敏，不声称覆盖所有错误码、权限拒绝、限流或传输错误。
- 9项工作流写工具没有找到对应完整公开响应定义：`createWorkflow`、`updateWorkflow`、`addWorkflowNode`、`updateWorkflowNode`、`deleteWorkflowNode`、`connectWorkflowNodes`、`disconnectWorkflowNodes`、`validateWorkflowNode`、`publishWorkflow`。官方description/编写说明仅确认部分行为，相关`WorkflowGetResponse`只作读取模型参考，不能冒充这些写工具的输出Schema。未执行这些工具取样。
- 已保留差异：queryRecords实调有MCP补充页码；getWorkflow实调`fk_workspace_id/config`与REST`workspace_id/options`不同；Widget的MCP输入明确4列，而REST返回模型文案仍有12列示例。按来源分别呈现，不静默改名或混用。

## 原样一致性检查

- official-mvp-tools.json 的52个原始工具对象与 live-discovery.json 对应对象逐项深比较一致：名称、描述、输入Schema、注解等均未改写。
- HTML内嵌的52个工具对象与同一快照一致，每个对象的SHA-256校验通过。
- 52个工具均带实际返回的inputSchema；均未声明outputSchema，未擅自补齐。
- 当前选择集：35项直接工具、17项经listTools发现后由callTool调用。
- 按官方readOnlyHint计数：31项true、21项false。false含保存节点测试状态，不等于21种业务数据写入。
- 分组：定位与结构读取9、应用与字段搭建6、记录与关联8、数据分析3、仪表盘11、工作流15，共52。
- 52个占位调用示例通过项目已有Schema子集检查；此检查不是完整Draft2020验证，不证明业务字段/节点/权限正确。

## 本地HTML验证

临时浏览器、离线页面渲染，无业务网络请求。通过：

- 六组/六场景、直接/延迟及只读性筛选、关键词搜索、空结果、重置。
- 展开/收起、流程到工具跳转、9份配置/说明展示、原始JSON导出一致性。
- 深浅主题、面试视图、打印前后状态恢复。
- 1440px桌面、390px与320px手机宽度无页面级横向溢出；宽表在容器内滚动。
- 页面JavaScript无未捕获异常。

旧28项自定义目录保持历史内容不变，其既有静态检查仍通过；README和旧契约首页已注明其不再作为当前对外注册基线。

## 不在本轮证据范围

未进行写入业务回归、生产性能或成功率测试；1次只读错误取样不等于完整异常覆盖。官方未声明outputSchema，不能从样例或相关REST模型推导全部MCP输出契约。六类功能已做的确认来自用户，本报告不将其改写为“未实现”，也不替代团队已有的上线与验收记录。
