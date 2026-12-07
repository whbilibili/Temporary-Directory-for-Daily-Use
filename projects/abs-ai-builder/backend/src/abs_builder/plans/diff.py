import re
from dataclasses import dataclass, replace

from pydantic import BaseModel

from abs_builder.plans.schema import PlanDesign, name_key


@dataclass(frozen=True)
class PlanChange:
    operation: str
    kind: str
    ref: str
    before: dict | None
    after: dict | None
    parent_ref: str | None = None
    reason: str = "direct"


class ScopeMismatch(Exception):
    pass


def _shape(model: BaseModel, *, exclude=None) -> dict:
    return model.model_dump(mode="json", exclude=exclude)


def _objects(plan: PlanDesign) -> dict[str, tuple[str, str | None, dict]]:
    result = {"@app": ("app", None, _shape(plan.app))}
    for table in plan.tables:
        result[table.ref] = ("table", None, _shape(table, exclude={"fields"}))
        for field in table.fields:
            result[field.ref] = ("field", table.ref, _shape(field))
    for relation in plan.relations:
        result[relation.ref] = ("relation", relation.source_table_ref, _shape(relation))
    return result


def diff_plans(before: PlanDesign, after: PlanDesign) -> list[PlanChange]:
    _check_order(
        [table.ref for table in before.tables], [table.ref for table in after.tables]
    )
    _check_order(
        [rel.ref for rel in before.relations], [rel.ref for rel in after.relations]
    )
    previous_tables = {table.ref: table for table in before.tables}
    for table in after.tables:
        if table.ref in previous_tables:
            _check_order(
                [field.ref for field in previous_tables[table.ref].fields],
                [field.ref for field in table.fields],
            )
    old, new = _objects(before), _objects(after)
    changes = []
    for ref in dict.fromkeys([*old, *new]):
        prior = old.get(ref)
        updated = new.get(ref)
        if prior == updated:
            continue
        kind, parent_ref, _ = updated or prior
        if prior is not None and updated is not None and prior[:2] != updated[:2]:
            raise ScopeMismatch(
                "existing logical reference changed its identity or parent"
            )
        changes.append(
            PlanChange(
                "add" if prior is None else "remove" if updated is None else "update",
                kind,
                ref,
                prior[2] if prior else None,
                updated[2] if updated else None,
                parent_ref,
            )
        )
    return changes


def _check_order(before: list[str], after: list[str]) -> None:
    shared = set(before) & set(after)
    if [ref for ref in before if ref in shared] != [
        ref for ref in after if ref in shared
    ]:
        raise ScopeMismatch("existing resources changed order")


_VERBS = {
    "add": ("增加", "添加", "新增", "补充", "加上", "add", "create", "include"),
    "remove": ("移除", "删除", "去掉", "删掉", "remove", "delete", "drop"),
    "update": (
        "改成",
        "改为",
        "设为",
        "修改",
        "调整",
        "更改",
        "重命名",
        "rename",
        "change",
        "update",
        "set",
    ),
}
_TYPES = {
    "short_text": ("短文本", "short text"),
    "long_text": ("长文本", "long text"),
    "phone": ("电话", "phone"),
    "number": ("数值", "number"),
    "decimal": ("十进制", "decimal"),
    "date_time": ("日期时间", "date time", "datetime"),
    "person": ("人员", "person"),
    "single_select": ("单选", "single select"),
}
_STATEMENT_BREAK = re.compile(
    r"[。！？!?；;\n]+|\.(?=\s|$)"
    r"|[，,]\s*(?=(?:但|而是|不要|不需要|别|顺便|并请|but\b|do not\b|don't\b|not\b))"
)
_NEGATED_ACTION = re.compile(
    r"(?:不要再|不要|不得|不需要|不必|取消|停止|不再|无需|别|\b(?:don't|do not|cancel)\s+)\s*$"
)
_QUESTION = re.compile(
    r"^(?:请问\s*)?(?:(?:我想知道|我该|我应该)?(?:如何|怎么|怎样)"
    r"|请解释|请说明|解释一下|说明一下|(?:please\s+)?(?:explain|describe|how|tell me how)\b)"
)


def _word_pattern(value: str) -> str:
    value = name_key(value)
    escaped = re.escape(value)
    if value.isascii():
        return rf"(?<![a-z0-9_]){escaped}(?![a-z0-9_])"
    return escaped


def _mentions(sentence: str, value: str) -> bool:
    return bool(value.strip() and re.search(_word_pattern(value), sentence))


def _explicit_operation(sentence: str, operation: str) -> bool:
    if _QUESTION.match(sentence):
        return False
    return any(
        not _NEGATED_ACTION.search(sentence[: match.start()])
        for word in _VERBS[operation]
        for match in re.finditer(_word_pattern(word), sentence)
    )


def _statements(text: str) -> list[str]:
    return [
        part.strip() for part in _STATEMENT_BREAK.split(name_key(text)) if part.strip()
    ]


def revision_instruction(text: str) -> bool:
    return any(
        _explicit_operation(statement, operation)
        for statement in _statements(text)
        for operation in _VERBS
    )


