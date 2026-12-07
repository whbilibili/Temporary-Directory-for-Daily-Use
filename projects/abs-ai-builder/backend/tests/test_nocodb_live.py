import pytest

from abs_builder.adapters.capabilities import inspect_target
from abs_builder.settings import Settings


@pytest.mark.nocodb_live
def test_authorized_nocodb_target_has_readable_table_schema():
    settings = Settings()
    if not settings.nocodb_configured:
        pytest.skip("Authorized NocoDB test target is not configured")
    report = inspect_target(settings)
    assert report.capabilities.state == "readable", report.capabilities.reason
    assert report.capabilities.sampled_table, report.capabilities.reason
    assert report.capabilities.can_read_table_structure == "supported"
