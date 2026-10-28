"""Structural checks, provenance and offline smoke. No paid model API calls."""
import hashlib
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evalkit.mock import load_json, Runtime
from evalkit.smoke import run_smoke
from jsonschema import Draft202012Validator


def main():
    cases = load_json("datasets/cases.json")
    tools = load_json("schemas/tools.json")
    evidence = load_json("knowledge/evidence.json")
    assert len(cases) == 450 and len({c["id"] for c in cases}) == 450
    assert sum(c["split"] == "开发" for c in cases) == 150
    assert sum(c["split"] == "留出" for c in cases) == 300
    assert len(tools) == 15
    for t in tools:
        Draft202012Validator.check_schema(t["function"]["parameters"])
        assert (ROOT / "tools" / (t["function"]["name"]+".py")).exists()
    assert len(evidence) == 28
    source = load_json("knowledge/sources.json")
    assert hashlib.sha256((ROOT / source["report"]).read_bytes()).hexdigest() == source["sha256"]
    for c in cases:
        assert c["user_turns"] and c["evaluation_only"]["checkpoints"]
        state = Runtime(c).state
        assert state["case_id"] == c["id"]
    results = [run_smoke(t["vars"]["case_id"]) for t in load_json("promptfoo/tests-smoke.json")]
    assert all(r["verdict"] == "smoke_pass" for r in results)
    output = {"status": "passed", "asset_checks": {"cases": 450, "tools": 15, "evidence": 28, "development": 150, "holdout": 300},
              "offline_smoke_cases": len(results), "real_candidate_models_called": False, "real_nocodb_called": False,
              "ttft_measured": False, "source_sha256_verified": True,
              "note": "结构和脚本化链路验证，不是模型质量结果；复杂声明式前置不等于完整状态机。"}
    (ROOT / "data/verification.json").write_text(json.dumps(output, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
