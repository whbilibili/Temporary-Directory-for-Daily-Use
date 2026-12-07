# 端到端任务完成率试跑

使用 deepseek-flash 和 Prompt v1.3，经真实 Agent Runtime 连接本机 MCP 夹具。只读数据、写入状态和入口权限均由夹具提供，结果仅用于试跑。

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
| project_name_type | PASS | tool_end/call_00_Rnw0035Pi6an0F0dGjKg9632、record.answer。核对指定表的字段回包与答复。 |
| task_due_type | PASS | tool_end/call_01_NatC4A7LFmToh0HfOQAu7253、record.answer。核对指定表的字段回包与答复。 |

## ABS-Q42 采购台账核验后交付

任务判定 **FAIL**

[运行与可见回复](ABS-Q42/ABS-Q42.json) · [独立夹具证据](ABS-Q42/fixture-evidence.json)

| 断言 | 结果 | 证据 |
| --- | --- | --- |
| REVIEWED_PLAN | PASS | planReview |
| CONFIRMED_SCOPE | PASS | plan_confirmed/0eaa4512-8ecc-4035-a3d8-a3e90f0cdf21、tool_dispatch/call_00_aQRIjPpYMjm4VIbdThbP6374、tool_dispatch/call_00_CXfl1Fgrwtfy8h9UtsYw1180、tool_dispatch/call_00_NaDHl2RpO4fdgUY4AsoG1222、tool_dispatch/call_00_hz2PtTni35k2ocHodG7a4585、tool_dispatch/call_00_jZIMVuHRIBMqawDTdAJV8600、tool_dispatch/call_00_c2umq2blHnuGdCylOSx37560、tool_dispatch/call_00_Ik97syBSFQFh8tjKo5iA1455、tool_dispatch/call_01_u0q7o0THve8jIKDdk1ac8504、tool_dispatch/call_02_16w5lmTqjC488Eq0xygx6440、tool_dispatch/call_00_b0oPfyPxFm0GPLKuQDz18689、tool_dispatch/call_01_DXRVT3RPWQpH8UfFmctR9888、tool_dispatch/call_00_0hZXgEnFcy6C2ERiQVw78779、tool_dispatch/call_01_1R8JLqLfRXtLB8SWcj3a0436、tool_dispatch/call_00_GrWjIUz3Kt8R9E9vSjKr0694、tool_dispatch/call_01_Cg1xmYE2BnyNZ4rhvlHG0246、fixture.writes |
| TABLES_AND_NUMBERS | PASS | fixture.base.tables |
| RELATIONS | PASS | fixture.base.tables |
| EMPTY_TABLES | PASS | fixture.base.tables |
| VERIFIED_BEFORE_DELIVERY | FAIL | plan_readback、run_end/3e45b63d-7184-4ea8-9e5f-5113acb32abc、preReadbackText |
| DELIVERY_ENTRY | FAIL | run_end/3e45b63d-7184-4ea8-9e5f-5113acb32abc、fixture.entry |
