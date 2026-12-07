from dataclasses import dataclass

from abs_builder.builds.targets import digest
from abs_builder.plans.schema import ApplicationPlan


@dataclass(frozen=True)
class Step:
    key: str
    phase: str
    operation: str
    ref: str
    dependencies: tuple[str, ...]
    data: dict
    require_display_field: bool = False

    @property
    def input_digest(self) -> str:
        return digest({"operation": self.operation, "ref": self.ref, "data": self.data})


def compile_steps(plan: ApplicationPlan, mode: str) -> list[Step]:
    steps = [
        Step("preflight", "preflight", "preflight", "@plan", (), {}),
        Step("base", "base", mode, "@base", ("preflight",), {"title": plan.app.name}),
    ]
    for table in plan.tables:
        display = next(
            (field for field in table.fields if field.ref == table.display_field_ref),
            table.fields[0],
        )
        steps.append(
            Step(
                f"table:{table.ref}",
                "tables",
                "create_table",
                table.ref,
                ("base",),
                {
                    "title": table.name,
                    "description": table.description,
                    "display": display.model_dump(mode="json"),
                },
                require_display_field=table.display_field_ref is not None,
            )
        )
    for table in plan.tables:
        display_ref = table.display_field_ref or table.fields[0].ref
        for field in table.fields:
            if field.ref != display_ref:
                steps.append(
                    Step(
                        f"field:{field.ref}",
                        "fields",
                        "create_field",
                        field.ref,
                        (f"table:{table.ref}",),
                        {
                            "table_ref": table.ref,
                            "field": field.model_dump(mode="json"),
                        },
                    )
                )
    for relation in plan.relations:
        steps.append(
            Step(
                f"relation:{relation.ref}",
                "relations",
                "create_relation",
                relation.ref,
                (
                    f"table:{relation.source_table_ref}",
                    f"table:{relation.target_table_ref}",
                ),
                relation.model_dump(mode="json"),
            )
        )
    steps.append(
        Step(
            "verify", "verify", "verify", "@plan", tuple(step.key for step in steps), {}
        )
    )
    return steps
