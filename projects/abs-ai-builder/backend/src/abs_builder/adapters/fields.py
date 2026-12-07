from typing import Any

from abs_builder.adapters.nocodb import NocoError, resource_id

FIELD_TYPES = {
    "short_text": "SingleLineText",
    "long_text": "LongText",
    "phone": "PhoneNumber",
    "number": "Number",
    "decimal": "Decimal",
    "date_time": "DateTime",
    "person": "User",
    "single_select": "SingleSelect",
}


def field_payload(field: dict) -> dict:
    kind = field["type"]
    payload = {"title": field["name"], "type": FIELD_TYPES[kind]}
    config = field["config"]
    if config.get("required"):
        raise NocoError("required_field_unsupported")
    if kind == "decimal":
        payload["options"] = {"precision": config["precision"]}
    if kind == "single_select":
        payload["options"] = {
            "choices": [{"title": title} for title in config["options"]]
        }
    if kind == "person":
        payload["options"] = {"allow_multiple_users": False}
    return payload


def verify_field(remote: dict, field: dict) -> str:
    wanted = field_payload(field)
    if remote.get("title") != wanted["title"] or remote.get("type") != wanted["type"]:
        raise NocoError("field_mismatch")
    options: dict[str, Any] = remote.get("options") or {}
    if field["type"] == "single_select":
        actual = options.get("choices", [])
        if (
            not isinstance(actual, list)
            or [choice.get("title") for choice in actual if isinstance(choice, dict)]
            != field["config"]["options"]
        ):
            raise NocoError("field_options_mismatch")
    if (
        field["type"] == "decimal"
        and options.get("precision", 0) != field["config"]["precision"]
    ):
        raise NocoError("field_options_mismatch")
    if (
        field["type"] == "person"
        and options.get("allow_multiple_users", False) is not False
    ):
        raise NocoError("field_options_mismatch")
    return resource_id(remote.get("id"))


def relation_payload(relation: dict, target_table_id: str) -> dict:
    return {
        "title": relation["name"],
        "type": "Links",
        "options": {
            "related_table_id": resource_id(target_table_id),
            "relation_type": "bt",
        },
    }


def verify_relation(
    remote: dict,
    target_table_id: str,
    expected_name: str | None,
    *,
    reverse: bool = False,
) -> str:
    options = remote.get("options") or {}
    directions = {"hm", "om"} if reverse else {"bt", "mo"}
    if (
        remote.get("type") not in {"Links", "LinkToAnotherRecord"}
        or options.get("related_table_id") != target_table_id
        or options.get("relation_type") not in directions
        or options.get("related_base_id") is not None
        or (expected_name is not None and remote.get("title") != expected_name)
    ):
        raise NocoError("relation_mismatch")
    return resource_id(remote.get("id"))
