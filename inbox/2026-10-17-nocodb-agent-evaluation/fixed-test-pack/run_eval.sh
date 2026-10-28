#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo '缺少项目Python环境，请先按README安装.venv。' >&2
  exit 1
fi
exec .venv/bin/python scripts/run_eval.py "$@"
