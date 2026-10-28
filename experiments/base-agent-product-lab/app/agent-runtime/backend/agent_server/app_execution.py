"""Local durable execution kernel; adapters are injected by trusted server code.

No MCP adapter or HTTP endpoint is registered here. A recorded success is not
proof of platform correctness; runs finish executed_unverified pending a grader.
"""
from __future__ import annotations

import copy
import fcntl
import hashlib
import hmac
import json
import os
import secrets
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid4

from .app_spec import compile_app_spec


class RunRefused(ValueError):
    """Invalid approval, identity, binding, state or concurrent worker."""


class StepAdapter(Protocol):
    def execute(self, tool: str, arguments: dict, operation_id: str) -> dict:
        """Return resource id or record_ids; unknown effects must raise."""


def _hash(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def _valid_id(value):
    return isinstance(value, (str, int)) and not isinstance(value, bool) and bool(str(value).strip())


class AppRunStore:
    compile = staticmethod(compile_app_spec)

    def __init__(self, root: Path, clock: Callable[[], float] = time.time):
        self.root = root
        self.clock = clock
        root.mkdir(parents=True, exist_ok=True)

    def _path(self, run_id):
        if not isinstance(run_id, str) or str(UUID(run_id)) != run_id:
            raise RunRefused("invalid run id")
        return self.root / f"{run_id}.json"

    def _save(self, run):
        path = self._path(run["run_id"])
        fd, tmp = tempfile.mkstemp(dir=self.root, prefix=".checkpoint-")
        try:
            with os.fdopen(fd, "w") as handle:
                json.dump(run, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
            dir_fd = os.open(self.root, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def _load(self, run_id, owner):
        run = json.loads(self._path(run_id).read_text())
        if run["owner"] != owner:
            raise RunRefused("run owner mismatch")
        expected = self.compile(run["spec"])
        if expected["plan_hash"] != run["plan_hash"] or (
            _hash(run["user_bindings"]) != run["bindings_hash"]
        ):
            raise RunRefused("approved plan or user bindings changed")
        return run, expected

    def preview(self, raw: dict, *, owner: str, user_bindings: dict, ttl: int = 900):
        """Trusted owner/bindings come from server auth, never model arguments."""
        if not isinstance(owner, str) or not owner.strip() or type(ttl) is not int or ttl <= 0:
            raise RunRefused("invalid owner or expiry")
        plan = self.compile(raw)
        if not isinstance(user_bindings, dict) or any(
            not isinstance(k, str) or not k.strip() or not _valid_id(v)
            for k, v in user_bindings.items()
        ):
            raise RunRefused("invalid trusted user bindings")
        needed = {v["user_ref"] for t in plan["spec"].get("tables", []) for r in t["records"]
                  for v in r["values"].values() if isinstance(v, dict) and "user_ref" in v}
        if not needed <= set(user_bindings):
            raise RunRefused("unresolved user reference")
        token = secrets.token_urlsafe(32)
        run = {"run_id": str(uuid4()), "owner": owner, "spec": plan["spec"],
               "plan_hash": plan["plan_hash"], "user_bindings": copy.deepcopy(user_bindings),
               "bindings_hash": _hash(user_bindings),
               "token_hash": hashlib.sha256(token.encode()).hexdigest(),
               "expires_at": self.clock() + ttl, "approved": False,
               "status": "awaiting_confirmation", "steps": {}}
        self._save(run)
        return {"run_id": run["run_id"], "plan_hash": run["plan_hash"],
                "confirmation_token": token, "plan": plan}

    def _lock(self, run_id):
        path = self._path(run_id).with_suffix(".lock")
        handle = path.open("a")
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            handle.close()
            raise RunRefused("run already executing") from exc
        return handle

    def decide(self, run_id, *, owner, token, plan_hash, approved: bool):
        with self._lock(run_id):
            run, _ = self._load(run_id, owner)
            if type(approved) is not bool or not isinstance(token, str):
                raise RunRefused("invalid decision")
            if run["status"] != "awaiting_confirmation":
                raise RunRefused("decision already consumed")
            if self.clock() >= run["expires_at"]:
                run["status"] = "expired"
                self._save(run)
                raise RunRefused("approval expired")
            if plan_hash != run["plan_hash"] or not hmac.compare_digest(
                hashlib.sha256(token.encode()).hexdigest(), run["token_hash"]
            ):
                raise RunRefused("approval mismatch")
            run["token_hash"] = ""
            run["approved"] = approved
            run["status"] = "approved" if approved else "rejected"
            self._save(run)
            return self.inspect(run_id, owner=owner)

    def inspect(self, run_id, *, owner):
        run, _ = self._load(run_id, owner)
        result = copy.deepcopy(run)
        result.pop("token_hash", None)
        return result

    def _resolve(self, value, run):
        if isinstance(value, list):
            return [self._resolve(item, run) for item in value]
        if not isinstance(value, dict):
            return value
        if set(value) == {"step_ref", "result_key"}:
            step = run["steps"].get(value["step_ref"], {})
            if step.get("status") != "succeeded":
                raise RunRefused("unresolved step reference")
            result = step["result"].get(value["result_key"])
            if not _valid_id(result):
                raise RunRefused("missing resource id")
            return result
        if set(value) == {"user_ref"}:
            return run["user_bindings"][value["user_ref"]]
        if set(value) == {"record_ref"}:
            records = run["steps"].get("records_requirements", {}).get("result", {})
            result = records.get("record_ids", {}).get(value["record_ref"])
            if not _valid_id(result):
                raise RunRefused("missing requirement record id")
            return result
        return {key: self._resolve(item, run) for key, item in value.items()}

    @staticmethod
    def _check_result(step, result):
        if not isinstance(result, dict) or result.get("status") != "succeeded":
            raise RunRefused("adapter did not report a successful step")
        if step["tool"] == "nocodb_insert_records":
            expected = {r["key"] for r in step["arguments"]["records"]}
            mapping = result.get("record_ids")
            if not isinstance(mapping, dict) or set(mapping) != expected or any(
                not _valid_id(value) for value in mapping.values()
            ):
                raise RunRefused("incomplete record id mapping")
        elif step["tool"] == "nocodb_get_app_snapshot":
            if not isinstance(result.get("snapshot"), dict):
                raise RunRefused("missing snapshot")
        elif not _valid_id(result.get("id")):
            raise RunRefused("missing created resource id")

    def execute(self, run_id, *, owner, adapter: StepAdapter, max_steps: int = 8):
        """Execute only approved runs. Unknown outcomes always stop replay."""
        if type(max_steps) is not int or not 1 <= max_steps <= 8:
            raise RunRefused("invalid step budget")
        with self._lock(run_id):
            run, plan = self._load(run_id, owner)
            if not run["approved"] or run["status"] not in {"approved", "running", "paused"}:
                raise RunRefused("run is not approved or cannot be resumed")
            if any(s["status"] in {"started", "unknown"} for s in run["steps"].values()):
                run["status"] = "unknown"
                self._save(run)
                return self.inspect(run_id, owner=owner)
            completed_now = 0
            for step in plan["steps"]:
                key = step["key"]
                if run["steps"].get(key, {}).get("status") == "succeeded":
                    continue
                if completed_now == max_steps:
                    run["status"] = "paused"
                    self._save(run)
                    return self.inspect(run_id, owner=owner)
                if any(run["steps"].get(d, {}).get("status") != "succeeded"
                       for d in step["depends_on"]):
                    raise RunRefused("dependency not complete")
                arguments = self._resolve(step["arguments"], run)
                operation_id = f"{run_id}:{plan['plan_hash']}:{key}"
                run["status"] = "running"
                run["steps"][key] = {"status": "started", "operation_id": operation_id}
                self._save(run)  # must survive a crash before the side effect
                try:
                    result = adapter.execute(step["tool"], arguments, operation_id)
                    self._check_result(step, result)
                    # Validate persistence BEFORE treating the operation as successful.
                    json.dumps(result, allow_nan=False)
                except Exception as exc:  # noqa: BLE001 — any adapter error may follow a write
                    run["steps"][key]["status"] = "unknown"
                    run["steps"][key]["error_type"] = type(exc).__name__
                    run["status"] = "unknown"
                    self._save(run)
                    return self.inspect(run_id, owner=owner)
                run["steps"][key].update(status="succeeded", result=copy.deepcopy(result))
                self._save(run)
                completed_now += 1
            run["status"] = "executed_unverified"
            self._save(run)
            return self.inspect(run_id, owner=owner)
