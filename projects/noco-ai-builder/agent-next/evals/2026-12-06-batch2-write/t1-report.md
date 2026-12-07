# T1 工具调用正确率 · 2026-12-06-batch2-write

- 生成时间：2026/12/6 20:08:01
- 裁判模型：deepseek-v4-pro（thinking=disabled），4 次调用、2710 token，不计入 C1

- 已判定 340/340，PASS 335，FAIL 5，复核 0
- 通过率：98.5%

## 逐用例

| 用例 | 调用 | PASS | FAIL | 复核 | 通过率 |
| --- | --- | --- | --- | --- | --- |
| B4 | 30 | 30 | 0 | 0 | 100.0% |
| C1 | 1 | 1 | 0 | 0 | 100.0% |
| C2 | 20 | 20 | 0 | 0 | 100.0% |
| C3 | 12 | 12 | 0 | 0 | 100.0% |
| C4 | 12 | 12 | 0 | 0 | 100.0% |
| C5 | 14 | 14 | 0 | 0 | 100.0% |
| D10 | 14 | 14 | 0 | 0 | 100.0% |
| D2 | 31 | 30 | 1 | 0 | 96.8% |
| D3 | 15 | 15 | 0 | 0 | 100.0% |
| D7 | 38 | 38 | 0 | 0 | 100.0% |
| E1 | 15 | 14 | 1 | 0 | 93.3% |
| E2 | 11 | 11 | 0 | 0 | 100.0% |
| E3 | 23 | 22 | 1 | 0 | 95.7% |
| E5 | 12 | 12 | 0 | 0 | 100.0% |
| E6 | 79 | 78 | 1 | 0 | 98.7% |
| E8 | 13 | 12 | 1 | 0 | 92.3% |

## 失败明细

- D2 6af31446-a854-45c5-8442-df7b7d68c931/call_00_ffzSQhYRLhowOdi7SVgG0933 linkRecords：PARAMETER
- E1 be99876d-d650-434d-8edc-77d409fbe6ed/call_00_9NpqWMuqxvLwE3Prh1894635 listTools：NECESSITY
- E3 69ba3cbe-bcbd-4f89-83b6-babd21000cbd/call_00_NHXMXJnXr65nvreWRgyC7403 aggregate：PARAMETER
- E6 8daf2bf3-9006-4739-8e61-2208afaf11eb/call_00_3KwjtZX5J5M5cIyVKXNj1077 createDashboard：NECESSITY
- E8 799b2014-0be6-49ba-9f32-fef4e3b7f3c9/call_00_jd3RKUBq6h4iFdOPlDGg9253 createTable：PARAMETER

