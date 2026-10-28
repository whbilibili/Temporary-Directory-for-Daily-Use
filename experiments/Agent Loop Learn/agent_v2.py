"""
agent_v2.py —— 在最小 Agent Loop 上实现多轮对话

相对 agent.py 的三个核心改进：
1. 会话历史跨轮持久：messages 从"函数内局部变量"变成 Agent 实例状态
2. MCP 会话只启动一次：原版每次提问都拉起新子进程，改为整个对话复用同一会话
3. 历史裁剪保证 tool_calls 配对完整：直接截断会产生孤儿 tool 消息导致 API 报错

运行：
    python agent_v2.py                          # 交互式多轮
    python agent_v2.py "北京天气怎么样"          # 单次提问（仍会保存会话）
    python agent_v2.py --new "北京天气怎么样"    # 强制开启新会话

交互命令：
    /reset    清空历史，重新开始
    /history  查看当前会话的消息构成
    /exit     退出
"""
import asyncio
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from openai import OpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agent import (
    BUILTIN_TOOLS,
    MAX_TURNS,
    MCP_SERVER_SCRIPT,
    SKILLS_DIR,
    load_api_key,
    load_skills,
    match_skills,
    mcp_result_to_text,
    mcp_tools_to_openai,
)

BASE_DIR = Path(__file__).resolve().parent
SESSION_DIR = BASE_DIR / "sessions"          # 会话持久化目录
KEEP_TURNS = 10                              # 保留最近多少轮对话，超出则裁剪
BASE_SYSTEM_PROMPT = (
    "你是一个务实的中文助手。需要客观数据（时间/天气/计算）时，"
    "必须调用工具获取，禁止编造。"
)


def ensure_dir(path: Path):
    """确保目录存在。

    不用 mkdir(exist_ok=True)：部分受控运行环境（如沙箱路径代理）会在目录
    已存在时仍抛 EEXIST/PermissionError，先判断再创建更稳妥。
    """
    if not path.exists():
        path.mkdir(parents=True)


# ============ 历史裁剪：避免孤儿 tool 消息 ============
def trim_history(messages: list, keep_turns: int = KEEP_TURNS) -> list:
    """保留 system + 最近 keep_turns 轮对话。

    为什么不能直接 messages[:-n]：
    一轮对话在 messages 里的结构是
        user → assistant(tool_calls) → tool → tool → assistant(最终回答)
    若裁剪起点落在 tool 或 assistant(tool_calls) 上，就会留下"没有归属"的
    tool 消息，OpenAI 兼容接口会直接返回 400 错误。
    因此裁剪后向前扫描，直到遇到 user 消息才停下，保证配对完整。

    为什么需要最后的兜底（实测踩过的坑）：
    当**单轮对话本身就超过 keep_turns * 2 条**时（例如一次并行调用 40 个工具），
    粗裁得到的片段里第一条不是 user，前面的 while 循环会把所有消息都丢掉，
    最终只剩 system——模型彻底失忆且**不报任何错**。
    所以必须再从原始数据里回退，保证至少保留一轮完整对话。
    """
    if len(messages) <= 2:
        return messages

    system = messages[0]                       # system 消息始终保留
    rest = messages[1:]

    trimmed = rest[-(keep_turns * 2):]         # 粗略按条数保留最近若干条
    while trimmed and trimmed[0]["role"] != "user":
        trimmed.pop(0)                        # 丢弃开头的孤儿消息

    # 兜底：粗裁后一条不剩时，从原始数据回退到最后一轮的起点。
    # 注意范围必须含 0——rest[0] 就可能是唯一的 user 消息。
    if not trimmed:
        for i in range(len(rest) - 1, -1, -1):
            if rest[i]["role"] == "user":
                trimmed = rest[i:]
                break

    return [system] + trimmed


