"""Read-only example tools; fixtures are synthetic, never production data."""
from pydantic import BaseModel, ConfigDict, Field


class SalesQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    min_amount: float = Field(default=0, ge=0, le=1_000_000_000)


SALES = (
    {"name": "北辰商机", "stage": "洽谈", "amount": 12000},
    {"name": "青禾商机", "stage": "成交", "amount": 28000},
    {"name": "山川商机", "stage": "洽谈", "amount": 16000},
)
TOOLS = [{"type": "function", "function": {
    "name": "summarize_sales",
    "description": "统计本地合成商机数据的数量、金额与阶段分组。只读，不操作业务平台。",
    "parameters": SalesQuery.model_json_schema(),
}}]


def execute_tool(name: str, arguments: dict) -> dict:
    if name != "summarize_sales":
        raise ValueError("工具未注册，拒绝执行")
    query = SalesQuery.model_validate(arguments)
    records = [r for r in SALES if r["amount"] >= query.min_amount]
    groups: dict[str, dict] = {}
    for record in records:
        group = groups.setdefault(record["stage"], {"count": 0, "amount": 0})
        group["count"] += 1
        group["amount"] += record["amount"]
    return {"source": "本地合成数据", "count": len(records),
            "total_amount": sum(r["amount"] for r in records), "by_stage": groups}

