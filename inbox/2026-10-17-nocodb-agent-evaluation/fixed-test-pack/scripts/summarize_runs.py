"""Summarize statuses without counting missing/needs-review as passes."""
import argparse
import json
from collections import Counter
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    records = [json.loads(f.read_text()) for f in args.directory.glob("*.json")]
    online = [r for r in records if r.get("mode") == "online_candidate_with_mock_tools"]
    count = Counter(r.get("verdict", "needs_review") for r in online)
    repeats = Counter(r["case_id"] for r in online)
    all_cost = [r.get("cost") for r in online]
    same_currency = {c["currency"] for c in all_cost if c}
    cost = sum(c["amount"] for c in all_cost) if online and all(all_cost) and len(same_currency) == 1 else None
    print(json.dumps({"online_attempts": len(online), "unique_cases": len(repeats), "statuses": count,
        "passed_over_executed": count["pass"]/len(online) if online else None,
        "three_runs_all_pass_cases": sum(1 for cid,n in repeats.items() if n == 3 and all(r["verdict"] == "pass" for r in online if r["case_id"] == cid)),
        "known_complete_candidate_cost": cost, "cost_per_pass": cost/count["pass"] if cost is not None and count["pass"] else None,
        "ttft": "not_measured_non_streaming", "offline_smoke_excluded": len(records)-len(online),
        "note": "该目录可含多轮实验；正式比较应每轮单独目录，按冻结计划核对缺测。未复核状态不是通过。"}, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
