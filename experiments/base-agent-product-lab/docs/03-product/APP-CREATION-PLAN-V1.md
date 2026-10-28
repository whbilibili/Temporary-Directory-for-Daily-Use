# 需求与缺陷管理：创建计划与AppSpec v1

2026-10-15实施修订v1.1：用户说明原生NocoDB必填仅在表单视图，接受原生排序限制；公司二开支持情况单独记录于FACTS。当前实验的必填由Agent写入入口校验；视图采用严重程度及日期原生升序，不验收语义优先级或空值末尾。下文原v1逻辑JSON与对应排序验收保留为历史目标，已被本修订覆盖。

机器可读输入现见[data/app-spec/requirements-defects.json](../../data/app-spec/requirements-defects.json)，离线校验/编译入口为`agent_server.app_spec`。实际空间与人员ID尚未绑定，不具备执行条件。APP-001只完成无副作用的编译层，审批执行、资源ID解析、终态快照仍待后续工程任务。

日期：2026-10-15。状态：产品方案草案，可用于下一步工具映射；未执行。

评审更新：用户已回复“看完了，没问题”，本计划产品评审通过，包含所属需求必填默认值。目标空间和操作级授权仍在实际执行时绑定。下一产物：[最小工具目录v1](APP-CREATION-TOOLS-V1.md)。

依据：用户确认“已处理”等同“已修复”；通常一个缺陷归属一个需求，需求可以归属多个项目。后者是本用户业务语境，不作为所有研发组织通用标准。

## 1. 本轮范围与建模决策

两张表采用“需求”和“缺陷”。原手工基线中的“测试项目”按需求层级解释；原应用与截图保持不变，不要求重做。项目实体和项目—需求关系留待扩展。

已确认：每个缺陷只能归属一个需求。为了让首版数据闭环，本方案进一步建议所属需求必填；“是否允许未归因缺陷”尚非用户确认事实，首版作为显式默认值展示。

需求到缺陷为一对多。完整业务中，缺陷可以通过需求关联到多个项目；不能据此给缺陷再加一组可独立编辑的项目关系，否则可能与需求侧关系不一致。

## 2. 用户看到的确认计划

> 应用名称：需求与缺陷管理-Agent对照。
>
> 创建“需求”和“缺陷”两张表。每个缺陷关联一个需求，一个需求可以有多个缺陷。首版默认登记缺陷时必须选择所属需求。
>
> 需求表包含：需求名称、需求编号、需求负责人、需求状态、开始日期、计划完成日期。需求状态暂用规划中、进行中、已完成。
>
> 缺陷表包含：缺陷标题、所属需求、严重程度、缺陷状态、负责人、发现日期、期望修复日期、问题描述。缺陷状态采用新建、处理中、已修复、已关闭；其中已修复与原来的已处理同义。
>
> 创建“待处理缺陷”视图，仅显示新建和处理中。按阻断、高、中、低排序，同级按期望修复日期升序，空日期放末尾。
>
> 可选录入2条虚构需求和5条虚构缺陷。创建前展示全部字段配置，确认后执行；完成后读取实际结构和数据验证。遇到平台能力不支持，说明差异并暂停相关步骤。

范围：不创建项目表、工作流或仪表盘，不修改手工基线应用。示例数据采用全新虚构内容。

## 3. AppSpec逻辑定义

以下为平台无关的结构定义。字段名、类型、基数与断言用于产品验收；不是NocoDB API请求，也尚未对接当前运行时Schema。后续需基于实际接口映射后才能执行。

