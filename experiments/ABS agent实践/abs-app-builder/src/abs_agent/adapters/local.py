from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, Callable


class LocalABSAdapter:
    """Persistent local platform simulator with an idempotent operation ledger."""

    platform_name = "local-simulator"

    def __init__(self, data_dir: Path):
        self.path = data_dir / "platform.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        if not self.path.exists():
            self._save({"version": 0, "apps": {}, "operations": {}})

    def apply_plan(self, plan: dict[str, Any]) -> dict[str, Any]:
        task_id = plan["task_id"]
        plan_hash = plan["plan_hash"]
        app = self._operation(
            f"{task_id}:{plan_hash}:app:{plan['app']['ref']}",
            lambda state: self._create_app(state, plan),
        )
        app_id = app["id"]

        tables: dict[str, dict[str, Any]] = {}
        for table_plan in plan["tables"]:
            table = self._operation(
                f"{task_id}:{plan_hash}:table:{table_plan['ref']}",
                lambda state, table_plan=table_plan: self._create_table(state, app_id, table_plan),
            )
            tables[table_plan["ref"]] = table
            for field_plan in table_plan["fields"]:
                if field_plan["type"] == "link":
                    continue
                self._operation(
                    f"{task_id}:{plan_hash}:field:{field_plan['ref']}",
                    lambda state, table_id=table["id"], field_plan=field_plan: self._create_field(
                        state, app_id, table_id, field_plan
                    ),
                )

        for relation_plan in plan["relations"]:
            self._operation(
                f"{task_id}:{plan_hash}:relation:{relation_plan['ref']}",
                lambda state, relation_plan=relation_plan: self._create_relation(
                    state, app_id, tables, relation_plan
                ),
            )

        for view_plan in plan["views"]:
            self._operation(
                f"{task_id}:{plan_hash}:view:{view_plan['ref']}",
                lambda state, view_plan=view_plan: self._create_view(
                    state, app_id, tables[view_plan["table_ref"]]["id"], view_plan
                ),
            )

        rows_by_ref: dict[str, str] = {}
        for row_plan in plan["sample_data"]:
            record = self._operation(
                f"{task_id}:{plan_hash}:record:{row_plan['ref']}",
                lambda state, row_plan=row_plan: self._create_record(
                    state,
                    app_id,
                    tables[row_plan["table_ref"]]["id"],
                    row_plan,
                    rows_by_ref,
                ),
            )
            rows_by_ref[row_plan["ref"]] = record["id"]

        return self.snapshot(app_id)

    def snapshot(self, app_id: str) -> dict[str, Any]:
        with self._lock:
            state = self._load()
            app = state["apps"].get(app_id)
            if not app:
                raise KeyError(app_id)
            return copy.deepcopy(app)

    def _operation(self, key: str, mutate: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
        with self._lock:
            state = self._load()
            if key in state["operations"]:
                return copy.deepcopy(state["operations"][key]["result"])
            result = mutate(state)
            state["operations"][key] = {"status": "SUCCEEDED", "result": result}
            state["version"] += 1
            self._save(state)
            return copy.deepcopy(result)

    def _create_app(self, state: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
        app_id = f"app_{uuid.uuid4().hex[:12]}"
        app = {
            "id": app_id,
            "ref": plan["app"]["ref"],
            "name": plan["app"]["name"],
            "workspace_ref": plan["app"]["workspace_ref"],
            "task_id": plan["task_id"],
            "plan_hash": plan["plan_hash"],
            "tables": {},
            "relations": {},
        }
        state["apps"][app_id] = app
        return {"id": app_id, "ref": app["ref"], "name": app["name"]}

    def _create_table(self, state: dict[str, Any], app_id: str, table_plan: dict[str, Any]) -> dict[str, Any]:
        table_id = f"tbl_{uuid.uuid4().hex[:12]}"
        table = {
            "id": table_id,
            "ref": table_plan["ref"],
            "name": table_plan["name"],
            "fields": {},
            "views": {},
            "records": {},
        }
        state["apps"][app_id]["tables"][table_id] = table
        return {"id": table_id, "ref": table["ref"], "name": table["name"]}

    def _create_field(
        self,
        state: dict[str, Any],
        app_id: str,
        table_id: str,
        field_plan: dict[str, Any],
    ) -> dict[str, Any]:
        field_id = f"fld_{uuid.uuid4().hex[:12]}"
        field = {"id": field_id, **copy.deepcopy(field_plan)}
        state["apps"][app_id]["tables"][table_id]["fields"][field_id] = field
        return {"id": field_id, "ref": field["ref"], "type": field["type"]}

    def _create_relation(
        self,
        state: dict[str, Any],
        app_id: str,
        tables: dict[str, dict[str, Any]],
        relation_plan: dict[str, Any],
    ) -> dict[str, Any]:
        relation_id = f"rel_{uuid.uuid4().hex[:12]}"
        relation = {
            "id": relation_id,
            **copy.deepcopy(relation_plan),
            "from_table_id": tables[relation_plan["from_table"]]["id"],
            "to_table_id": tables[relation_plan["to_table"]]["id"],
        }
        state["apps"][app_id]["relations"][relation_id] = relation
        link_field = {
            "id": f"fld_{uuid.uuid4().hex[:12]}",
            "ref": relation_plan["field_ref"],
            "name": "所属项目",
            "type": "link",
            "required": not relation_plan["nullable"],
            "relation_ref": relation_plan["ref"],
        }
        from_table = state["apps"][app_id]["tables"][relation["from_table_id"]]
        from_table["fields"][link_field["id"]] = link_field
        return {"id": relation_id, "ref": relation["ref"], "field_id": link_field["id"]}

    def _create_view(
        self,
        state: dict[str, Any],
        app_id: str,
        table_id: str,
        view_plan: dict[str, Any],
    ) -> dict[str, Any]:
        view_id = f"view_{uuid.uuid4().hex[:12]}"
        view = {"id": view_id, **copy.deepcopy(view_plan)}
        state["apps"][app_id]["tables"][table_id]["views"][view_id] = view
        return {"id": view_id, "ref": view["ref"], "name": view["name"]}

    def _create_record(
        self,
        state: dict[str, Any],
        app_id: str,
        table_id: str,
        row_plan: dict[str, Any],
        rows_by_ref: dict[str, str],
    ) -> dict[str, Any]:
        record_id = f"rec_{uuid.uuid4().hex[:12]}"
        values = copy.deepcopy(row_plan["values"])
        for key, value in list(values.items()):
            if key.endswith(".project") and isinstance(value, str):
                if value not in rows_by_ref:
                    raise ValueError(f"关联行尚未创建: {value}")
                values[key] = rows_by_ref[value]
        record = {"id": record_id, "ref": row_plan["ref"], "values": values}
        state["apps"][app_id]["tables"][table_id]["records"][record_id] = record
        return {"id": record_id, "ref": record["ref"]}

    def _load(self) -> dict[str, Any]:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self, payload: dict[str, Any]) -> None:
        fd, temp_name = tempfile.mkstemp(prefix=".platform.", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

