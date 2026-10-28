"""Promptfoo custom Python provider; uses context.vars.case_id, never expected output."""
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evalkit.mock import load_json
from evalkit.runner import run_case, save_record
from evalkit.smoke import run_smoke


def call_api(prompt, options, context):
    config = options.get("config", {})
    case_id = context.get("vars", {}).get("case_id", str(prompt).strip())
    try:
        if config.get("mode") == "offline_smoke":
            record = run_smoke(case_id)
        else:
            config_path = Path(config.get("models_file", "config/models.local.json"))
            if not config_path.is_absolute():
                config_path = ROOT / config_path
            models = json.loads(config_path.read_text(encoding="utf-8"))["models"]
            alias = config.get("model_alias", "candidate-a")
            candidate = models[alias]
            judge_alias = config.get("judge_alias")
            judge = models[judge_alias] if judge_alias else None
            record = run_case(case_id, candidate, judge, config.get("knowledge_mode", "preloaded"))
            record["model_alias"] = alias
        record["promptfoo_context"] = {k: context.get(k) for k in ("evaluationId", "testCaseId", "repeatIndex")}
        relative = save_record(record, config.get("model_alias", "offline-smoke"))
        result = {"output": json.dumps(record, ensure_ascii=False), "cached": False, "metadata": {"trace_file": relative, "verdict": record["verdict"], "mode": record["mode"]}}
        if record["verdict"] == "error":
            result["error"] = "执行错误：" + (record.get("provider_error") or "请查看原始轨迹")
        if record.get("cost") and record["cost"]["currency"] == "USD":
            result["cost"] = record["cost"]["amount"]
        usage = record.get("usage", [])
        if usage and all(u and "prompt_tokens" in u and "completion_tokens" in u for u in usage):
            result["tokenUsage"] = {"prompt": sum(u["prompt_tokens"] for u in usage), "completion": sum(u["completion_tokens"] for u in usage), "total": sum(u.get("total_tokens", u["prompt_tokens"]+u["completion_tokens"]) for u in usage), "numRequests": len(usage)}
        return result
    except (ValueError, KeyError, StopIteration, FileNotFoundError) as exc:
        return {"error": f"评测准备失败：{type(exc).__name__}。检查case_id、模型配置文件与依赖；未运行不算通过。"}
