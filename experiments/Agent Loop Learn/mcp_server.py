"""
mcp_server.py —— 最小 MCP Server（独立进程，通过 stdio 与 agent 通信）

MCP（Model Context Protocol）的核心思想：
把"工具"从 agent 主程序中解耦出去，变成一个独立进程/服务，
agent 通过标准协议（JSON-RPC over stdio）动态发现并调用它的工具。

本服务提供 1 个工具：get_weather(city) —— 返回模拟天气数据。
运行方式：不需要手动运行，agent.py 会作为子进程自动拉起本文件。

注意：这里使用 mcp 2.x 的 API（MCPServer）。mcp 1.x 中该类叫 FastMCP，
即 `from mcp.server.fastmcp import FastMCP`，用法完全一致，仅类名不同。
"""
from mcp.server import MCPServer

# 创建一个 MCP 服务实例，名称为 "weather-server"
mcp = MCPServer("weather-server")

# 模拟的天气数据源（真实场景中这里应调用天气 API 或数据库）
MOCK_WEATHER = {
    "北京": {"condition": "晴", "temperature": 16, "wind": "北风2级"},
    "上海": {"condition": "多云", "temperature": 21, "wind": "东风3级"},
    "深圳": {"condition": "阵雨", "temperature": 27, "wind": "南风2级"},
}


# @mcp.tool() 装饰器把普通函数注册为 MCP 工具；
# 函数签名和 docstring 会被自动转成 JSON Schema，供模型理解如何调用
@mcp.tool()
def get_weather(city: str) -> str:
    """查询指定城市的天气。city 为城市名，如：北京"""
    data = MOCK_WEATHER.get(city)
    if data is None:
        return f"未收录 {city} 的天气数据，目前支持：{'、'.join(MOCK_WEATHER)}"
    return f"{city}：{data['condition']}，气温 {data['temperature']}°C，{data['wind']}"


if __name__ == "__main__":
    # 默认以 stdio 模式运行：父进程（agent）通过标准输入输出与它通信
    mcp.run()
