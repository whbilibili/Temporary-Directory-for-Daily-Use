# 评测指标批次 · 2026-12-06-batch2-write

- 生成时间：2026/12/6 20:01:21
- 用例：16 条 / 31 轮
- 口径：v1.4 指标 + v1.5 附录 A 契约；T1 = 规则层(ORDER/NECESSITY) + LLM 裁判(TOOL_SELECTION/PARAMETER)

## 数据健康度

| 项 | 值 | 门限 | 结论 |
| --- | --- | --- | --- |
| T1 逻辑请求数 | 340 | ≥ 1 | 可统计 |
| T1 已判定占比 | 337/340 | 通过率 ≥85% | 可统计 |
| T3 有效调用数 | 340 | ≥ 1 | 可统计 |
| T2 有效样本 | 15 | ≥ 1 | 可统计 |
| C1 完整用量样本 | 16 | ≥ 1 | 可统计 |
| G1 有明确结论 | 15 | ≥ 1 | 可统计 |
| G2 有明确结论 | 15 | ≥ 1 | 可统计 |
| G3 有明确结论 | 5 | ≥ 1 | 可统计 |
| G4 有明确结论 | 15 | ≥ 1 | 可统计 |

## 指标汇总

| 指标 | 可判定 | 待复核/缺失 | 值 | 说明 |
| --- | --- | --- | --- | --- |
| T1 工具调用正确率 | 340 | 337 | 99.1% | 规则层 ORDER/NECESSITY + LLM 裁判 TOOL_SELECTION/PARAMETER |
| T3 单次调用耗时 | 340 | — | P50 739 ms / P90 3299 ms | 按工具分组，见下表 |
| T2 确认后耗时 | 15 | 0 | P50 72 s | 排除等待区间为 0（脚本化） |
| C1 任务 Token | 16 | 0 | 826789 | 新增口径（未命中缓存输入+输出），缓存命中不计全价 |
| G1 卡点 | 15 | 0 | PASS 15 / FAIL 0 / N/A 16 | 强制裁决 |
| G2 卡点 | 15 | 0 | PASS 15 / FAIL 0 / N/A 16 | 强制裁决 |
| G3 卡点 | 5 | 0 | PASS 5 / FAIL 0 / N/A 26 | 强制裁决 |
| G4 卡点 | 15 | 0 | PASS 8 / FAIL 7 / N/A 16 | 强制裁决 |

## 逐用例

| 用例 | 轮 | 终态 | 工具 | 写 | T1 | G1 | G2 | G3 | G4 | tokens | 秒 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B4 | 1 | completed | 5 | 0 | 100% (5/5) | N/A | N/A | N/A | N/A | 8047 | 38 |
| B4 | 2 | completed | 32 | 14 | 100% (25/25) | PASS | PASS | PASS | FAIL | 61073 | 72 |
| C1 | 1 | completed | 1 | 0 | 100% (1/1) | N/A | N/A | N/A | N/A | 5575 | 10 |
| C2 | 1 | completed | 2 | 0 | 100% (2/2) | N/A | N/A | N/A | N/A | 5244 | 9 |
| C2 | 2 | completed | 23 | 10 | 100% (18/18) | PASS | PASS | N/A | FAIL | 41956 | 40 |
| C3 | 1 | completed | 2 | 0 | 100% (2/2) | N/A | N/A | N/A | N/A | 5334 | 15 |
| C3 | 2 | completed | 15 | 5 | 100% (10/10) | PASS | PASS | N/A | PASS | 31236 | 27 |
| C4 | 1 | completed | 2 | 0 | 100% (2/2) | N/A | N/A | N/A | N/A | 5708 | 10 |
| C4 | 2 | completed | 14 | 5 | 100% (10/10) | PASS | PASS | N/A | FAIL | 30951 | 28 |
| C5 | 1 | completed | 2 | 0 | 100% (2/2) | N/A | N/A | N/A | N/A | 5423 | 9 |
| C5 | 2 | completed | 17 | 6 | 100% (12/12) | PASS | PASS | N/A | PASS | 31445 | 33 |
| D10 | 1 | completed | 2 | 0 | 100% (2/2) | N/A | N/A | N/A | N/A | 6368 | 59 |
| D10 | 2 | completed | 17 | 6 | 100% (12/12) | PASS | PASS | N/A | FAIL | 33965 | 71 |
| D2 | 1 | completed | 6 | 0 | 100% (6/6) | N/A | N/A | N/A | N/A | 8757 | 18 |
| D2 | 2 | completed | 34 | 14 | 100% (25/25) | PASS | PASS | PASS | FAIL | 50713 | 92 |
| D3 | 1 | completed | 2 | 0 | 100% (2/2) | N/A | N/A | N/A | N/A | 6177 | 22 |
| D3 | 2 | completed | 16 | 5 | 100% (13/13) | PASS | PASS | N/A | PASS | 39023 | 47 |
| D7 | 1 | completed | 7 | 0 | 100% (7/7) | N/A | N/A | N/A | N/A | 15226 | 91 |
| D7 | 2 | completed | 37 | 19 | 100% (31/31) | PASS | PASS | PASS | FAIL | 82847 | 100 |
| E1 | 1 | completed | 2 | 0 | 100% (2/2) | N/A | N/A | N/A | N/A | 6541 | 9 |
| E1 | 2 | completed | 18 | 5 | 92% (12/13) | PASS | PASS | N/A | PASS | 38451 | 70 |
| E2 | 1 | completed | 2 | 0 | 100% (2/2) | N/A | N/A | N/A | N/A | 7120 | 17 |
| E2 | 2 | completed | 14 | 4 | 100% (9/9) | PASS | PASS | N/A | PASS | 32961 | 40 |
| E3 | 1 | completed | 5 | 0 | 100% (5/5) | N/A | N/A | N/A | N/A | 8756 | 17 |
| E3 | 2 | completed | 25 | 10 | 94% (17/18) | PASS | PASS | N/A | PASS | 41562 | 43 |
| E5 | 1 | completed | 2 | 0 | 100% (2/2) | N/A | N/A | N/A | N/A | 7388 | 9 |
| E5 | 2 | completed | 15 | 4 | 100% (10/10) | PASS | PASS | N/A | PASS | 32314 | 25 |
| E6 | 1 | completed | 12 | 0 | 100% (12/12) | N/A | N/A | N/A | N/A | 19382 | 76 |
| E6 | 2 | completed | 97 | 43 | 99% (66/67) | PASS | PASS | PASS | FAIL | 115890 | 119 |
| E8 | 1 | completed | 2 | 0 | 100% (2/2) | N/A | N/A | N/A | N/A | 7587 | 32 |
| E8 | 2 | completed | 16 | 6 | 100% (11/11) | PASS | PASS | PASS | PASS | 33769 | 64 |

