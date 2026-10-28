# NocoDB只读能力探测

日期：2026-10-15。范围：项目当前配置的MCP服务，读取工具及字段选项Schema；未创建、修改或删除业务对象，未读取业务记录。结论仅适用于本次服务响应，不外推所有NocoDB版本。

## 1. 结果

沙箱内首次连接失败；沙箱外同配置只读探测成功，故不能把首次失败归因为服务停止。未输出凭据或带认证标识的连接地址。

成功读取`tables`、`fields`、`views`、`filters`、`sorts`分类定义，以及默认工具列表。调用`getFieldOptionsSchema`分别取得LinkToAnotherRecord、SingleSelect、User、Date的精确选项Schema。

| 需求 | 真实响应 | 判断 |
| --- | --- | --- |
| 两表与非关联字段 | createTable支持fields数组；字段包含title/type/description/default_value/unique/options | 接口可表达基础结构，尚未执行创建 |
| 单选枚举 | SingleSelect.options.choices为title/color对象数组 | 已找到正确参数；不是直接传字符串options数组 |
| 缺陷归属单需求 | LinkToAnotherRecord.options要求relation_type和related_table_id；含mo/bt等关系类型 | 可表达多对一候选；实际创建及记录写入的基数约束需验证 |
| 人员字段 | User.options.allow_multiple_users为boolean | 单人员候选配置false；可选用户范围及记录值仍需核验 |
| 日期 | Date.options.date_format支持YYYY-MM-DD | 日期展示可表达；不需要DateTime来表示纯日期 |
| 字段必填 | createField.field仅允许title/type/description/default_value/unique/options；additionalProperties=false。四类已查options中亦无通用required | 当前已查创建字段接口不能表达通用必填。不能把JSON Schema的required当作业务字段必填 |
| 视图与列 | createView含baseId/tableId/title/type/options/fields | 可创建grid并指定展示字段；需真实回读 |
| 待处理筛选 | createFilter支持OR条件组及eq叶子 | 将逻辑in编译为状态eq新建 OR eq处理中，不猜数组value；接口value只接受标量/null |
| 严重程度排序 | addSort仅baseId/viewId/field_id/direction | 无显式ordered_values；依赖枚举选项顺序的排序行为需实测 |
| 空日期末尾 | addSort没有nulls参数 | 不能直接表达nulls:last；平台默认行为需实测 |
| 示例数据 | 默认列表包含createRecords，records最多100条，服务声明非幂等 | 本地领域工具20条上限可更严格；必须另做防重复 |
| 终态查询 | 默认列表包含getView，参数baseId/viewId | 可回读视图；本轮未读取实例，完整快照工具仍待映射 |
| 应用容器 | createTable使用baseId；listBases需workspaceId | create_app到base的映射及目标空间尚待确认；本轮未查询组织、用户或业务列表 |

## 2. 适配决策建议

保留已批准业务目标，先把以下差异列入实施工作：

1. 字段类型与枚举按真实Schema编译，逻辑key映射为工具返回的真实ID。
2. 单需求关系采用多对一候选，建后用一个需求多缺陷和单缺陷多需求反例验证。
3. 通用必填继续查其他已授权接口或平台元数据，不静默删掉必填要求。若只能在Agent入口验证，应明确“仅Agent写入校验，其他UI/API仍可绕过”，属于方案降级，不能称平台全局必填。
4. 枚举排序与空值顺序在隔离测试应用中验证原生行为。若不满足，提出增加辅助排序字段等具体变更，重新评审后执行。
5. 创建视图领域工具内部编排createView、createFilter、addSort多步请求，报告partial和各步ID；整体无事务保证。

## 3. 当前实施范围

可以据此设计类型编译、枚举、关系和视图适配，但完整AppSpec尚不能宣称可执行。下一工程工作优先补足字段必填的接口证据和排序行为验证方案，再定义最小实现任务。实际写入前绑定测试应用、目标空间和操作清单，复用现有审批门。

## 4. 面试可用的取舍

> 我先把业务需求写成平台无关计划，再读取真实工具Schema做能力对账。探测发现基础字段和多对一关系有参数支持，但通用必填、自定义排序与空值顺序不能直接照搬逻辑定义。我将接口可表达、平台行为待验证、应用层校验三者分开，避免把模型生成的计划当成已经落地的能力。

这是本地实测与设计复盘，不是公司历史成绩。Schema存在只证明服务声明接受相应参数，不证明执行、权限、数据正确性和恢复已经通过。
