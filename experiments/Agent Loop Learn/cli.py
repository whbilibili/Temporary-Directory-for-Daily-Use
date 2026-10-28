"""
cli.py —— 增强版交互式 CLI：在 agent_v2 基础上改善终端体验

与 agent_v2.py 的关系：
    业务逻辑（Agent 类、工具分发、MCP 会话）完全复用，这里只替换"输入输出层"。

解决的体验问题：
    1. ↑/↓ 翻历史    —— PromptSession 内置，不用自己实现
    2. ←/→ 改字、Ctrl+W 删词、Ctrl+A/E 跳行首尾 —— 行编辑能力
    3. / 命令自动补全 —— 输入 /h 后按 Tab 提示
    4. 流式输出      —— 回答逐字打印，不用干等整段生成完
    5. Ctrl+C 中断当前生成，而不是退出程序

运行：
    python cli.py

交互命令：
    /help      显示帮助
    /history   查看历史构成
    /sessions  列出本地会话
    /switch    切换到指定历史会话
    /reset     清空当前会话
    /save      立即落盘
    /exit      退出
"""
import asyncio
import json
import sys

from openai import OpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from prompt_toolkit import PromptSession
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings

from agent import (
    BUILTIN_TOOLS,
    MCP_SERVER_SCRIPT,
    load_api_key,
    mcp_result_to_text,
    mcp_tools_to_openai,
)
from agent_v2 import BASE_SYSTEM_PROMPT, MAX_TURNS, SESSION_DIR, Agent, trim_history

COMMANDS = {
    "/help": "显示帮助",
    "/history": "查看当前会话的消息构成",
    "/sessions": "列出本地所有会话",
    "/switch": "切换到指定会话，用法：/switch <会话ID>",
    "/reset": "清空当前会话并开启新会话",
    "/save": "立即把当前会话保存到磁盘",
    "/exit": "退出程序",
}

BANNER = """
╭──────────────────────────────────────────────╮
│  DeepSeek Agent CLI  ·  多轮持续对话          │
╭──────────────────────────────────────────────╯
  /help 查看命令   ↑↓ 翻历史   Ctrl+C 中断生成   Ctrl+D 退出
"""


class StreamingAgent(Agent):
    """继承 Agent，只覆写 chat 方法以加入流式输出。

    为什么不改 agent_v2：流式是"输出层"关注点，与会话管理正交。
    分成两个类后，agent_v2 仍可被其他前端（Web、GUI）复用。
    """

    async def chat_stream(self, query: str) -> str:
        """流式版本：模型输出逐 token 打印，同时完整内容进历史"""
        # —— 以下准备逻辑与父类一致 ——
        system_msg = {
            "role": "system",
            "content": BASE_SYSTEM_PROMPT + match_skills_safe(query),
        }
        if self.messages and isinstance(self.messages[0], dict) and self.messages[0].get("role") == "system":
            self.messages[0] = system_msg
        else:
            self.messages.insert(0, system_msg)
        self.messages.append({"role": "user", "content": query})

        for turn in range(1, MAX_TURNS + 1):
            self.messages = trim_history(self.messages)
            resp = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=self.messages,
                tools=self.tools,
                stream=True,                      # ← 唯一新增参数
            )

            # 流式响应里，工具调用是被"分片"下发的，需要自己累积。
            # 这是流式 + function calling 最容易踩的坑，详见下方注释。
            content_parts = []
            tool_acc = {}          # {index: {"id":..., "name":..., "args": "..."}}
            printed_any = False

            for chunk in resp:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta

                # 情况一：普通文本增量，直接打印
                if delta.content:
                    if not printed_any:
                        print()                # 换行，避免和 prompt 连在一起
                        printed_any = True
                    content_parts.append(delta.content)
                    print(delta.content, end="", flush=True)

                # 情况二：工具调用增量，累积到 tool_acc
                if delta.tool_calls:
                    for tc in delta.tool_calls:
                        slot = tool_acc.setdefault(tc.index, {"id": None, "name": "", "args": ""})
                        if tc.id:
                            slot["id"] = tc.id
                        if tc.function:
                            if tc.function.name:
                                slot["name"] += tc.function.name
                            if tc.function.arguments:
                                slot["args"] += tc.function.arguments   # 参数是分片的 JSON 字符串，必须拼接

            # 把累积结果组装成完整的 tool_calls 对象
            tool_calls = []
            if tool_acc:
                print()                          # 结束流式文本，腾出新行
                for slot in tool_acc.values():
                    if not slot["name"]:
                        continue
                    tool_calls.append({
                        "id": slot["id"],
                        "type": "function",
                        "function": {"name": slot["name"], "arguments": slot["args"] or "{}"},
                    })

            assistant_msg = {
                "role": "assistant",
                "content": "".join(content_parts) or None,
            }
            if tool_calls:
                assistant_msg["tool_calls"] = tool_calls

            self.messages.append(assistant_msg)

            # 出口：无工具调用 → 已打印完，直接返回
            if not tool_calls:
                self.save_session()
                return assistant_msg.get("content") or ""

            # 继续：执行工具
            for call in tool_calls:
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    args = {}

                if name in BUILTIN_TOOLS:
                    output = str(BUILTIN_TOOLS[name]["fn"](**args))
                elif name in self.mcp_names:
                    r = await self.mcp_session.call_tool(name, args)
                    output = mcp_result_to_text(r)
                else:
                    output = f"未知工具：{name}"

                print(f"  ⚙ {name}({json.dumps(args, ensure_ascii=False)}) → {output}")
                self.messages.append({
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": output,
                })

        self.save_session()
        return "已达到最大循环轮数。"


