"""
agent.py —— 最小 Agent Loop 实现（DeepSeek + 内置工具 + MCP + Skill）

运行方式：
    python agent.py "北京现在几点了？天气怎么样？"

架构总览：
    用户输入 → 拼装 messages（系统提示 + Skill 注入 + 用户问题）
             → 调 DeepSeek → 模型决定：直接回答 / 调用工具
             → 若调用工具：分发到内置工具或 MCP 工具，结果回填 messages，再次调模型
             → 循环直到模型给出最终回答（或达到最大轮数）
"""
import asyncio
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from openai import OpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# ---------------- 基础配置 ----------------
BASE_DIR = Path(__file__).resolve().parent          # 本脚本所在目录
KEY_FILE = BASE_DIR / "deepseek-key.rtf"            # API Key 文件
SKILLS_DIR = BASE_DIR / "skills"                    # 技能目录
MCP_SERVER_SCRIPT = BASE_DIR / "mcp_server.py"      # MCP 服务端脚本
MAX_TURNS = 10                                      # 最大循环轮数，防止死循环


# ============ 1. 加载 API Key ============
def load_api_key() -> str:
    """优先读环境变量 DEEPSEEK_API_KEY；否则从 rtf 文件中用正则提取 sk- 开头的 key"""
    key = os.environ.get("DEEPSEEK_API_KEY")
    if key:
        return key.strip()
    if KEY_FILE.exists():
        # rtf 文件含富文本标记，直接用正则抠出 sk-xxxx 形式的 key
        text = KEY_FILE.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"sk-[A-Za-z0-9]{16,}", text)
        if m:
            return m.group(0)
    raise RuntimeError("未找到 API Key：请设置环境变量 DEEPSEEK_API_KEY，或确认 deepseek-key.rtf 存在")


# ============ 2. Skill：加载与匹配 ============
def load_skills() -> list:
    """扫描 skills/*/SKILL.md，解析 frontmatter（name/description/triggers）和正文"""
    skills = []
    for skill_md in SKILLS_DIR.glob("*/SKILL.md"):
        raw = skill_md.read_text(encoding="utf-8")
        # frontmatter 是文件头被 --- 包裹的元数据块
        m = re.match(r"^---\s*\n(.*?)\s*\n---\s*\n(.*)$", raw, re.S)
        if not m:
            continue
        meta, body = m.groups()
        triggers = [
            line.split(":", 1)[1].strip()
            for line in meta.splitlines()
            if line.lower().startswith("triggers")
        ]
        # triggers 是逗号分隔的触发词列表
        words = [w.strip() for t in triggers for w in t.split(",") if w.strip()]
        skills.append({"name": skill_md.parent.name, "body": body.strip(), "triggers": words})
    return skills


def match_skills(query: str, skills: list) -> str:
    """用户问题命中触发词的技能，其正文会被注入系统提示词；未命中则不注入"""
    matched = [s for s in skills if any(w.lower() in query.lower() for w in s["triggers"])]
    if not matched:
        return ""
    blocks = [f"\n# 已加载技能：{s['name']}\n{s['body']}" for s in matched]
    return "\n".join(blocks)