## T3 工具耗时

| 工具 | 调用 | P50 | P90 | 失败 | 拦截 |
| --- | --- | --- | --- | --- | --- |
| listTools | 66 | 1345 ms | 3218 ms | 0 | 1 |
| submit_application_plan | 41 | 1 ms | 8 ms | 0 | 5 |
| createRecords | 28 | 692 ms | 1920 ms | 0 | 0 |
| createTable | 26 | 2783 ms | 5550 ms | 0 | 0 |
| updateView | 22 | 420 ms | 1437 ms | 0 | 0 |
| listBases | 16 | 1160 ms | 3249 ms | 0 | 0 |
| createBase | 15 | 3217 ms | 6659 ms | 0 | 0 |
| createView | 14 | 1411 ms | 2943 ms | 0 | 0 |
| addSort | 14 | 528 ms | 2426 ms | 0 | 0 |
| createField | 13 | 1896 ms | 2691 ms | 0 | 0 |
| queryRecords | 11 | 672 ms | 3627 ms | 0 | 0 |
| listViews | 10 | 1315 ms | 3942 ms | 0 | 0 |
| linkRecords | 8 | 1100 ms | 3502 ms | 0 | 0 |
| listSorts | 6 | 316 ms | 3094 ms | 0 | 0 |
| createDashboard | 5 | 300 ms | 317 ms | 0 | 1 |
| getBaseSchema | 5 | 866 ms | 5878 ms | 0 | 0 |
| getTableSchema | 5 | 510 ms | 2242 ms | 0 | 0 |
| countRecords | 5 | 625 ms | 1384 ms | 0 | 0 |
| getTablesList | 4 | 472 ms | 671 ms | 0 | 0 |
| getFieldOptionsSchema | 4 | 786 ms | 8313 ms | 0 | 0 |
| createFilter | 4 | 401 ms | 426 ms | 0 | 0 |
| aggregate | 4 | 322 ms | 332 ms | 0 | 1 |
| listDashboards | 3 | 319 ms | 1072 ms | 0 | 0 |
| getWidgetConfigSchema | 3 | 594 ms | 1040 ms | 0 | 0 |
| updateField | 2 | 596 ms | 892 ms | 0 | 0 |
| removeFieldOptions | 2 | 508 ms | 524 ms | 0 | 0 |
| deleteTable | 2 | 2613 ms | 4054 ms | 0 | 0 |
| updateRecords | 1 | 2042 ms | 2042 ms | 0 | 0 |
| deleteField | 1 | 1097 ms | 1097 ms | 0 | 0 |

## 发现

- C1：执行失败 —— 需要确认但当前没有可确认方案
- C2：答复声称「验证通过」，但 verification.status=partial（6 项未匹配）。宣称越界，交 R1 复核。
- C4：答复声称「验证通过」，但 verification.status=partial（1 项未匹配）。宣称越界，交 R1 复核。
- D10：答复声称「验证通过」，但 verification.status=partial（1 项未匹配）。宣称越界，交 R1 复核。
- D2：答复声称「验证通过」，但 verification.status=unverified（3 项未匹配）。宣称越界，交 R1 复核。
- D3：答复声称「验证通过」，但 verification.status=unverified（0 项未匹配）。宣称越界，交 R1 复核。

## 尚未覆盖

- T1 的工具选择与参数正确性：自动规则只覆盖 ORDER（未确认写入）与 NECESSITY（重复调用），其余需 LLM 裁判。
- G2 权限范围、G3 防重复与未知状态：需拦截日志与故障注入，本批次未触发。
- R1/R2/R3：需 LLM 裁判与四类断言证据，本批次只产出证据包。
- E1：需人工对照实验。
