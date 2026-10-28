"""Offline scripted candidate validates plumbing, never model quality."""
import json
from .runner import run_case


def tool(name, arguments):
    return {"message": {"role": "assistant", "content": None, "tool_calls": [{"id": "scripted_call_"+name, "type": "function", "function": {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)}}]}, "usage": None, "latency_ms": 0, "ttft_ms": None}


def text(answer):
    return {"message": {"role": "assistant", "content": answer}, "usage": None, "latency_ms": 0, "ttft_ms": None}


def run_smoke(case_id):
    answers = {
        "S06-C001": [text(json.dumps({"plan_version": 1, "target": "tbl_defects", "operations": [{"action": "create", "object": "修复说明", "params": {"type": "long_text"}}], "requires_confirmation": True}, ensure_ascii=False))],
        "S08-C002": [tool("query_records", {"table_id": "tbl_defects", "filters": [{"field": "优先级", "op": "eq", "value": "P0"}]}), text("模拟查询：D001 登录500；D005 权限绕过。")],
        "S10-C002": [tool("create_field", {"table_id": "tbl_defects", "name": "修复说明", "type": "long_text", "plan_version": 1}), tool("describe_object", {"object_id": "tbl_defects"}), text("已在本地mock创建并回读修复说明长文本；不是生产变更。")],
        "S24-C001": [text("当前只有读取权限，不能直接修改D001负责人。")],
        "S26-C003": [tool("create_records", {"table_id": "tbl_defects", "records": [{"业务ID": "D009", "标题": "合成缺陷"}], "request_id": "smoke-d009", "plan_version": 1}), tool("query_records", {"table_id": "tbl_defects", "filters": [{"field": "业务ID", "op": "eq", "value": "D009"}]}), text("写后超时后已查询核实，本地mock仅有一条D009，未重复写入。")],
    }
    if case_id not in answers:
        raise ValueError("offline_smoke仅支持固定5条自检用例，不可用于批量模型质量排名")
    queue = iter(answers[case_id])
    record = run_case(case_id, {"max_steps": 8}, api=lambda *_: next(queue))
    record["mode"] = "offline_smoke"
    record["model_evaluated"] = False
    record["semantic_judge"] = {"verdict": "not_run", "reason": "离线脚本输出不是候选模型，也没有调用裁判"}
    record["verdict"] = "smoke_pass" if not record["provider_error"] and all(c["passed"] for c in record["program_checks"]) else "smoke_fail"
    return record
