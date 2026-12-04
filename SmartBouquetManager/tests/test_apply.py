import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sbm.apply import Applier, Conflict
from sbm.enigma2 import parse_lamedb

from . import fixtures


def snapshot(directory):
    return {p.name: p.read_bytes() for p in directory.iterdir()}


class ApplyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name) / "enigma2"
        self.data = Path(temp.name) / "data"
        self.target.mkdir()
        self.data.mkdir()
        fixtures.enigma_dir(self.target)
        self.services = parse_lamedb(self.target / "lamedb").services
        self.applier = Applier(self.target, self.data)
        self.before = snapshot(self.target)

    def plan(self, *items):
        return self.applier.plan([{"id": i, "name": i, "kind": k, "refs": [r]} for i, k, r in items], self.services)

    def both(self):
        return self.plan(("one", "tv", fixtures.REF_ONE), ("two", "radio", fixtures.REF_RADIO))

    def test_apply_preserves_foreign_content_and_restores(self):
        backup = self.applier.apply(self.both())
        index = (self.target / "bouquets.tv").read_text()
        self.assertTrue(index.startswith(fixtures.BOUQUETS_TV))
        self.assertIn('"userbouquet.sbm_one.tv"', index)
        self.assertEqual((self.target / "userbouquet.favourites.tv").read_text(), "#NAME Mine\n")
        self.assertEqual(self.both()["files"], [])  # idempotent
        self.applier.restore(backup)
        self.assertEqual(snapshot(self.target), self.before)

    def test_foreign_non_utf8_bytes_survive(self):
        index = self.target / "bouquets.tv"
        index.write_bytes(index.read_bytes() + b"#DESCRIPTION M\xfcll\n")
        self.applier.apply(self.plan(("one", "tv", fixtures.REF_ONE)))
        self.assertIn(b"M\xfcll\n", index.read_bytes())

    def test_removed_bouquet_is_deleted(self):
        self.applier.apply(self.both())
        self.applier.apply(self.plan())
        self.assertEqual(snapshot(self.target), self.before)

    def test_concurrent_modification(self):
        plan = self.both()
        (self.target / "bouquets.tv").write_text("changed\n")
        with self.assertRaises(Conflict):
            self.applier.apply(plan)
        self.assertFalse((self.target / "userbouquet.sbm_one.tv").exists())

    def test_restore_refuses_later_changes(self):
        backup = self.applier.apply(self.both())
        (self.target / "userbouquet.sbm_one.tv").write_text("edited\n")
        with self.assertRaises(Conflict):
            self.applier.restore(backup)
        self.applier.restore(backup, force=True)
        self.assertEqual(snapshot(self.target), self.before)

    def test_partial_failure_rolls_back(self):
        plan = self.both()
        original = Applier._put
        calls = []

        def failing(applier, name, data, mode=0o644):
            calls.append(name)
            if len(calls) == 3:
                raise OSError("disk full")
            original(applier, name, data, mode)
        with mock.patch.object(Applier, "_put", failing):
            with self.assertRaises(OSError):
                self.applier.apply(plan)
        self.assertEqual(snapshot(self.target), self.before)
        self.assertEqual(self.applier.list()[0]["state"], "rolled_back")

    def test_crash_recovery(self):
        plan = self.both()
        # A crash is simulated by suppressing the in-process rollback.
        with mock.patch.object(Applier, "_revert", side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                self.applier.apply(plan, verify=mock.Mock(side_effect=KeyboardInterrupt))
        self.assertNotEqual(snapshot(self.target), self.before)
        self.assertEqual(len(Applier(self.target, self.data).recover()), 1)
        self.assertEqual(snapshot(self.target), self.before)

    def test_symlinks_and_paths_refused(self):
        outside = self.data / "outside"
        outside.write_text("secret")
        (self.target / "userbouquet.sbm_one.tv").symlink_to(outside)
        with self.assertRaises(ValueError):
            self.both()
        self.assertEqual(outside.read_text(), "secret")
        with self.assertRaises(ValueError):
            self.applier.restore("../../etc")
        with self.assertRaises(ValueError):
            self.plan(("../x", "tv", fixtures.REF_ONE))

    def test_missing_index_and_mixed_kinds(self):
        with self.assertRaises(ValueError):
            self.plan(("one", "tv", fixtures.REF_RADIO))
        (self.target / "bouquets.tv").unlink()
        with self.assertRaises(ValueError):
            self.plan(("one", "tv", fixtures.REF_ONE))
