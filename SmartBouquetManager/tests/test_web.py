"""HTTP, security, contract and end-to-end API tests against a real server."""
import http.client
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path

from sbm import auth
from sbm.service import App
from sbm.web import create_server, is_address, own_names

from . import fixtures


class FakeReceiver:
    state = False

    def recording(self):
        return self.state

    def reload_bouquets(self):
        return True


class ServerCase(unittest.TestCase):
    password = None

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "e2").mkdir()
        fixtures.enigma_dir(self.root / "e2")
        self.receiver = FakeReceiver()
        self.app = App(self.root / "e2", self.root / "data", self.receiver)
        if self.password:
            self.app.store.save("auth", auth.hash_password(self.password, iterations=1000))
        self.server = create_server(self.app, port=0)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.headers = {}

    def call(self, method, path, body=None, headers=None, raw=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        send = dict(self.headers, **(headers or {}))
        data = raw
        if body is not None:
            data = json.dumps(body).encode()
            send.setdefault("Content-Type", "application/json")
        connection.request(method, path, data, send)
        response = connection.getresponse()
        content = response.read()
        connection.close()
        if response.headers.get_content_type() == "application/json":
            content = json.loads(content)
        return response.status, content, response.headers

    def post(self, path, body=None, **kwargs):
        status, content, _ = self.call("POST", path, {} if body is None and "raw" not in kwargs else body, **kwargs)
        return status, content


class EndToEndTests(ServerCase):
    def setUp(self):
        super().setUp()
        self.headers = {"X-CSRF-Token": self.call("GET", "/api/v1/session")[1]["csrf"]}

    def test_import_filter_edit_apply_restore(self):
        data = fixtures.xlsx(fixtures.CHANNEL_ROWS)
        status, preview = self.post("/api/v1/imports/xlsx", raw=data)
        self.assertEqual((status, preview["committed"]), (200, False))
        status = self.call("GET", "/api/v1/status")[1]
        self.assertEqual((status["channels"], status["installed"]), (0, status["version"]))
        self.assertEqual(self.post("/api/v1/imports/xlsx?commit=1", raw=data)[1]["channels"], 4)
        page = self.call("GET", "/api/v1/services?access=fta&kind=tv")[1]
        self.assertEqual(page["total"], 2)
        refs = [r["ref"] for r in page["items"]]
        status, saved = self.post("/api/v1/bouquets",
                                  {"revision": 0, "items": [{"name": "Frei", "kind": "tv", "refs": refs}]})
        self.assertEqual(status, 200)
        self.assertEqual(self.post("/api/v1/bouquets", {"revision": 0, "items": []})[0], 409)
        self.assertIn("#NAME Frei", self.post("/api/v1/export", {"id": saved["items"][0]["id"]})[1]["content"])
        plan = self.post("/api/v1/plans")[1]
        self.assertEqual(len(plan["files"]), 2)
        self.assertEqual(self.post("/api/v1/apply", {"plan_id": plan["id"]})[0], 400)
        self.receiver.state = True
        approve = {"plan_id": plan["id"], "approved": True, "no_recording": True}
        self.assertEqual(self.post("/api/v1/apply", approve)[0], 409)
        self.receiver.state = None
        self.assertEqual(self.post("/api/v1/apply", dict(approve, no_recording=False))[0], 409)
        status, applied = self.post("/api/v1/apply", approve)
        self.assertEqual(status, 200)
        status, _ = self.post("/api/v1/restore",
                              {"backup_id": applied["backup"], "approved": True, "no_recording": True})
        self.assertEqual(status, 200)
        self.assertEqual((self.root / "e2" / "bouquets.tv").read_text(), fixtures.BOUQUETS_TV)

    def test_mapping_and_channels(self):
        self.post("/api/v1/imports/xlsx?commit=1", raw=fixtures.xlsx(fixtures.CHANNEL_ROWS))
        channel = self.call("GET", "/api/v1/channels?status=unmatched")[1]["items"][0]
        self.assertEqual(self.post("/api/v1/mappings", {"channel_id": channel["id"], "ref": "1:0:bad"})[0], 400)
        self.assertEqual(self.post("/api/v1/mappings", {"channel_id": channel["id"], "ref": fixtures.REF_ONE})[0], 200)
        self.assertEqual(self.call("GET", "/api/v1/channels?status=reviewed")[1]["total"], 1)

    def test_security_headers_host_origin_csrf_limits(self):
        status, _, headers = self.call("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(self.call("GET", "/", headers={"Host": "evil.example"})[0], 421)
        self.assertEqual(self.post("/api/v1/plans", headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.post("/api/v1/plans", headers={"X-CSRF-Token": "x"})[0], 403)
        self.assertEqual(self.post("/api/v1/plans", headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.call("POST", "/api/v1/imports/xlsx", headers={"Content-Length": "99999999"})[0], 413)
        self.assertEqual(self.call("GET", "/../sbm/store.py")[0], 404)
        self.assertEqual(self.call("GET", "/api/v1/apply")[0], 404)
        status, error, _ = self.call("POST", "/api/v1/bouquets", {"revision": 0, "items": [None]})
        self.assertEqual((status, sorted(error)), (400, ["code", "message", "request_id"]))

    def test_settings_diagnostics_assistant_consent(self):
        self.assertEqual(self.post("/api/v1/settings", {"openai_model": "m", "openai_daily_limit": 2})[0], 200)
        self.assertEqual(self.post("/api/v1/settings", {"openai_daily_limit": 10**6})[0], 400)
        self.assertEqual(self.post("/api/v1/settings", {"openai_key": "x"})[0], 400)
        self.assertEqual(self.post("/api/v1/planner", {"profile": {}, "ai": True})[0], 400)
        status, result = self.post("/api/v1/planner", {"profile": {"era": "2000", "scope": "all"}})
        self.assertEqual((status, result["source"]), (200, "local"))
        self.assertTrue(result["bouquets"][0]["refs"])
        self.assertEqual(self.call("GET", "/api/v1/profile")[1]["era"], "2000")
        self.assertIn("python", self.call("GET", "/api/v1/diagnostics")[1])


class AuthTests(ServerCase):
    password = "synthetic-password"

    def test_login_session_logout_and_throttle(self):
        self.assertEqual(self.call("GET", "/api/v1/status")[0], 401)
        self.assertFalse(self.call("GET", "/api/v1/session")[1]["authenticated"])
        self.assertEqual(self.post("/api/v1/plans")[0], 401)
        self.assertEqual(self.post("/api/v1/login", {"password": "wrong"})[0], 401)
        status, body, headers = self.call("POST", "/api/v1/login", {"password": self.password})
        self.assertEqual(status, 200)
        cookie = headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        self.headers = {"Cookie": cookie.split(";")[0], "X-CSRF-Token": body["csrf"]}
        self.assertEqual(self.call("GET", "/api/v1/status")[0], 200)
        self.assertEqual(self.post("/api/v1/logout")[0], 200)
        self.assertEqual(self.call("GET", "/api/v1/status")[0], 401)
        statuses = [self.post("/api/v1/login", {"password": "wrong"})[0] for _ in range(5)]
        self.assertEqual(statuses[-1], 429)


class BindTests(unittest.TestCase):
    def test_lan_requires_password_and_tls(self):
        with tempfile.TemporaryDirectory() as d:
            app = App(Path(d), Path(d) / "data", FakeReceiver())
            with self.assertRaisesRegex(ValueError, "Passwort"):
                create_server(app, bind="0.0.0.0", port=0)
            app.store.save("auth", auth.hash_password("synthetic-password", iterations=1000))
            with self.assertRaisesRegex(ValueError, "TLS"):
                create_server(app, bind="0.0.0.0", port=0)
            create_server(app, bind="0.0.0.0", port=0, allow_plaintext=True).server_close()
            self.assertTrue(is_address("192.0.2.7") and is_address("2001:db8::1"))
            self.assertFalse(is_address("evil.example"))
            self.assertIn(socket.gethostname().lower(), own_names())
            with self.assertRaisesRegex(ValueError, "mindestens 6"):
                auth.hash_password("12345")
            auth.hash_password("123456", iterations=1000)