def cancels_clarification(text: str) -> bool:
    sentence = name_key(text)
    return any(
        _mentions(sentence, word)
        for word in (
            "算了",
            "不用了",
            "取消",
            "撤回",
            "不需要了",
            "不必了",
            "不改了",
            "不要改",
            "不要加",
            "不要删",
            "别改",
            "别加",
            "别删",
            "不要修改",
            "never mind",
            "cancel",
            "forget it",
            "do not change",
        )
    )


def _field_type_answer(statement: str) -> str | None:
    for kind, labels in _TYPES.items():
        if any(
            re.fullmatch(
                rf"(?:就用|用|使用|类型为|类型是|use\s+)?\s*{re.escape(label)}\s*(?:字段|类型|即可|就好)?",
                statement,
            )
            for label in labels
        ):
            return kind
    return None


def _direct_change(
    change: PlanChange,
    sentence: str,
    names: dict[str, str],
    mentioned_tables: set[str],
    ambiguous: set[str],
    clarified_type: str | None,
) -> bool:
    if not _explicit_operation(sentence, change.operation):
        return False
    old, new = change.before or {}, change.after or {}
    # New resources name their destination, and existing resources name their current object.
    item = new if change.operation == "add" else old
    if change.kind == "app":
        if not any(
            _mentions(sentence, word)
            for word in ("应用", "app", "application", item["name"])
        ):
            return False
    elif not _mentions(sentence, item["name"]):
        return False
    if (
        change.operation == "add"
        and change.parent_ref
        and not _mentions(sentence, names[change.parent_ref])
    ):
        return False
    if (
        change.operation == "add"
        and change.kind == "relation"
        and not _mentions(sentence, names[new["target_table_ref"]])
    ):
        return False
    if (
        change.operation == "add"
        and change.kind == "field"
        and clarified_type is not None
        and new["type"] != clarified_type
    ):
        return False
    if (
        change.parent_ref
        and (mentioned_tables or name_key(item["name"]) in ambiguous)
        and change.parent_ref not in mentioned_tables
    ):
        return False
    if change.operation == "update":
        for key, value in new.items():
            if old.get(key) == value:
                continue
            if key in {"name", "description"} and _mentions(sentence, value):
                continue
            if key == "type" and any(
                _mentions(sentence, label) for label in _TYPES[value]
            ):
                continue
            if key == "target_table_ref" and _mentions(sentence, names[value]):
                continue
            if (
                key == "display_field_ref"
                and value in names
                and _mentions(sentence, names[value])
            ):
                continue
            if (
                key == "config"
                and change.kind == "field"
                and _explicit_config(old.get(key, {}), value, sentence)
            ):
                continue
            return False
    return True


def _explicit_config(before: dict, after: dict, sentence: str) -> bool:
    for key in before.keys() | after.keys():
        if before.get(key) == after.get(key):
            continue
        if key == "options":
            changed = set(before.get(key, [])) ^ set(after.get(key, []))
            if changed and all(_mentions(sentence, value) for value in changed):
                continue
        if key == "precision" and _mentions(sentence, str(after.get(key))):
            continue
        if key == "required" and _mentions(
            sentence, "必填" if after.get(key) else "可选"
        ):
            continue
        return False
    return True


def authorize_diff(
    before: PlanDesign, after: PlanDesign, request_text: str
) -> list[PlanChange]:
    changes = diff_plans(before, after)
    statements = _statements(request_text)
    names = {
        ref: value[2]["name"]
        for ref, value in (_objects(before) | _objects(after)).items()
    }
    scopes = [
        (
            statement,
            {
                table.ref
                for table in [*before.tables, *after.tables]
                if _mentions(statement, table.name)
            },
            _field_type_answer(following)
            or _field_type_answer(re.split(r"[，,]", statement)[-1].strip()),
        )
        for statement, following in zip(statements, [*statements[1:], ""])
    ]
    field_parents: dict[str, set[str]] = {}
    for table in before.tables:
        for field in table.fields:
            field_parents.setdefault(name_key(field.name), set()).add(table.ref)
    ambiguous = {name for name, parents in field_parents.items() if len(parents) > 1}
    direct = {
        change.ref
        for change in changes
        if any(
            _direct_change(
                change, statement, names, mentioned_tables, ambiguous, clarified_type
            )
            for statement, mentioned_tables, clarified_type in scopes
        )
    }
    removed = {
        change.ref
        for change in changes
        if change.ref in direct and change.operation == "remove"
    }
    added = {
        change.ref
        for change in changes
        if change.ref in direct and change.operation == "add"
    }
    approved = []
    for change in changes:
        if change.ref in direct:
            approved.append(change)
        elif change.operation == "remove" and (
            change.parent_ref in removed
            or (
                change.kind == "relation"
                and change.before
                and change.before["target_table_ref"] in removed
            )
        ):
            approved.append(replace(change, reason="parent_or_related_table_removed"))
        elif (
            change.operation == "add"
            and change.kind == "field"
            and change.parent_ref in added
        ):
            approved.append(replace(change, reason="initial_field_of_new_table"))
        elif (
            change.kind == "table"
            and change.before
            and change.after
            and (
                change.before.get("display_field_ref") in removed
                and {
                    key
                    for key in change.before
                    if change.before[key] != change.after[key]
                }
                == {"display_field_ref"}
            )
        ):
            approved.append(replace(change, reason="display_field_removed"))
        else:
            raise ScopeMismatch("candidate exceeds explicit revision scope")
    return approved