# ============ Agent：会话状态的持有者 ============
class Agent:
    """把"历史"从函数局部变量提升为实例状态，这是多轮对话的关键改动"""

    def __init__(self, client: OpenAI, tools: list, mcp_names: set, mcp_session: ClientSession):
        self.client = client
        self.tools = tools
        self.mcp_names = mcp_names
        self.mcp_session = mcp_session
        self.messages = []                      # 会话历史，跨轮次存活
        self.session_id = None

    # --- 会话管理 ---
    def reset(self, new_session: bool = False):
        """清空历史。new_session=True 时分配新的会话 ID（落盘为新文件）"""
        self.messages = []
        self.session_id = datetime.now().strftime("%Y%m%d-%H%M%S") if new_session else None
        if new_session:
            ensure_dir(SESSION_DIR)

    def load_session(self, session_id: str) -> bool:
        """从磁盘恢复历史，实现跨进程的多轮对话。

        容错：会话文件可能因磁盘满、进程被 kill、并发写中断而截断，
        此时 json.loads 会抛 JSONDecodeError。若不处理，整个程序无法启动。
        这里降级为空会话并告警，而不是崩溃。
        """
        path = SESSION_DIR / f"{session_id}.json"
        if not path.exists():
            return False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            print(f"[警告] 会话 {session_id} 已损坏，已忽略：{type(e).__name__}: {e}")
            return False
        if not isinstance(data, list) or not data:
            print(f"[警告] 会话 {session_id} 内容格式异常，已忽略")
            return False
        self.messages = data
        self.session_id = session_id
        return True

    def save_session(self):
        """持久化到磁盘。SDK 返回的是 Pydantic 对象，需转成 dict 才能序列化"""
        if not self.session_id:
            return
        ensure_dir(SESSION_DIR)
        path = SESSION_DIR / f"{self.session_id}.json"
        # model_dump 把 ChatCompletionMessage 转成普通字典；
        # skip_none 去掉 content=None 之外的空字段，避免请求体臃肿
        serializable = [
            m if isinstance(m, dict) else m.model_dump(exclude_none=True)
            for m in self.messages
        ]
        path.write_text(json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8")

    def stats(self) -> str:
        """统计会话构成，用于 /history 命令"""
        counts = {}
        chars = 0
        for m in self.messages:
            # 消息可能是 dict（用户/system 消息），也可能是 Pydantic 对象（模型返回）。
            # 两种形态都要统计，否则助手回答的长度会被完全漏掉。
            if isinstance(m, dict):
                role = m["role"]
                content = str(m.get("content") or "")
                # tool_calls 的参数字符串也要计入，它同样消耗 token
                for tc in m.get("tool_calls") or []:
                    content += str(tc.get("function", {}).get("arguments") or "")
            else:
                role = m.role
                content = str(m.content or "")
            counts[role] = counts.get(role, 0) + 1
            chars += len(content)
        detail = "、".join(f"{k}×{v}" for k, v in counts.items())
        return f"会话 {self.session_id or '(未启用)'}：{len(self.messages)} 条消息（{detail}），约 {chars} 字符"

    # --- 单轮对话 ---
    async def chat(self, query: str) -> str:
        """处理一轮对话。与 agent.py 的 run_agent 逻辑一致，区别是历史被保留"""
        # 1) 每轮重建 system 消息：技能相关性取决于当前问题，
        #    命中则注入。注意 messages 可能为空（新会话/已 reset），
        #    不能直接写 self.messages[0]，否则 IndexError。
        system_msg = {
            "role": "system",
            "content": BASE_SYSTEM_PROMPT + match_skills(query, load_skills()),
        }
        if self.messages and isinstance(self.messages[0], dict) and self.messages[0].get("role") == "system":
            self.messages[0] = system_msg      # 已有 system → 原地替换
        else:
            self.messages.insert(0, system_msg)  # 没有 system → 插到最前

        # 2) 追加本轮用户输入
        self.messages.append({"role": "user", "content": query})

        # 3) Agent Loop：与单轮版完全相同的循环
        for turn in range(1, MAX_TURNS + 1):
            self.messages = trim_history(self.messages)      # 调模型前裁剪，控制 token
            resp = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=self.messages,
                tools=self.tools,
            )
            msg = resp.choices[0].message

            # 出口：模型给出最终回答
            if not msg.tool_calls:
                self.messages.append(msg)                    # 回答也进历史，下一轮才有上下文
                self.save_session()
                return msg.content

            # 继续：执行工具并回填
            self.messages.append(msg)
            for tc in msg.tool_calls:
                name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}

                if name in BUILTIN_TOOLS:
                    output = str(BUILTIN_TOOLS[name]["fn"](**args))
                elif name in self.mcp_names:
                    r = await self.mcp_session.call_tool(name, args)
                    output = mcp_result_to_text(r)
                else:
                    output = f"未知工具：{name}"

                print(f"  [Turn {turn}] {name}({args}) → {output}")
                self.messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": output,
                })

        self.save_session()
        return "已达到最大循环轮数，强制退出。"


# ============ 启动：MCP 会话整个对话只建一次 ============
async def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    # --new 强制开新会话；--resume <id> 恢复历史会话
    force_new = "--new" in sys.argv
    resume_id = None
    if "--resume" in sys.argv:
        idx = sys.argv.index("--resume")
        if idx + 1 < len(sys.argv):
            resume_id = sys.argv[idx + 1]

    client = OpenAI(api_key=load_api_key(), base_url="https://api.deepseek.com")

    # 关键改进：stdio_client 在整个对话期间保持开启，
    # 原版每次 run_agent 都重新拉起子进程，多轮下会重复启动 N 次
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(MCP_SERVER_SCRIPT)],
    )
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            mcp_list = await session.list_tools()
            mcp_names = {t.name for t in mcp_list.tools}
            tools = [v["schema"] for v in BUILTIN_TOOLS.values()] + mcp_tools_to_openai(mcp_list)
            print(f"[已加载] 内置工具：{list(BUILTIN_TOOLS)} | MCP 工具：{sorted(mcp_names)}")

            agent = Agent(client, tools, mcp_names, session)

            # 会话初始化三选一：恢复指定会话 → 沿用最近会话 → 开新会话
            resumed = False
            if resume_id:
                resumed = agent.load_session(resume_id)
                if not resumed:
                    print(f"[会话] 未找到 {resume_id}，改为新建")
            if not resumed and not force_new:
                # 默认行为：复用最近一次会话，实现跨进程的多轮对话
                existing = sorted(SESSION_DIR.glob("*.json")) if SESSION_DIR.exists() else []
                if existing:
                    resumed = agent.load_session(existing[-1].stem)

            if not resumed:
                agent.reset(new_session=True)
            print(f"[会话] {agent.session_id}（{len(agent.messages)} 条历史）"
                  f"（输入 /exit 退出，/reset 清空，/history 查看历史）\n")

            # --- 模式一：命令行单次提问 ---
            if args:
                query = " ".join(args).strip()
                print(f"\n你：{query}")
                print(f"\n助手：{await agent.chat(query)}")
                return

            # --- 模式二：交互式多轮 ---
            while True:
                try:
                    query = input("\n你：").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\n再见。")
                    break

                if not query:
                    continue
                if query in ("/exit", "/quit"):
                    print("再见。")
                    break
                if query == "/reset":
                    agent.reset(new_session=True)
                    print(f"[会话] 已重置为 {agent.session_id}")
                    continue
                if query == "/history":
                    print(f"[历史] {agent.stats()}")
                    continue

                print(f"\n助手：{await agent.chat(query)}")


if __name__ == "__main__":
    asyncio.run(main())
