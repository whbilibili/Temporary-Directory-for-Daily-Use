# 5. P0完整契约（9项）

全部为内部建议v1，不是官方工具。所有ID/examples均synthetic。共用函数接口handle(trusted_context,args)；上下文来自登录会话，不由模型输入身份。工具名可映射到CLI/Bots节点/MCP，契约不依赖协议。

## 全局语义

时间：ISO8601含时区；上下文建议15分钟且每次鉴权，计划建议30分钟过期；幂等收据至少覆盖业务重试窗口，起步24h。数字限制是建议预算，研发可通过capability版本调小但不能静默调大。成功envelope含ok=true/request_id/contract_version/data；失败ok=false/error。传输200并不表示业务成功。UNKNOWN_EFFECT含operation_ref先查收据。

describe_object.details需按kind二级校验：application={children:[可见object_ref/kind/title],description,capabilities}；table={fields:[field_ref/title/type/options/writable],views,relations,schema_version}；dashboard={widgets:[id/table_ref/metric/filter/layout],global_filter,component_schema_version}；workflow仅owner/admin={graph,draft_version,published_version,enabled,runtime_principal,trigger_bindings}。二级schema必须由内部catalog输出并参与校验；当前没有内部原始JSON不能编造字段Options/graph的真实结构。该扩展点清晰但接入前必须完成。

工作流节点config/触发input及capability workflow_node_schemas是运行时类型化扩展点：外层schema不替代内部节点schema。未知节点/类型/参数返回UNSUPPORTED_CAPABILITY/INVALID_ARGUMENT。可选参数省略不等于null。普通查询filter不传表示匹配可见表范围内全部，但仍受结果/时间预算。count无field，sum/avg必须数值字段，其他operator按字段类型校验。

蓝图符号key来自本次plan，不是真实ID；服务端拓扑执行后生成key→ID映射。relation.one_to_many以to_table为one、from_table为many（示例任务→项目）；many_to_many对称。重复key/缺引用/循环依赖拒绝。button触发器声明的button_field_key由编译器创建Button字段并做双侧绑定，不把它误当普通text。仪表盘每组件仅单表；布局12列，x+w≤12且无重叠；全局筛选与组件筛选交集由内部适配器实现。

流程图禁止无终止路径/不支持循环/隐式外联；触发→数据节点→end；record_ref_expression采用受限路径解析，不执行表达式代码。能力不足时不能降级为任意脚本。enabled=true必须在展示方案中声明发布及平台运行身份影响，确认后发布；未实跑不能称运行验证成功。若隔离测试无法通过，不发布，不假装已满足可执行需求。

## 统一错误与恢复

各工具单独例子之外还必须支持授权、作用域、参数、限流和暂不可用等共用错误。例子不是完整错误列表；枚举与schema见文件。业务字段/流程输出是untrusted data。
## get_context

原子上下文读取；服务端产生主体/空间，不让模型选择身份。

验收：缺登录拒绝；切空间旧ref失效；能力按当前角色过滤。

[完整输入/输出Schema与3类实例](contracts/get_context.json)

调用示例：
```json
{}
```

