# Claude Code 源码学习包

完成日期：2026-10-01。已下载 Claw Code 固定提交源码，并完成约 1.1 万中文字、26 条引用的中文讲解。

- [阅读版 HTML](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/research/claude-code-source-study-2026-10-01/2026-10-01-claude-code源码深度解析.html)：目录、可跳转引用、原创主循环教学演示。
- [PDF](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/research/claude-code-source-study-2026-10-01/2026-10-01-claude-code源码深度解析.pdf)：13 页打印阅读版。
- [Markdown](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/research/claude-code-source-study-2026-10-01/2026-10-01-claude-code源码深度解析.md)：可编辑正文。
- [Claw Code 固定源码包](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/claude-code-study-2026-10-01/claw-code-08106b0.tar.gz)。
- [Claw Code 已解压目录](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/claude-code-study-2026-10-01/claw-code)。
- [下载校验记录](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/claude-code-study-2026-10-01/DOWNLOAD.json)。

选型依据是公开关注度与可追踪工程实现。本次快照 Star 195,283，Fork 108,296；当前仓库为 ultraworkers/claw-code，维护者定位是由 agent 维护的展品，核心为 Rust 社区实现。它不是 Anthropic 官方开源的原版，本文也未认证其 clean-room 开发流程。

源码以 codeload 固定提交压缩包下载，395 个普通文件与解压目录逐一哈希匹配，没有 Git 历史。未执行仓库程序、依赖安装或任何第三方安装脚本。另存了 12 个 TypeScript 社区镜像参考文件用于对照，来源身份与真实性边界见正文。

## 一点就能读的源码导航

| 看什么 | 社区 Rust 实现 | TypeScript 原版参考 |
| --- | --- | --- |
| 主循环 | [run_turn](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/claude-code-study-2026-10-01/claw-code/rust/crates/runtime/src/conversation.rs:325) | [queryLoop](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/research/claude-code-source-study-2026-10-01/evidence/original-reference/src/query.ts:241) |
| 工具契约 | [工具模块](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/claude-code-study-2026-10-01/claw-code/rust/crates/tools/src/lib.rs) | [Tool 类型](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/research/claude-code-source-study-2026-10-01/evidence/original-reference/src/Tool.ts:362) |
| 工具调度 | [执行分支](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/claude-code-study-2026-10-01/claw-code/rust/crates/runtime/src/conversation.rs:465) | [工具分组](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/research/claude-code-source-study-2026-10-01/evidence/original-reference/src/services/tools/toolOrchestration.ts:19) |
| 上下文压缩 | [规则式摘要](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/claude-code-study-2026-10-01/claw-code/rust/crates/runtime/src/compact.rs:203) | [模型摘要入口](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/research/claude-code-source-study-2026-10-01/evidence/original-reference/src/services/compact/compact.ts:387) |
| 权限 | [authorize_with_context](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/claude-code-study-2026-10-01/claw-code/rust/crates/runtime/src/permissions.rs:186) | [权限规则](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/research/claude-code-source-study-2026-10-01/evidence/original-reference/src/utils/permissions/permissions.ts) |
| 上下文构造 | [SystemPromptBuilder](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/claude-code-study-2026-10-01/claw-code/rust/crates/runtime/src/prompt.rs:211) | [getUserContext](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/research/claude-code-source-study-2026-10-01/evidence/original-reference/src/context.ts:155) |
| 会话保存 | [save_to_path](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/claude-code-study-2026-10-01/claw-code/rust/crates/runtime/src/session.rs:231) | [子会话路径](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/research/claude-code-source-study-2026-10-01/evidence/original-reference/src/utils/sessionStorage.ts:257) |
| 缓存观察 | [缓存模块](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/claude-code-study-2026-10-01/claw-code/rust/crates/api/src/prompt_cache.rs) | [返回检测](/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/research/claude-code-source-study-2026-10-01/evidence/original-reference/src/services/api/promptCacheBreakDetection.ts:437) |

## 验证范围

Markdown 结构、引用编号和来源完整性检查通过；26 条引用全部通过联网 URL 可访问性检查。这不等于每条技术主张的真实性由脚本认证，正文结论另经人工阅读核对。

HTML 使用中文适配校验，检查了 275 个内容块、76 个锚点链接和 26 个来源入口。教学演示在 mock DOM 中验证了 8 步状态与重启逻辑。内置浏览器禁止 file 协议，因此没有完成 HTML 的浏览器视觉或真实点击验收。PDF 共 13 页，已抽查首、中、末页，中文显示正常。

技能附带 HTML 校验器仅接受其特定 CSS 布局，而且把 U+24C2 至 U+1F251 之间的汉字也归为 emoji，无法正确验证本中文页面；本包的 verify_artifacts.py 保留全文比对与锚点检查。核心 Markdown 与联网引用校验器通过。
