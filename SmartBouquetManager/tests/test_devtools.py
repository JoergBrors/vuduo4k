"""Repository tooling: private-file guard and local data handling."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[2] / "tools"


def load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PrivateDataTests(unittest.TestCase):
    def test_guard(self):
        guard = load("check_private")
        bad = ["lamedb", "x/lamedb5", "userbouquet.favourites.tv", "local-data/enigma2/other", "a/Sender.XLSX",
               "openai.key", "satellites.xml"]
        self.assertEqual(guard.offending(bad + ["local-data/README.md", "sbm/enigma2.py"]), bad)

    def test_originals_are_copied_not_modified(self):
        devenv = load("devenv")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / "data" / "enigma2"
            source.mkdir(parents=True)
            (source / "lamedb").write_text("eDVB services /4/\n")
            (source / "unrelated").write_text("x")
            with mock.patch.multiple(devenv, DATA=root / "data", RUN=root / "run"):
                target = devenv.prepare()
            self.assertEqual(sorted(p.name for p in target.iterdir()), ["bouquets.radio", "bouquets.tv", "lamedb"])
            self.assertEqual(sorted(p.name for p in source.iterdir()), ["lamedb", "unrelated"])
