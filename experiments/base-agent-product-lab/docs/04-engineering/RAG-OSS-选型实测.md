# RAG 开源方案选型实测

日期：2026-10-13
目的：判断是否有可直接挂载到 LangGraph 的开源 RAG 方案，避免重复造轮子
方法：**不采信文档与博客，本机逐一实测安装与运行**

---

## 0. 结论先行

**应该用开源，但只用「组件级」，不用「平台级」。**

| 层次 | 决定 | 理由 |
| --- | --- | --- |
| **组件级**（BM25、向量库、embedding） | **用开源**，实测哪个能装就用哪个 | 这些是基础设施，无产品差异空间 |
| **平台级**（Dify / RAGFlow / FastGPT / MaxKB） | **不用** | 它们是「自己的世界观」，接进 LangGraph 反而要对抗其内置编排 |
| **切分、编排、拒答、反馈** | **自研** | 这正是本项目要验证的部分，用现成的就没法做对照实验 |

**核心理由**：本项目的价值在 §4 的对照实验与 §7 的矛盾治理、§8.1 的反馈分类——
这些没有任何开源方案能给你，因为它们要按你的评测集跑出数据才有意义。
用现成平台，PRD 里那套产品决策就全部落空。

---

## 1. 实测结果总表

| 方案 | 版本 | 可安装 | 可用性 | 中文支持 | 结论 |
| --- | --- | --- | --- | --- | --- |
| **rank-bm25** | 0.2.2 | ✅ | ✅ 已跑通 | 字符 bigram 完全可用 | **采用** |
| **tantivy**（Rust BM25） | 0.26.2 | ✅ | ⚠️ 部分 | **默认分词器中文命中 0** | 备选，成本高 |
| **jieba**（中文分词） | 0.42.1 | ❌ | — | — | **本机不可用** |
| langchain-text-splitters | 1.1.3 | ❌ 未测完 | — | — | 不必要 |
| bm25s | 0.3.13 | 未测 | — | — | 无必要 |
| sqlite-fts5 | — | ❌ PyPI 404 | — | — | 不存在 |
| Dify / RAGFlow / FastGPT / MaxKB | — | 未装 | — | — | **平台级，不采纳** |

---

## 2. 关键实测细节

### 2.1 rank-bm25 + 字符 bigram：**已跑通**（采用）

**验证数据**（4 条中文 chunk，查询「怎么设置外键和关联关系」）：

```
1.610  关联字段用于在两张表之间建立关系，创建时选择目标表即可完…
0.000  网格视图是 NocoDB 默认的表格视图，支持排序、筛选与分组…
0.000  工作流可以配置触发器，当记录满足条件时自动执行脚本…
0.000  单选字段提供固定选项，配置后单元格只能从预设值中选择…
```

命中正确 chunk，分数 1.610 vs 其余 0.000，**无需 jieba**。

```python
from rank_bm25 import BM25Okapi
def char_bigram(s):
    s = "".join(s.split())
    return [s[i:i+2] for i in range(len(s)-1)] or [s]
bm25 = BM25Okapi([char_bigram(c) for c in chunks])
scores = bm25.get_scores(char_bigram(query))
```

**已加入项目依赖**：`rank-bm25>=0.2.2`（拉入 numpy 2.5.4）。

### 2.2 jieba：**本机装不上**（关键约束）

- PyPI 上 jieba 0.42.1 **只有 sdist，无 wheel**
- 必须本地构建，构建过程被本机 safe-delete shim 拦截
- 报错：`SAFE_DELETE_BULK_CONFIRM_REQUIRED`（构建时清理临时目录被拒）
- 安装耗时 4 分 44 秒后失败

**这恰好验证了 PRD §4.2 的选型判断**：外部实测显示中文小语料上字符 bigram
优于 jieba（Hit@1 15/18 vs 14/18）。本机既然装不上 jieba，bigram 就不只是
「更优选项」，而是**唯一可行选项**——两条独立证据指向同一结论。

### 2.3 tantivy：装得上，但中文要额外工作

