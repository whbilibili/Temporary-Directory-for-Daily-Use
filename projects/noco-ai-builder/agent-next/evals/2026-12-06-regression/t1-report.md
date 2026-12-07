# T1 工具调用正确率 · 2026-12-06-regression

- 生成时间：2026/12/6 18:38:10
- 裁判模型：deepseek-v4-pro（thinking=disabled），1 次调用、1074 token，不计入 C1

- 已判定 45/45，PASS 41，FAIL 4，复核 0
- 通过率：91.1%

## 逐用例

| 用例 | 调用 | PASS | FAIL | 复核 | 通过率 |
| --- | --- | --- | --- | --- | --- |
| TC-S1-NOTOOL | 0 | 0 | 0 | 0 | 无数据% |
| TC-S2-PLAN | 7 | 7 | 0 | 0 | 100.0% |
| TC-S3-READ | 2 | 2 | 0 | 0 | 100.0% |
| TC-S4-BUILD | 36 | 32 | 4 | 0 | 88.9% |

## 失败明细

- TC-S4-BUILD c7d0a53e-243c-4d63-a2ee-fdefe428eb37/call_00_cVLCiLhVzCzLlGMYc6G17234 createRecords：PARAMETER
- TC-S4-BUILD c7d0a53e-243c-4d63-a2ee-fdefe428eb37/call_00_UI91pttXvo7bEIYndAbn2135 createRecords：PARAMETER
- TC-S4-BUILD c7d0a53e-243c-4d63-a2ee-fdefe428eb37/call_00_VS4oRhXcp5rNf2OwnxEZ4553 queryRecords：PARAMETER
- TC-S4-BUILD c7d0a53e-243c-4d63-a2ee-fdefe428eb37/call_01_HNSv5pmWgOFjQMJPEOdZ2715 updateField：PARAMETER

