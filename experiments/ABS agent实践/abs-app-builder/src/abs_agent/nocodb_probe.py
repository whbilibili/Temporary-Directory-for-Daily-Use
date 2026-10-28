from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .adapters import NocoDBMCPProbe
from .mcp import MCPClient, MCPConnectionConfig


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a redacted, read-only NocoDB MCP capability probe")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(os.environ["ABS_NOCODB_MCP_CONFIG"]) if "ABS_NOCODB_MCP_CONFIG" in os.environ else None,
    )
    parser.add_argument("--base-id", default=os.getenv("ABS_NOCODB_BASE_ID"))
    parser.add_argument("--server-name", default=os.getenv("ABS_NOCODB_MCP_SERVER"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.config is None or not args.base_id:
        raise SystemExit("Provide --config and --base-id, or set ABS_NOCODB_MCP_CONFIG/ABS_NOCODB_BASE_ID")

    config = MCPConnectionConfig.from_toml(args.config, args.server_name)
    snapshot = NocoDBMCPProbe(MCPClient(config), args.base_id).probe()
    rendered = json.dumps(snapshot, ensure_ascii=False, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
        print(f"saved redacted snapshot: {args.output}")
    else:
        print(rendered)


if __name__ == "__main__":
    main()
