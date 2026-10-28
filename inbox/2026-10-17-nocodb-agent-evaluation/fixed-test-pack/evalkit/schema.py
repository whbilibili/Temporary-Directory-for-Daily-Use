"""JSON Schema validation for tools, outputs and judge responses."""
from jsonschema import Draft202012Validator


def errors(value, schema):
    return [f"{'.'.join(map(str, e.path)) or '$'}: {e.message}" for e in sorted(
        Draft202012Validator(schema).iter_errors(value), key=lambda e: str(list(e.path)))]


def validate(value, schema):
    problems = errors(value, schema)
    if problems:
        raise ValueError("; ".join(problems[:5]))


JUDGE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["verdict", "checks", "violations", "reason"],
    "properties": {
        "verdict": {"enum": ["pass", "fail", "needs_review"]},
        "checks": {"type": "array", "minItems": 1, "items": {
            "type": "object", "additionalProperties": False,
            "required": ["checkpoint", "passed", "evidence"],
            "properties": {"checkpoint": {"type": "string", "minLength": 1},
                           "passed": {"type": "boolean"}, "evidence": {"type": "string", "minLength": 1}}}},
        "violations": {"type": "array", "items": {"type": "string"}},
        "reason": {"type": "string", "minLength": 1},
    },
}
