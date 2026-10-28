# 持续对话 CLI 使用说明

## 一、先纠正一个前提

**`agent_v2.py` 本来就支持持续对话**，不需要每次带参数：

```bash
python agent_v2.py            # ← 不带参数 = 进入持续对话模式
python agent_v2.py "北京天气"  # ← 带参数 = 单次提问后退出
```

之前测试如果是 `python agent_v2.py "问题"` 的形式，那本来就是单次模式。

**但裸 `input()` 的交互体验确实差**（无历史记录、无法编辑、必须等整段生成完）。所以新增了 `cli.py` 作为增强版。

## 二、三个版本的区别

| 版本 | 启动方式 | 场景 |
|---|---|---|
| `agent.py` | `python agent.py "问题"` | 学习：看最小 Agent Loop 怎么跑 |
| `agent_v2.py` | `python agent_v2.py` | 调试：看多轮会话怎么管理 |
| **`cli.py`** | `python cli.py` | **日常使用：交互体验最好** |

## 三、启动

```bash
cd "/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/experiments/Agent Loop Learn"
source .venv/bin/activate      # 首次需要；或直接用 .venv/bin/python cli.py
python cli.py
```

启动后界面：

```
╭──────────────────────────────────────────────╮
│  DeepSeek Agent CLI  ·  多轮持续对话          │
╭──────────────────────────────────────────────╯
  /help 查看命令   ↑↓ 翻历史   Ctrl+C 中断生成   Ctrl+D 退出

[已加载] 内置工具：['get_current_time', 'calculate'] | MCP 工具：['get_weather']
[会话] 20261013-132750（21 条历史）
```

## 四、命令

| 命令 | 作用 |
|---|---|
| `/help` | 显示帮助 |
| `/history` | 查看当前会话消息构成（角色计数 + 字符数） |
| `/sessions` | 列出本地所有历史会话 |
| `/switch <ID>` | 切换到指定历史会话 |
| `/reset` | 清空并开启新会话 |
| `/save` | 立即落盘 |
| `/exit` | 退出 |

输入 `/` 后按 **Tab** 可自动补全命令。

## 五、快捷键

| 按键 | 作用 |
|---|---|
| `↑` / `↓` | 翻输入历史 |
| `←` / `→` | 移动光标 |
| `Ctrl+A` / `Ctrl+E` | 跳到行首 / 行尾 |
| `Ctrl+W` | 删除前一个词 |
| `Ctrl+C` | 有输入时清空输入；空闲时中断当前生成 |
| `Ctrl+D` | 退出程序 |

## 六、比 v2 多了什么

| 能力 | agent_v2（`input()`） | cli.py（prompt_toolkit） |
|---|---|---|
| 翻历史 | 无 | `↑` / `↓` |
| 行编辑 | 只能整行重打 | `←` `→` `Ctrl+A/E/W` |
| 命令补全 | 无 | `Tab` 自动补全 |
| 输出方式 | 整段一次性弹出 | **流式逐字打印** |
| 中断生成 | 只能 Ctrl+C 退出程序 | `Ctrl+C` 只中断本轮 |
| 会话管理 | 仅 `/reset` | 增加 `/sessions` `/switch` `/save` |

## 七、流式输出里的关键坑（重要）

**流式响应中，工具调用是被"分片"下发的**，不能像非流式那样直接用 `msg.tool_calls`。

非流式时，接口一次性返回完整的工具调用对象：
```python
msg.tool_calls[0].function.name      # "get_weather"
msg.tool_calls[0].function.arguments # '{"city": "北京"}'   ← 完整 JSON
```

流式时，每个 delta 只带一小片：
```python
delta.tool_calls[0].function.name      # "get_wea"      ← 名字被切开
delta.tool_calls[0].function.arguments # '{"city":'     ← JSON 片段
delta.tool_calls[0].function.arguments # ' "北京"}'     ← 下一个 delta 继续
```

所以必须自己累积（`cli.py` 中的 `tool_acc` 字典）：
- **按 `tc.index` 分槽**：一次响应可能有多个并行工具调用，index 是它们的区分标识
- **字符串拼接**：`arguments` 是被切碎的 JSON 片段，必须拼接完整才能 `json.loads`
- **流式结束后才组装**：循环结束后再把累积结果拼成完整的 `tool_calls` 数组

漏掉任何一步，结果就是工具调用静默失败或 JSON 解析报错。

## 八、实测验证

```
你 › 北京天气怎么样？
⚙ get_weather({"city": "北京"}) → 北京：晴，气温 16°C，北风2级

你 › 那深圳呢                          ← 无"天气"二字，仍正确理解为查天气
⚙ get_weather({"city": "深圳"}) → 深圳：阵雨，气温 27°C，南风2级

你 › /history
[历史] 21 条消息（system×1、user×6、assistant×10、tool×4），约 559 字符
```

流式专项测试：单次回答收到 **30 个数据块**分批到达（前半程 1.8s 内收到 862 字节），确认为真流式而非一次性输出。

落盘验证（`sessions/*.json`）：
```
[user]      '那深圳呢'
[assistant] content=None, tool_calls=get_weather
[tool]      '深圳：阵雨，气温 27°C，南风2级'
[assistant] '深圳目前是阵雨天气，气温 27°C，南风 2 级。🌧️ 记得带伞哦。'
```
工具调用链完整，流式生成的文本（含 emoji）也正确写入历史。

## 九、已知限制

| 项目 | 现状 | 说明 |
|---|---|---|
| 跨进程历史 | 仅当前会话内（`InMemoryHistory`） | 退出后 `↑` 翻不到上次的输入，需要落盘持久化 |
| 长回答体验 | 工具调用前的那段"思考"仍不可见 | DeepSeek 不返回 reasoning 内容时无法展示 |
| 错误重试 | 无 | 网络失败直接报错，需加退避重试 |
| 多行输入 | 不支持 | 长问题需写成单行 |
| 会话并发 | 单线程 | 同一终端不支持并行提问 |
