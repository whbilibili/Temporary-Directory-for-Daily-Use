#!/usr/bin/env python3
"""Configure the local Hermes/Open WebUI stack without printing secrets."""

from __future__ import annotations

import json
import os
import re
import secrets
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
WORKSPACE = PROJECT.parents[1]
HERMES_HOME = Path(
    os.environ.get("HERMES_HOME", PROJECT / ".local" / "hermes")
)
NOCODB_TOML = WORKSPACE / "experiments" / "abs-agent-lab" / ".local" / "nocodb-mcp.toml"


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value
    return values


def write_env(path: Path, values: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"{key}={value}\n" for key, value in sorted(values.items()))
    path.write_text(body)
    path.chmod(0o600)


def read_nocodb_connection() -> tuple[str, str]:
    text = NOCODB_TOML.read_text()
    url_match = re.search(r'^url\s*=\s*"([^"]+)"', text, re.MULTILINE)
    key_match = re.search(r'x-api-key"\s*=\s*"([^"]+)"', text)
    if not url_match or not key_match:
        raise RuntimeError(f"Cannot parse NocoDB connection from {NOCODB_TOML}")
    return url_match.group(1), key_match.group(1)


def main() -> None:
    nocodb_url, nocodb_key = read_nocodb_connection()
    hermes_env_path = HERMES_HOME / ".env"
    hermes_env = read_env(hermes_env_path)
    api_key = hermes_env.get("API_SERVER_KEY") or secrets.token_urlsafe(36)
    hermes_env.update(
        {
            "API_SERVER_ENABLED": "true",
            "API_SERVER_HOST": "0.0.0.0",
            "API_SERVER_PORT": "8642",
            "API_SERVER_KEY": api_key,
            "API_SERVER_MODEL_NAME": "abs-agent",
            "NOCODB_MCP_API_KEY": nocodb_key,
        }
    )
    write_env(hermes_env_path, hermes_env)

    project_env = read_env(PROJECT / ".env")
    project_env.update(
        {
            "HERMES_API_KEY": api_key,
            "OPEN_WEBUI_PORT": project_env.get("OPEN_WEBUI_PORT", "3000"),
            "WEBUI_SECRET_KEY": project_env.get("WEBUI_SECRET_KEY")
            or secrets.token_hex(32),
        }
    )
    write_env(PROJECT / ".env", project_env)

    config_path = HERMES_HOME / "config.yaml"
    # JSON is valid YAML. Keeping this file JSON-shaped avoids adding a host-side
    # PyYAML dependency while remaining readable by Hermes.
    config = json.loads(config_path.read_text()) if config_path.exists() else {}
    if not isinstance(config, dict):
        raise RuntimeError(f"Unexpected Hermes config root in {config_path}")
    servers = config.setdefault("mcp_servers", {})
    servers["nocodb_abs_lab"] = {
        "url": nocodb_url,
        "headers": {"x-api-key": "${NOCODB_MCP_API_KEY}"},
        "enabled": True,
        "timeout": 120,
        "connect_timeout": 60,
        "supports_parallel_tool_calls": False,
        "trust": "untrusted",
        "tools": {
            "exclude": ["submitFeedback", "listBaseMembers"],
            "resources": False,
            "prompts": False,
        },
    }
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n")
    config_path.chmod(0o600)
    print("Configured Hermes API server, Open WebUI credentials, and NocoDB MCP.")
    print("Secrets were written to ignored files with mode 0600.")


if __name__ == "__main__":
    main()
