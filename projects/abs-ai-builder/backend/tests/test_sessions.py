from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import insert

from abs_builder.api import create_app
from abs_builder.persistence.models import messages
from abs_builder.persistence.sessions import create_session
from abs_builder.settings import Settings


def test_session_lifecycle_persists_and_checks_ownership(tmp_path, monkeypatch):
    database_path = tmp_path / "business.sqlite3"
    monkeypatch.setenv("ABS_DATABASE_PATH", str(database_path))
    command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
    settings = Settings(
        _env_file=None,
        database_path=database_path,
        operator_access_code="ephemeral-test-code",
        session_secret="synthetic_test_signing_secret_at_least_32_characters",
        validation_only=True,
    )
    headers = {"Origin": settings.web_origin}
    app = create_app(settings)
    with TestClient(app) as client:
        assert client.post("/api/v1/sessions", headers=headers).status_code == 401
        assert (
            client.post(
                "/api/v1/operator/session",
                headers=headers,
                json={"access_code": "ephemeral-test-code"},
            ).status_code
            == 200
        )
        assert client.post("/api/v1/sessions").status_code == 403
        created = client.post("/api/v1/sessions", headers=headers)
        assert created.status_code == 201
        session_id = created.json()["session_id"]
        other_session = create_session(app.state.database, "different-operator")
        assert client.get(f"/api/v1/sessions/{other_session}").status_code == 404
        with app.state.database.begin() as connection:
            connection.execute(
                insert(messages),
                [
                    {
                        "id": "m2",
                        "session_id": session_id,
                        "role": "assistant",
                        "status": "delivered",
                        "content": "第二条",
                        "created_at": "2026-11-23T11:01:00+00:00",
                    },
                    {
                        "id": "m1",
                        "session_id": session_id,
                        "role": "user",
                        "status": "delivered",
                        "content": "第一条",
                        "created_at": "2026-11-23T11:00:00+00:00",
                    },
                ],
            )
        cookie = client.cookies.get("abs_operator")

    with TestClient(create_app(settings)) as fresh:
        fresh.cookies.set("abs_operator", cookie)
        restored = fresh.get(f"/api/v1/sessions/{session_id}")
    assert restored.status_code == 200
    assert [message["id"] for message in restored.json()["messages"]] == ["m1", "m2"]
    assert restored.json()["active_plan_version"] is None
