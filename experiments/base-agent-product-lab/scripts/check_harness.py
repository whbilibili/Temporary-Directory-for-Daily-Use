"""Validate the coding harness without starting services or mutating business data."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "docs/exec-plans/feature-list.json"
PROGRESS = ROOT / "docs/exec-plans/progress.txt"
REQUIRED = (
    "AGENTS.md",
    "ARCHITECTURE.md",
    "PLANS.md",
    "docs/caveats.md",
    "docs/QUALITY_SCORE.md",
    "docs/RELIABILITY.md",
    "docs/SECURITY.md",
    "docs/PRODUCT_SENSE.md",
    "docs/exec-plans/feature-list.json",
    "docs/exec-plans/progress.txt",
    "docs/exec-plans/issues.json",
    "docs/exec-plans/tech-debt-tracker.md",
    "docs/design-docs/index.md",
    "docs/product-specs/index.md",
)
VALID_STATUS = {"pending", "in_progress", "completed", "failed", "blocked"}


def main() -> None:
    errors: list[str] = []
    for name in REQUIRED:
        if not (ROOT / name).is_file():
            errors.append(f"missing harness file: {name}")

    agents_lines = (ROOT / "AGENTS.md").read_text().splitlines()
    progress_lines = PROGRESS.read_text().splitlines()
    if len(agents_lines) > 100:
        errors.append(f"AGENTS.md exceeds 100 lines: {len(agents_lines)}")
    if len(progress_lines) > 200:
        errors.append(f"progress.txt exceeds 200 lines: {len(progress_lines)}")

    try:
        payload = json.loads(PLAN.read_text())
        if payload.get("mode") != "monolithic":
            errors.append("T108 harness must remain monolithic until explicitly redesigned")
        if payload.get("execution") != "serial":
            errors.append("T108 harness must remain serial until the user authorizes parallel work")
        tasks = payload["tasks"]
        ids = [task["task_id"] for task in tasks]
        if len(ids) != len(set(ids)):
            errors.append("duplicate task_id in harness")
        for task in tasks:
            task_id = task.get("task_id", "<unknown>")
            if task.get("status") not in VALID_STATUS:
                errors.append(f"{task_id}: invalid status")
            if task.get("plan_path") is not None:
                errors.append(f"{task_id}: serial task must have null plan_path")
            if not task.get("verification"):
                errors.append(f"{task_id}: missing verification command")
            if not task.get("acceptance_criteria"):
                errors.append(f"{task_id}: missing acceptance criteria")
            metadata = task.get("metadata", {})
            if not metadata.get("files_affected"):
                errors.append(f"{task_id}: missing files_affected")
            contracts = task.get("contracts", {})
            for key in ("database", "backend_api", "external_integration", "coding_standards_ref"):
                if key not in contracts:
                    errors.append(f"{task_id}: missing contracts.{key}")
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        errors.append(f"invalid feature-list.json: {exc}")

    active_entries = [path.name for path in (ROOT / "docs/exec-plans/active").iterdir()]
    if active_entries not in ([], [".gitkeep"]):
        errors.append(f"serial active directory must be empty: {active_entries}")

    if errors:
        raise SystemExit("\n".join(errors))
    print(f"PASS: harness valid, {len(tasks)} serial tasks, next={next_pending(tasks)}")


def next_pending(tasks: list[dict]) -> str:
    return next((task["task_id"] for task in tasks if task["status"] in {"pending", "failed"}), "none")


if __name__ == "__main__":
    main()