- 有 cp312 macOS arm64 **预编译 wheel**（7.8MB），安装约 1 分 38 秒
- 性能极快：**200 次查询 1.0ms**
- **但默认分词器对中文命中 0 条**
- 注册中文 tokenizer 需 `TextAnalyzer` 正确构造，而 **tantivy 0.26.2 的 Python API
  与网络示例差异较大**（实测连试 6 处 API 均报错：`Schema.builder` 不存在、
  `IndexWriter` 不可直接实例化、`QueryParser` 不存在、`parse_query` 签名不同、
  `TextAnalyzer.simple` 不存在、`SearchResult` 不可迭代）

**结论**：性能优秀但接入成本不确定。当前小语料规模下 rank-bm25 已够用，
**暂不引入 tantivy**；若未来语料规模上万再评估。

### 2.4 切分：**自研，不引入 langchain-text-splitters**

实测自实现按标题层级切分（40 行代码）：

```
[ 39] 字段类型 > 关联字段 ⏎ 关联字段用于在两张表之间建立关系。⏎ 创建时选择目标表。
[ 28] 字段类型 > 关联字段 > 校验规则 ⏎ 目标表必须已存在。
[ 19] 字段类型 > 单选字段 ⏎ 提供固定选项。
[ 17] 视图 > 网格视图 ⏎ 默认表格视图。
```

**块首自动拼入标题路径**——这正是外部实测中 Hit@1 提升最大的手段。
`RecursiveCharacterTextSplitter` 只按字符长度切，拿不到标题层级，
反而要我写适配层。**自研更短且直接命中 PRD §9.4 的 P0 优化项。**

### 2.5 平台级方案为何不采纳

Dify / RAGFlow / FastGPT / MaxKB 是**平台**，不是库：

| 平台 | 定位 | 不采纳原因 |
| --- | --- | --- |
| Dify | LLM 应用开发平台 | 自带可视化 Workflow 编排，与 LangGraph 的编排职责**冲突** |
| RAGFlow | 深度文档解析引擎 | 强项是 PDF/扫描件解析（需 ES + MySQL + MinIO，16G 内存），本项目语料是干净 Markdown/文本，**杀鸡用牛刀** |
| FastGPT | 轻量知识库问答 | 同样自带编排；且它是「产品」不是「组件」，无法嵌入 LangGraph |
| MaxKB | 企业级智能体平台 | Vue + Django 全栈，无法作为库嵌入 |

**它们解决的问题与我们不同**：它们解决「不写代码也能搭知识库」，
我们的问题是「在 LangGraph 里精确控制检索行为以做对照实验」。

---

## 3. 最终技术栈

```
LangGraph（已有）
  ├─ 检索节点：rank-bm25 0.2.2 + 字符 bigram     ← 开源，实测通过
  ├─ 向量节点：待定（embedding 来源未定，见 PRD R-1）  ← 唯一未决
  ├─ 切分：自研按标题层级                          ← 无依赖，命中 P0 优化
  ├─ 融合：自研 RRF                                ← 十行代码，无需库
  ├─ 编排 / 拒答 / 反馈：自研                       ← 这是本项目的价值所在
  └─ checkpointer：langgraph-checkpoint-sqlite（已有）
```

**新增依赖只有 1 个**：`rank-bm25`（含 numpy）。这在求职展示上是有利的——
说明我们评估过生态、选了最轻的可行方案，而不是无脑堆依赖。

---

## 4. 未解决的

**embedding 来源仍无解**（PRD R-1）。本次实测未覆盖该项，原因：
- DeepSeek 官方无 embedding 接口（已核实）
- sentence-transformers 本体较大，未在本轮安装验证
- 候选 bge-small-zh / bge-m3 的模型文件下载未测

**这是 P2（R2 向量检索 + R3 混合）的唯一阻塞项。**

---

## 5. 附：本次实测的可复用结论

| 结论 | 复用价值 |
| --- | --- |
| `uv add` 在本机沙箱下会被 SIGTERM（exit 137），需 `dangerouslyDisableSandbox` | 高：所有装包操作都会遇到 |
| `uv sync --frozen` 不会装新依赖，须用 `uv sync` | 中：易误判为安装失败 |
| 沙箱内 `uv pip install` 耗时极长（rank-bm25 1min03s，tantivy 1min38s，jieba 4min44s 失败） | 中：需用后台任务而非前台等待 |
| PyPI 分发形式可预判安装可行性：只有 sdist = 必须本地构建 = 大概率失败 | 高：选型第一步就该查 |
| tantivy 0.26.2 Python API 与公开示例差异大，不可照抄博客 | 中：避免浪费时间 |
