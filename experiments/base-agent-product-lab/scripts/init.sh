#!/usr/bin/env bash
set -eu
workbench_root="$(cd "$(dirname "$0")/.." && pwd)"
if ! command -v python3.12 >/dev/null 2>&1; then
  echo 'Python 3.12 is required; install a compatible interpreter with uv.' >&2
  exit 1
fi
python3.12 "$workbench_root/scripts/check_workbench.py"
