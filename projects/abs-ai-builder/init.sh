#!/usr/bin/env bash
set -euo pipefail

root_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
cd -- "$root_dir"

skip_test=0
if [[ $# -gt 1 ]]; then
  printf '%s\n' 'Usage: ./init.sh [--skip-test]' >&2
  exit 2
fi
case "${1:-}" in
  '') ;;
  --skip-test) skip_test=1 ;;
  -h|--help)
    printf '%s\n' 'Usage: ./init.sh [--skip-test]' 'Validates project tooling, a temporary SQLite schema, unit tests and builds.'
    exit 0 ;;
  *) printf 'Unknown option: %s\n' "$1" >&2; exit 2 ;;
esac

# Toolchain checks run even when the repository only contains planning artifacts.
for tool in node npm python3.12 uv; do
  if ! command -v "$tool" >/dev/null; then
    printf 'Missing tool: %s\n' "$tool" >&2
    exit 1
  fi
done
node -e 'const [major, minor] = process.versions.node.split(".").map(Number); if (major < 20 || (major === 20 && minor < 19)) { console.error("Node.js 20.19+ required"); process.exit(1) }'
npm_version=$(npm --version)
if [[ ${npm_version%%.*} -lt 10 ]]; then
  printf '%s\n' 'npm 10+ required' >&2
  exit 1
fi
python3.12 -c 'import sys; assert sys.version_info[:2] == (3, 12), "Python 3.12 required"'
printf 'Toolchain: Node %s, npm %s, %s, %s\n' "$(node --version)" "$npm_version" "$(python3.12 --version)" "$(uv --version)"

if [[ ! -f backend/pyproject.toml && ! -f web/package.json ]]; then
  printf '%s\n' 'Planning scaffold only. Dependency, type, database, test and build checks were skipped.'
  printf '%s\n' '[Next Steps] Read AGENTS.md and start INFRA-001.'
  exit 0
fi

for required in backend/pyproject.toml backend/uv.lock backend/alembic.ini web/package.json web/package-lock.json; do
  if [[ ! -f $required ]]; then
    printf 'Scaffold incomplete: missing %s\n' "$required" >&2
    exit 1
  fi
done

# Populate missing local configuration with safe defaults. Existing values are preserved.
if [[ ! -e .env.local && ! -e .env ]]; then
  (
    umask 077
    set -o noclobber
    cat > .env.local <<'ENV'
ABS_BACKEND_ORIGIN=http://127.0.0.1:8000
ABS_WEB_ORIGIN=http://127.0.0.1:3000
ABS_NOCODB_TARGET_MODE=disabled
ABS_ENABLE_NOCODB_WRITE=0
ENV
  )
fi

# Offline commands use disposable stores and a validation flag that disables all external calls.
check_dir=$(mktemp -d "${TMPDIR:-/tmp}/abs-builder-validation.XXXXXX")
trap 'rm -rf -- "$check_dir"' EXIT
export ABS_VALIDATION_ONLY=1
export ABS_ENABLE_NOCODB_WRITE=0
export ABS_NOCODB_TARGET_MODE=disabled
export ABS_DATABASE_PATH="$check_dir/validation.sqlite3"
export ABS_CHECKPOINT_PATH="$check_dir/checkpoints.sqlite3"
export NEXT_TELEMETRY_DISABLED=1
export UV_PROJECT_ENVIRONMENT="$root_dir/backend/.venv"

# Install locked dependencies only when the corresponding local directories are absent.
if [[ ! -d web/node_modules ]]; then
  npm --prefix web ci
fi
if [[ ! -x backend/.venv/bin/pytest ]]; then
  (cd backend && uv sync --locked --group dev)
fi

# Check the TypeScript contract and verify migrations on an isolated local SQLite file.
npm --prefix web run api:check
npm --prefix web run typecheck
(cd backend && uv run --locked --no-sync alembic upgrade head && uv run --locked --no-sync alembic check)
python3.12 - "$ABS_DATABASE_PATH" <<'PY'
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

database_uri = Path(sys.argv[1]).resolve().as_uri() + "?mode=ro"
with closing(sqlite3.connect(database_uri, uri=True)) as connection:
    assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    assert not connection.execute("PRAGMA foreign_key_check").fetchall()
    assert connection.execute("SELECT version_num FROM alembic_version").fetchone()
PY

# Run offline unit tests unless explicitly skipped.
if [[ $skip_test -eq 0 ]]; then
  (cd backend && uv run --locked --no-sync pytest -q -m 'not nocodb_live and not model_live')
  npm --prefix web test
else
  printf '%s\n' 'Offline tests skipped by request.'
fi

# Validate build outputs locally. The Python packages are written to the temporary directory.
(cd backend && uv build --out-dir "$check_dir/dist")
npm --prefix web run build
printf '%s\n' '[Next Steps] See AGENTS.md for visual checks and the separately authorized live acceptance.'
