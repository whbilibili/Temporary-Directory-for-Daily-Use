from __future__ import annotations

import argparse
import json
import os
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .adapters import NocoDBWriteCanary
from .mcp import MCPClient, MCPConnectionConfig


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run one controlled live-write canary in an isolated NocoDB Base"
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(os.environ["ABS_NOCODB_MCP_CONFIG"])
        if "ABS_NOCODB_MCP_CONFIG" in os.environ
        else None,
    )
    parser.add_argument("--base-id", default=os.getenv("ABS_NOCODB_BASE_ID"))
    parser.add_argument("--server-name", default=os.getenv("ABS_NOCODB_MCP_SERVER"))
    parser.add_argument("--expected-base-title", required=True)
    parser.add_argument("--enable-write", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--journal", type=Path)
    args = parser.parse_args()

    if args.config is None or not args.base_id:
        raise SystemExit("Provide --config and --base-id, or set the corresponding environment variables")
    if not args.enable_write or os.getenv("ABS_ENABLE_NOCODB_WRITE") != "YES":
        raise SystemExit(
            "Live write requires both --enable-write and ABS_ENABLE_NOCODB_WRITE=YES"
        )

    now = datetime.now(UTC)
    run_ref = f"abs-canary-{now.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(3)}"
    table_title = f"ABS_AGENT_DEMO_{now.strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(2).upper()}"
    journal_path = args.journal or Path(".runtime/nocodb-canary") / f"{run_ref}.jsonl"
    journal_path.parent.mkdir(parents=True, exist_ok=True)

    def checkpoint(event: dict[str, Any]) -> None:
        item = {"recorded_at": datetime.now(UTC).isoformat(), **event}
        with journal_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")
        journal_path.chmod(0o600)

    config = MCPConnectionConfig.from_toml(args.config, args.server_name)
    canary = NocoDBWriteCanary(
        MCPClient(config),
        args.base_id,
        args.expected_base_title,
        enabled=True,
        checkpoint=checkpoint,
    )
    evidence = canary.run(table_title, run_ref)
    rendered = json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered + "\n", encoding="utf-8")
    print(f"verified controlled canary: {table_title}")
    print(f"saved redacted evidence: {args.output}")
    print(f"saved private operation journal: {journal_path}")


if __name__ == "__main__":
    main()
