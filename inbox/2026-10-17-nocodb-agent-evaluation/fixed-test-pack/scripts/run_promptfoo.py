"""Launch the installed Promptfoo with a compatible Node and this Python environment."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def preflight(args):
    """Check local JSON configuration and inherited keys before starting paid runs."""
    if not args or args[0] != "eval":
        return
    paths = []
    for index, arg in enumerate(args):
        if arg in ("--config", "-c") and index + 1 < len(args):
            paths.append(args[index + 1])
        elif arg.startswith("--config="):
            paths.append(arg.split("=", 1)[1])
    problems = []
    for name in paths:
        config_path = Path(name)
        if not config_path.is_absolute():
            config_path = ROOT / config_path
        if config_path.suffix != ".json":
            continue  # This pack generates JSON; Promptfoo handles other formats itself.
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
            for provider in config.get("providers", []):
                if not isinstance(provider, dict):
                    continue
                options = provider.get("config", {})
                if options.get("mode") != "online":
                    continue
                models_path = Path(options.get("models_file", "config/models.local.json"))
                if not models_path.is_absolute():
                    models_path = ROOT / models_path
                models = json.loads(models_path.read_text(encoding="utf-8"))["models"]
                for alias in (options.get("model_alias", "candidate-a"), options.get("judge_alias")):
                    if not alias:
                        continue
                    if alias not in models:
                        problems.append("模型别名未在models文件中定义，请核对model_alias/judge_alias")
                        continue
                    model = models[alias]
                    if not model.get("require_api_key", True):
                        continue
                    env_name = model.get("api_key_env", "EVAL_CANDIDATE_API_KEY")
                    if not isinstance(env_name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", env_name):
                        problems.append("api_key_env必须填写环境变量名，不是密钥值")
                    elif not os.environ.get(env_name, "").strip():
                        problems.append("缺少环境变量：" + env_name)
        except (OSError, ValueError, KeyError, TypeError):
            problems.append("无法读取JSON评测配置或models文件，请检查文件路径和格式")
    if problems:
        raise SystemExit("启动前检查未通过（没有启动评测）：\n- " + "\n- ".join(dict.fromkeys(problems)) + "\n请在运行本命令的同一个终端设置并export这些变量；配置网页只保存变量名。")


def main():
    args = sys.argv[1:]
    if args == ["smoke"]:
        args = ["eval", "--config", "promptfoo/config-offline-smoke.json", "--no-cache"]
    elif not args:
        args = ["--help"]
    preflight(args)
    local = ROOT / "config/runtime.local.json"
    settings = json.loads(local.read_text()) if local.exists() else {}
    node = settings.get("node") or shutil.which("node")
    if not node:
        raise SystemExit("未找到Node，请安装Node 22.22+或在config/runtime.local.json设置node路径。")
    version = subprocess.check_output([node, "--version"], text=True).strip().lstrip("v")
    if tuple(map(int, version.split(".")[:2])) < (22, 22):
        raise SystemExit("当前Node版本"+version+"低于22.22；请切换版本或在config/runtime.local.json设置兼容node路径。")
    package = ROOT / "node_modules/promptfoo/package.json"
    if not package.exists():
        raise SystemExit("尚未安装Promptfoo，请先在包目录运行npm ci。")
    info = json.loads(package.read_text())
    binary = info["bin"]["promptfoo"] if isinstance(info["bin"], dict) else info["bin"]
    environment = {**os.environ, "PATH": str(Path(node).parent)+os.pathsep+os.environ.get("PATH", ""),
                   "PROMPTFOO_PYTHON": sys.executable, "PROMPTFOO_CONFIG_DIR": str(ROOT / ".promptfoo"),
                   "PROMPTFOO_DISABLE_TELEMETRY": "1"}
    raise SystemExit(subprocess.call([node, str(package.parent / binary), *args], cwd=ROOT, env=environment))


if __name__ == "__main__": main()
