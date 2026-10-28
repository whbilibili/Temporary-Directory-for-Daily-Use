"""
tools.py —— LangGraph 智能体的工具层

设计要点（与项目原有 mcp_server.py 的对照）
- 原 mcp_server.py：工具跑在独立子进程，通过 JSON-RPC over stdio 通信，需要 agent 自己做进程管理。
- 本文件：用 LangChain 的 @tool 装饰器把函数直接注册为工具，**同进程调用**，
  零 IPC 开销。工具的 JSON Schema 由类型注解 + docstring 自动生成。

为什么不用 MCP：LangGraph 原生支持挂载 MCP 客户端（langchain-mcp-adapters），
但那需要额外起 MCP Server 进程。对原型阶段来说，同进程 @tool 更简单可靠。
等工具需要跨进程复用/跨团队共享时，再迁到 MCP server + adapters 即可。

所有工具都必须遵守：失败时返回「可读的错误字符串」而不是抛异常，
因为抛异常会导致整个 ReAct 循环中断，而 agent 看到错误文本后能自行换策略重试。
"""

from __future__ import annotations

import ast
import operator
from datetime import datetime, timezone, timedelta

from langchain_core.tools import tool

# 时区：中国标准时间 UTC+8。Python 标准库不含时区库，
# 这里用固定偏移避免为一个 demo 引入 zoneinfo 的数据文件依赖。
CN_TZ = timezone(timedelta(hours=8))


@tool
def get_current_time(timezone_offset_hours: int = 8) -> str:
    """获取当前的准确日期与时间。当用户问「现在几点」「今天几号」「今天星期几」
    或任何需要判断"当前时间"的场景时，必须调用本工具，禁止凭记忆或推测回答。

    Args:
        timezone_offset_hours: 相对 UTC 的时区偏移小时数，中国大陆用 8。
    """
    try:
        tz = timezone(timedelta(hours=timezone_offset_hours))
        now = datetime.now(tz)
        weekday_cn = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
        return (
            f"{now.year}年{now.month}月{now.day}日 "
            f"{weekday_cn[now.weekday()]} "
            f"{now.hour:02d}:{now.minute:02d}:{now.second:02d} (UTC+{timezone_offset_hours})"
        )
    except Exception as exc:  # noqa: BLE001
        return f"时间查询失败：{exc}"


@tool
def get_weather(city: str) -> str:
    """查询指定城市的实时天气。回答任何天气相关问题前必须调用本工具，
    严禁凭训练数据中的记忆编造天气。

    Args:
        city: 城市中文名，如「北京」「上海」「深圳」。
    """
    # 演示用离线数据。接真实 API 时替换此 dict 即可（如高德/和风天气 API）。
    mock = {
        "北京": {"condition": "晴", "temperature": 16, "wind": "北风 2 级", "humidity": 35},
        "上海": {"condition": "多云", "temperature": 21, "wind": "东风 3 级", "humidity": 62},
        "深圳": {"condition": "阵雨", "temperature": 27, "wind": "南风 2 级", "humidity": 78},
        "杭州": {"condition": "小雨", "temperature": 19, "wind": "东南风 2 级", "humidity": 81},
        "成都": {"condition": "阴", "temperature": 18, "wind": "北风 1 级", "humidity": 70},
    }
    data = mock.get(city.strip())
    if data is None:
        return (
            f"未收录「{city}」的天气数据。目前支持：{'、'.join(mock.keys())}。"
            f"请直接告知用户该城市暂无数据，不要编造。"
        )
    return (
        f"{city}：{data['condition']}，气温 {data['temperature']}°C，"
        f"{data['wind']}，相对湿度 {data['humidity']}%"
    )


# 用 AST 白名单求值实现安全计算器，而不是直接 eval()。
# eval 会执行任意代码，是明确的 RCE 漏洞，即便输入来自模型也不可接受。
_ALLOWED_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
# 幂运算（ast.Pow）与 pow() 函数**故意不放行**。
# 原因：`9**9**9` 会尝试构造约 3.8 亿位整数，实测耗尽 CPU 与内存导致进程被拖垮
# （本项目早期版本已踩过此坑，进程直接被 SIGKILL）。移除 pow() 是为防等价绕过。
_ALLOWED_FUNCS = {"abs": abs, "round": round, "min": min, "max": max, "sum": sum}

# 资源上限：任何中间结果超过阈值即中止，防止乘法连乘等组合爆炸
MAX_MAGNITUDE = 10**100
MAX_EXPR_LENGTH = 200


def _safe_eval(node: ast.AST) -> float:
    """递归计算 AST 节点，只放行常量/四则运算/少数内置函数。"""
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            if abs(node.value) > MAX_MAGNITUDE:
                raise ValueError("输入数值超出上限")
            return node.value
        raise ValueError(f"不支持的常量：{node.value!r}")
    if isinstance(node, ast.BinOp):
        # 幂运算显式拦截：即便将来误加回白名单，这里也能兜住
        if isinstance(node.op, ast.Pow):
            raise ValueError("出于安全考虑不支持幂运算（**）")
        if type(node.op) not in _ALLOWED_BINOPS:
            raise ValueError(f"不支持的运算符：{type(node.op).__name__}")
        result = _ALLOWED_BINOPS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
        if abs(result) > MAX_MAGNITUDE:
            raise ValueError("计算结果超出上限")
        return result
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_BINOPS:
        return _ALLOWED_BINOPS[type(node.op)](_safe_eval(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id not in _ALLOWED_FUNCS:
            raise ValueError(f"不支持的函数：{node.func.id}")
        if node.keywords:
            raise ValueError("函数不支持关键字参数")
        return _ALLOWED_FUNCS[node.func.id](*[_safe_eval(a) for a in node.args])
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_safe_eval(e) for e in node.elts]
    raise ValueError(f"不支持的表达式元素：{type(node).__name__}")


@tool
def calculator(expression: str) -> str:
    """计算数学表达式。做算术题时必须使用本工具，不要用心算给结果。
    支持 + - * / // % 与括号，以及 abs/round/min/max/sum。
    不支持幂运算（**）。

    Args:
        expression: 数学表达式字符串，如 "(1+2)*3 / 4"。
    """
    if len(expression) > MAX_EXPR_LENGTH:
        return f"表达式过长（{len(expression)} 字符），请拆分为多步计算。"
    try:
        tree = ast.parse(expression, mode="eval")
        result = _safe_eval(tree)
        if isinstance(result, float) and result.is_integer():
            result = int(result)
        return f"{expression} = {result}"
    except ZeroDivisionError:
        return "计算失败：除数不能为 0。"
    except Exception as exc:  # noqa: BLE001
        return f"计算失败：{exc}。仅支持 + - * / // % 与括号，以及 abs/round/min/max/sum。"


# 导出工具列表，绑定给 LLM 用
TOOLS = [get_current_time, get_weather, calculator]