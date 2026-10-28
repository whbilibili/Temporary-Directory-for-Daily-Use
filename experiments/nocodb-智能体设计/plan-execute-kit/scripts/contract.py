"""Contract validation and stable fingerprints. No network or business writes.

The dispatcher must additionally enforce identity, authorization, tool access,
deadlines, exclusive dispatch, evidence authenticity, and state transitions.
"""
import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, ValidationError

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = {
    "task_plan": "task-plan",
    "execution_request": "execution-request",
    "step_result": "step-result",
    "run_state": "run-state",
}


def load(path):
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError(f"duplicate JSON key: {k}")
            result[k] = v
        return result
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=pairs,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))


def digest(value):
    # Protocol-specific canonical bytes, not RFC 8785. See 02-契约与展示.md.
    validate_numbers(value)
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"), allow_nan=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def validate_numbers(value):
    if isinstance(value, dict):
        for v in value.values():
            validate_numbers(v)
    elif isinstance(value, list):
        for v in value:
            validate_numbers(v)
    elif isinstance(value, float):
        raise ValueError("floating numbers are unsupported; use decimal strings")
    elif type(value) is int:
        require(abs(value) <= 9007199254740991, "integer outside exact cross-language range")


def binding(plan):
    return {"plan_id": plan["plan_id"], "revision": plan["revision"],
            "content_hash": digest(plan)}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(items, key, label):
    values = [x[key] for x in items]
    require(len(values) == len(set(values)), f"duplicate {label}")


def schema_validate(data, name):
    validate_numbers(data)
    schema = load(ROOT / "contracts" / f"{name}.schema.json")
    Draft202012Validator.check_schema(schema)
    errors = sorted(Draft202012Validator(schema, format_checker=FormatChecker())
                    .iter_errors(data), key=lambda e: str(list(e.path)))
    if errors:
        e = errors[0]
        raise ValueError(f"{name}: {list(e.path)}: {e.message}")


def ancestors(plan):
    steps = {s["step_id"]: s for s in plan["steps"]}
    resolved, visiting = {}, set()
    def visit(sid):
        require(sid in steps, f"unknown dependency: {sid}")
        require(sid not in visiting, f"dependency cycle at {sid}")
        if sid in resolved:
            return resolved[sid]
        visiting.add(sid)
        result = set()
        for dep in steps[sid]["depends_on"]:
            result.add(dep)
            result.update(visit(dep))
        visiting.remove(sid)
        resolved[sid] = result
        return result
    for sid in steps:
        visit(sid)
    return resolved


def validate_plan(plan):
    schema_validate(plan, "task-plan")
    unique(plan["steps"], "step_id", "step_id")
    unique(plan["context_refs"], "ref_id", "context ref")
    unique(plan["assumptions"], "assumption_id", "assumption")
    unique(plan["open_questions"], "question_id", "question")
    context = {c["ref_id"] for c in plan["context_refs"]}
    require(plan["scope"]["environment_ref"] in context, "missing environment context")
    check_ids = [c["check_id"] for c in plan["acceptance"]]
    producers = {}
    for step in plan["steps"]:
        for output in step["outputs"]:
            ref = output["ref_id"]
            require(ref not in producers and ref not in context, f"duplicate output ref: {ref}")
            producers[ref] = step["step_id"]
        check_ids.extend(c["check_id"] for c in step["acceptance"])
    require(len(check_ids) == len(set(check_ids)), "duplicate check_id")
    all_refs = context | set(producers)
    require(set(plan["scope"]["target_refs"]) <= all_refs, "unknown scope target")
    prior = ancestors(plan)
    registry = load(ROOT / "contracts" / "registry.json")
    for step in plan["steps"]:
        sid = step["step_id"]
        require(set(step["context_refs"]) <= context, f"unknown context ref in {sid}")
        for ref in step["input_refs"] + step["target_refs"]:
            require(ref in all_refs, f"unknown ref {ref}")
            if ref in producers:
                require(producers[ref] in prior[sid], f"{sid} lacks dependency for {ref}")
        require(set(step["target_refs"]) <= set(plan["scope"]["target_refs"]),
                f"step target outside scope: {sid}")
        if step["selection"] and step["selection"]["snapshot_ref"]:
            require(step["selection"]["snapshot_ref"] in context, "unknown selection snapshot")
        spec = step["spec"]
        require(spec["schema_ref"] in registry, f"unregistered spec: {spec['schema_ref']}")
        spec_schema = load(ROOT / "contracts" / registry[spec["schema_ref"]])
        Draft202012Validator(spec_schema).validate(spec["data"])
        if "target_ref" in spec["data"]:
            require(spec["data"]["target_ref"] in step["target_refs"], "spec target mismatch")
        # Generic schema intentionally permits no confirmation for read-only profiles.
        # Actual confirmation policy is enforced by the host, not this validator.
    if plan["supersedes"]:
        require(plan["supersedes"]["plan_id"] == plan["plan_id"], "supersedes different plan")
        require(plan["supersedes"]["revision"] < plan["revision"], "non-increasing revision")
        require(bool(plan["change_summary"]), "revision requires change_summary")
    else:
        require(plan["revision"] == 1, "revision after first requires supersedes")
    return plan


