from typing import Annotated, Literal
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field, model_validator

ResourceRef = Annotated[
    str, Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_]*$")
]
Name = Annotated[str, Field(min_length=1, max_length=120)]
Description = Annotated[str, Field(min_length=1, max_length=1000)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Application(StrictModel):
    name: Name
    description: Description


class PlainConfig(StrictModel):
    required: bool = False


class SelectConfig(PlainConfig):
    options: Annotated[list[Name], Field(min_length=1, max_length=100)]

    @model_validator(mode="after")
    def unique_options(self):
        if len({name_key(name) for name in self.options}) != len(self.options):
            raise ValueError("duplicate select option")
        return self


class DecimalConfig(PlainConfig):
    precision: Annotated[int, Field(ge=0, le=8)] = 2


class FieldIdentity(StrictModel):
    ref: ResourceRef
    name: Name


class PlainField(FieldIdentity):
    type: Literal["short_text", "long_text", "phone", "number", "date_time", "person"]
    config: PlainConfig = Field(default_factory=PlainConfig)


class SelectField(FieldIdentity):
    type: Literal["single_select"]
    config: SelectConfig


class DecimalField(FieldIdentity):
    type: Literal["decimal"]
    config: DecimalConfig = Field(default_factory=DecimalConfig)


FieldDefinition = Annotated[
    PlainField | SelectField | DecimalField, Field(discriminator="type")
]


class TableSpec(FieldIdentity):
    description: Description
    display_field_ref: ResourceRef | None = None
    fields: Annotated[list[FieldDefinition], Field(min_length=1, max_length=100)]


class RelationSpec(FieldIdentity):
    source_table_ref: ResourceRef
    target_table_ref: ResourceRef
    cardinality: Literal["many_to_one"]


def name_key(name: str) -> str:
    return normalize("NFC", name).casefold()


class PlanDesign(StrictModel):
    app: Application
    tables: Annotated[list[TableSpec], Field(min_length=1, max_length=30)]
    relations: Annotated[list[RelationSpec], Field(max_length=100)] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_resources(self):
        tables = {table.ref: table for table in self.tables}
        refs = [table.ref for table in self.tables]
        table_names: set[str] = set()
        field_names: dict[str, set[str]] = {}
        for table in self.tables:
            title = name_key(table.name)
            if title in table_names:
                raise ValueError("duplicate table name")
            table_names.add(title)
            names = {name_key(field.name) for field in table.fields}
            if len(names) != len(table.fields):
                raise ValueError("duplicate field name")
            field_names[table.ref] = names
            table_field_refs = [field.ref for field in table.fields]
            refs.extend(table_field_refs)
            if (
                table.display_field_ref is not None
                and table.display_field_ref not in table_field_refs
            ):
                raise ValueError("display field does not belong to its table")

        for relation in self.relations:
            if (
                relation.source_table_ref not in tables
                or relation.target_table_ref not in tables
            ):
                raise ValueError("relation references a missing table")
            if relation.source_table_ref == relation.target_table_ref:
                raise ValueError("cross-table relation requires two distinct tables")
            name = name_key(relation.name)
            names = field_names[relation.source_table_ref]
            if name in names:
                raise ValueError("relation conflicts with a field or relation name")
            names.add(name)
            refs.append(relation.ref)

        if len(set(refs)) != len(refs):
            raise ValueError("duplicate logical resource reference")
        return self


class ApplicationPlan(PlanDesign):
    schema_version: Literal[1] = 1
    plan_id: str
    version: Annotated[int, Field(ge=1)]
    status: Literal["review", "confirmed"] = "review"


class PlannerTurn(StrictModel):
    kind: Literal["clarify", "consult", "plan_ready"]
    reply: Annotated[str, Field(min_length=1, max_length=3000)]
    plan: PlanDesign | None = None

    @model_validator(mode="after")
    def validate_kind(self):
        if (self.kind == "plan_ready") != (self.plan is not None):
            raise ValueError("only a plan_ready turn can include a plan")
        return self
