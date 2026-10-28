"""Validate this design catalog with the JSON Schema subset it uses.

Standard-library static check; not a full Draft 2020-12 validator or an
implementation/integration test. Runtime validation remains a B0 work item.
"""
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
catalog = json.loads((ROOT / "tool-catalog.json").read_text())
DEFS = catalog["$defs"]


def matches_type(value, kind):
    return {
        "object": lambda: isinstance(value, dict),
        "array": lambda: isinstance(value, list),
        "string": lambda: isinstance(value, str),
        "integer": lambda: isinstance(value, int) and not isinstance(value, bool),
        "number": lambda: isinstance(value, (int, float)) and not isinstance(value, bool),
        "boolean": lambda: isinstance(value, bool),
        "null": lambda: value is None,
    }[kind]()


def validate(value, schema, path="$"):
    if "$ref" in schema:
        name = schema["$ref"].removeprefix("#/$defs/")
        assert schema["$ref"].startswith("#/$defs/") and name in DEFS
        return validate(value, DEFS[name], path)
    for keyword in ("anyOf", "oneOf"):
        if keyword in schema:
            successes = 0
            for choice in schema[keyword]:
                try:
                    validate(value, choice, path)
                except AssertionError:
                    continue
                successes += 1
            assert successes >= 1 if keyword == "anyOf" else successes == 1, (
                path, keyword, successes
            )
    if "type" in schema:
        kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        assert any(matches_type(value, kind) for kind in kinds), (path, kinds)
    if "enum" in schema:
        assert value in schema["enum"], (path, schema["enum"])
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        assert all(key in value for key in schema.get("required", [])), (
            path, "missing required"
        )
        assert len(value) >= schema.get("minProperties", 0), (path, "minProperties")
        for key, item in value.items():
            if key in properties:
                validate(item, properties[key], f"{path}.{key}")
            else:
                additional = schema.get("additionalProperties", True)
                assert additional is not False, (path, "unknown property", key)
                if isinstance(additional, dict):
                    validate(item, additional, f"{path}.{key}")
    if isinstance(value, list):
        assert schema.get("minItems", 0) <= len(value) <= schema.get(
            "maxItems", float("inf")
        ), (path, "array bounds")
        if "items" in schema:
            for index, item in enumerate(value):
                validate(item, schema["items"], f"{path}[{index}]")
    if isinstance(value, str):
        assert len(value) >= schema.get("minLength", 0), (path, "minLength")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        assert schema.get("minimum", float("-inf")) <= value <= schema.get(
            "maximum", float("inf")
        ), (path, "numeric bounds")


def check_refs(node):
    if isinstance(node, dict):
        if "$ref" in node:
            assert node["$ref"].startswith("#/$defs/"), node["$ref"]
            assert node["$ref"].removeprefix("#/$defs/") in DEFS, node["$ref"]
        for child in node.values():
            check_refs(child)
    elif isinstance(node, list):
        for child in node:
            check_refs(child)


def rejected(value, schema):
    try:
        validate(value, schema)
    except AssertionError:
        return
    raise AssertionError("Expected invalid example to be rejected")


tools = catalog["tools"]
assert len(tools) == 28
assert len({tool["name"] for tool in tools}) == 28
assert Counter(tool["batch"] for tool in tools) == {"B1": 20, "B2": 6, "B3": 2}
check_refs(catalog)
by_name = {tool["name"]: tool for tool in tools}
for tool in tools:
    assert re.fullmatch(r"[a-z][a-z0-9_]*", tool["name"])
    for key in ("version", "description", "permission", "confirmation", "limits",
                "recovery", "verification", "rollback", "error_codes"):
        assert tool[key], (tool["name"], key)
    for key in ("inputSchema", "outputDataSchema"):
        assert tool[key]["$schema"].endswith("/draft/2020-12/schema")
    validate(tool["exampleInput"], tool["inputSchema"])
    bad = dict(tool["exampleInput"], forged_actor_id="admin")
    rejected(bad, tool["inputSchema"])
rejected({}, by_name["task_get"]["inputSchema"])
rejected(
    {"operation_key": "k", "precondition": {"schema_revision": "r"},
     "table_id": "m1", "field_id": "c1"},
    by_name["field_update_metadata"]["inputSchema"],
)
rejected(
    {"table_id": "m1", "field_ids": ["c1"], "page_size": 101},
    by_name["records_query"]["inputSchema"],
)
rejected(
    {"operation_key": "k", "precondition": {"schema_revision": "r"},
     "table_id": "m1", "record_ids": [], "expected_count": 1},
    by_name["records_delete"]["inputSchema"],
)
local_links = 0
for doc in ROOT.glob("*.md"):
    content = doc.read_text()
    for target in re.findall(r"\]\(([^)]+)\)", content):
        if "://" in target or target.startswith("#"):
            continue
        assert (doc.parent / target.split("#")[0]).exists(), (doc.name, target)
        local_links += 1
assert len(re.findall(r"^\| A\d\d \|", (ROOT / "01-场景流程与验收.md").read_text(), re.M)) == 34
print(f"PASS: {len(tools)} tool definitions, all local refs, 28 valid examples")
print("PASS: 28 forged-actor examples and 4 boundary-invalid examples rejected")
print(f"PASS: {local_links} local document links; 34 acceptance seed cases")
print("NOTE: subset static validation only; no platform integration was run")

