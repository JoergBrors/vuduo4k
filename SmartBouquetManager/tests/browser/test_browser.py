"""Playwright scenario as pytest tests, for the VS Code Test Explorer.

Deliberately not a package: `unittest discover` skips this directory.
"""
import importlib.util
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
spec = importlib.util.spec_from_file_location("browser_test", Path(__file__).resolve().parents[2] / "tools" / "browser_test.py")
browser_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(browser_test)


@pytest.mark.parametrize("engine", ["webkit", "chromium"])
def test_scenario(engine, tmp_path):
    with sync_api.sync_playwright() as playwright:
        assert browser_test.run(playwright, engine, tmp_path)
