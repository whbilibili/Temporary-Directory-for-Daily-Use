# T1 工具调用正确率 · 2026-12-06-abs014-verify2

- 生成时间：2026/12/6 18:37:09
- 裁判模型：deepseek-v4-pro（thinking=disabled），1 次调用、628 token，不计入 C1

- 已判定 27/27，PASS 25，FAIL 2，复核 0
- 通过率：92.6%

## 逐用例

| 用例 | 调用 | PASS | FAIL | 复核 | 通过率 |
| --- | --- | --- | --- | --- | --- |
| TC-S4-BUILD | 27 | 25 | 2 | 0 | 92.6% |

## 失败明细

- TC-S4-BUILD 790a405a-5b40-4bd7-8aac-1ca26e87db8b/call_00_YkxCiiDW8DoAoeMk2JnG8359 updateField：PARAMETER
- TC-S4-BUILD 790a405a-5b40-4bd7-8aac-1ca26e87db8b/call_00_Ak0I4ObGGcFmndiIJnOV0699 queryRecords：PARAMETER

