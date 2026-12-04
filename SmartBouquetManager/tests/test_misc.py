import hashlib
import importlib.util
import io
import json
import tarfile
import tempfile
import unittest
import urllib.error
from pathlib import Path

from sbm import __version__, assistant, updates
from sbm.receiver import Receiver
from sbm.store import Store

ROOT = Path(__file__).resolve().parent.parent


def answer(payload):
    return {"status": "completed", "output": [
        {"type": "reasoning"},
        {"type": "message", "content": [{"type": "output_text", "text": json.dumps(payload)}]}]}


class AssistantTests(unittest.TestCase):
    """The transport is faked; no real OpenAI call is made."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name))
        self.store.save("settings", {"openai_model": "test-model", "openai_daily_limit": 2})
        self.rows = [{"genre": "News", "languages": ["Deutsch"], "provider": "P", "countries": [],
                      "ref": "SECRET-REF", "name": "SECRET-NAME"}]

    def test_request_is_minimal_and_strict(self):
        seen = []

        def send(request, key, timeout):
            seen.append(request)
            f = {k: None for k in assistant.schema()["properties"]["bouquets"]["items"]["properties"]["filter"]["required"]}
            return answer({"bouquets": [{"name": "A", "kind": "tv", "sort": ["name"], "filter": dict(f, access="fta")}]})
        result = assistant.run(self.store, "freie Sender", self.rows, "key", send)
        self.assertEqual(result[0]["filter"], {"access": "fta"})
        text = json.dumps(seen[0])
        self.assertNotIn("SECRET", text)
        self.assertNotIn('"key"', text)
        self.assertFalse(seen[0]["store"])
        self.assertTrue(seen[0]["text"]["format"]["strict"])

    def test_every_object_is_closed(self):
        def walk(node):
            if isinstance(node, dict):
                if node.get("type") == "object":
                    self.assertFalse(node["additionalProperties"])
                    self.assertEqual(node["required"], list(node["properties"]))
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)
        walk(assistant.schema())

    def test_bad_responses_and_limit(self):
        for body in ({"status": "incomplete"}, {"output": []},
                     {"output": [{"type": "message", "content": [{"type": "refusal", "refusal": "no"}]}]},
                     answer({"x": 1}), answer({"bouquets": [{"name": "a", "kind": "tv", "sort": [], "filter": {"cmd": "x"}}]})):
            with self.assertRaises(ValueError):
                assistant.parse_response(body)
        for _ in range(2):
            assistant.run(self.store, "x", self.rows, "key", lambda *a: answer({"bouquets": []}))
        with self.assertRaisesRegex(ValueError, "Tageslimit"):
            assistant.run(self.store, "x", self.rows, "key", lambda *a: answer({"bouquets": []}))
        with self.assertRaises(ValueError):
            assistant.run(self.store, "x", self.rows, "")

    def test_secret_permissions(self):
        path = self.store.directory / "openai.key"
        path.write_text("synthetic\n")
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            self.store.secret("openai.key")
        path.chmod(0o600)
        self.assertEqual(self.store.secret("openai.key"), "synthetic")


class UpdateAndReceiverTests(unittest.TestCase):
    def test_update_check(self):
        self.assertTrue(updates.check(lambda: {"tag_name": "v99.0.0"})["available"])
        self.assertFalse(updates.check(lambda: {"tag_name": "v" + __version__})["available"])

        def missing():
            raise urllib.error.HTTPError("u", 404, "no", {}, None)
        self.assertIn("kein Release", updates.check(missing)["message"])

    def test_receiver_unknown_without_openwebif(self):
        self.assertIsNone(Receiver(None).recording())
        receiver = Receiver(None)
        receiver._get = lambda path: b'{"isRecording": "true"}'
        self.assertTrue(receiver.recording())


class PackageTests(unittest.TestCase):
    def test_reproducible_and_complete(self):
        spec = importlib.util.spec_from_file_location("build", ROOT / "packaging" / "build.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            first, second = module.build(Path(a)).read_bytes(), module.build(Path(b)).read_bytes()
            self.assertEqual(first, second)
            self.assertTrue((Path(a) / "SHA256SUMS").read_text().startswith(hashlib.sha256(first).hexdigest()))

        def members(data):
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
                return {m.name[2:]: tar.extractfile(m).read() if m.isfile() else None for m in tar}
        outer = members(first)
        data, control = members(outer["data.tar.gz"]), members(outer["control.tar.gz"])
        for name in ("opt/smartbouquetmanager/sbm/web.py", "opt/smartbouquetmanager/sbm/static/app.js",
                     "etc/init.d/smartbouquetmanager", "usr/bin/smartbouquetmanager"):
            self.assertIn(name, data)
        self.assertIn(f"Version: {__version__}".encode(), control["control"])
        self.assertFalse(any("tests" in n or "pycache" in n for n in data))
