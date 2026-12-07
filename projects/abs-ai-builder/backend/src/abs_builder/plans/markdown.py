import html
import re

from abs_builder.plans.schema import ApplicationPlan


def escape(text: str) -> str:
    return re.sub(
        r"([\\`*_[\]|~#!])", r"\\\1", html.escape(" ".join(text.splitlines()))
    )


def render_markdown(plan: ApplicationPlan) -> str:
    lines = [
        f"# {escape(plan.app.name)}",
        "",
        f"方案版本 V{plan.version}",
        "",
        escape(plan.app.description),
    ]
    names = {table.ref: table.name for table in plan.tables}
    for table in plan.tables:
        lines.extend(
            [
                "",
                f"## {escape(table.name)}",
                "",
                escape(table.description),
                "",
                "| 字段 | 类型 | 配置 |",
                "| --- | --- | --- |",
            ]
        )
        for field in table.fields:
            config = field.config.model_dump(exclude_defaults=True)
            if "options" in config:
                config["options"] = "、".join(config["options"])
            settings = "、".join(
                f"{key} = {escape(str(value))}" for key, value in config.items()
            )
            lines.append(
                f"| {escape(field.name)} | {escape(field.type)} | {settings or '—'} |"
            )
    if plan.relations:
        lines.extend(["", "## 表关联", ""])
        for relation in plan.relations:
            source = escape(names[relation.source_table_ref])
            target = escape(names[relation.target_table_ref])
            lines.append(f"- {source} → {target}（{escape(relation.name)}，多对一）")
    return "\n".join(lines) + "\n"
