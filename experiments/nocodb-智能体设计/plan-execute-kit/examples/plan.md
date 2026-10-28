# 为缺陷表增加修复说明

计划：plan\-demo / 第 1 版

内容摘要：`sha256:ddac91b118281c3677c0ef09ed03e780b2c2066a13992321b8835a95d6b624f4`

## 目标

支持记录缺陷修复过程

## 操作范围

- 环境：demo\-environment
- 目标：defects\-table
- 仅新增一个名为修复说明的可空长文本字段

## 保留要求

- 现有字段及其属性
- 现有记录及其关联

## 假设

- 修复说明允许为空

## 待解决问题

无

## 本版变化

无

## 执行步骤

### s1：新增修复说明字段

在缺陷表添加修复说明，已存在时核对规格，不覆盖

- 依赖：无
- 输入：defects\-table
- 目标：defects\-table
- 操作类别：create
- 确认要求建议：需确认计划

预期改动（完整规格）：

    {
      "schema_ref": "example-field-change/1.0",
      "data": {
        "target_ref": "defects-table",
        "field": {
          "name": "修复说明",
          "type": "long-text",
          "required": false
        },
        "on_existing": "verify-or-stop"
      }
    }

前置条件：

- 目标环境及表 ID 已核实
- 当前结构与已确认改动兼容

保留要求：

- 现有字段和记录

产出：

- repair\-field：新增或已核实符合规格的修复说明字段

验收：

- c1：字段名称为修复说明，类型为长文本且允许为空；检查方法：读取字段元数据并对照规格

## 整体验收

- final1：仅新增预期字段，现有结构、记录和关联未被修改；检查方法：前后结构对照、操作日志及记录未变更证据

## 上下文依据

- demo\-environment：虚构测试环境，不连接真实实例；来源：fixture://environment；版本：1；摘要：未固定，执行前核实
- defects\-table：缺陷表，虚构 ID table\-demo；来源：fixture://tables/table\-demo；版本：1；摘要：未固定，执行前核实
- field\-snapshot：创建前结构快照，不含修复说明字段；来源：fixture://snapshots/before\.json；版本：1；摘要：sha256:44b7bc9c46c8aa00ef498bc60b73f211025fd14cd3588ead430dc0e08a6a9dba

确认与执行状态由框架单独记录；本页为计划内容，不表示已经授权或执行。