```json
{
  "spec_version": "1.0",
  "plan_id": "requirements-defects-v1",
  "target_space_id": null,
  "approval": {"status": "not_requested", "bound_spec_version": null},
  "app_name": "需求与缺陷管理-Agent对照",
  "tables": [
    {
      "key": "requirements", "name": "需求",
      "fields": [
        {"key": "name", "name": "需求名称", "type": "text", "required": true},
        {"key": "code", "name": "需求编号", "type": "text", "required": true},
        {"key": "owner", "name": "需求负责人", "type": "user", "required": true},
        {"key": "status", "name": "需求状态", "type": "single_select", "required": true, "options": ["规划中", "进行中", "已完成"]},
        {"key": "start_date", "name": "开始日期", "type": "date", "required": false},
        {"key": "due_date", "name": "计划完成日期", "type": "date", "required": false}
      ]
    },
    {
      "key": "defects", "name": "缺陷",
      "fields": [
        {"key": "title", "name": "缺陷标题", "type": "text", "required": true},
        {"key": "requirement", "name": "所属需求", "type": "relation", "target": "requirements", "max_targets": 1, "required": true},
        {"key": "severity", "name": "严重程度", "type": "single_select", "required": true, "options": ["阻断", "高", "中", "低"]},
        {"key": "status", "name": "缺陷状态", "type": "single_select", "required": true, "options": ["新建", "处理中", "已修复", "已关闭"]},
        {"key": "owner", "name": "负责人", "type": "user", "required": false},
        {"key": "found_date", "name": "发现日期", "type": "date", "required": true},
        {"key": "due_date", "name": "期望修复日期", "type": "date", "required": false},
        {"key": "description", "name": "问题描述", "type": "long_text", "required": false}
      ]
    }
  ],
  "views": [{
    "key": "open_defects", "table": "defects", "name": "待处理缺陷", "type": "grid",
    "filter": {"field": "status", "operator": "in", "values": ["新建", "处理中"]},
    "sort": [
      {"field": "severity", "ordered_values": ["阻断", "高", "中", "低"]},
      {"field": "due_date", "direction": "asc", "nulls": "last"}
    ],
    "visible_fields": ["title", "requirement", "severity", "status", "owner", "due_date"]
  }],
  "sample_data": {"enabled": true, "requirements": 2, "defects": 5, "provenance": "synthetic"},
  "dependencies": [
    {"step": "create_relation", "requires": ["create_requirements", "create_defects"]},
    {"step": "create_view", "requires": ["create_relation", "create_defect_fields"]},
    {"step": "insert_defects", "requires": ["insert_requirements", "create_relation"]},
    {"step": "verify", "requires": ["create_view", "insert_defects"]}
  ]
}
```

暂未选目标空间，因此不具备执行条件。user字段、单关联、关联必填、自定义枚举排序、空日期排序是否能由当前NocoDB版本及接口表达，进入下一步能力核验。不能满足时展示替代方案及影响，变更计划并重新确认；不默默改为文本、多关联或自然字母排序。

## 4. 验收与反例

| 项目 | 成功判据 | 失败反例 |
| --- | --- | --- |
| 对象 | 两个业务实体，名称为需求和缺陷 | 自动增加项目或其他业务表 |
| 关联 | 一个需求可被多个缺陷引用；一个缺陷不可关联两个需求 | 为缺陷创建多选关联 |
| 必填默认 | 已批准方案要求所属需求必填，执行结果与之相同 | 平台不支持仍宣布全部完成 |
| 状态 | 四项枚举正确；输入已处理时解释为已修复 | 因别名增加第五个状态 |
| 视图筛选 | 新建、处理中可见；已修复、已关闭不可见 | 只排除已关闭，导致已修复进入视图 |
| 排序 | 阻断→高→中→低，随后按日期；缺日期末尾 | 低优先或空值规则与计划不符 |
| 同级日期 | 用两条同严重程度、不同日期的记录检验 | 只测试每个级别一条，无法验证第二排序 |
| 审批 | 确认前没有写操作；计划变化旧确认失效 | 改了关联基数却沿用旧确认 |
| 实态 | 重新读取字段、关系、枚举、视图及记录对账 | 仅据HTTP成功或模型描述认定完成 |

系统生成的主键、反向关联、默认视图和内部关系表须单独记录，不等于擅自扩展业务实体；不得用“恰好14个物理列”验收。

## 5. 基线可比性

17分44秒的原始记录保持不变。Agent试验应披露项目→需求命名变化、已处理→已修复别名规范化，以及补充排序规则；先做同范围的质量对照。存在实质范围差异或基线缺项时，暂不发布精确效率提升百分比，不强迫重做原始基线。

## 6. 下一步

核验当前NocoDB可用能力，形成最小工具目录和核心契约；将本逻辑定义映射到真实接口。所需产品判断已经足够启动此项工作，无需继续补充公司历史。
