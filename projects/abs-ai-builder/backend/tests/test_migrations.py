from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from abs_builder.persistence.database import create_database_engine

ALEMBIC_CONFIG = Path(__file__).parents[1] / "alembic.ini"


def test_schema_upgrade_and_constraints(tmp_path, monkeypatch):
    path = tmp_path / "business.sqlite3"
    monkeypatch.setenv("ABS_DATABASE_PATH", str(path))
    config = Config(str(ALEMBIC_CONFIG))
    command.upgrade(config, "head")
    command.upgrade(config, "head")
    command.check(config)

    engine = create_database_engine(path)
    try:
        assert set(inspect(engine).get_table_names()) == {
            "sessions",
            "messages",
            "plan_versions",
            "confirmations",
            "build_runs",
            "build_steps",
            "step_attempts",
            "resource_mappings",
            "run_events",
            "alembic_version",
        }
        assert any(
            index["name"] == "uq_build_runs_active_session" and index["unique"]
            for index in inspect(engine).get_indexes("build_runs")
        )
        with engine.connect() as connection:
            assert (
                connection.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
            )
            assert not connection.execute(text("PRAGMA foreign_key_check")).all()
        with pytest.raises(IntegrityError), engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO run_events (run_id, seq, event_type, public_payload_json, created_at) "
                    "VALUES ('missing', 1, 'queued', '{}', '2026-11-23')"
                )
            )
    finally:
        engine.dispose()