def verify_checks(checks, evidence, required):
    unique(evidence, "evidence_id", "evidence_id")
    unique(checks, "check_id", "observed check_id")
    available = {x["evidence_id"] for x in evidence}
    for check in checks:
        require(check["check_id"] in required, "unknown check_id")
        require(set(check["evidence_refs"]) <= available, "unknown check evidence")
        if check["outcome"] == "passed":
            require(bool(check["evidence_refs"]), "passed check requires evidence")


def validate(data, plan=None, request=None):
    kind = data.get("kind")
    require(kind in SCHEMAS, "unknown contract kind")
    if kind == "task_plan":
        return validate_plan(data)
    schema_validate(data, SCHEMAS[kind])
    require(plan is not None, "non-plan contract requires --plan")
    validate_plan(plan)
    require(data["plan_binding"] == binding(plan), "plan binding mismatch")
    steps = {s["step_id"]: s for s in plan["steps"]}
    if kind == "execution_request":
        require(not any(q["blocks_execution"] for q in plan["open_questions"]),
                "blocking questions unresolved")
        selected = set(data["step_ids"])
        require(selected <= set(steps), "unknown dispatched step")
        require(all(x["step_id"] in selected for x in data["prior_result_refs"]),
                "prior result outside dispatch")
        if data["mode"] == "reconcile":
            require(selected <= {x["step_id"] for x in data["prior_result_refs"]},
                    "reconciliation requires prior result for each step")
        require(data["environment_ref"] == plan["scope"]["environment_ref"], "environment mismatch")
        unique(data["input_bindings"], "ref_id", "input binding")
        unique(data["context_refs"], "ref_id", "dispatch context")
        unique(data["dependency_result_refs"], "step_id", "dependency result")
        bound = {x["ref_id"] for x in data["input_bindings"]}
        contexts = {x["ref_id"]: x for x in data["context_refs"]}
        originals = {x["ref_id"]: x for x in plan["context_refs"]}
        require(all(k in originals and originals[k] == v for k, v in contexts.items()),
                "dispatch changed or added plan context")
        require(all(x["environment_ref"] == data["environment_ref"] for x in data["input_bindings"]),
                "input environment mismatch")
        external = {d for sid in selected for d in steps[sid]["depends_on"]} - selected
        require(external == {x["step_id"] for x in data["dependency_result_refs"]},
                "dependency receipts do not match external dependencies")
        internal_outputs = {o["ref_id"] for sid in selected for o in steps[sid]["outputs"]}
        needed = {r for sid in selected for r in steps[sid]["input_refs"] + steps[sid]["target_refs"]}
        require(needed <= bound | set(contexts) | internal_outputs, "missing execution input")
        require(bound <= needed, "unnecessary input binding")
        needed_context = {plan["scope"]["environment_ref"]} | (needed & set(originals))
        needed_context |= {r for sid in selected for r in steps[sid]["context_refs"]}
        needed_context |= {steps[s]["selection"]["snapshot_ref"] for s in selected
                           if steps[s]["selection"] and steps[s]["selection"]["snapshot_ref"]}
        require(needed_context <= set(contexts), "missing required rule/snapshot context")
    elif kind == "step_result":
        require(request is not None, "step result requires --request")
        validate(request, plan)
        for key in ("run_id", "dispatch_id", "attempt_id", "plan_binding"):
            require(data[key] == request[key], f"request/result mismatch: {key}")
        require(data["step_id"] in request["step_ids"], "result outside dispatch")
        step = steps[data["step_id"]]
        unique(data["outputs"], "ref_id", "result output")
        declared = {x["ref_id"] for x in step["outputs"]}
        require({x["ref_id"] for x in data["outputs"]} <= declared, "undeclared output")
        require(all(x["environment_ref"] == request["environment_ref"] for x in data["outputs"]),
                "output environment mismatch")
        required = {c["check_id"] for c in step["acceptance"]}
        verify_checks(data["checks"], data["evidence"], required)
        available = {e["evidence_id"] for e in data["evidence"]}
        for change in data["changes"]:
            require(change["target_ref"] in step["target_refs"], "change outside step target")
            require(change["effect"] == step["effect"], "change effect mismatch")
            require(set(change["evidence_refs"]) <= available, "unknown change evidence")
            if change["certainty"] == "confirmed":
                require(bool(change["evidence_refs"]), "confirmed change requires evidence")
        require(datetime.fromisoformat(data["started_at"]) <= datetime.fromisoformat(data["finished_at"]),
                "negative execution duration")
        if data["status"] == "succeeded":
            require({x["ref_id"] for x in data["outputs"]} == declared, "missing output")
            require({c["check_id"] for c in data["checks"]} == required and
                    all(c["outcome"] == "passed" for c in data["checks"]), "acceptance incomplete")
            require(all(c["certainty"] == "confirmed" for c in data["changes"]), "unknown successful change")
            require(data["next_action"] == "continue", "success action mismatch")
        if data["status"] == "unknown" or any(c["certainty"] == "unknown" for c in data["changes"]):
            require(data["status"] != "succeeded" and data["next_action"] == "reconcile",
                    "unknown effect requires reconciliation")
        if data["status"] == "needs_replan":
            require(data["next_action"] == "replan", "replan action mismatch")
    else:
        unique(data["steps"], "step_id", "state step")
        unique(data["resource_bindings"], "ref_id", "resource binding")
        require({x["step_id"] for x in data["steps"]} == set(steps), "state step set mismatch")
        valid_refs = {c["ref_id"] for c in plan["context_refs"]} | {
            o["ref_id"] for s in plan["steps"] for o in s["outputs"]}
        require({b["ref_id"] for b in data["resource_bindings"]} <= valid_refs, "unknown state binding")
        require(all(b["environment_ref"] == plan["scope"]["environment_ref"]
                    for b in data["resource_bindings"]), "state environment mismatch")
        for state in data["steps"]:
            if state["status"] == "running":
                require(state["active_dispatch_id"] is not None, "running step without dispatch")
            else:
                require(state["active_dispatch_id"] is None, "inactive step has active dispatch")
            if state["status"] == "succeeded":
                require(bool(state["result_refs"]) and state["attempts"] > 0, "success lacks receipt")
        required = {c["check_id"] for c in plan["acceptance"]}
        verify_checks(data["final_checks"], data["evidence"], required)
        if data["status"] == "succeeded":
            require(all(s["status"] == "succeeded" for s in data["steps"]), "unfinished steps")
            require({c["check_id"] for c in data["final_checks"]} == required and
                    all(c["outcome"] == "passed" for c in data["final_checks"]), "final acceptance incomplete")
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("document", type=Path)
    p.add_argument("--plan", type=Path)
    p.add_argument("--request", type=Path)
    a = p.parse_args()
    try:
        data = load(a.document)
        validate(data, load(a.plan) if a.plan else None, load(a.request) if a.request else None)
        print(json.dumps({"valid": True, "kind": data["kind"], "content_hash": digest(data)}))
    except (ValueError, ValidationError, KeyError, OSError) as e:
        p.exit(1, f"Invalid contract: {e}\n")


if __name__ == "__main__":
    main()
