import importlib.util
import json
from pathlib import Path

import httpx
import pytest

spec = importlib.util.spec_from_file_location(
    "pipe_installer", Path(__file__).resolve().parents[2] / "openwebui/install.py",
)
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


@pytest.mark.parametrize("existing", [False, True])
def test_install_idempotent_and_preserves_other_functions(existing):
    calls = []
    record = {**installer.function_form(), "is_active": existing, "type": "pipe"}

    def handle(request):
        calls.append((request.method, request.url.path))
        path = request.url.path
        if path.endswith("/list"):
            data = ([record] if existing else []) + [{"id": "hermes", "is_active": True}]
        elif path == "/api/models":
            data = {"data": [{"id": installer.FUNCTION_ID}, {"id": "hermes"}]}
        else:
            if path.endswith("/toggle"):
                record["is_active"] = True
            data = record
        return httpx.Response(200, json=data)

    with httpx.Client(base_url="http://localhost:3000", transport=httpx.MockTransport(handle)) as c:
        assert installer.install(c)["model_visible"] is True
    assert not any("/sync" in path or "hermes" in path for _, path in calls)
    assert sum(path.endswith("/toggle") for _, path in calls) == (0 if existing else 1)
    assert not any("valves" in path for _, path in calls)


def test_export_has_no_credentials(tmp_path):
    records = json.loads(installer.export(tmp_path / "pipe.json").read_text())
    assert records[0]["is_active"] is False and records[0]["type"] == "pipe"
    assert records[0]["id"] == installer.FUNCTION_ID
    assert "LLM_API_KEY" not in records[0]["content"]


def test_missing_credentials_do_not_mutate(monkeypatch, tmp_path):
    monkeypatch.setattr(installer, "KEY_FILE", tmp_path / "absent.env")
    monkeypatch.delenv("OPENWEBUI_API_KEY", raising=False)
    monkeypatch.delenv("OPENWEBUI_ACCESS_TOKEN", raising=False)
    with pytest.raises(ValueError, match="配置"):
        installer.credentials()


def test_credentials_never_sent_to_remote_host(monkeypatch, tmp_path):
    monkeypatch.setattr(installer, "KEY_FILE", tmp_path / "absent.env")
    monkeypatch.setenv("OPENWEBUI_API_KEY", "test-secret")
    monkeypatch.setenv("OPENWEBUI_URL", "https://evil.test")
    with pytest.raises(ValueError, match="本机"):
        installer.credentials()
