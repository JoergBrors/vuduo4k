import json
import tempfile
import unittest
import urllib.error
from pathlib import Path

from sbm import __version__, assistant, updates
from sbm.receiver import Receiver
from sbm.store import Store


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