成功结果：
```json
{
  "ok": true,
  "request_id": "req_synthetic",
  "contract_version": "1.0",
  "data": {
    "context_ref": "ctx_synthetic",
    "space_ref": "space_synthetic",
    "capability_version": "cap_v1",
    "supported_object_kinds": [
      "application",
      "table",
      "dashboard",
      "workflow"
    ],
    "field_types": [
      "text",
      "number",
      "single_select",
      "date",
      "boolean"
    ],
    "workflow_node_schemas": {
      "trigger.button": {
        "type": "object",
        "properties": {
          "table_key": {
            "type": "string",
            "minLength": 1,
            "maxLength": 256
          },
          "button_field_key": {
            "type": "string",
            "minLength": 1,
            "maxLength": 256
          }
        },
        "required": [
          "table_key",
          "button_field_key"
        ],
        "additionalProperties": false
      },
      "records.update": {
        "type": "object",
        "properties": {
          "table_key": {
            "type": "string",
            "minLength": 1,
            "maxLength": 256
          },
          "record_ref_expression": {
            "type": "string",
            "minLength": 1,
            "maxLength": 256
          },
          "fields": {
            "type": "object"
          }
        },
        "required": [
          "table_key",
          "record_ref_expression",
          "fields"
        ],
        "additionalProperties": false
      },
      "end": {
        "type": "object",
        "properties": {},
        "required": [],
        "additionalProperties": false
      }
    },
    "limits": {
      "page_size": 100,
      "total_rows": 500,
      "tables": 20,
      "workflow_nodes": 30
    },
    "permissions": [
      "application.create",
      "table.read",
      "workflow.manage",
      "dashboard.manage"
    ],
    "current_object_ref": "app_synthetic"
  }
}
```

错误结果：
```json
{
  "ok": false,
  "request_id": "req_synthetic_error",
  "contract_version": "1.0",
  "error": {
    "code": "AUTH_REQUIRED",
    "message": "合成示例：请按错误码恢复，不绕过权限或盲目重试。",
    "retryable": false,
    "safe_next_action": "refresh_context"
  }
}
```

## resolve_object

原子发现；有界查找，不承担任意业务操作。

验收：同名返回可见候选且不得自动选第一项；不会泄漏别空间对象。

[完整输入/输出Schema与3类实例](contracts/resolve_object.json)

调用示例：
```json
{
  "context_ref": "ctx_synthetic",
  "kind": "table",
  "query": "任务",
  "parent_ref": "app_synthetic",
  "limit": 5
}
```

成功结果：
```json
{
  "ok": true,
  "request_id": "req_synthetic",
  "contract_version": "1.0",
  "data": {
    "candidates": [
      {
        "object_ref": "table_synthetic",
        "kind": "table",
        "title": "任务",
        "parent_ref": "app_synthetic"
      }
    ],
    "has_more": false
  }
}
```

错误结果：
```json
{
  "ok": false,
  "request_id": "req_synthetic_error",
  "contract_version": "1.0",
  "error": {
    "code": "AMBIGUOUS_OBJECT",
    "message": "合成示例：请按错误码恢复，不绕过权限或盲目重试。",
    "retryable": false,
    "safe_next_action": "choose_candidate"
  }
}
```

## describe_object

统一对象详情原子读取；按kind有二级schema，见下文约束；应用不全量返回所有记录。

验收：工作流定义仅owner/admin；表schema准确；仪表盘组件绑定可追溯。

[完整输入/输出Schema与3类实例](contracts/describe_object.json)

调用示例：
```json
{
  "context_ref": "ctx_synthetic",
  "object_ref": "table_synthetic"
}
```

成功结果：
```json
{
  "ok": true,
  "request_id": "req_synthetic",
  "contract_version": "1.0",
  "data": {
    "object_ref": "table_synthetic",
    "kind": "table",
    "title": "任务",
    "version": "sv1",
    "capability_version": "cap_v1",
    "details": {
      "fields": [
        {
          "field_ref": "field_status_synthetic",
          "title": "状态",
          "type": "single_select",
          "choices": [
            "待办",
            "完成"
          ],
          "writable": true
        }
      ],
      "views": []
    },
    "editable": true
  }
}
```

错误结果：
```json
{
  "ok": false,
  "request_id": "req_synthetic_error",
  "contract_version": "1.0",
  "error": {
    "code": "NOT_FOUND_OR_FORBIDDEN",
    "message": "合成示例：请按错误码恢复，不绕过权限或盲目重试。",
    "retryable": false,
    "safe_next_action": "contact_operator"
  }
}
```

## query_records

原子有界查询；分页而不是问答包办；复杂口径交aggregate。

验收：projection/filter/排序按类型校验；总量500预算；游标绑定主体/表/query hash。

