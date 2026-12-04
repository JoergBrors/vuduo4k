import tempfile
import unittest
import urllib.error
from pathlib import Path

from sbm import __version__, updates
from sbm.receiver import Receiver
from sbm.store import Store


class SecretTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name))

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