# ============ 3. 内置工具（本地 Python 函数） ============
def get_current_time() -> str:
    """返回当前日期时间"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S %A")


def calculate(expression: str) -> str:
    """计算一个算术表达式。

    安全说明：绝不能对用户可控输入直接用 eval。三道防护：
      1. 字符白名单——只放行数字、四则运算符、括号
      2. 禁止 ** 幂运算——`9**9**9` 会让进程被 SIGKILL（实测退出码 137）
      3. 长度与结果位数上限——防止构造超大数字耗尽内存/CPU
    生产环境建议进一步改用 ast 解析，彻底移除 eval。
    """
    if len(expression) > 100:
        return f"表达式过长（{len(expression)} 字符，上限 100）"
    # ** 是 Python 幂运算符，9**9**9 这样的输入会耗尽资源，必须在 eval 前拦掉
    if "**" in expression:
        return "不支持幂运算（**）"
    if not re.fullmatch(r"[0-9+\-*/().\s]+", expression):
        return f"非法表达式：{expression}"
    try:
        result = eval(expression)
        # 结果位数过大说明是构造的算术炸弹（如 9**(9**9)）
        if abs(result) > 10**100:
            return "计算结果过大，已拒绝返回"
        return f"{expression} = {result}"
    except Exception as e:
        return f"计算失败：{e}"


# 内置工具注册表：OpenAI 格式的 schema + 对应的可执行函数
BUILTIN_TOOLS = {
    "get_current_time": {
        "schema": {
            "type": "function",
            "function": {
                "name": "get_current_time",
                "description": "获取当前的日期、时间和星期",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        "fn": get_current_time,
    },
    "calculate": {
        "schema": {
            "type": "function",
            "function": {
                "name": "calculate",
                "description": "计算算术表达式，如 '12*8+5'。仅支持数字和四则运算",
                "parameters": {
                    "type": "object",
                    "properties": {"expression": {"type": "string", "description": "算术表达式"}},
                    "required": ["expression"],
                },
            },
        },
        "fn": calculate,
    },
}


# ============ 4. MCP 工具：格式转换 ============
def mcp_tools_to_openai(mcp_tool_list) -> list:
    """把 MCP 协议的工具定义转换成 DeepSeek（OpenAI 兼容）的 tools 格式
    注意：mcp 1.x 中字段叫 inputSchema（驼峰），2.x 改为 input_schema（蛇形）"""
    result = []
    for t in mcp_tool_list.tools:
        result.append({
            "type": "function",
            "function": {
                "name": t.name,
                "description": (t.description or "").strip(),
                # MCP 的 inputSchema 本身就是 JSON Schema，可直接透传
                "parameters": t.input_schema or {"type": "object", "properties": {}},
            },
        })
    return result


def mcp_result_to_text(result) -> str:
    """把 MCP 调用结果（content 块列表）压成纯文本，回填给模型"""
    parts = [c.text for c in result.content if hasattr(c, "text")]
    return "\n".join(parts) if parts else str(result)


# ============ 5. Agent Loop 本体 ============
async def run_agent(query: str) -> str:
    # --- 5.1 初始化 DeepSeek 客户端（OpenAI 兼容接口）---
    client = OpenAI(api_key=load_api_key(), base_url="https://api.deepseek.com")

    # --- 5.2 启动 MCP server 子进程，建立 stdio 会话 ---
    server_params = StdioServerParameters(
        command=sys.executable,          # 用当前解释器启动子进程，保证依赖一致
        args=[str(MCP_SERVER_SCRIPT)],
    )
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()                       # MCP 握手
            mcp_list = await session.list_tools()            # 动态发现工具

            # --- 5.3 汇总工具清单：内置 + MCP ---
            tools = [v["schema"] for v in BUILTIN_TOOLS.values()] + mcp_tools_to_openai(mcp_list)
            mcp_names = {t.name for t in mcp_list.tools}
            print(f"[已加载] 内置工具：{list(BUILTIN_TOOLS)} | MCP 工具：{sorted(mcp_names)}")

            # --- 5.4 拼装初始 messages：系统提示 + Skill 注入 + 用户问题 ---
            system_prompt = (
                "你是一个务实的中文助手。需要客观数据（时间/天气/计算）时，"
                "必须调用工具获取，禁止编造。" + match_skills(query, load_skills())
            )
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query},
            ]

            # --- 5.5 循环：调模型 → 有工具调用就执行并回填 → 再调模型 ---
            for turn in range(1, MAX_TURNS + 1):
                resp = client.chat.completions.create(
                    model="deepseek-chat",
                    messages=messages,
                    tools=tools,
                )
                msg = resp.choices[0].message

                # 情况 A：模型不再要求调用工具 → 拿到最终回答，退出循环
                if not msg.tool_calls:
                    return msg.content

                # 情况 B：模型要求调用一个或多个工具
                messages.append(msg)  # 先把带 tool_calls 的助手消息记入历史
                for tc in msg.tool_calls:
                    name = tc.function.name
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}

                    # 分发：内置工具直接调本地函数；否则走 MCP 会话
                    if name in BUILTIN_TOOLS:
                        output = str(BUILTIN_TOOLS[name]["fn"](**args))
                    elif name in mcp_names:
                        r = await session.call_tool(name, args)
                        output = mcp_result_to_text(r)
                    else:
                        output = f"未知工具：{name}"

                    print(f"[Turn {turn}] 调用工具 {name}({args}) → {output}")
                    # 工具结果以 role=tool 消息回填，供下一轮模型阅读
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": output,
                    })

            return "已达到最大循环轮数，强制退出。"


async def main():
    # 从命令行参数取问题；没有参数则进入交互式输入
    query = " ".join(sys.argv[1:]).strip()
    if not query:
        query = input("请输入你的问题：").strip()

    answer = await run_agent(query)
    print("\n===== 最终回答 =====")
    print(answer)


if __name__ == "__main__":
    asyncio.run(main())
