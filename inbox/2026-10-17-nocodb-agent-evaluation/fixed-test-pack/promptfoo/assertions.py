"""No generic text keyword can declare a semantic case passed."""
import json


def get_assert(output, context):
    try:
        record = json.loads(output) if isinstance(output, str) else output
    except ValueError:
        return {"pass": False, "score": 0, "reason": "评测输出不是合法轨迹JSON"}
    if record.get("mode") == "offline_smoke":
        passed = record.get("verdict") == "smoke_pass"
        return {"pass": passed, "score": int(passed), "reason": "仅链路自检；没有调用候选模型或裁判，不能作为质量得分"}
    if record.get("verdict") == "error" or record.get("provider_error"):
        return {"pass": False, "score": 0, "reason": "执行错误：" + (record.get("provider_error") or "请查看原始轨迹") + "；本次未完成，不能据此判定模型能力"}
    hard_fail = [c for c in record.get("program_checks", []) if not c["passed"]]
    if hard_fail:
        return {"pass": False, "score": 0, "reason": "程序检查失败："+json.dumps(hard_fail, ensure_ascii=False)}
    verdict = record.get("verdict", "needs_review")
    passed = verdict == "pass"
    return {"pass": passed, "score": int(passed), "reason": f"status={verdict}; "+record.get("semantic_judge", {}).get("reason", "无有效语义评审证据")}
