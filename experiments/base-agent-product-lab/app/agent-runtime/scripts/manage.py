#!/usr/bin/env python3
"""Start/stop only this runtime's own process groups; no global service changes."""
import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".runtime"


def running(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def owned(pid, marker):
    result = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True)
    return marker in result.stdout


def status():
    for name, url in [("backend", "http://127.0.0.1:8100/health"),
                      ("frontend", "http://127.0.0.1:3100")]:
        try:
            with urlopen(url, timeout=2) as response:
                print(f"{name}: HTTP {response.status} — {url}")
        except OSError:
            print(f"{name}: unavailable — {url}")


def stop():
    for name in ["frontend", "backend"]:
        path = STATE / f"{name}.json"
        if not path.exists():
            continue
        data = json.loads(path.read_text())
        if running(data["pid"]):
            if not owned(data["pid"], data["marker"]):
                raise SystemExit(f"Refusing to stop unrecognized process for {name}")
            os.killpg(data["pid"], signal.SIGTERM)
            for _ in range(50):
                if not running(data["pid"]) or not owned(data["pid"], data["marker"]):
                    break
                time.sleep(.1)
            else:
                raise SystemExit(f"{name} is still stopping; retry after a few seconds")
        path.unlink()
        print(f"Stopped {name}")


def start():
    STATE.mkdir(exist_ok=True)
    for name in ["backend", "frontend"]:
        path = STATE / f"{name}.json"
        if path.exists() and running(json.loads(path.read_text())["pid"]):
            raise SystemExit("Runtime is already running; use status or stop first.")
    for port in [8100, 3100]:
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                raise SystemExit(f"Port {port} is occupied; existing services left untouched.")
    python = ROOT / "backend/.venv/bin/python"
    next_cli = ROOT / "frontend/node_modules/next/dist/bin/next"
    node = shutil.which("node")
    if not python.exists() or not next_cli.exists() or not node:
        raise SystemExit("Install backend/frontend dependencies first.")
    if not (ROOT / "frontend/.next/BUILD_ID").exists():
        raise SystemExit("Run npm run build in frontend first.")
    specs = [
        ("backend", ROOT / "backend", [str(python), "-m", "uvicorn", "agent_server.main:app", "--host", "127.0.0.1", "--port", "8100"], "agent_server.main:app"),
        ("frontend", ROOT / "frontend", [node, str(next_cli), "start", "--hostname", "127.0.0.1", "--port", "3100"], "next-server"),
    ]
    try:
        for name, cwd, command, marker in specs:
            with (STATE / f"{name}.log").open("a") as log:
                proc = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL,
                                        stdout=log, stderr=log, start_new_session=True,
                                        env={**os.environ, "NEXT_TELEMETRY_DISABLED": "1"})
            (STATE / f"{name}.json").write_text(json.dumps({"pid": proc.pid, "marker": marker}))
            time.sleep(.3)
            if proc.poll() is not None:
                raise RuntimeError(f"{name} failed to start; inspect .runtime/{name}.log")
        for url in ["http://127.0.0.1:8100/health", "http://127.0.0.1:3100"]:
            for attempt in range(30):
                try:
                    with urlopen(url, timeout=2) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(.5)
            else:
                raise RuntimeError(f"Service readiness failed: {url}")
    except (RuntimeError, OSError):
        stop()
        raise
    status()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "stop", "status"])
    args = parser.parse_args()
    {"start": start, "stop": stop, "status": status}[args.action]()
