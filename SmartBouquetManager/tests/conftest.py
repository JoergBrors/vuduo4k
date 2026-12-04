"""Mark tests that use real servers or file transactions as integration tests."""
import pytest

INTEGRATION = {"test_web", "test_apply", "test_receiver_contract", "test_astra_source", "test_templates_snapshots", "test_scan",
               "test_scan_plugin"}


def pytest_collection_modifyitems(items):
    for item in items:
        if item.module.__name__.rsplit(".", 1)[-1] == "test_browser":
            item.add_marker(pytest.mark.browser)
        if item.module.__name__.rsplit(".", 1)[-1] in INTEGRATION:
            item.add_marker(pytest.mark.integration)
