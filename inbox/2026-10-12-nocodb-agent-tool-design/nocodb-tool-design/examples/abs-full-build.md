# ABS完整应用构建示例
日期2026-10-12。用户本轮确认：ABS同系统且规则有效；首版需应用/多表关联/可执行工作流/仪表盘及对象查询分析问答。历史事实原始索引：experiments/base-agent-product-lab/docs/01-discovery/FACTS.md，F02/F03/F07/F11/F19/F25/F30/F31；这是产品规则依据，未经代码核验。
以下工具/ID/结果为建议契约与合成示例，不是官方同名工具，不是已运行成功。不具备内部仓库/API，接线需研发定位。

## 用户需求
“创建项目和任务管理应用；任务关联项目，点击完成按钮将任务设为完成；显示任务总数看板。”
## 工具集合及优先级
get_context→plan_build→展示方案并确认固定revision/hash（现有规则）→execute_plan→get_operation→run_workflow→get_operation；信息问答使用resolve_object/describe_object，数据分析用query_records/aggregate_records。共9P0；普通编辑/同步P1；破坏性结构变更P2；公开/权限管理暂不建设。

## 完整构建输入
```json
{
  "name": "plan_build",
  "arguments": {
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
}
```
按钮声明由编译器生成Button字段、流程监听以及字段绑定；所有业务key是局部符号，后端ID由执行收据映射。多表先创建再关联；工作流静态校验/隔离效果校验后按用户已确认enabled发布；看板单表组件数据与12列布局校验。用户确认覆盖发布，不覆盖自动实跑。

## 实跑输入
```json
{
  "name": "run_workflow",
  "arguments": {
    "context_ref": "ctx_synthetic",
    "workflow_ref": "workflow_synthetic",
    "published_version": "wv1",
    "trigger_ref": "button_synthetic",
    "input": {
      "record_ref": "row_synthetic"
    },
    "idempotency_key": "synthetic_run_001"
  }
}
```
运行身份由平台配置，非模型参数。触发者有表/按钮访问可触发；非owner/admin不能读流程定义。trigger_ref只从可信按钮元数据发现，不能猜。服务端校验已发布版本、绑定、运行账号白名单，返回run operation。

## 执行/恢复与验收
- execute_plan提交前验证授权hash、角色、capability/schema版本，权限初始化完成前应用不可见。
- 断在关联步骤时作业partial，已成功表不重复建；同key查收据恢复，不能重新创建全应用。
- 工作流运行响应丢失时先get_operation；不能换key再点击。查看结果需权限裁剪。
- 验收用隔离应用：2表关系正确、Button双侧绑定、发布版本一致、一次实际触发只改目标任务、执行日志actor/runtime_actor正确、看板count等于参考数据、不越界不重叠。后台作业成功还需UI/数据回读。
- 如果内部没有发布/执行接口，该核心任务是实现阻塞；不能以草稿保存替代“工作流可执行”。

## 实施卡
读取[上游commit与二开diff][应用/表/字段API][Bots schema和发布触发][图表schema][权限初始化/运行账号策略]。
在[能力服务待定位]实现计划编译/执行/receipt；[Bots适配器待定位]实现图转换、按钮绑定、运行；[图表适配器待定位]实现布局/指标。未定位不得虚构路径。
证据必须包含代码commit/行号、契约验证、两租户/角色负测、响应丢失/重放/部分失败、领域回读、UI验收与清理。示例作为需求样本，不作为实施证明。
