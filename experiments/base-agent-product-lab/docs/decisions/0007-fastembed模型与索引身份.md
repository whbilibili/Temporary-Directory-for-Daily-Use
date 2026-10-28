# 0007 FastEmbed 模型与索引身份

日期：2026-10-14  
状态：已采纳

## 决策

RAG-005 的生产默认 embedding 采用 FastEmbed 0.9.0 支持的
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`：384 维、Apache-2.0、
多语言模型，官方列表标注体积约 0.22 GB。

依据：

- FastEmbed 官方支持列表：<https://qdrant.github.io/fastembed/examples/Supported_Models/>
- FastEmbed 官方使用说明：<https://qdrant.github.io/fastembed/Getting%20Started/>

选择它而不是默认英文 BGE 的原因是本项目核心场景是“中文 query 检索英文官方 chunk”；
选择 multilingual MiniLM 而不是 2.24 GB 的 multilingual-e5-large，是为了首版兼顾多语言能力、
本地体积和求职 Demo 启动成本。效果优劣必须由 RAG-009 评测验证，模型标签不是效果证据。

## 索引身份

collection 名称由以下三部分共同决定：

1. embedder 的模型名称；
2. 实测向量维度；
3. 原始模型名称的短哈希。

重开既有 collection 时必须验证向量维度；不一致则抛 `VectorUnavailable` 并降级 BM25，
禁止把不同模型或维度的向量混在同一 collection。当前语料中已删除的 chunk 对应点必须在
upsert 前显式删除。

## 网络与缓存边界

本轮只安装 FastEmbed Python 依赖，没有下载模型权重。生产默认缓存放在 Qdrant storage
同级的 `models/` 目录。首次真实使用可能联网下载权重；离线缓存缺失时必须产生类型化错误，
由 registry 显式降级 BM25。确定性哈希 embedder 只用于离线测试，不代表语义检索能力。