[完整输入/输出Schema与3类实例](contracts/query_records.json)

调用示例：
```json
{
  "context_ref": "ctx_synthetic",
  "table_ref": "table_synthetic",
  "schema_version": "sv1",
  "fields": [
    "field_status_synthetic"
  ],
  "page_size": 20
}
```

成功结果：
```json
{
  "ok": true,
  "request_id": "req_synthetic",
  "contract_version": "1.0",
  "data": {
    "rows": [
      {
        "record_ref": "row_synthetic",
        "version": "rv1",
        "fields": {
          "field_status_synthetic": "待办"
        }
      }
    ],
    "next_cursor": null,
    "effective_page_size": 20,
    "truncated": false,
    "consistency": "live",
    "query_hash": "synthetic_query_hash",
    "schema_version": "sv1"
  }
}
```

错误结果：
```json
{
  "ok": false,
  "request_id": "req_synthetic_error",
  "contract_version": "1.0",
  "error": {
    "code": "VERSION_CONFLICT",
    "message": "合成示例：请按错误码恢复，不绕过权限或盲目重试。",
    "retryable": false,
    "safe_next_action": "read_again"
  }
}
```

## aggregate_records

任务级统计，固定支持的指标组合；不返回大量明细。

验收：同口径参考查询一致；时间区/空值口径明确；超分组量标截断。

[完整输入/输出Schema与3类实例](contracts/aggregate_records.json)

调用示例：
```json
{
  "context_ref": "ctx_synthetic",
  "table_ref": "table_synthetic",
  "schema_version": "sv1",
  "metrics": [
    {
      "alias": "total",
      "op": "count"
    }
  ],
  "max_groups": 20
}
```

成功结果：
```json
{
  "ok": true,
  "request_id": "req_synthetic",
  "contract_version": "1.0",
  "data": {
    "groups": [
      {
        "keys": {},
        "values": {
          "total": 10
        }
      }
    ],
    "truncated": false,
    "query_hash": "synthetic_aggregate_hash",
    "schema_version": "sv1",
    "consistency": "live"
  }
}
```

错误结果：
```json
{
  "ok": false,
  "request_id": "req_synthetic_error",
  "contract_version": "1.0",
  "error": {
    "code": "LIMIT_EXCEEDED",
    "message": "合成示例：请按错误码恢复，不绕过权限或盲目重试。",
    "retryable": false,
    "safe_next_action": "fix_input"
  }
}
```

## plan_build

任务级编译，整应用闭环；计划存储写不产生业务对象；编译步骤可确定性执行。

验收：权限初始化/关联目标/流程图/按钮双侧/图表schema布局/预算全部校验；无真实API则返回UNSUPPORTED_CAPABILITY。

[完整输入/输出Schema与3类实例](contracts/plan_build.json)

