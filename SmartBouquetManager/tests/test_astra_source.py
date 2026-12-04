"""Download, archive and refresh logic with local synthetic data. No network."""
import io
import json
import os
import stat
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path

from sbm import assistant, astra_source
from sbm.service import App

from . import fixtures
from .test_web import ServerCase


class Response(io.BytesIO):
    def __init__(self, body, kind="application/json", url=astra_source.URL):
        super().__init__(body)
        self.headers, self.url = {"Content-Type": kind}, url

    def geturl(self):
        return self.url


def http_error(code):
    return urllib.error.HTTPError(astra_source.URL, code, "x", Message(), None)


class DownloadTests(unittest.TestCase):
    def opener(self, *results):
        queue = list(results)
        self.calls = 0

        def open_(request, timeout):
            self.calls += 1
            self.agent = request.get_header("User-agent")
            result = queue.pop(0)
            if isinstance(result, Exception):
                raise result
            return result
        return open_

    def test_retries_then_succeeds(self):
        waits = []
        body, meta = astra_source.download(self.opener(OSError(), http_error(503), Response(b"[]")), sleep=waits.append)
        self.assertEqual((body, self.calls, waits), (b"[]", 3, [5, 15]))
        self.assertEqual(meta["url"], astra_source.URL)
        self.assertIn("SmartBouquetManager", self.agent)

    def test_client_error_is_not_retried(self):
        with self.assertRaisesRegex(ValueError, "HTTP 403"):
            astra_source.download(self.opener(http_error(403)), sleep=lambda s: None)
        self.assertEqual(self.calls, 1)

    def test_rejects_html_foreign_redirect_and_oversize(self):
        for response in (Response(b"<html>", "text/html"), Response(b"[]", url="https://example.org/x"),
                         Response(b"[]", url="http://astra.de/x"), Response(b"x" * (astra_source.MAX_UPLOAD + 1))):
            with self.assertRaises(ValueError):
                astra_source.download(self.opener(response), sleep=lambda s: None)

    def test_schedule(self):
        due = astra_source.next_due
        self.assertEqual(due({}, "off"), float("inf"))
        self.assertEqual(due({}, "weekly"), 0)
        self.assertEqual(due({"last_attempt": 100}, "daily"), 100 + 86400)
        self.assertEqual(due({"last_attempt": 100, "failures": 1}, "weekly"), 100 + 3600)
        self.assertEqual(due({"last_attempt": 100, "failures": 30}, "daily"), 100 + 86400)


class RefreshTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "e2").mkdir()
        fixtures.enigma_dir(root / "e2")
        self.app = App(root / "e2", root / "data")
        self.archive = root / "data" / "astra-archive"
        self.body = fixtures.listing()
        self.app.astra_fetch = lambda: (self.body, {"url": "synthetic"})

    def enable(self, interval="weekly"):
        self.app.save_settings({"astra_consent": True, "astra_interval": interval})

    def test_needs_consent(self):
        with self.assertRaisesRegex(ValueError, "nicht aktiviert"):
            self.app.refresh_astra()
        self.assertIsNone(self.app.refresh_if_due())
        with self.assertRaises(ValueError):
            self.app.save_settings({"astra_interval": "minutely"})

    def test_update_unchanged_and_diff(self):
        self.enable()
        first = self.app.refresh_if_due()
        self.assertEqual((first["result"], first["channels"]), ("updated", 3))
        source = self.app.store.load("catalog")["source"]
        self.assertEqual((source["origin"], source["url"], source["sha256"]), ("download", "synthetic", first["sha256"]))
        original = self.archive / source["file"]
        self.assertEqual(original.read_bytes(), self.body)
        self.assertEqual(stat.S_IMODE(os.stat(original).st_mode), 0o600)
        self.assertIsNone(self.app.refresh_if_due())  # not due again
        self.body = fixtures.listing(html="<p>other markup only</p>")
        self.assertEqual(self.app.refresh_astra()["result"], "unchanged")
        self.body = fixtures.listing(("Test Eins HD", "Test Zwei HD", "Neu HD"))
        diff = self.app.refresh_astra()["diff"]
        self.assertEqual((diff["added"], diff["removed"]), (["Neu HD"], ["Test Fehlt HD"]))

    def test_failures_keep_last_list(self):
        self.enable()
        self.app.refresh_astra()
        before = self.app.store.load("catalog")
        for body in (b"<html>", b"[]", fixtures.listing(("Nur einer",))):
            self.body = body
            with self.assertRaises(ValueError):
                self.app.refresh_astra()
        self.assertEqual(self.app.store.load("catalog"), before)
        state = self.app.astra_status()["state"]
        self.assertEqual((state["result"], state["failures"]), ("error", 3))

    def test_archive_is_limited(self):
        for number in range(13):
            astra_source.archive(self.archive, b"x", "a" * 64, number * 60.0)
        self.assertEqual(len(list(self.archive.glob("*.json"))), astra_source.KEEP)


class ApiTests(ServerCase):
    def post(self, path, body):
        csrf = self.call("GET", "/api/v1/session")[1]["csrf"]
        return self.call("POST", path, body, headers={"X-CSRF-Token": csrf})

    def test_key_is_write_only(self):
        key = "sk-synthetic-0123456789abcdef"
        status, body, _ = self.post("/api/v1/openai-key", {"key": key})
        self.assertEqual((status, body["openai_key_present"]), (200, True))
        self.assertNotIn(key, json.dumps(body))
        self.assertNotIn(key, json.dumps(self.call("GET", "/api/v1/settings")[1]))
        path = self.app.store.directory / "openai.key"
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertEqual(self.post("/api/v1/openai-key", {"key": "short"})[0], 400)
        self.assertFalse(self.post("/api/v1/openai-key", {"key": ""})[1]["openai_key_present"])
        self.assertFalse(path.exists())

    def test_refresh_and_uhd_summary(self):
        self.app.astra_fetch = lambda: (fixtures.listing(), {"url": "synthetic"})
        self.assertEqual(self.post("/api/v1/astra/refresh", {})[0], 400)
        self.post("/api/v1/settings", {"astra_consent": True})
        self.assertEqual(self.post("/api/v1/astra/refresh", {})[1]["result"], "updated")
        page = self.call("GET", "/api/v1/channels?access=")[1]
        self.assertEqual((page["total"], page["uhd"]["catalog"]), (0, 0))
        page = self.call("GET", "/api/v1/channels?access=fta&quality=HD")[1]
        self.assertTrue(all(c["transponder_known"] for c in page["items"]))
        self.assertEqual(page["total"], 3)


class ModelListTests(unittest.TestCase):
    def test_filters_and_requires_key(self):
        data = {"data": [{"id": "text-b"}, {"id": "x-embedding-1"}, {"id": "text-a"}]}
        self.assertEqual(assistant.list_models("k", lambda key: data), ["text-a", "text-b"])
        with self.assertRaises(ValueError):
            assistant.list_models("", lambda key: data)
        with self.assertRaises(ValueError):
            assistant.list_models("k", lambda key: {})
