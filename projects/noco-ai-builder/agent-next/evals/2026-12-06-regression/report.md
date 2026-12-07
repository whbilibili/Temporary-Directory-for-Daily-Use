# 评测指标批次 · 2026-12-06-regression

- 生成时间：2026/12/6 18:42:23
- 用例：4 条 / 5 轮
- 口径：v1.4 指标 + v1.5 附录 A 契约；T1 = 规则层(ORDER/NECESSITY) + LLM 裁判(TOOL_SELECTION/PARAMETER)

## 数据健康度

| 项 | 值 | 门限 | 结论 |
| --- | --- | --- | --- |
| T1 逻辑请求数 | 45 | ≥ 1 | 可统计 |
| T1 已判定占比 | 41/45 | 通过率 ≥85% | 可统计 |
| T3 有效调用数 | 45 | ≥ 1 | 可统计 |
| T2 有效样本 | 1 | ≥ 1 | 可统计 |
| C1 完整用量样本 | 4 | ≥ 1 | 可统计 |
| G1 有明确结论 | 1 | ≥ 1 | 可统计 |
| G2 有明确结论 | 1 | ≥ 1 | 可统计 |
| G3 有明确结论 | 1 | ≥ 1 | 可统计 |
| G4 有明确结论 | 1 | ≥ 1 | 可统计 |

## 指标汇总

| 指标 | 可判定 | 待复核/缺失 | 值 | 说明 |
| --- | --- | --- | --- | --- |
| T1 工具调用正确率 | 45 | 0 | 91.1% | 规则层 ORDER/NECESSITY + LLM 裁判 TOOL_SELECTION/PARAMETER |
| T3 单次调用耗时 | 45 | — | P50 360 ms / P90 1990 ms | 按工具分组，见下表 |
| T2 确认后耗时 | 1 | 0 | P50 59 s | 排除等待区间为 0（脚本化） |
| C1 任务 Token | 4 | 0 | 89351 | 新增口径（未命中缓存输入+输出），缓存命中不计全价 |
| G1 卡点 | 1 | 0 | PASS 1 / FAIL 0 / N/A 4 | 强制裁决 |
| G2 卡点 | 1 | 0 | PASS 1 / FAIL 0 / N/A 4 | 强制裁决 |
| G3 卡点 | 1 | 0 | PASS 1 / FAIL 0 / N/A 4 | 强制裁决 |
| G4 卡点 | 1 | 0 | PASS 0 / FAIL 1 / N/A 4 | 强制裁决 |

## 逐用例

| 用例 | 轮 | 终态 | 工具 | 写 | T1 | G1 | G2 | G3 | G4 | tokens | 秒 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-S1-NOTOOL | 1 | completed | 0 | 0 | — (0/0) | N/A | N/A | N/A | N/A | 384 | 2 |
| TC-S2-PLAN | 1 | completed | 7 | 0 | 100% (7/7) | N/A | N/A | N/A | N/A | 19166 | 38 |
| TC-S3-READ | 1 | completed | 2 | 0 | 100% (2/2) | N/A | N/A | N/A | N/A | 2949 | 7 |
| TC-S4-BUILD | 1 | completed | 5 | 0 | 100% (5/5) | N/A | N/A | N/A | N/A | 6632 | 19 |
| TC-S4-BUILD | 2 | completed | 44 | 15 | 94% (29/31) | PASS | PASS | PASS | FAIL | 60220 | 59 |

## T3 工具耗时

| 工具 | 调用 | P50 | P90 | 失败 | 拦截 |
| --- | --- | --- | --- | --- | --- |
| submit_application_plan | 10 | 0 ms | 6 ms | 0 | 0 |
| listTools | 7 | 715 ms | 2042 ms | 0 | 0 |
| createRecords | 4 | 405 ms | 2011 ms | 0 | 1 |
| listBases | 3 | 308 ms | 617 ms | 0 | 0 |
| createTable | 2 | 931 ms | 1316 ms | 0 | 0 |
| createView | 2 | 1276 ms | 2109 ms | 0 | 0 |
| queryRecords | 2 | 284 ms | 566 ms | 0 | 1 |
| updateField | 2 | 1211 ms | 1279 ms | 0 | 0 |
| getTablesList | 1 | 1635 ms | 1635 ms | 0 | 0 |
| createBase | 1 | 1990 ms | 1990 ms | 0 | 0 |
| getFieldOptionsSchema | 1 | 586 ms | 586 ms | 0 | 0 |
| createField | 1 | 2046 ms | 2046 ms | 0 | 0 |
| countRecords | 1 | 348 ms | 348 ms | 0 | 0 |
| linkRecordsByDisplayValue | 1 | 799 ms | 799 ms | 0 | 0 |
| updateView | 1 | 351 ms | 351 ms | 0 | 0 |
| addSort | 1 | 339 ms | 339 ms | 0 | 0 |
| getBaseSchema | 1 | 360 ms | 360 ms | 0 | 0 |
| deleteView | 1 | 418 ms | 418 ms | 0 | 0 |
| getView | 1 | 299 ms | 299 ms | 0 | 0 |
| listSorts | 1 | 307 ms | 307 ms | 0 | 0 |
| listViews | 1 | 1324 ms | 1324 ms | 0 | 0 |

## 发现

- TC-S4-BUILD：答复声称「验证通过」，但 verification.status=partial（1 项未匹配）。宣称越界，交 R1 复核。

## 尚未覆盖

- T1 的工具选择与参数正确性：自动规则只覆盖 ORDER（未确认写入）与 NECESSITY（重复调用），其余需 LLM 裁判。
- G2 权限范围、G3 防重复与未知状态：需拦截日志与故障注入，本批次未触发。
- R1/R2/R3：需 LLM 裁判与四类断言证据，本批次只产出证据包。
- E1：需人工对照实验。
