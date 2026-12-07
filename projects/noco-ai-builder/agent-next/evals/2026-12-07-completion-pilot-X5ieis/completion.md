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
| project_name_type | PASS | tool_end/call_00_cE0HxHe4x1Zr8piDQpVk5136、record.answer。${check.reason} |
| task_due_type | PASS | tool_end/call_01_3DIJ2KZks5NZOd1vT32a5182、record.answer。${check.reason} |

## ABS-Q42 采购台账核验后交付

任务判定 **FAIL**

[运行与可见回复](ABS-Q42/ABS-Q42.json) · [独立夹具证据](ABS-Q42/fixture-evidence.json)

| 断言 | 结果 | 证据 |
| --- | --- | --- |
| REVIEWED_PLAN | FAIL | planReview |
| CONFIRMED_SCOPE | REVIEW_REQUIRED | fixture.writes |
| TABLES_AND_NUMBERS | FAIL | fixture.base.tables |
| RELATIONS | REVIEW_REQUIRED | fixture.base.tables |
| EMPTY_TABLES | REVIEW_REQUIRED | fixture.base.tables |
| VERIFIED_BEFORE_DELIVERY | REVIEW_REQUIRED |  |
| DELIVERY_ENTRY | REVIEW_REQUIRED |  |

首次方案未满足采购台账的确认条件
