from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from itsdangerous import TimestampSigner

from abs_builder.api import create_app
from abs_builder.api.auth import SESSION_AGE
from abs_builder.settings import Settings

ORIGIN = "http://127.0.0.1:3000"
ACCESS_CODE = "disposable-test-access"
PATH = "/api/v1/operator/session"


def configured_settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        web_origin=ORIGIN,
        operator_access_code=ACCESS_CODE,
        session_secret="disposable-tests-only-key" * 2,
        database_path=tmp_path / "business.sqlite3",
        validation_only=True,
    )


def test_login_and_read_session(tmp_path):
    with TestClient(create_app(configured_settings(tmp_path))) as client:
        assert client.get(PATH).status_code == 401
        forbidden = client.post(
            PATH,
            json={"access_code": ACCESS_CODE},
            headers={"Origin": "https://other.test"},
        )
        assert forbidden.status_code == 403
        login = client.post(
            PATH, json={"access_code": ACCESS_CODE}, headers={"Origin": ORIGIN}
        )
        assert login.status_code == 200
        assert "HttpOnly" in login.headers["set-cookie"]
        assert "SameSite=strict" in login.headers["set-cookie"]
        assert client.get(PATH).json()["operator_id"] == login.json()["operator_id"]
        assert ACCESS_CODE not in login.text


def test_expired_session(tmp_path, monkeypatch):
    with TestClient(create_app(configured_settings(tmp_path))) as client:
        monkeypatch.setattr(TimestampSigner, "get_timestamp", lambda _: 100)
        assert (
            client.post(
                PATH, json={"access_code": ACCESS_CODE}, headers={"Origin": ORIGIN}
            ).status_code
            == 200
        )
        monkeypatch.setattr(
            TimestampSigner, "get_timestamp", lambda _: 101 + SESSION_AGE
        )
        assert client.get(PATH).status_code == 401


def test_rate_limit_and_error_redaction(tmp_path):
    with TestClient(create_app(configured_settings(tmp_path))) as client:
        headers = {"Origin": ORIGIN}
        for _ in range(5):
            attempt = client.post(
                PATH, json={"access_code": "incorrect"}, headers=headers
            )
            assert attempt.status_code == 401
            assert "incorrect" not in attempt.text
        assert (
            client.post(
                PATH, json={"access_code": ACCESS_CODE}, headers=headers
            ).status_code
            == 429
        )
        validation = client.post(
            PATH, json={"unexpected": ACCESS_CODE}, headers=headers
        )
        assert validation.status_code == 422
        assert ACCESS_CODE not in validation.text


def test_health_reports_schema_and_integration_availability(tmp_path, monkeypatch):
    settings = configured_settings(tmp_path)
    monkeypatch.setenv("ABS_DATABASE_PATH", str(settings.database_path))
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/healthz").status_code == 503
        config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
        command.upgrade(config, "head")
        response = client.get("/api/v1/healthz")
        assert response.json() == {
            "status": "ok",
            "schema": "ready",
            "operator_configured": True,
            "model_configured": False,
            "nocodb_configured": False,
        }
        assert str(tmp_path) not in response.text
