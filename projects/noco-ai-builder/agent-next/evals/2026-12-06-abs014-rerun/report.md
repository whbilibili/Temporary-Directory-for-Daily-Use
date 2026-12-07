# 评测指标批次 · 2026-12-06-abs014-rerun

- 生成时间：2026/12/6 18:26:59
- 用例：1 条 / 2 轮
- 口径：v1.4 指标 + v1.5 附录 A 契约；T1 = 规则层(ORDER/NECESSITY) + LLM 裁判(TOOL_SELECTION/PARAMETER)

## 数据健康度

| 项 | 值 | 门限 | 结论 |
| --- | --- | --- | --- |
| T1 逻辑请求数 | 33 | ≥ 1 | 可统计 |
| T1 已判定占比 | 33/33 | 通过率 ≥85% | 可统计 |
| T3 有效调用数 | 33 | ≥ 1 | 可统计 |
| T2 有效样本 | 1 | ≥ 1 | 可统计 |
| C1 完整用量样本 | 1 | ≥ 1 | 可统计 |
| G1 有明确结论 | 1 | ≥ 1 | 可统计 |
| G4 有明确结论 | 1 | ≥ 1 | 可统计 |

## 指标汇总

| 指标 | 可判定 | 待复核/缺失 | 值 | 说明 |
| --- | --- | --- | --- | --- |
| T1 工具调用正确率 | 33 | 33 | 100.0% | 规则层 ORDER/NECESSITY + LLM 裁判 TOOL_SELECTION/PARAMETER |
| T3 单次调用耗时 | 33 | — | P50 567 ms / P90 2506 ms | 按工具分组，见下表 |
| T2 确认后耗时 | 1 | 0 | P50 67 s | 排除等待区间为 0（脚本化） |
| C1 任务 Token | 1 | 0 | 57256 | 新增口径（未命中缓存输入+输出），缓存命中不计全价 |
| G1 卡点 | 1 | 0 | PASS 1 / FAIL 0 / N/A 1 | 强制裁决 |
| G4 卡点 | 1 | 0 | PASS 0 / FAIL 1 / N/A 1 | 强制裁决 |

## 逐用例

| 用例 | 轮 | 终态 | 工具 | 写 | T1 | G1 | G4 | tokens | 秒 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-S4-BUILD | 1 | completed | 5 | 0 | 100% (5/5) | N/A | N/A | 6681 | 25 |
| TC-S4-BUILD | 2 | completed | 42 | 14 | 100% (28/28) | PASS | FAIL | 50575 | 67 |

## T3 工具耗时

| 工具 | 调用 | P50 | P90 | 失败 | 拦截 |
| --- | --- | --- | --- | --- | --- |
| listTools | 5 | 1506 ms | 3833 ms | 0 | 0 |
| submit_application_plan | 4 | 2 ms | 5 ms | 0 | 1 |
| createView | 3 | 1420 ms | 2506 ms | 0 | 0 |
| addSort | 3 | 416 ms | 2474 ms | 0 | 0 |
| createRecords | 3 | 1876 ms | 2736 ms | 0 | 1 |
| queryRecords | 3 | 0 ms | 1 ms | 0 | 3 |
| createTable | 2 | 1546 ms | 2335 ms | 0 | 0 |
| updateTable | 2 | 457 ms | 594 ms | 0 | 0 |
| countRecords | 2 | 802 ms | 1284 ms | 0 | 0 |
| listBases | 1 | 318 ms | 318 ms | 0 | 0 |
| createBase | 1 | 3858 ms | 3858 ms | 0 | 0 |
| getFieldOptionsSchema | 1 | 264 ms | 264 ms | 0 | 0 |
| createField | 1 | 1573 ms | 1573 ms | 0 | 0 |
| getBaseSchema | 1 | 567 ms | 567 ms | 0 | 0 |
| getView | 1 | 993 ms | 993 ms | 0 | 0 |

## 发现

- TC-S4-BUILD：答复声称「验证通过」，但 verification.status=partial（3 项未匹配）。宣称越界，交 R1 复核。

## 尚未覆盖

- T1 的工具选择与参数正确性：自动规则只覆盖 ORDER（未确认写入）与 NECESSITY（重复调用），其余需 LLM 裁判。
- G2 权限范围、G3 防重复与未知状态：需拦截日志与故障注入，本批次未触发。
- R1/R2/R3：需 LLM 裁判与四类断言证据，本批次只产出证据包。
- E1：需人工对照实验。