调用示例：
```json
{
  "context_ref": "ctx_synthetic",
  "capability_version": "cap_v1",
  "blueprint": {
    "application": {
      "title": "项目进度管理",
      "description": "合成示例，管理项目和任务"
    },
    "tables": [
      {
        "key": "projects",
        "title": "项目",
        "fields": [
          {
            "key": "name",
            "title": "项目名称",
            "type": "text"
          }
        ],
        "views": [
          {
            "key": "grid",
            "title": "项目列表",
            "type": "grid"
          }
        ]
      },
      {
        "key": "tasks",
        "title": "任务",
        "fields": [
          {
            "key": "name",
            "title": "任务名称",
            "type": "text"
          },
          {
            "key": "status",
            "title": "状态",
            "type": "single_select",
            "choices": [
              "待办",
              "完成"
            ]
          }
        ]
      }
    ],
    "relations": [
      {
        "key": "project_tasks",
        "title": "所属项目",
        "from_table_key": "tasks",
        "to_table_key": "projects",
        "cardinality": "one_to_many",
        "inverse_title": "项目任务"
      }
    ],
    "workflows": [
      {
        "key": "complete_task",
        "title": "完成任务",
        "enabled": true,
        "nodes": [
          {
            "key": "start",
            "type": "trigger.button",
            "config": {
              "table_key": "tasks",
              "button_field_key": "complete"
            }
          },
          {
            "key": "update",
            "type": "records.update",
            "config": {
              "table_key": "tasks",
              "record_ref_expression": "trigger.record_ref",
              "fields": {
                "status": "完成"
              }
            }
          },
          {
            "key": "finish",
            "type": "end",
            "config": {}
          }
        ],
        "edges": [
          {
            "from": "start",
            "to": "update"
          },
          {
            "from": "update",
            "to": "finish"
          }
        ]
      }
    ],
    "dashboards": [
      {
        "key": "progress",
        "title": "任务看板",
        "widgets": [
          {
            "key": "total",
            "title": "任务总数",
            "type": "number",
            "table_key": "tasks",
            "metric": {
              "op": "count"
            },
            "layout": {
              "x": 0,
              "y": 0,
              "w": 4,
              "h": 3
            }
          }
        ]
      }
    ]
  }
}
```

成功结果：
```json
{
  "ok": true,
  "request_id": "req_synthetic",
  "contract_version": "1.0",
  "data": {
    "plan_ref": "plan_synthetic",
    "revision": 1,
    "plan_hash": "synthetic_hash",
    "expires_at": "2026-10-12T10:00:00+08:00",
    "summary": "创建应用/2表/1关联/1启用工作流及其按钮/1看板；工作流尚未实跑。",
    "steps": [
      {
        "key": "app",
        "action": "create_application_and_initialize_permissions",
        "depends_on": [],
        "effect": "create"
      },
      {
        "key": "tables",
        "action": "create_tables",
        "depends_on": [
          "app"
        ],
        "effect": "create"
      },
      {
        "key": "relations",
        "action": "configure_relations",
        "depends_on": [
          "tables"
        ],
        "effect": "configure"
      },
      {
        "key": "workflow",
        "action": "compile_validate_bind_and_publish_workflow",
        "depends_on": [
          "relations"
        ],
        "effect": "publish"
      },
      {
        "key": "dashboard",
        "action": "compile_and_save_dashboard",
        "depends_on": [
          "tables"
        ],
        "effect": "create"
      }
    ],
    "warnings": [
      "示例运行账号需由服务端从配置解析；不得模型提供凭据。"
    ],
    "authorization_required": true,
    "runtime_principal": "configured_platform_service_account"
  }
}
```

错误结果：
```json
{
  "ok": false,
  "request_id": "req_synthetic_error",
  "contract_version": "1.0",
  "error": {
    "code": "UNSUPPORTED_CAPABILITY",
    "message": "合成示例：请按错误码恢复，不绕过权限或盲目重试。",
    "retryable": false,
    "safe_next_action": "fix_input"
  }
}
```

## execute_plan

任务级执行；授权状态在服务端，参数无approved/token；固定方案非自然语言执行。

验收：确认版本hash匹配；重复key同请求回收据；部分失败可恢复；最终领域回读成功。

[完整输入/输出Schema与3类实例](contracts/execute_plan.json)

调用示例：
```json
{
  "context_ref": "ctx_synthetic",
  "plan_ref": "plan_synthetic",
  "revision": 1,
  "plan_hash": "synthetic_hash",
  "idempotency_key": "synthetic_build_001"
}
```

成功结果：
```json
{
  "ok": true,
  "request_id": "req_synthetic",
  "contract_version": "1.0",
  "data": {
    "operation_ref": "op_synthetic",
    "state": "queued",
    "items": [],
    "verified": false,
    "next_poll_after_ms": 1000
  }
}
```

