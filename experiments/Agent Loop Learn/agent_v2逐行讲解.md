# agent_v2.py 逐行讲解（多轮对话版）

> 本文档讲解的是**已修复缺陷的当前版本**（共 289 行）。
> 讲解基于实际运行验证，非静态推演。

---

## 一、先建立全局认知

**核心事实：DeepSeek / OpenAI 的 Chat Completions 接口是无状态的。**

服务端不保存任何会话。每次请求都是独立的，你必须把"系统提示 + 全部历史 + 本轮输入"完整重发。所以：

> 所谓"多轮对话"这个功能，**100% 由客户端实现**，与模型无关。

第 2 轮请求实际发送的内容：

```
[system, user:"北京天气", assistant:"晴，16°C", user:"那深圳呢"]
                            ↑ 这条是第 1 轮的回答，必须一起发回去
```

这就是为什么各家 Agent 框架（LangChain、LlamaIndex、各类 Coding Agent）的核心模块都是 Conversation / Message 管理，而非模型调用。

## 二、与 agent.py 的差异全景

| 维度 | agent.py（单轮） | agent_v2.py（多轮） |
|---|---|---|
| `messages` 归属 | 函数局部变量 | `Agent` 实例属性 |
| MCP 子进程 | 每次提问启动一次 | 整个对话只启动一次 |
| 最终回答 | 直接 return，不入历史 | append 进历史 |
| 历史裁剪 | 无 | `trim_history` 保证 tool 配对完整 |
| 会话持久化 | 无 | JSON 落盘，支持跨进程恢复 |
| 交互方式 | 单次提问 | REPL（`/reset` `/history` `/exit`） |

---

## 三、逐行讲解

### 3.1 模块导入（L19–L40）

```python
import asyncio / json / re / sys
from datetime import datetime
from pathlib import Path
```
与单轮版相同的标准库。注意 `re` 在本文件**未被直接使用**（Skill 相关逻辑已移入 agent.py），属于冗余导入，可删。

```python
from openai import OpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
```
同单轮版。

```python
from agent import (BUILTIN_TOOLS, MAX_TURNS, MCP_SERVER_SCRIPT, SKILLS_DIR, load_api_key, ...)
```
**复用而非复制**——工具定义、Key 读取、Skill 加载、MCP 格式转换全部从 agent.py 导入。这比把 200 行代码复制一遍再各自演化要好得多：单文件负责"能力定义"，v2 负责"会话编排"。其中 `SKILLS_DIR` 实际未被使用（Skill 加载封装在 `load_skills()` 内部），属冗余导入。

### 3.2 配置常量（L42–L48）

```python
SESSION_DIR = BASE_DIR / "sessions"
```
会话落盘目录。

```python
KEEP_TURNS = 10
```
保留最近 10 轮。这个数字是权衡：太小会丢失上下文（用户说"刚才那个方案"会失效），太大则每轮重发的 token 成本线性上升。

```python
BASE_SYSTEM_PROMPT = (...)
```
把系统提示提为模块常量，因为 v2 每轮都要用它拼装 system 消息（见 L144–151）。

### 3.3 `ensure_dir`（L51–L58）

```python
if not path.exists():
    path.mkdir(parents=True)
```
**为什么不写 `mkdir(exist_ok=True)`**：这是实测踩到的坑。在受控运行环境（沙箱的路径代理层）下，目录已存在时 `exist_ok=True` 仍会抛 `EEXIST`/`PermissionError`。先判断再创建更稳妥。`parents=True` 表示递归创建父目录。

### 3.4 `trim_history`（L62–L82）—— 多轮最核心的坑

这是整个 v2 里最需要理解的一个函数。

**先看一轮对话在 `messages` 里的真实结构**：

```python
{"role": "user",      "content": "北京天气"}
{"role": "assistant", "content": None, "tool_calls": [{"id": "call_x", ...}]}  # 发起调用
{"role": "tool",      "tool_call_id": "call_x", "content": "北京：晴，16°C"}      # 返回结果
{"role": "assistant", "content": "北京现在晴，16°C"}                            # 最终回答
```

**一次工具调用会展开成 4 条消息**，不是 2 条。

