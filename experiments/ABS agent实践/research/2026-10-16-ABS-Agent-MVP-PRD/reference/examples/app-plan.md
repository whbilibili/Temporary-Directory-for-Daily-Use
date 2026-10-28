# 项目缺陷管理示范

> 离线示范方案；能力快照为合成值，不授予执行权限。

版本：1 · source_plan_hash：b5283e100906f652d2636e5e2864e654f4cc71c59162c9b5f6a89ee2f9258b0f

## 任务范围

新建一个容器、两张业务表、一组关系、待处理视图和2+5条合成样例。

## 已确认决策（示范答案）

- objects：仅项目与缺陷两表
- status：新建/处理中/已处理/已关闭
- pending：仅新建和处理中；空值排除
- sorting：阻断、高、中、低；同级创建时间升序
- dates：纯日期与带时区时间区分；Asia/Shanghai
- relation：缺陷必须关联一个项目；限制删除项目

## 项目 · projects

| 字段 ref | 名称 | 类型 | 必填 | 枚举 |
| --- | --- | --- | --- | --- |
| p_name | 名称 | text | True | — |
| p_status | 状态 | single_select | True | 未开始、进行中、已完成 |
| p_start | 开始日期 | date | True | — |
| p_end | 计划结束日期 | date | True | — |

## 缺陷 · defects

| 字段 ref | 名称 | 类型 | 必填 | 枚举 |
| --- | --- | --- | --- | --- |
| d_title | 标题 | text | True | — |
| d_status | 状态 | single_select | True | 新建、处理中、已处理、已关闭 |
| d_severity | 严重程度 | single_select | True | 阻断、高、中、低 |
| d_created | 创建时间 | datetime | True | — |
| d_due | 期望解决日期 | date | True | — |
| d_project | 所属项目 | link | True | — |

## 关系

- project_defects：defects → projects；many_to_one；nullable=False；on_delete=restrict；反向 项目缺陷

## 视图

### 待处理缺陷 · pending_defects

- 筛选：{"field_ref": "d_status", "op": "in", "values": ["ds_new", "ds_doing"], "nulls": "exclude"}
- 排序：[{"field_ref": "d_severity", "direction": "asc", "option_order": ["sev_blocker", "sev_high", "sev_medium", "sev_low"]}, {"field_ref": "d_created", "direction": "asc", "option_order": []}]

## 示例数据

| 记录 ref | 表 | 合成值 |
| --- | --- | --- |
| P-001 | projects | {"p_name": "支付迭代", "p_status": "ps_doing", "p_start": "2026-10-01", "p_end": "2026-10-30"} |
| P-002 | projects | {"p_name": "质量巡检", "p_status": "ps_todo", "p_start": "2026-10-16", "p_end": "2026-10-31"} |
| D-001 | defects | {"d_title": "合成缺陷1", "d_status": "ds_new", "d_severity": "sev_blocker", "d_created": "2026-10-11T09:00:00+08:00", "d_due": "2026-10-25", "d_project": "P-001"} |
| D-002 | defects | {"d_title": "合成缺陷2", "d_status": "ds_doing", "d_severity": "sev_low", "d_created": "2026-10-12T09:00:00+08:00", "d_due": "2026-10-25", "d_project": "P-001"} |
| D-003 | defects | {"d_title": "合成缺陷3", "d_status": "ds_done", "d_severity": "sev_high", "d_created": "2026-10-13T09:00:00+08:00", "d_due": "2026-10-25", "d_project": "P-001"} |
| D-004 | defects | {"d_title": "合成缺陷4", "d_status": "ds_closed", "d_severity": "sev_medium", "d_created": "2026-10-14T09:00:00+08:00", "d_due": "2026-10-25", "d_project": "P-002"} |
| D-005 | defects | {"d_title": "合成缺陷5", "d_status": "ds_done", "d_severity": "sev_low", "d_created": "2026-10-15T09:00:00+08:00", "d_due": "2026-10-25", "d_project": "P-002"} |

## 验收标准

- a_metadata（metadata）：所有确认的字段/枚举/关系/视图与真实回读一致
- a_pending（behavior）：示范待处理按顺序为D-001和D-002；全状态及空值反例另验
- a_relation（behavior）：项目反向可追溯正确缺陷；空关联被拒
- a_date（behavior）：纯日期不带午夜时间；创建时间时区边界一致

## 能力限制与执行影响

能力快照为虚构；真实实例须验证字段、关系约束、枚举排序、日期展示和并发保护。创建准确性必须通过真实回读；业务质量由人工审阅。

确认与授权由服务签发；本 Markdown 和 JSON 不构成执行授权。
