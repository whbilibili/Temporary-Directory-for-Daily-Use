import httpx

from abs_builder.adapters.capabilities import inspect_target
from abs_builder.adapters.nocodb import NocoDB
from abs_builder.settings import Settings


def nc_settings(**overrides):
    return Settings.model_validate(
        {
            "nocodb_origin": "https://nocodb.test",
            "nocodb_token": "unit-test-token",
            "nocodb_target_mode": "existing_base",
            "nocodb_base_id": "p_test",
            "validation_only": False,
            **overrides,
        }
    )


def test_v3_reads_only_the_authorized_target():
    requests = []
    responses = {
        "/api/v3/meta/bases/p_test": {
            "id": "p_test",
            "title": "Test Base",
            "workspace_id": "w_test",
        },
        "/api/v3/meta/bases/p_test/tables": {"list": [{"id": "m_test"}]},
        "/api/v3/meta/bases/p_test/tables/m_test": {
            "id": "m_test",
            "base_id": "p_test",
            "fields": [{"id": "f_test"}],
        },
    }

    def upstream(request):
        assert request.method == "GET"
        assert request.headers["xc-token"] == "unit-test-token"
        requests.append(request.url.path)
        return httpx.Response(200, json=responses[request.url.path])

    settings = nc_settings(nocodb_workspace_id="w_test")
    with NocoDB(settings, transport=httpx.MockTransport(upstream)) as client:
        report = inspect_target(settings, client=client)

    assert requests == list(responses)
    assert report.api_variant == "v3"
    assert report.capabilities.sampled_fields == 1
    assert report.capabilities.can_create_base == "unknown"
    public = report.model_dump_json()
    assert (
        "m_test" not in public
        and "f_test" not in public
        and "unit-test-token" not in public
    )


def test_v3_to_v2_fallback_after_missing_endpoint():
    def upstream(request):
        if request.url.path.startswith("/api/v3/"):
            return httpx.Response(404)
        if request.url.path.endswith("tables/m_test"):
            return httpx.Response(
                200,
                json={
                    "id": "m_test",
                    "base_id": "p_test",
                    "columns": [{"id": "f_test"}],
                },
            )
        if request.url.path.endswith("/tables"):
            return httpx.Response(200, json={"list": [{"id": "m_test"}]})
        return httpx.Response(200, json={"id": "p_test"})

    settings = nc_settings()
    with NocoDB(settings, transport=httpx.MockTransport(upstream)) as client:
        report = inspect_target(settings, client=client)
    assert report.api_variant == "v2" and report.capabilities.sampled_table


def test_denied_read_does_not_probe_another_endpoint():
    paths = []

    def upstream(request):
        paths.append(request.url.path)
        return httpx.Response(
            403, json={"message": "sensitive token or request details"}
        )

    settings = nc_settings()
    with NocoDB(settings, transport=httpx.MockTransport(upstream)) as client:
        report = inspect_target(settings, client=client)
    assert paths == ["/api/v3/meta/bases/p_test"]
    assert report.capabilities.reason == "http_error_403"
    assert "sensitive" not in report.model_dump_json()


def test_workspace_without_sample_base_never_reads_unapproved_base():
    def upstream(request):
        assert request.method == "GET"
        assert request.url.path == "/api/v3/meta/workspaces/w_test/bases"
        return httpx.Response(
            200, json={"list": [{"id": "p_another", "workspace_id": "w_test"}]}
        )

    settings = nc_settings(
        nocodb_target_mode="create_base",
        nocodb_workspace_id="w_test",
        nocodb_base_id=None,
    )
    with NocoDB(settings, transport=httpx.MockTransport(upstream)) as client:
        report = inspect_target(settings, client=client)
    assert report.capabilities.reason == "no_authorized_sample_base"
    assert not report.capabilities.sampled_table