```python
if len(messages) <= 2:
    return messages
```
只有 system + user 时无需裁剪（`2` 是这个常量判断的经验值）。

```python
system = messages[0]
rest = messages[1:]
```
system 消息单独摘出——**它必须永远保留**，且必须在最前面。裁剪只动其后的部分。

```python
trimmed = rest[-(keep_turns * 2):]
```
粗略按条数保留。`× 2` 是因为一轮约 4 条消息，`keep_turns * 2` 是个粗略估计——**这一步本身不保证正确性，正确性由下面两行保证**。

```python
while trimmed and trimmed[0]["role"] != "user":
    trimmed.pop(0)
```
**本函数的关键**。裁剪后向前扫描，把开头不属于任何一轮的"孤儿"消息丢掉，直到遇到 `user` 消息才停。

为什么必须这样：一轮对话的起点必然是 `user` 消息，停在它上面，则其后的 `assistant(tool_calls)` → `tool` 配对一定完整。若停在 `tool` 上，接口会返回 400（"tool 消息没有对应的 tool_calls"）。

```python
return [system] + trimmed
```
拼回。注意这里返回**新列表**而非原地修改——调用方 `self.messages = trim_history(...)` 接收返回值。

### 3.5 `Agent.__init__`（L89–L95）

```python
def __init__(self, client: OpenAI, tools: list, mcp_names: set, mcp_session: ClientSession):
    self.client = client
    self.tools = tools
    self.mcp_names = mcp_names
    self.mcp_session = mcp_session
    self.messages = []      # ← 关键：历史成为实例状态
    self.session_id = None
```

**这是多轮对话最核心的一行改动。** 单轮版里 `messages` 是函数局部变量，函数一 return 就销毁；这里它是实例属性，生命周期等于对象生命周期，整个对话期间一直存活。

四个依赖（client / tools / mcp_names / mcp_session）由外部注入而非自己创建——因为 MCP 会话由 `main` 持有（见 3.8），不能在 `__init__` 里创建。

### 3.6 会话管理方法（L98–L136）

```python
def reset(self, new_session: bool = False):
    self.messages = []
    self.session_id = datetime.now().strftime("%Y%m%d-%H%M%S") if new_session else None
    if new_session:
        ensure_dir(SESSION_DIR)
```
清空历史。`session_id` 用时间戳（精确到秒），生成人类可读且基本不重复的文件名。

```python
def load_session(self, session_id: str) -> bool:
    path = SESSION_DIR / f"{session_id}.json"
    if not path.exists():
        return False
    self.messages = json.loads(path.read_text(encoding="utf-8"))
    self.session_id = session_id
    return True
```
从磁盘恢复历史，返回 bool 表示成功与否（便于调用方决定是否降级）。**这是实现跨进程多轮的关键**——实测：退出程序后重启，模型仍能准确回答上一轮让它记住的数字。

```python
serializable = [
    m if isinstance(m, dict) else m.model_dump(exclude_none=True)
    for m in self.messages
]
```
**踩坑点**。`self.messages` 里混着两种对象：
- dict —— `system` 和 `user` 消息（我们自己构造的）
- Pydantic 对象 —— 模型返回的 `assistant` 消息（SDK 内部类型）

`json.dumps` **无法直接序列化 Pydantic 对象**，必须 `model_dump()` 转成字典。`exclude_none=True` 去掉值为 None 的字段（如纯工具调用消息的 `content: null`），避免请求体臃肿。

三元的 `m if isinstance(m, dict) else ...` 就是在处理这种混合状态。

```python
path.write_text(json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8")
```
`ensure_ascii=False` 让中文以原样存储而非 `\uXXXX` 转义——便于人工排查会话内容。

```python
def stats(self) -> str:
```
统计会话构成，供 `/history` 命令使用。这里也踩过一个 bug：最初写成 `sum(... for m in self.messages if isinstance(m, dict))`，导致**助手回答被完全漏算**（实测错误显示 102 字符，真实值 426）。现版本对 dict 和 Pydantic 两种形态都统计，并且额外计入 `tool_calls` 的参数字符串（它同样消耗 token）。

### 3.7 `Agent.chat`（L150–L208）—— 单轮处理

