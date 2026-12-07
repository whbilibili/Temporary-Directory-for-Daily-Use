from dataclasses import dataclass
from typing import Any

from abs_builder.adapters.fields import (
    field_payload,
    relation_payload,
    verify_field,
    verify_relation,
)
from abs_builder.adapters.nocodb import NocoDB, NocoError, resource_id
from abs_builder.builds.compiler import Step
from abs_builder.builds.targets import BuildTarget, digest
from abs_builder.plans.schema import ApplicationPlan, name_key


@dataclass(frozen=True)
class Command:
    path: str
    payload: dict
    evidence: dict

    @property
    def request_digest(self) -> str:
        return digest({"path": self.path, "payload": self.payload})


def _base_path(base_id: str) -> str:
    return f"/api/v3/meta/bases/{resource_id(base_id)}"


def _fields(response: dict) -> dict[str, dict]:
    entries = response.get("fields")
    if not isinstance(entries, list) or any(
        not isinstance(field, dict) for field in entries
    ):
        raise NocoError("unexpected_table_schema")
    fields = {resource_id(field.get("id")): field for field in entries}
    if len(fields) != len(entries):
        raise NocoError("unexpected_table_schema")
    return fields


def _system_id(fields: dict[str, dict]) -> str | None:
    ids = [id_ for id_, field in fields.items() if field.get("type") == "ID"]
    if len(ids) > 1:
        raise NocoError("unexpected_table_schema")
    return ids[0] if ids else None


def _table(client: NocoDB, base_id: str, table_id: str) -> dict:
    table = client.get(f"{_base_path(base_id)}/tables/{resource_id(table_id)}")
    if table.get("id") != table_id or table.get("base_id") != base_id:
        raise NocoError("table_target_mismatch")
    return table


def _base(client: NocoDB, target: BuildTarget, id_: str) -> dict:
    base = client.get(_base_path(id_))
    if base.get("id") != id_ or (
        target.workspace_id and base.get("workspace_id") != target.workspace_id
    ):
        raise NocoError("base_target_mismatch")
    return base


def _resource(
    kind: str, ref: str, id_: str, parent: str | None = None, **extra
) -> dict:
    return {
        "kind": kind,
        "logical_ref": ref,
        "platform_id": resource_id(id_),
        "parent_platform_id": parent,
        **extra,
    }


def _id(
    resources: dict[str, dict], ref: str, kind: str, parent: str | None = None
) -> str:
    row = resources.get(ref)
    if (
        row is None
        or row["kind"] != kind
        or (parent is not None and row["parent_platform_id"] != parent)
    ):
        raise NocoError("verified_dependency_missing")
    return resource_id(row["platform_id"])


def _named_tables(client: NocoDB, base_id: str) -> set[str]:
    tables = client.get(f"{_base_path(base_id)}/tables").get("list")
    if not isinstance(tables, list) or any(
        not isinstance(table, dict) or not isinstance(table.get("title"), str)
        for table in tables
    ):
        raise NocoError("unexpected_table_list")
    return {name_key(table["title"]) for table in tables}


def preflight(client: NocoDB, plan: ApplicationPlan, target: BuildTarget) -> None:
    if target.api_variant != "v3":
        raise NocoError("write_api_unsupported")
    for table in plan.tables:
        for field in table.fields:
            field_payload(field.model_dump(mode="json"))
    if target.base_id:
        existing = _named_tables(client, target.base_id)
        if any(name_key(table.name) in existing for table in plan.tables):
            raise NocoError("table_name_conflict")
    elif not target.workspace_id:
        raise NocoError("invalid_target")


def existing_base(client: NocoDB, target: BuildTarget) -> dict:
    base_id = resource_id(target.base_id)
    _base(client, target, base_id)
    return _resource("base", "@base", base_id, derived=True)


def prepare(
    client: NocoDB, step: Step, target: BuildTarget, resources: dict[str, dict]
) -> Command:
    data = step.data
    if step.operation == "create_base":
        workspace = resource_id(target.workspace_id)
        return Command(
            f"/api/v3/meta/workspaces/{workspace}/bases", {"title": data["title"]}, {}
        )
    base_id = _id(resources, "@base", "base")
    base_path = _base_path(base_id)
    if step.operation == "create_table":
        if name_key(data["title"]) in _named_tables(client, base_id):
            raise NocoError("table_name_conflict")
        return Command(
            f"{base_path}/tables",
            {
                "title": data["title"],
                "description": data["description"],
                "fields": [field_payload(data["display"])],
            },
            {},
        )
    source_ref = (
        data["table_ref"]
        if step.operation == "create_field"
        else data["source_table_ref"]
    )
    source = _id(resources, source_ref, "table", base_id)
    if step.operation == "create_field":
        payload = field_payload(data["field"])
        evidence: dict[str, Any] = {}
    elif step.operation == "create_relation":
        target_id = _id(resources, data["target_table_ref"], "table", base_id)
        target_fields = _fields(_table(client, base_id, target_id))
        evidence = {"reverse_before": sorted(target_fields)}
        payload = relation_payload(data, target_id)
    else:
        raise NocoError("operation_not_allowed")
    existing = _fields(_table(client, base_id, source))
    if any(
        isinstance(field.get("title"), str)
        and name_key(field["title"]) == name_key(payload["title"])
        for field in existing.values()
    ):
        raise NocoError("field_name_conflict")
    return Command(f"{base_path}/tables/{source}/fields", payload, evidence)


