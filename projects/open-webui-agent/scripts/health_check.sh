#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"
set -a
source "$PROJECT_DIR/.env"
set +a

wait_for_service() {
  local service="$1"
  local probe="$2"
  local attempts=60

  for ((attempt = 1; attempt <= attempts; attempt++)); do
    if docker compose exec -T "$service" sh -lc "$probe" >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done

  echo "$service did not become healthy within 120 seconds." >&2
  docker compose logs --no-color --tail=80 "$service" >&2
  return 1
}

wait_for_service hermes \
  "python -c \"import urllib.request; urllib.request.urlopen('http://127.0.0.1:8642/health', timeout=5).read()\""
wait_for_service open-webui \
  "python -c \"import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=5).read()\""

# 从 Open WebUI 容器访问 Hermes，验证服务间网络、Bearer Token 和模型目录。
docker compose exec -T open-webui python -c \
  "import os, urllib.request; r=urllib.request.Request('http://hermes:8642/v1/models', headers={'Authorization': 'Bearer ' + os.environ['OPENAI_API_KEY']}); urllib.request.urlopen(r, timeout=10).read()"

# 使用 Hermes 自带诊断验证 NocoDB MCP 握手和工具发现。
docker compose exec -T hermes /opt/hermes/bin/hermes mcp test nocodb_abs_lab >/dev/null

echo "Hermes API, Open WebUI, internal authentication, and NocoDB MCP are healthy."