def match_skills_safe(query: str) -> str:
    """Skill 匹配失败不应中断对话（例如 skills 目录缺失）"""
    try:
        from agent import match_skills, load_skills
        return match_skills(query, load_skills())
    except Exception:
        return ""


def print_help():
    print("\n可用命令：")
    for cmd, desc in COMMANDS.items():
        print(f"  {cmd:<12} {desc}")
    print("\n快捷键：↑/↓ 翻历史  Tab 补全  Ctrl+C 中断当前生成  Ctrl+D 退出")
    print()


def list_sessions():
    if not SESSION_DIR.exists():
        print("\n暂无历史会话\n")
        return
    files = sorted(SESSION_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    print(f"\n本地会话（{len(files)} 个）：")
    for p in files[:10]:
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            size = len(data)
        except Exception:
            size = "?"
        print(f"  {p.stem}   {size} 条消息")
    print()


async def main():
    client = OpenAI(api_key=load_api_key(), base_url="https://api.deepseek.com")

    server_params = StdioServerParameters(
        command=sys.executable,                  # 用当前解释器，保证 MCP 子进程依赖一致
        args=[str(MCP_SERVER_SCRIPT)],
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            mcp_list = await session.list_tools()
            mcp_names = {t.name for t in mcp_list.tools}
            tools = [v["schema"] for v in BUILTIN_TOOLS.values()] + mcp_tools_to_openai(mcp_list)

            agent = StreamingAgent(client, tools, mcp_names, session)

            # 恢复最近会话（与 v2 一致的行为）
            resumed = False
            existing = sorted(SESSION_DIR.glob("*.json")) if SESSION_DIR.exists() else []
            if existing:
                resumed = agent.load_session(existing[-1].stem)
            if not resumed:
                agent.reset(new_session=True)

            print(BANNER)
            print(f"[已加载] 内置工具：{list(BUILTIN_TOOLS)} | MCP 工具：{sorted(mcp_names)}")
            print(f"[会话] {agent.session_id}（{len(agent.messages)} 条历史）\n")

            # --- 交互输入：带历史记录与自动补全 ---
            bindings = KeyBindings()

            @bindings.add("c-c")
            def _(event):
                """Ctrl+C 在输入阶段：先清空输入，只有输入为空时才退出"""
                if event.current_buffer.text:
                    event.current_buffer.reset()
                else:
                    event.app.exit(exception=KeyboardInterrupt)

            session_cli = PromptSession(
                history=InMemoryHistory(),
                completer=WordCompleter(list(COMMANDS.keys()), sentence=True),
                key_bindings=bindings,
                complete_while_typing=True,
            )

            async def run_with_interrupt(query: str) -> None:
                """把生成过程放进独立 task，使 Ctrl+C 能中断它而不退出整个程序。

                实测坑：直接在 while 循环里 try/except KeyboardInterrupt 是无效的——
                信号量引发的 KeyboardInterrupt 会穿透 asyncio.run 直接终止进程。
                正确做法是 asyncio.wait 挂起等待，捕获后再主动取消 task。
                """
                task = asyncio.create_task(agent.chat_stream(query))
                try:
                    await asyncio.wait({task})
                except (KeyboardInterrupt, asyncio.CancelledError):
                    # 用户主动打断：取消生成任务，但不退出程序
                    task.cancel()
                    try:
                        await task
                    except (asyncio.CancelledError, Exception):
                        pass
                    print("\n[已中断]")

            while True:
                try:
                    query = (await session_cli.prompt_async("你 › ")).strip()
                except (EOFError, KeyboardInterrupt):
                    print("\n再见。\n")
                    break

                if not query:
                    continue

                if query in ("/exit", "/quit", "/q"):
                    print("再见。\n")
                    break

                if query == "/help" or query == "/h":
                    print_help()
                    continue
                if query == "/history":
                    print(f"\n[历史] {agent.stats()}\n")
                    continue
                if query == "/sessions":
                    list_sessions()
                    continue
                if query == "/reset":
                    agent.reset(new_session=True)
                    print(f"\n[会话] 已重置为 {agent.session_id}\n")
                    continue
                if query == "/save":
                    agent.save_session()
                    print(f"\n[已保存] {agent.session_id}\n")
                    continue
                if query.startswith("/switch"):
                    parts = query.split()
                    if len(parts) == 2 and agent.load_session(parts[1]):
                        print(f"\n[会话] 已切换到 {parts[1]}（{len(agent.messages)} 条历史）\n")
                    else:
                        print("\n用法：/switch <会话ID>，用 /sessions 查看列表\n")
                    continue

                # 正常提问：流式输出（Ctrl+C 可中断本轮，不退出程序）
                try:
                    await run_with_interrupt(query)
                    print()
                except Exception as e:
                    print(f"\n[出错] {type(e).__name__}: {e}\n")


if __name__ == "__main__":
    asyncio.run(main())