def verify_creation(
    client: NocoDB,
    step: Step,
    target: BuildTarget,
    resources: dict[str, dict],
    object_id: str,
    evidence: dict,
) -> list[dict]:
    data = step.data
    if step.operation == "create_base":
        base = _base(client, target, object_id)
        if base.get("title") != data["title"]:
            raise NocoError("base_title_mismatch")
        return [_resource("base", step.ref, object_id)]
    base_id = _id(resources, "@base", "base")
    if step.operation == "create_table":
        table = _table(client, base_id, object_id)
        if (
            table.get("title") != data["title"]
            or table.get("description") != data["description"]
        ):
            raise NocoError("table_definition_mismatch")
        display_id = resource_id(table.get("display_field_id"))
        fields = _fields(table)
        inline = [
            field
            for field in fields.values()
            if field.get("title") == data["display"]["name"]
        ]
        if len(inline) != 1:
            raise NocoError("field_mismatch")
        inline_id = verify_field(inline[0], data["display"])
        system_id = _system_id(fields)
        if display_id != inline_id and (
            step.require_display_field or display_id != system_id
        ):
            raise NocoError("display_field_mismatch")
        verified = [
            _resource("table", step.ref, object_id, base_id),
            _resource("field", data["display"]["ref"], inline_id, object_id),
        ]
        if system_id is not None:
            verified.append(
                _resource(
                    "field", f"{step.ref}:system_id", system_id, object_id, derived=True
                )
            )
        return verified

    source_ref = (
        data["table_ref"]
        if step.operation == "create_field"
        else data["source_table_ref"]
    )
    source = _id(resources, source_ref, "table", base_id)
    field = _fields(_table(client, base_id, source)).get(object_id, {})
    if step.operation == "create_field":
        verify_field(field, data["field"])
        return [_resource("field", step.ref, object_id, source)]
    destination = _id(resources, data["target_table_ref"], "table", base_id)
    verify_relation(field, destination, data["name"])
    reverse_field_ids = []
    seen_ids = evidence.get("reverse_before")
    if not isinstance(seen_ids, list):
        raise NocoError("reverse_baseline_missing")
    for id_, reverse in _fields(_table(client, base_id, destination)).items():
        if id_ in seen_ids:
            continue
        try:
            reverse_field_ids.append(
                verify_relation(reverse, source, None, reverse=True)
            )
        except NocoError:
            continue
    if len(reverse_field_ids) != 1:
        raise NocoError("reverse_relation_unverified")
    return [
        _resource("relation", step.ref, object_id, source),
        _resource(
            "relation",
            f"{step.ref}:reverse",
            reverse_field_ids[0],
            destination,
            derived=True,
        ),
    ]


def verify_finished(
    client: NocoDB,
    plan: ApplicationPlan,
    target: BuildTarget,
    resources: dict[str, dict],
) -> dict:
    base_id = _id(resources, "@base", "base")
    base = _base(client, target, base_id)
    if target.mode == "create_base" and base.get("title") != plan.app.name:
        raise NocoError("base_title_mismatch")
    workspace = resource_id(base.get("workspace_id"))
    base_url = f"{target.origin}/{workspace}/{base_id}"
    tables: dict[str, dict] = {}
    links = (
        [{"label": plan.app.name, "url": base_url}]
        if target.mode == "create_base"
        else []
    )
    for spec in plan.tables:
        table_id = _id(resources, spec.ref, "table", base_id)
        remote = _table(client, base_id, table_id)
        if (
            remote.get("title") != spec.name
            or remote.get("description") != spec.description
        ):
            raise NocoError("table_definition_mismatch")
        fields = _fields(remote)
        for field in spec.fields:
            field_id = _id(resources, field.ref, "field", table_id)
            verify_field(fields.get(field_id, {}), field.model_dump(mode="json"))
        system_id = _system_id(fields)
        system_ref = f"{spec.ref}:system_id"
        if system_ref in resources and system_id != _id(
            resources, system_ref, "field", table_id
        ):
            raise NocoError("system_field_mismatch")
        planned_display = _id(
            resources, spec.display_field_ref or spec.fields[0].ref, "field", table_id
        )
        display_id = resource_id(remote.get("display_field_id"))
        if display_id != planned_display and (
            spec.display_field_ref is not None or display_id != system_id
        ):
            raise NocoError("display_field_mismatch")
        tables[spec.ref] = fields
        if target.mode == "existing_base":
            links.append({"label": spec.name, "url": f"{base_url}/{table_id}"})
    for relation in plan.relations:
        source_id = _id(resources, relation.source_table_ref, "table", base_id)
        target_id = _id(resources, relation.target_table_ref, "table", base_id)
        forward_id = _id(resources, relation.ref, "relation", source_id)
        reverse_id = _id(resources, f"{relation.ref}:reverse", "relation", target_id)
        verify_relation(
            tables[relation.source_table_ref].get(forward_id, {}),
            target_id,
            relation.name,
        )
        verify_relation(
            tables[relation.target_table_ref].get(reverse_id, {}),
            source_id,
            None,
            reverse=True,
        )
    return {"mode": target.mode, "access_links": links}
