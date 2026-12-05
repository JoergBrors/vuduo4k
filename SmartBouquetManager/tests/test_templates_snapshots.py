"""Templates and full backup/restore with synthetic data."""
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sbm import snapshots, templates

from . import fixtures
from .test_web import ServerCase


def row(name, public=False, hdplus=None, quality="HD", kind="tv"):
    return {"ref": name, "name": name, "kind": kind, "public": public, "hdplus": hdplus, "quality": quality,
            "provider": "", "genre": "", "countries": [], "markets": [], "languages": [], "tags": [], "fta": True}


ROWS = [row("ZDF HD", True), row("Das Erste HD", True), row("MDR Sachsen HD", True), row("MDR S-Anhalt HD", True),
        row("NDR FS NDS HD", True), row("Niedersachsen TV"), row("Sachsen Eins"), row("WDR Mediathek (Internet)", True),
        row("WDR HD Bonn", True), row("Pay HD", hdplus=True), row("Alt", quality="SD")]


class TemplateTests(unittest.TestCase):
    def names(self, template, state=""):
        return templates.build(ROWS, template, state)["refs"]

    def test_states_do_not_mix(self):
        self.assertEqual(self.names("bundesland", "sn"), ["Das Erste HD", "ZDF HD", "MDR Sachsen HD", "Sachsen Eins"])
        self.assertEqual(self.names("bundesland", "st"), ["Das Erste HD", "ZDF HD", "MDR S-Anhalt HD"])
        self.assertEqual(self.names("bundesland", "nw"), ["Das Erste HD", "ZDF HD", "WDR HD Bonn"])

    def test_other_templates_and_errors(self):
        self.assertEqual(self.names("hdplus"), ["Pay HD"])
        self.assertEqual(self.names("sd"), ["Alt"])
        self.assertIn("ZDF HD", self.names("public"))
        for args in (("bundesland", ""), ("unknown", "")):
            with self.assertRaises(ValueError):
                templates.build(ROWS, *args)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.e2 = Path(temp.name) / "e2"
        self.e2.mkdir()
        fixtures.enigma_dir(self.e2)
        self.snapshots = snapshots.Snapshots(self.e2, Path(temp.name) / "data")

    def state(self):
        return {p.name: p.read_bytes() for p in self.e2.iterdir()}

    def test_restore_brings_back_lamedb_and_bouquets(self):
        original = self.state()
        ident = self.snapshots.create()["id"]
        (self.e2 / "lamedb").write_text("broken")
        (self.e2 / "userbouquet.sbm_new.tv").write_text("#NAME new")
        (self.e2 / "userbouquet.foreign.tv").write_text("#NAME foreign")
        self.snapshots.restore(ident)
        expected = dict(original, **{"userbouquet.foreign.tv": b"#NAME foreign"})
        self.assertEqual(self.state(), expected)
        self.assertEqual(self.snapshots.list()[0]["reason"] in ("vor Wiederherstellung", "manuell"), True)
        self.assertEqual(len(self.snapshots.list()), 2)

    def test_copies_are_compressed_and_old_plain_snapshots_still_restore(self):
        before = (self.e2 / "lamedb").read_bytes()
        ident = self.snapshots.create()["id"]
        directory = self.snapshots.root / ident
        self.assertEqual(gzip.decompress((directory / "lamedb.gz").read_bytes()), before)
        manifest = json.loads((directory / "manifest.json").read_text())
        for entry in manifest["files"]:  # turn it into the former format
            packed = directory / (entry["name"] + ".gz")
            (directory / entry["name"]).write_bytes(gzip.decompress(packed.read_bytes()))
            packed.unlink()
            del entry["gzip"]
        (directory / "manifest.json").write_text(json.dumps(manifest))
        (self.e2 / "lamedb").write_text("changed")
        self.snapshots.restore(ident)
        self.assertEqual((self.e2 / "lamedb").read_bytes(), before)

    def test_damaged_snapshot_changes_nothing(self):
        ident = self.snapshots.create()["id"]
        (self.snapshots.root / ident / "lamedb.gz").write_bytes(b"tampered")
        before = self.state()
        with self.assertRaisesRegex(ValueError, "beschädigt"):
            self.snapshots.restore(ident)
        with self.assertRaises(ValueError):
            self.snapshots.restore("../etc")
        self.assertEqual(self.state(), before)

    def test_failed_write_is_rolled_back(self):
        ident = self.snapshots.create()["id"]
        (self.e2 / "lamedb").write_text("current")
        before = self.state()
        real, calls = snapshots.atomic_write, []

        def failing(path, data, mode=0o600):
            if path.parent == self.e2:
                calls.append(path)
                if len(calls) == 2:
                    raise OSError("disk full")
            real(path, data, mode)
        with mock.patch.object(snapshots, "atomic_write", failing), self.assertRaises(OSError):
            self.snapshots.restore(ident)
        self.assertEqual(self.state(), before)


class ApiTests(ServerCase):
    def post(self, path, body):
        csrf = self.call("GET", "/api/v1/session")[1]["csrf"]
        return self.call("POST", path, body, headers={"X-CSRF-Token": csrf})

    def test_templates_and_restore_guard(self):
        self.assertIn("by", self.call("GET", "/api/v1/templates")[1]["states"])
        self.assertEqual(self.post("/api/v1/bouquets/template", {"template": "public"})[0], 200)
        ident = self.post("/api/v1/snapshots", {})[1]["id"]
        self.assertEqual(self.post("/api/v1/snapshots/restore", {"id": ident})[0], 400)
        self.receiver.state = True
        request = {"id": ident, "approved": True, "no_recording": True}
        self.assertEqual(self.post("/api/v1/snapshots/restore", request)[0], 409)
        self.receiver.state = False
        self.assertEqual(self.post("/api/v1/snapshots/restore", request)[1]["restored"], ident)
