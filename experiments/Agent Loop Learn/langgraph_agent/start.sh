#!/usr/bin/env bash
# 一键启动 LangGraph 网关
#
# 用法：
#   ./start.sh              # 前台启动（Ctrl+C 停止）
#   ./start.sh daemon       # 后台启动，日志写入 gateway.log
#   ./start.sh stop         # 停止后台进程
#   ./start.sh test         # 跑一遍冒烟测试
#
# 关键点：必须以 0.0.0.0 监听。若绑 127.0.0.1，
# Docker 里的 Open WebUI 容器无法通过 host.docker.internal 访问。

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

PYTHON="../.venv-langgraph/bin/python"
PORT="${PORT:-8200}"

if [[ ! -x "$PYTHON" ]]; then
  echo "错误：找不到虚拟环境 $PYTHON"
  echo "请先执行：../.venv-langgraph/bin/pip install langgraph langchain-openai fastapi uvicorn[standard] python-dotenv"
  exit 1
fi

if [[ ! -f .env ]]; then
  echo "错误：缺少 .env 文件"
  echo "请执行：cp .env.example .env 并填入 DEEPSEEK_API_KEY"
  exit 1
fi

case "${1:-}" in
  stop)
    pkill -f "python server.py" && echo "已停止" || echo "未找到运行中的进程"
    ;;

  daemon)
    nohup "$PYTHON" server.py > gateway.log 2>&1 &
    echo "已在后台启动（PID $!），日志：$DIR/gateway.log"
    sleep 3
    curl -sf "http://localhost:$PORT/health" && echo || echo "启动失败，请查看 gateway.log"
    ;;

  test)
    echo "— 健康检查 —"
    curl -sf "http://localhost:$PORT/health" && echo
    echo "— 模型列表 —"
    curl -sf "http://localhost:$PORT/v1/models" && echo
    echo "— 对话测试 —"
    curl -sf --max-time 90 "http://localhost:$PORT/v1/chat/completions" \
      -H "Content-Type: application/json" \
      -d '{"model":"deepseek-v4-pro","user":"smoke-test","messages":[{"role":"user","content":"现在几点？"}]}'
    echo
    ;;

  *)
    echo "启动网关 → http://0.0.0.0:$PORT"
    echo "Open WebUI 连接地址：http://host.docker.internal:$PORT/v1"
    PORT="$PORT" exec "$PYTHON" server.py
    ;;
esac