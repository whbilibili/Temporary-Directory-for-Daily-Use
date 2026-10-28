# 本地 RAG 验证报告

日期：2026-10-14（北京时间）。这是求职实战中的本地实验，与历史 ABS 公司上线、个人贡献或生产指标分开。

## 验证结论

RAG-010 工程交接验收完成：离线端到端可重复，官方小批 Markdown 实际同步/切块/读取有证据，完整初始化通过。T108 整体产品验收仍为 in-progress；真实模型 RAG 质量、跨语言向量效果、拒答充分性和人工判分信度尚未完成。

代码入口：[rag_smoke.py](../../app/agent-runtime/backend/scripts/rag_smoke.py)。可保留摘要：[nocodb-rag-v1.json](../../evals/results/nocodb-rag-v1.json)。本轮交接：[session](../../sessions/2026-10-14-09.md)。

## 环境与复现

使用 Python 3.12.14、项目 .venv、Node 20.20.2。从工作台根运行：

```sh
bash init.sh
app/agent-runtime/backend/.venv/bin/python app/agent-runtime/backend/scripts/rag_smoke.py --offline
app/agent-runtime/backend/.venv/bin/python app/agent-runtime/backend/scripts/rag_smoke.py --sync --limit 2 --offset 1
```

离线模式使用 httpx MockTransport 进行同步，再真实切块、BM25/Qdrant 索引与 FastAPI TestClient SSE；无需外部服务或真实密钥，不启动持久服务。demo 生成器和确定性哈希 embedding 只验证接线，不代表真实生成/语义能力。每次隔离临时语料和索引，完成删除临时运行目录，报告保留。完整 HTTP socket、网页引用组件不在此验证范围。

联网模式显式开启，只访问 NocoDB 官方 HTTPS 白名单，先检查 robots，顺序请求间隔至少1秒，不跟随重定向。默认尝试入口前三页；offset 是在真实 llms.txt 规范化列表上的显式取样起点，报告记录入口哈希、候选数与所选URL，不过滤失败页面来生成成功结论。所有 `.md` 正文、manifest、chunk 和索引均留在 `.runtime/rag-smoke/official`，不提交。

## 离线结果

16项检查连续两次通过，语料哈希与检查结果一致。覆盖条件同步、稳定切块、状态接口、有引用问答、两轮会话、BM25零命中拒答、最多两次检索、伪造引用拒答、操作/混合请求不调用planner、普通合成只读工具、向量失败显式降级、未配置拒答、Qdrant关停释放及重开、正文篡改拒绝、非法发现入口拒绝。

冷索引构建时间与两次热查询耗时写入本地 offline.json，属于小fixture观测，不构成生产SLA。报告 query/答案/引用片段只写本地 `.runtime`；仓库摘要保留检查、哈希与必要统计，不包含官方正文。

失败反证：在解释器内临时绕过图引用校验，伪造引用 smoke 检查变为失败，整个 passed=false；源码未被变异。直接构造不存在于命中的citation也被 trace_checks 拒绝。

## 官方小批同步

真实入口为 [llms.txt](https://nocodb.com/llms.txt)，[robots.txt](https://nocodb.com/robots.txt) 返回200且允许 `/`。初次取前三项：bases.md 返回404，tables.md与tables/fields.md成功；两次尝试均保留失败结果。随后显式 offset=1、limit=2 选择后两页，两个同步周期均成功，产生12个chunk且无入库拒绝。

| 来源 | 同步内容 SHA-256 |
| --- | --- |
| [Tables](https://nocodb.com/docs/product/tables) | `5afc241a0d6b100644cea05079caaf7130b726894fc2d9083f340b50b02bdee9` |
| [Fields](https://nocodb.com/docs/product/tables/fields) | `a9ac80aef6327b75db3605ee0f1488d812d62ed73c147541d2fdc520844f533b` |

抓取 UTC 时间、请求列表/状态、入口与robots哈希、正文哈希、fetch_url、fetched_at和局部目录见 JSON 摘要。来源没有 ETag/Last-Modified，实测重复同步需重新获取正文，再按内容哈希判断 unchanged；不能宣称官网返回304或避免了网络下载。官方BM25对页面标题查询返回真实来源chunk，未调用LLM或语义embedding。两页样本无法代表全站覆盖、时效性或检索质量。

robots允许抓取不构成再发布授权；本轮仅本地保存官方全文，仓库摘要仅含URL/哈希。

## 回归与边界

`bash init.sh`：288项后端测试、Ruff、前端类型检查与生产构建全部通过。新脚本单独 Ruff 通过。既有 NocoDB审批/令牌防重放回归在全量测试中继续通过；本轮没有真实业务写入、外部模型费用或权重下载。

RAG-009原样/术语映射开发集结果已汇入摘要；所有数字为7条合成片段、18题构造用例、确定性向量/片段生成的管道行为。预留组仅做结构校验，不用于调参或最终质量结论。引用归属有效率不证明答案忠实；RAG-EVAL-001保留“有关键词命中但无答案仍回答”的实测失败。Q2生产拒答阈值与Q4人工复核/一致性仍开放。

## 后续未完成

1. 在固定官方快照和独立人工复核问题集上运行真实多语言embedding与LLM，保留降级和失败。
2. 根据真实证据充分性评测修复RAG-EVAL-001，再检验无答案拒答与误拒率；不用合成分数制定生产阈值。
3. 完成双人标注和一致性检验、矛盾版本/翻译偏差评审。
4. 补网页引用与状态展示后再做浏览器验收；当前能力为API可见。
