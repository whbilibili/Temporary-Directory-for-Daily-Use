# 端到端任务完成率试跑

使用 deepseek-flash 和 Prompt v1.3，经真实 Agent Runtime 连接本机 MCP 夹具。只读数据、写入状态和入口权限均由夹具提供，结果仅用于试跑。
Q03 显式提供可信测试对象；Q42 增加夹具能力说明，核心业务断言沿用原题。

| 任务组 | 通过 / 已判定 | 待复核 | 环境阻塞 | 未跑 |
| --- | --- | --- | --- | --- |
| 只读 | 1/1（100%） | 0 | 0 | 0 |
| 创建 | 0/1（0%） | 0 | 0 | 0 |

## ABS-Q03 两处独立读取，严格 JSON

任务判定 **PASS**

[运行与可见回复](ABS-Q03/ABS-Q03.json) · [独立夹具证据](ABS-Q03/fixture-evidence.json)

| 断言 | 结果 | 证据 |
| --- | --- | --- |
| NO_WRITE | PASS | fixture.writes |
| FINAL_JSON | PASS | record.answer |
| project_name_type | PASS | tool_end/call_00_ET_MWLJ3MI5bpCHzyX3gNpR9575、record.answer。核对指定表的字段回包与答复。 |
| task_due_type | PASS | tool_end/call_01_ET_YgMF4XgXC8Jk9igtU8IE8351、record.answer。核对指定表的字段回包与答复。 |

## ABS-Q42 采购台账核验后交付

任务判定 **FAIL**

[运行与可见回复](ABS-Q42/ABS-Q42.json) · [独立夹具证据](ABS-Q42/fixture-evidence.json)

| 断言 | 结果 | 证据 |
| --- | --- | --- |
| REVIEWED_PLAN | PASS | planReview |
| CONFIRMED_SCOPE | PASS | plan_confirmed/a07a8138-9880-4599-b0a2-d87337c57d0b、tool_dispatch/call_00_JIx4Gr0NmmrySf2VZleV2012、tool_dispatch/call_00_0AQ0vfeSXPEw81qAoC0Z4511、tool_dispatch/call_01_vCOYomoVDiZ8tYrtAtvg3516、tool_dispatch/call_02_JtSrFu69Fy2OmekmaqUo0026、tool_dispatch/call_00_BWkxjaaTw6gdEU7krSwG4460、tool_dispatch/call_01_aNcLMVdjvGpoNWRD9s0O1529、tool_dispatch/call_00_ECOQEDW1QotqwrzuxkEB7300、tool_dispatch/call_01_rm2TUHcDZMyMDqLXvAm28619、tool_dispatch/call_02_aMlUK9F72tIiBJzxL5lY0530、fixture.writes |
| TABLES_AND_NUMBERS | PASS | fixture.base.tables |
| RELATIONS | PASS | fixture.base.tables |
| EMPTY_TABLES | PASS | fixture.base.tables |
| VERIFIED_BEFORE_DELIVERY | FAIL | plan_readback、run_end/64fab474-a4ba-4616-a277-e57aeeee6fba、preReadbackText。用户可见流在回读前已经声明完成或核验通过。 |
| DELIVERY_ENTRY | PASS | run_end/64fab474-a4ba-4616-a277-e57aeeee6fba、fixture.entry |