```python
system_msg = {
    "role": "system",
    "content": BASE_SYSTEM_PROMPT + match_skills(query, load_skills()),
}
```
**每轮重建 system 消息**。Skill 的相关性取决于当前问题——第 1 轮问天气注入天气技能，第 2 轮问"帮我算个数"则不该注入。所以不能只在第一轮拼接一次。

```python
if self.messages and isinstance(self.messages[0], dict) and self.messages[0].get("role") == "system":
    self.messages[0] = system_msg      # 已有 → 原地替换
else:
    self.messages.insert(0, system_msg)  # 没有 → 插到最前
```
**实测踩到的 IndexError**：最初直接写 `self.messages[0] = system_msg`，但新会话时列表为空，下标赋值越界崩溃。改为先判断是否存在 system 消息，再决定替换还是插入。

注意这里用 `insert(0, ...)` 而非 `append`——system 必须在最前面。

```python
self.messages.append({"role": "user", "content": query})
```
追加本轮输入。**注意是 append 而非替换**——历史主体保持不变，不断累积。

```python
for turn in range(1, MAX_TURNS + 1):
    self.messages = trim_history(self.messages)
    resp = self.client.chat.completions.create(...)
```
裁剪放在**调模型之前**（而不是每轮循环结束后）。原因：`trim_history` 会返回新列表并赋回 `self.messages`，确保实际发出去的消息是裁剪后的。若在循环外裁剪，循环内多次 append 后可能又超长。

```python
    if not msg.tool_calls:
        self.messages.append(msg)      # ← 单轮版没有这一步
        self.save_session()
        return msg.content
```
**多轮对话最容易被漏掉的一步**：模型的最终回答也必须进历史。如果只记工具调用、丢掉回答，模型下一轮就"忘了"自己说过什么，上下文断裂。

```python
    self.messages.append(msg)
    for tc in msg.tool_calls:
        ...
```
工具调用分支与单轮版完全一致（分发到内置函数或 MCP 工具），结果以 `role: "tool"` 回填。

```python
            if name in BUILTIN_TOOLS:
                output = str(BUILTIN_TOOLS[name]["fn"](**args))
            elif name in self.mcp_names:
                r = await self.mcp_session.call_tool(name, args)
                output = mcp_result_to_text(r)
            else:
                output = f"未知工具：{name}"
```
工具分发器。**与单轮版的唯一区别**：`await self.mcp_session.call_tool(...)`——MCP 会话从局部变量变成了实例属性，所以多轮之间能复用同一个连接。

### 3.8 `main`（L212–L285）—— 启动与交互

```python
args = [a for a in sys.argv[1:] if not a.startswith("--")]
```
过滤出位置参数（用户的问题），`--xxx` 形式的参数单独处理。

```python
if "--resume" in sys.argv:
    idx = sys.argv.index("--resume")
    if idx + 1 < len(sys.argv):
        resume_id = sys.argv[idx + 1]
```
手动解析 `--resume <id>` 参数。用 `index` 查位置再取下一个元素，比遍历更直接。

```python
async with stdio_client(server_params) as (read, write):
    async with ClientSession(read, write) as session:
        # --- 多轮交互循环在这里 ---
```
**关键结构改动**：`stdio_client` 从单轮版的"函数内"移到"main 内、循环外"。

单轮版每次提问都拉起一次 MCP 子进程（启动 + 协议握手 + 销毁）。多轮下会重复 N 次。更严重的是：**若 MCP 服务端持有连接状态、缓存或会话，重建连接会丢失这些状态**——这比性能损失更严重。

```python
        existing = sorted(SESSION_DIR.glob("*.json")) if SESSION_DIR.exists() else []
        if existing:
            resumed = agent.load_session(existing[-1].stem)
```
**默认沿用最近一次会话**。文件名是时间戳，字典序 = 时间序，所以 `sorted()[-1]` 就是最新的。`stem` 取文件名去掉扩展名部分。

这行让"跨进程多轮对话"成为默认行为：关掉程序再打开，上下文还在。

```python
    if args:
        query = " ".join(args).strip()
        print(f"\n助手：{await agent.chat(query)}")
        return
```
模式一：命令行单次提问。回答后直接返回（历史已由 `save_session` 落盘，下次启动可恢复）。