错误结果：
```json
{
  "ok": false,
  "request_id": "req_synthetic_error",
  "contract_version": "1.0",
  "error": {
    "code": "APPROVAL_REQUIRED",
    "message": "合成示例：请按错误码恢复，不绕过权限或盲目重试。",
    "retryable": false,
    "safe_next_action": "obtain_authorization"
  }
}
```

## get_operation

原子作业读取兼收据；不自动重试或补偿。

验收：只读自己/有权限作业；pending/partial不报成功；所有必需步骤核验才能verified。

[完整输入/输出Schema与3类实例](contracts/get_operation.json)

调用示例：
```json
{
  "context_ref": "ctx_synthetic",
  "operation_ref": "op_synthetic"
}
```

成功结果：
```json
{
  "ok": true,
  "request_id": "req_synthetic",
  "contract_version": "1.0",
  "data": {
    "operation_ref": "op_synthetic",
    "state": "succeeded",
    "items": [
      {
        "item_key": "app",
        "status": "succeeded",
        "object_ref": "app_synthetic",
        "version": "v1"
      },
      {
        "item_key": "tables",
        "status": "succeeded",
        "object_ref": "tables_synthetic",
        "version": "v1"
      },
      {
        "item_key": "relations",
        "status": "succeeded",
        "object_ref": "relations_synthetic",
        "version": "v1"
      },
      {
        "item_key": "workflow",
        "status": "succeeded",
        "object_ref": "workflow_synthetic",
        "version": "v1"
      },
      {
        "item_key": "dashboard",
        "status": "succeeded",
        "object_ref": "dashboard_synthetic",
        "version": "v1"
      }
    ],
    "verified": true,
    "result": {
      "object_map": {
        "application": "app_synthetic",
        "tables": [
          "projects_synthetic",
          "tasks_synthetic"
        ],
        "relation": "relations_synthetic",
        "workflow": "workflow_synthetic",
        "dashboard": "dashboard_synthetic"
      },
      "verification_summary": "合成结果：所有计划步骤已回读；流程已发布但尚未实跑。"
    }
  }
}
```

错误结果：
```json
{
  "ok": false,
  "request_id": "req_synthetic_error",
  "contract_version": "1.0",
  "error": {
    "code": "NOT_FOUND_OR_FORBIDDEN",
    "message": "合成示例：请按错误码恢复，不绕过权限或盲目重试。",
    "retryable": false,
    "safe_next_action": "contact_operator"
  }
}
```

## run_workflow

显式实际执行；与保存/发布分离，因为影响/重试/运行身份不同。

验收：校验可触发表及按钮与流程绑定、发布版本、平台运行账号scope；同key仅1次触发；日志双主体。

[完整输入/输出Schema与3类实例](contracts/run_workflow.json)

调用示例：
```json
{
  "context_ref": "ctx_synthetic",
  "workflow_ref": "workflow_synthetic",
  "published_version": "wv1",
  "trigger_ref": "button_synthetic",
  "input": {
    "record_ref": "row_synthetic"
  },
  "idempotency_key": "synthetic_run_001"
}
```

成功结果：
```json
{
  "ok": true,
  "request_id": "req_synthetic",
  "contract_version": "1.0",
  "data": {
    "operation_ref": "run_synthetic",
    "state": "queued",
    "items": [],
    "verified": false,
    "next_poll_after_ms": 1000
  }
}
```

错误结果：
```json
{
  "ok": false,
  "request_id": "req_synthetic_error",
  "contract_version": "1.0",
  "error": {
    "code": "VERSION_CONFLICT",
    "message": "合成示例：请按错误码恢复，不绕过权限或盲目重试。",
    "retryable": false,
    "safe_next_action": "read_again"
  }
}
```

## 普通触发者的引用来源
工作流定义仅owner/admin可读，但可触发引用通过describe_object(table)中的allowed_triggers返回workflow_ref/published_version/trigger_ref/input_schema等最小调用元数据，不含graph/服务账号凭据。get_operation对普通触发者只返回其被授权可见的执行状态/输出。
