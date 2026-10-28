import copy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from contract import binding, digest, load, validate
from render_plan import render


class ContractTest(unittest.TestCase):
    def setUp(self):
        self.plan = load(ROOT / "examples/plan.json")
        self.request = load(ROOT / "examples/request.json")
        self.result = load(ROOT / "examples/result.json")
        self.state = load(ROOT / "examples/state.json")

    def rejects_plan(self):
        with self.assertRaises(Exception):
            validate(self.plan)

    def test_full_handoff_and_unknown_receipt(self):
        validate(self.plan)
        validate(self.request, self.plan)
        validate(self.result, self.plan, self.request)
        validate(load(ROOT / "examples/result-unknown.json"), self.plan, self.request)
        validate(self.state, self.plan)

    def test_contract_schemas_are_valid(self):
        from jsonschema import Draft202012Validator
        for path in (ROOT / "contracts").glob("*.schema.json"):
            Draft202012Validator.check_schema(load(path))

    def test_cycle(self):
        self.plan["steps"][0]["depends_on"] = ["s1"]
        self.rejects_plan()

    def test_unknown_reference(self):
        self.plan["steps"][0]["input_refs"] = ["not-found"]
        self.rejects_plan()

    def test_output_requires_dependency(self):
        second = copy.deepcopy(self.plan["steps"][0])
        second.update(step_id="s2", input_refs=["repair-field"], outputs=[])
        second["acceptance"][0]["check_id"] = "c2"
        self.plan["steps"].append(second)
        self.rejects_plan()
        second["depends_on"] = ["s1"]
        validate(self.plan)

    def test_unregistered_domain_schema(self):
        self.plan["steps"][0]["spec"]["schema_ref"] = "unregistered/1"
        self.rejects_plan()

    def test_invalid_domain_spec(self):
        self.plan["steps"][0]["spec"]["data"]["field"]["required"] = "yes"
        self.rejects_plan()

    def test_spec_target_mismatch(self):
        self.plan["steps"][0]["spec"]["data"]["target_ref"] = "other"
        self.rejects_plan()

    def test_changed_plan_cannot_use_old_dispatch(self):
        self.plan["steps"][0]["spec"]["data"]["field"]["required"] = True
        with self.assertRaisesRegex(ValueError, "binding mismatch"):
            validate(self.request, self.plan)

    def test_blocking_questions_prevent_dispatch(self):
        self.plan["open_questions"] = [{"question_id": "q1", "question": "哪个环境？",
                                        "blocks_execution": True}]
        self.request["plan_binding"] = binding(self.plan)
        with self.assertRaisesRegex(ValueError, "blocking questions"):
            validate(self.request, self.plan)

    def test_dispatch_needs_rule_and_snapshot(self):
        self.request["context_refs"] = self.request["context_refs"][:2]
        with self.assertRaisesRegex(ValueError, "missing required"):
            validate(self.request, self.plan)

    def test_dispatch_cannot_replace_rule(self):
        self.request["context_refs"][0]["summary"] = "different rule"
        with self.assertRaisesRegex(ValueError, "changed or added"):
            validate(self.request, self.plan)

    def test_external_dependency_receipt_required(self):
        second = copy.deepcopy(self.plan["steps"][0])
        second.update(step_id="s2", depends_on=["s1"], outputs=[])
        second["acceptance"][0]["check_id"] = "c2"
        self.plan["steps"].append(second)
        self.request.update(plan_binding=binding(self.plan), step_ids=["s2"])
        with self.assertRaisesRegex(ValueError, "dependency receipts"):
            validate(self.request, self.plan)

    def test_outside_dispatch_result(self):
        self.result["step_id"] = "s2"
        with self.assertRaisesRegex(ValueError, "outside dispatch"):
            validate(self.result, self.plan, self.request)

    def test_late_result_identity_mismatch(self):
        self.result["attempt_id"] = "old-attempt"
        with self.assertRaisesRegex(ValueError, "mismatch"):
            validate(self.result, self.plan, self.request)

    def test_success_requires_all_checks_and_evidence(self):
        for mutate in (lambda r: r.update(checks=[]),
                       lambda r: r["checks"][0].update(evidence_refs=[]),
                       lambda r: r.update(outputs=[])):
            result = copy.deepcopy(self.result)
            mutate(result)
            with self.assertRaises(ValueError):
                validate(result, self.plan, self.request)

    def test_unknown_cannot_request_blind_retry(self):
        result = load(ROOT / "examples/result-unknown.json")
        result["next_action"] = "retry"
        with self.assertRaisesRegex(ValueError, "reconciliation"):
            validate(result, self.plan, self.request)

    def test_reconciliation_requires_previous_attempt_receipt(self):
        self.request["mode"] = "reconcile"
        with self.assertRaisesRegex(ValueError, "requires prior result"):
            validate(self.request, self.plan)
        self.request["prior_result_refs"] = [{"step_id": "s1",
            "result_locator": "fixture://result-unknown.json",
            "result_hash": digest(load(ROOT / "examples/result-unknown.json"))}]
        validate(self.request, self.plan)

    def test_result_change_outside_scope(self):
        self.result["changes"][0]["target_ref"] = "another-table"
        with self.assertRaisesRegex(ValueError, "outside step target"):
            validate(self.result, self.plan, self.request)

    def test_step_success_not_overall_success(self):
        self.state["final_checks"] = []
        with self.assertRaisesRegex(ValueError, "final acceptance"):
            validate(self.state, self.plan)

    def test_revision_requires_history(self):
        self.plan.update(revision=2, supersedes=binding(load(ROOT / "examples/plan.json")))
        self.rejects_plan()
        self.plan["change_summary"] = ["修复说明调整为必填"]
        self.plan["steps"][0]["spec"]["data"]["field"]["required"] = True
        validate(self.plan)

    def test_digest_stable_across_object_key_order(self):
        self.assertEqual(digest(self.plan), digest(dict(reversed(list(self.plan.items())))))

    def test_no_float_or_imprecise_integer(self):
        for value in (1.1, 9007199254740992):
            with self.assertRaises(ValueError):
                digest({"value": value})

    def test_duplicate_json_keys_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "duplicate.json"
            p.write_text('{"revision":1,"revision":2}')
            with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                load(p)

    def test_render_reflects_changed_spec_and_fingerprint(self):
        before = render(self.plan)
        old_binding = binding(self.plan)
        self.plan["steps"][0]["spec"]["data"]["field"]["required"] = True
        after = render(self.plan)
        self.assertNotEqual(before, after)
        self.assertIn('"required": true', after)
        self.assertIn(binding(self.plan)["content_hash"], after)
        self.assertNotEqual(binding(self.plan), old_binding)

    def test_render_escapes_untrusted_text(self):
        self.plan["title"] = '<script>alert(1)</script> [click](javascript:alert(1))'
        text = render(self.plan)
        self.assertNotIn("<script>", text)
        self.assertNotIn("[click](javascript:", text)

    def test_dates_compared_as_instants(self):
        self.result.update(started_at="2026-10-20T09:00:00+08:00",
                           finished_at="2026-10-20T01:01:00Z")
        validate(self.result, self.plan, self.request)
        self.result["finished_at"] = "2026-10-20T00:59:00Z"
        with self.assertRaisesRegex(ValueError, "negative execution duration"):
            validate(self.result, self.plan, self.request)


if __name__ == "__main__":
    unittest.main()