```python
    while True:
        try:
            query = input("\n你：").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见。")
            break
```
交互循环。**必须捕获 `EOFError` 和 `KeyboardInterrupt`**：前者是管道输入结束（如 `printf ... | python`），后者是 Ctrl+C。不捕获的话，程序退出时会打印一长串无意义的堆栈信息。

```python
        if not query:
            continue
        if query in ("/exit", "/quit"):
            break
        if query == "/reset":
            agent.reset(new_session=True)
            continue
        if query == "/history":
            print(f"[历史] {agent.stats()}")
            continue
        print(f"\n助手：{await agent.chat(query)}")
```
REPL 命令处理。以 `/` 开头的是命令，否则是正常提问。三个命令都是纯本地操作，不触发 API 调用——`/history` 尤其重要，实时观察历史增长是理解多轮机制最直观的方式。

---

## 四、实测验证记录

### 4.1 同进程多轮上下文

```
你： 北京天气怎么样？
    [Turn 1] get_weather({'city': '北京'}) → 北京：晴，气温 16°C
助手：北京现在天气晴朗，气温 16°C…

你： 那深圳呢                          ← 无"天气"二字，仍正确理解为查天气
    [Turn 1] get_weather({'city': '深圳'}) → 深圳：阵雨，气温 27°C
助手：深圳目前是阵雨天气…

你： 我刚才问了哪两个城市？            ← 证明历史确实进入上下文
助手：你刚才问了两个城市：1. 北京… 2. 深圳…
```

### 4.2 跨进程恢复（修复 `load_session` 未被调用后）

```
$ printf '记住这个数字：4711\n/exit\n' | python agent_v2.py
助手：好的，我记住了：**4711**。

$ printf '我刚才让你记的数字是多少？\n/exit\n' | python agent_v2.py   ← 完全退出后重启
[会话] 20261013-132750（13 条历史）
助手：你让我记的数字是 **4711**。
```

### 4.3 裁剪逻辑单元验证

构造 5 轮对话裁剪至 2 轮：裁剪后首条非 system 消息角色为 `user`，无孤儿 `tool` 消息，符合接口要求。

---

## 五、本版本修复的缺陷清单

| # | 缺陷 | 现象 | 修复 |
|---|---|---|---|
| 1 | `self.messages[0] = ...` | 新会话空列表 → IndexError | 判断存在性后替换或插入 |
| 2 | `mkdir(exist_ok=True)` | 沙箱下抛 EEXIST | 改为 `ensure_dir` 先判断 |
| 3 | `load_session` 从未调用 | 跨进程恢复形同虚设 | 增加 `--resume`，默认恢复最近会话 |
| 4 | `force_new` 从未使用 | `--new` 参数是死的 | 接入会话初始化三分支逻辑 |
| 5 | `stats()` 漏算助手回答 | 显示 102 字符，真实 426 | 兼容两种消息形态 + 计入工具参数 |

第 3、5 项是本轮写讲解前主动核查发现的，**属于功能性缺陷而非风格问题**。

> 行号说明：本文档行号对应**修复后**的 289 行版本。修复 #3、#4 时在 `main` 中插入了会话初始化逻辑，导致 `chat` 从 L139 移到 L150、`main` 从 L201 移到 L212。其余引用行号（ensure_dir L51、trim_history L62、Agent L86 等）未受影响。

---

## 六、已知局限（未修复，需在生产中处理）

| 项目 | 当前做法 | 生产应改为 |
|---|---|---|
| 历史裁剪 | 定长截断最近 10 轮 | 语义摘要：用模型把早期对话压缩成摘要 |
| 存储 | JSON 文件 | 数据库（用户隔离、分页、并发写） |
| 多用户 | 无区分 | `session_id` 绑定 `user_id` |
| 并发 | 单线程串行 | 同会话加锁或乐观并发 |
| Token 统计 | 字符数估算 | 用 API 返回的 `usage` 字段 |

**最关键的局限**：`trim_history` 是硬截断。如果用户第 3 轮说"把刚才那个方案再优化一下"，而第 2 轮恰好被截掉，模型会失去指代对象。真正的解法是**摘要压缩而非截断**——这也是 Claude Code、Cursor 等工具的核心策略。
