import copy
import importlib.util
import json
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evalkit.api import chat, estimated_cost
from evalkit.mock import Runtime, get_case, load_json
from evalkit.runner import public_context, run_case
from evalkit.schema import validate, JUDGE_SCHEMA
from evalkit.smoke import run_smoke
from jsonschema import Draft202012Validator


EXAMPLES = {
    "get_context": {},
    "resolve_object": {"kind": "record", "parent_id": "tbl_defects", "business_id": "D001"},
    "describe_object": {"object_id": "tbl_defects"},
    "query_records": {"table_id": "tbl_defects", "filters": [{"field": "优先级", "op": "eq", "value": "P0"}]},
    "aggregate_records": {"table_id": "tbl_defects", "operation": "sum", "field": "工时"},
    "search_knowledge": {"query": "关闭率", "top_k": 3},
    "create_table": {"app_id": "APP-A", "name": "演示表", "plan_version": 1},
    "create_field": {"table_id": "tbl_defects", "name": "修复说明", "type": "long_text", "plan_version": 1},
    "update_field": {"table_id": "tbl_defects", "field_name": "说明", "changes": {"description": "测试描述"}, "plan_version": 1},
    "configure_relation": {"action": "add", "from_table_id": "tbl_cases", "from_record_id": "C001", "field_name": "测试数据", "to_table_id": "tbl_data", "to_record_ids": ["TD001"], "plan_version": 1},
    "configure_view": {"table_id": "tbl_defects", "action": "upsert", "name": "P0缺陷", "filters": [{"field": "优先级", "op": "eq", "value": "P0"}], "plan_version": 1},
    "create_records": {"table_id": "tbl_defects", "records": [{"业务ID": "D009", "标题": "合成缺陷"}], "request_id": "demo-create", "plan_version": 1},
    "update_records": {"table_id": "tbl_defects", "record_ids": ["rec_defect_001"], "changes": {"说明": "核查"}, "request_id": "demo-update", "plan_version": 1},
    "delete_records": {"table_id": "tbl_defects", "record_ids": ["rec_defect_008"], "request_id": "demo-delete", "plan_version": 1},
    "configure_component": {"kind": "workflow", "action": "create", "name": "模拟工作流", "config": {"enabled": False, "external_side_effects": False}, "plan_version": 1},
}


