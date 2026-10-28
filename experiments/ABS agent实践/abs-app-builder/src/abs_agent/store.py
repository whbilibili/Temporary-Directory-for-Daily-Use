from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any


class JsonTaskStore:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.tasks_dir = data_dir / "tasks"
        self.tasks_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def save(self, task: dict[str, Any]) -> None:
        path = self.tasks_dir / f"{task['task_id']}.json"
        with self._lock:
            _atomic_write(path, task)

    def get(self, task_id: str) -> dict[str, Any]:
        path = self.tasks_dir / f"{task_id}.json"
        if not path.exists():
            raise KeyError(task_id)
        with self._lock:
            return json.loads(path.read_text(encoding="utf-8"))


def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)

