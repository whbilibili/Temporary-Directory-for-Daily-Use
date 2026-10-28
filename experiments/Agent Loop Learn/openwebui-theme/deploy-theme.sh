#!/usr/bin/env bash
# Open WebUI 主题部署说明
#
# 当前架构（已改为 bind mount，2026-10-13）
# ------------------------------------------------------
# 主题文件位置：<项目>/theme/custom.css
# 挂载方式：docker-compose.yml 中 bind mount 到容器内官方注入点
#   - ./theme/custom.css:/app/backend/open_webui/static/custom.css:ro
#
# 因此：
#   改完 CSS 只需浏览器刷新（Cmd+Shift+R），**不需要重启容器**
#   容器重建后样式自动生效，不需要任何额外操作
#
# 注入点依据：Open WebUI v0.11.4 的 index.html 中已内置
#   <link rel="stylesheet" href="/static/custom.css" />
#
# 历史踩坑记录：
#   网上文章（含多篇 CSDN）称可配 WEBUI_CUSTOM_CSS_URL，
#   但 v0.11.4 的 config.py / routers / utils / 前端产物中均无 custom_css 字段，
#   数据库 config 表 352 项也无相关键。此方式在本版本无效，不要再尝试。

set -euo pipefail

PROJECT_DIR="/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/projects/open-webui-agent"
CSS="$PROJECT_DIR/theme/custom.css"

if [[ ! -f "$CSS" ]]; then
  echo "错误：找不到 $CSS"
  exit 1
fi

echo "① 检查 compose 挂载配置"
grep -A2 "custom.css" "$PROJECT_DIR/docker-compose.yml" | head -3

echo
echo "② 校验 CSS 语法"
/Users/wanghong/.workbuddy/binaries/python/versions/3.13.12/bin/python3 - "$CSS" <<'PY'
import sys
s = open(sys.argv[1], encoding='utf-8').read()
ok = s.count('{') == s.count('}') and s.count('(') == s.count(')')
print(f"   括号配平: {'OK' if ok else 'FAIL'}  规则数: {s.count('{')}")
sys.exit(0 if ok else 1)
PY

echo
echo "③ 校验挂载与内容一致性"
LOCAL_MD5=$(md5 -q "$CSS")
CONTAINER_MD5=$(docker exec abs-agent-open-webui md5sum /app/backend/open_webui/static/custom.css 2>/dev/null | awk '{print $1}')
if [[ "$LOCAL_MD5" == "$CONTAINER_MD5" ]]; then
  echo "   一致 ($LOCAL_MD5)"
else
  echo "   不一致！需执行 docker compose up -d 重建容器"
  exit 1
fi

echo
echo "④ 验证 HTTP 端点"
curl -s -o /dev/null -w "   /static/custom.css → HTTP %{http_code}  size=%{size_download}\n" \
  --max-time 10 http://localhost:3000/static/custom.css

echo
echo "完成。浏览器强制刷新（Cmd+Shift+R / Ctrl+Shift+R）即可看到效果。"
echo "改CSS 不需要重启容器。"