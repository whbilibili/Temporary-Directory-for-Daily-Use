from fastapi.testclient import TestClient

from abs_builder.api import create_app
from abs_builder.builds.ledger import interrupt


def test_auth_and_replay_from_requested_sequence(queued_build):
    engine, settings, _, run = queued_build
    interrupt(engine, run, "write_outcome_unknown", unknown=True)
    config = settings.model_copy(update={"validation_only": True})
    with TestClient(create_app(config)) as client:
        path = f"/api/v1/runs/{run}/events"
        assert client.get(path).status_code == 401
        assert (
            client.post(
                "/api/v1/operator/session",
                headers={"Origin": settings.web_origin},
                json={"access_code": "test-access"},
            ).status_code
            == 200
        )
        result = client.get(path, headers={"Last-Event-ID": "1"})
        assert result.status_code == 200
        assert "text/event-stream" in result.headers["content-type"]
        assert "id: 2" in result.text and "id: 1" not in result.text
        assert "event: close" in result.text
        assert client.get(path, params={"after_seq": 50}).status_code == 409