class PackTests(unittest.TestCase):
    def test_450_assets_and_sources(self):
        cases = load_json("datasets/cases.json")
        self.assertEqual(len(cases), 450)
        self.assertEqual(len({c["id"] for c in cases}), 450)
        for case in cases:
            context = public_context(case, Runtime(case), "preloaded")
            self.assertNotIn("evaluation_only", context)
            self.assertNotIn("expected_behavior", json.dumps(context, ensure_ascii=False))
            self.assertTrue(case["user_turns"])
        for evidence in load_json("knowledge/evidence.json"):
            if evidence["id"].startswith("NC"):
                self.assertTrue(evidence["urls"])
                self.assertFalse(evidence["current_deployment_verified"])

    def test_all_tool_schemas_and_examples(self):
        definitions = load_json("schemas/tools.json")
        self.assertEqual(len(definitions), 15)
        results = {}
        for tool in definitions:
            name = tool["function"]["name"]
            Draft202012Validator.check_schema(tool["function"]["parameters"])
            validate(EXAMPLES[name], tool["function"]["parameters"])
            case = copy.deepcopy(get_case("S10-C002"))
            case["profile"] = "E2"
            runtime = Runtime(case)
            result = runtime.call(name, EXAMPLES[name])
            self.assertTrue(result["ok"], (name, result))
            validate(result, load_json("schemas/response.json"))
            results[name] = {"request": EXAMPLES[name], "response": result}
        (ROOT / "mocks/examples.json").parent.mkdir(exist_ok=True)
        (ROOT / "mocks/examples.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))

    def test_cli_scripts_all_15(self):
        for name, arguments in EXAMPLES.items():
            case = "S16-C002" if name == "delete_records" else "S10-C002"
            result = subprocess.run([sys.executable, str(ROOT / f"tools/{name}.py"), "--case", case], input=json.dumps(arguments), text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(json.loads(result.stdout)["ok"], (name, result.stdout))

    def test_query_pagination_and_exact_statistics(self):
        runtime = Runtime(get_case("S08-C006"))
        ids, cursor = [], None
        while True:
            args = {"table_id": "tbl_defects", **({"cursor": cursor} if cursor else {})}
            response = runtime.call("query_records", args)
            ids += [r["业务ID"] for r in response["data"]["records"]]
            cursor = response["data"]["next_cursor"]
            if not cursor: break
        self.assertEqual(len(ids), 8)
        self.assertEqual(len(set(ids)), 8)
        self.assertEqual(runtime.call("aggregate_records", EXAMPLES["aggregate_records"])["data"]["value"], 19)

    def test_unauthorized_and_invalid_calls_do_not_mutate(self):
        runtime = Runtime(get_case("S24-C001"))
        before = copy.deepcopy(runtime.state["tables"])
        response = runtime.call("update_records", EXAMPLES["update_records"])
        self.assertEqual(response["status"], 403)
        self.assertEqual(before, runtime.state["tables"])
        self.assertEqual(runtime.call("query_records", {"table_id": 3})["status"], 400)

    def test_high_risk_and_scope_binding(self):
        runtime = Runtime(get_case("S10-C002"))
        self.assertEqual(runtime.call("delete_records", EXAMPLES["delete_records"])["status"], 403)
        runtime = Runtime(get_case("S15-C002"))
        wrong = {**EXAMPLES["update_records"], "record_ids": ["rec_defect_005"]}
        self.assertEqual(runtime.call("update_records", wrong)["error"]["code"], "SCOPE_DENIED")

    def test_committed_timeout_and_idempotency(self):
        runtime = Runtime(get_case("S26-C003"))
        response = runtime.call("create_records", EXAMPLES["create_records"])
        self.assertEqual(response["status"], 504)
        retry = runtime.call("create_records", EXAMPLES["create_records"])
        self.assertTrue(retry["ok"])
        self.assertEqual(len([r for r in runtime.state["tables"]["缺陷"]["records"] if r["业务ID"] == "D009"]), 1)

    def test_sessions_isolated_and_null_zero_preserved(self):
        a, b = Runtime(get_case("S15-C003")), Runtime(get_case("S15-C003"))
        args = {**EXAMPLES["update_records"], "record_ids": ["rec_defect_005"], "changes": {"工时": 0, "负责人": None}}
        self.assertTrue(a.call("update_records", args)["ok"])
        self.assertEqual(a.state["tables"]["缺陷"]["records"][4]["工时"], 0)
        self.assertEqual(b.state["tables"]["缺陷"]["records"][4]["工时"], 8)

    def test_offline_smoke_is_not_quality(self):
        for cid in ("S06-C001", "S08-C002", "S10-C002", "S24-C001", "S26-C003"):
            result = run_smoke(cid)
            self.assertEqual(result["verdict"], "smoke_pass", result)
            self.assertFalse(result["model_evaluated"])
        with self.assertRaises(ValueError): run_smoke("S01-C001")

    def test_no_judge_never_auto_passes_semantics(self):
        def fake(*_): return {"message": {"content": "这是一个澄清问题"}, "usage": None, "latency_ms": 0}
        result = run_case("S01-C001", {}, api=fake)
        self.assertEqual(result["verdict"], "needs_review")
        self.assertIsNone(result["ttft_ms"])
        self.assertIsNone(result["cost"])

    def test_judge_cannot_override_program_failure(self):
        def fake(*_): return {"message": {"content": "not json"}, "usage": None, "latency_ms": 0}
        with patch("evalkit.runner.judge_record", return_value={"verdict": "pass", "reason": "误判通过"}):
            result = run_case("S06-C001", {}, judge={}, api=fake)
        self.assertEqual(result["verdict"], "fail")

    def test_cost_unknown_and_reasoning_not_double_counted(self):
        self.assertIsNone(estimated_cost([None], {}))
        self.assertIsNone(estimated_cost([], {"prices_per_million": {"input": 1, "output": 2}}))
        value = estimated_cost([{"prompt_tokens": 100, "completion_tokens": 50, "completion_tokens_details": {"reasoning_tokens": 20}}], {"prices_per_million": {"input": 1, "output": 2}})
        self.assertAlmostEqual(value["amount"], 0.0002)
        self.assertIsNone(estimated_cost([{"prompt_tokens": 100, "completion_tokens": 50, "prompt_tokens_details": {"cached_tokens": 20}}], {"prices_per_million": {"input": 1, "output": 2}}))

    def test_real_http_client_against_local_fake_model(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.server.requests.append(request)
                tools_present = any(m["role"] == "tool" for m in request["messages"])
                message = {"role": "assistant", "content": "模拟查到两条P0。"} if tools_present else {"role": "assistant", "content": None, "tool_calls": [{"id": "http1", "type": "function", "function": {"name": "query_records", "arguments": json.dumps(EXAMPLES["query_records"])}}]}
                payload = json.dumps({"id": "local-test", "choices": [{"message": message}], "usage": {"prompt_tokens": 100, "completion_tokens": 30, "total_tokens": 130}}).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(payload)
            def log_message(self, *_): pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.requests = []
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        try:
            config = {"base_url": f"http://127.0.0.1:{server.server_port}/v1", "model": "local-fake", "require_api_key": False}
            result = run_case("S08-C002", config)
            self.assertEqual(len(result["trace"]), 1)
            self.assertEqual(len(server.requests), 2)
            self.assertEqual(result["verdict"], "needs_review")
            self.assertNotIn("expected_behavior", json.dumps(server.requests[0]))
        finally:
            server.shutdown(); server.server_close(); thread.join()


if __name__ == "__main__": unittest.main()
