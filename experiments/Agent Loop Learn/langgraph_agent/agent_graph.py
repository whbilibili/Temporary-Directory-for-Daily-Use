"""
agent_graph.py —— LangGraph 图定义（ReAct 循环 + 记忆）

架构（对应本项目 agent.py 手写的 Agent Loop）
─────────────────────────────────────────────────────────
原 agent.py：手写 while 循环，messages 用 add_messages 归约，自己判断 tool_calls。
本文件：把同样的循环交给 LangGraph 的 StateGraph 声明式表达。

    ┌──────────┐  有 tool_calls?  ┌────────┐
    │  agent   │ ────yes───────→ │ tools  │
    │ (调用LLM) │ ←────no─────── │(执行)  │
    └──────────┘                 └────────┘
         ↑ 递归上限内自循环，直到无 tool_calls

关键 API（LangGraph 1.x）：
- StateGraph(State)：声明状态结构
- add_node / add_edge / add_conditional_edges：声明拓扑
- compile(checkpointer=...)：编译为可执行图，checkpointer 负责跨请求记忆
"""

from __future__ import annotations

import os
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import BaseMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langchain_openai import ChatOpenAI

from tools import TOOLS

# ── 配置 ──────────────────────────────────────────────────────────────
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
# 实际可用模型（/v1/models 校验过）：deepseek-v4-pro / deepseek-flash
MODEL_PRO = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-pro")
MODEL_FLASH = os.getenv("DEEPSEEK_MODEL_FAST", "deepseek-flash")

SYSTEM_PROMPT = """你是一个严谨、务实的智能体助手。

行为准则：
1. 涉及时间、天气、计算的问题，必须调用对应工具获取真实数据，禁止凭记忆编造。
2. 工具返回错误时，如实告知用户错误原因，不要重试掩盖。
3. 回答简洁、结构化：先给结论，再给依据。不要用空话套话。
4. 不确定的事情直接说不确定，不要给出看似精确的猜测。
"""


def build_llm(model: str | None = None, temperature: float = 0.3) -> ChatOpenAI:
    """构造绑定了工具的 DeepSeek 客户端。

    DeepSeek 走 OpenAI 兼容协议，因此直接用 ChatOpenAI + base_url，
    无需 deepseek 官方 SDK。
    """
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("缺少环境变量 DEEPSEEK_API_KEY，请在 .env 中配置")
    return ChatOpenAI(
        model=model or MODEL_PRO,
        api_key=api_key,
        base_url=DEEPSEEK_BASE_URL,
        temperature=temperature,
        timeout=60,
        max_retries=2,
    ).bind_tools(TOOLS)


# ── 状态定义 ──────────────────────────────────────────────────────────
class AgentState(TypedDict):
    # add_messages 归约器：追加消息而非整体覆盖，自动合并同 id 的消息，
    # 并把 OpenAI 的 {"role","content"} 字典转成 BaseMessage 对象。
    messages: Annotated[list[BaseMessage], add_messages]


# ── 节点 ──────────────────────────────────────────────────────────────
def make_agent_node(model: str | None = None):
    llm = build_llm(model)

    def agent(state: AgentState) -> dict:
        # system 消息只在首轮注入：若历史里已有 system 就不重复追加，
        # 否则每轮对话都会累积重复的 system prompt，浪费 token 且可能干扰模型。
        has_system = any(m.type == "system" for m in state["messages"])
        messages = (
            state["messages"]
            if has_system
            else [{"role": "system", "content": SYSTEM_PROMPT}, *state["messages"]]
        )
        return {"messages": [llm.invoke(messages)]}

    return agent


def route_after_agent(state: AgentState) -> Literal["tools", "__end__"]:
    """条件边：模型是否请求调用工具。"""
    last = state["messages"][-1]
    return "tools" if getattr(last, "tool_calls", None) else "__end__"


def build_graph(model: str | None = None, checkpointer=None):
    """编译并返回可执行图。checkpointer 为 None 时无跨请求记忆。"""
    g = StateGraph(AgentState)
    g.add_node("agent", make_agent_node(model))
    g.add_node("tools", ToolNode(TOOLS))  # 内置 ReAct 工具执行节点

    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", route_after_agent, {"tools": "tools", "__end__": END})
    g.add_edge("tools", "agent")  # 工具结果回灌给模型 → 形成 ReAct 循环

    # recursion_limit 防止模型陷入工具调用死循环（如反复调同一个工具）。
    return g.compile(checkpointer=checkpointer)