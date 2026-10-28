#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "$0")" && pwd)"
backend_dir="$project_root/app/agent-runtime/backend"
frontend_dir="$project_root/app/agent-runtime/frontend"
rag_uv_cache_dir="$project_root/app/agent-runtime/.runtime/uv-cache"
skip_test=0

if [[ "${1:-}" == "--skip-test" ]]; then
  skip_test=1
elif [[ -n "${1:-}" ]]; then
  echo "Usage: bash init.sh [--skip-test]" >&2
  exit 2
fi

echo "[1/7] Checking required runtimes"
command -v python3.12 >/dev/null || { echo "Python 3.12 is required" >&2; exit 1; }
command -v uv >/dev/null || { echo "uv is required" >&2; exit 1; }
command -v node >/dev/null || { echo "Node.js is required" >&2; exit 1; }
command -v npm >/dev/null || { echo "npm is required" >&2; exit 1; }
python3.12 --version
node --version

echo "[2/7] Checking local configuration"
if [[ ! -f "$backend_dir/.env" ]]; then
  cp "$backend_dir/.env.example" "$backend_dir/.env"
  echo "Created backend/.env from the demo-only example; no secret was added."
else
  echo "backend/.env exists; leaving it unchanged."
fi

echo "[3/7] Synchronizing locked dependencies"
mkdir -p "$rag_uv_cache_dir"
(cd "$backend_dir" && UV_CACHE_DIR="$rag_uv_cache_dir" uv sync --frozen)
if [[ ! -d "$frontend_dir/node_modules" ]]; then
  (cd "$frontend_dir" && npm ci)
else
  echo "frontend/node_modules exists; skipping npm ci."
fi

echo "[4/7] Compiling backend"
(cd "$backend_dir" && .venv/bin/python -m compileall -q agent_server)

echo "[5/7] Validating workbench and harness (schema dry-run)"
bash "$project_root/scripts/init.sh"
python3.12 "$project_root/scripts/check_harness.py"

if [[ "$skip_test" -eq 0 ]]; then
  echo "[6/7] Running backend and frontend checks"
  (cd "$backend_dir" && .venv/bin/python -m pytest -q)
  (cd "$backend_dir" && .venv/bin/ruff check agent_server tests)
  (cd "$frontend_dir" && npm run typecheck)
  (cd "$frontend_dir" && npm run build)
else
  echo "[6/7] Tests skipped by --skip-test"
fi

echo "[7/7] Ready"
echo "[Next Steps] Read docs/exec-plans/progress.txt and execute exactly one pending task."
echo "This script never starts services or calls live NocoDB/model endpoints."
