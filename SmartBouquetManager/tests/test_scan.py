"""Scan engine with SIMULATED tuners, plus control and review logic. No Enigma2 involved."""
import json
import tempfile
import time
import unittest
from pathlib import Path

from enigma2plugin.SmartBouquetScan import engine
from sbm import scan
from sbm.enigma2 import parse_lamedb

from . import fixtures
from .test_web import ServerCase

XML = b'''<satellites><sat name="x" position="192">
<transponder frequency="10994000" symbol_rate="22000000" polarization="0" fec_inner="4" system="1" modulation="2"/>
<transponder frequency="11494000" symbol_rate="22000000" polarization="0" fec_inner="3" system="1" modulation="2"/>
</sat><sat position="282"><transponder frequency="1" symbol_rate="1" polarization="0"/></sat></satellites>'''
TP = {"frequency": 10994000, "symbol_rate": 22000000, "polarization": 0, "fec": 4, "system": 1,
      "modulation": 2, "inversion": 2, "rolloff": 0, "pilot": 2}


def service(sid, name):
    return {"service_id": sid, "transport_stream_id": 5, "original_network_id": 1, "service_type": 31,
            "free_ca": 1, "service_name": name, "provider_name": "SIM"}


def section(number, last, *services):
    return {"header": {"transport_stream_id": 5, "original_network_id": 1, "version_number": 1,
                       "section_number": number, "last_section_number": last}, "content": list(services)}


class Handle:
    def __init__(self, box, slot):
        self.box, self.slot = box, slot

    def tune(self, tp):
        self.box.tuned.append(tp["frequency"])

    def status(self):
        return {"tuner_state": self.box.lock}

    def open_reader(self):
        return True

    def read(self):
        return self.box.sections.pop(0) if self.box.sections else None

    def close(self):
        self.box.held.discard(self.slot)


class SimulatedBox:
    def __init__(self, free=(1, 2)):
        self.free, self.held, self.tuned = list(free), set(), []
        self.busy, self.lock, self.asleep = None, "LOCKED", False
        self.sections = [section(0, 1, service(1, "UHD A")), section(1, 1, service(2, "UHD B"))]

    def activity(self):
        return self.busy

    def standby(self):
        return self.asleep

    def blocked(self):
        return None

    def candidates(self):
        return [0, 1, 2]

    def allocate(self, slot):
        if slot not in self.free or slot in self.held:
            return None
        self.held.add(slot)
        return Handle(self, slot)


RUN = {"command": "run", "id": "a", "queue": [TP]}


class EngineTests(unittest.TestCase):
    def run_ticks(self, e, control, start=0, count=4):
        for step in range(count):
            status = e.tick(start + step, control)
        return status

    def test_scans_one_transponder_and_releases(self):
        box = SimulatedBox()
        e = engine.Engine(box)
        status = self.run_ticks(e, RUN)
        self.assertEqual([s["name"] for s in status["services"]], ["UHD A", "UHD B"])
        self.assertEqual((box.held, status["remaining"]), (set(), 0))
        self.assertEqual(e.tick(20, RUN)["state"], "done")

    def test_keeps_a_spare_tuner(self):
        box = SimulatedBox(free=(1,))
        status = engine.Engine(box).tick(0, RUN)
        self.assertEqual((status["state"], box.held, box.tuned), ("waiting", set(), []))

    def test_last_tuner_only_when_the_user_allows_it(self):
        box = SimulatedBox(free=(1,))
        status = engine.Engine(box).tick(0, dict(RUN, last_tuner=True))
        self.assertEqual((status["state"], box.held), ("scanning", {1}))

    def test_standby_needs_no_spare_tuner(self):
        box = SimulatedBox(free=(1,))
        box.asleep = True
        self.assertEqual(engine.Engine(box).tick(0, RUN)["state"], "scanning")

    def test_activity_releases_immediately_and_resumes(self):
        box = SimulatedBox()
        e = engine.Engine(box)
        e.tick(0, RUN)
        self.assertEqual(len(box.held), 1)
        box.busy = "Aufnahme"
        status = e.tick(1, RUN)
        self.assertEqual((status["state"], status["remaining"], box.held), ("waiting", 1, set()))
        box.busy = None
        self.assertEqual(e.tick(30, RUN)["state"], "scanning")

    def test_pause_abort_zap_and_no_signal(self):
        box = SimulatedBox()
        e = engine.Engine(box)
        e.tick(0, RUN)
        e.interrupt(1, "Senderwechsel")
        self.assertEqual(box.held, set())
        e.tick(20, RUN)
        self.assertEqual(e.tick(21, dict(RUN, command="pause"))["remaining"], 1)
        self.assertEqual(box.held, set())
        e.tick(40, RUN)
        status = e.tick(41, dict(RUN, command="abort"))
        self.assertEqual((status["remaining"], box.held), (0, set()))
        box.lock = "TUNING"
        e.tick(50, dict(RUN, id="b"))
        status = e.tick(50 + engine.LOCK_TIMEOUT + 1, dict(RUN, id="b"))
        self.assertIn("Lock", status["failed"][0]["error"])
        self.assertEqual(box.held, set())


class HostTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "satellites.xml").write_bytes(XML)
        fixtures.enigma_dir(self.root)

    def test_targets_review_and_control(self):
        transponders = scan.satellite_transponders(self.root / "satellites.xml")
        self.assertEqual([t["frequency"] for t in transponders], [10994000, 11494000])
        services = parse_lamedb(self.root / "lamedb").services.values()
        channels = [{"id": "x", "name": "UHD A", "frequency": 10994, "polarization": "H", "rate": 22000,
                     "genre": "g", "quality": "UHD", "access": "Paket"}]
        first = scan.targets(transponders, channels, {"x": {"status": "unmatched"}}, services)[0]
        self.assertEqual((first["key"], first["reason"], first["missing"]), ("10994H", "neu", ["UHD A"]))
        known = next(iter(services))
        found = [{"sid": 99, "tsid": 5, "onid": 1, "name": "UHD A", "frequency": 10994000, "polarization": 0},
                 {"sid": known.sid, "tsid": known.tsid, "onid": known.onid, "name": "Anders", "frequency": 11494000,
                  "polarization": 0}]
        reviewed = scan.review(found, services, channels)
        self.assertEqual([r["state"] for r in reviewed], ["neu", "geändert"])
        self.assertEqual(reviewed[0]["astra"]["quality"], "UHD")
        control = scan.Control(self.root)
        with self.assertRaises(ValueError):
            control.write("pause")
        ident = control.write("run", transponders)["id"]
        self.assertEqual(control.write("pause")["id"], ident)
        self.assertFalse(control.status()["plugin"])
        with self.assertRaises(ValueError):
            scan.satellite_transponders(self._bomb())

    def _bomb(self):
        path = self.root / "bad.xml"
        path.write_bytes(b'<!DOCTYPE x [<!ENTITY a "b">]><satellites/>')
        return path


class ApiTests(ServerCase):
    def test_start_leaves_lamedb_untouched(self):
        (self.root / "satellites.xml").write_bytes(XML)
        self.app.satellites = self.root / "satellites.xml"
        before = (self.root / "e2" / "lamedb").read_bytes()
        csrf = self.call("GET", "/api/v1/session")[1]["csrf"]
        headers = {"X-CSRF-Token": csrf}
        body = {"mode": "selected", "transponders": ["10994H"]}
        self.assertEqual(self.call("POST", "/api/v1/scan/start", body, headers)[1], {"queued": 1})
        self.assertEqual(self.call("GET", "/api/v1/scan")[1]["command"], "run")
        self.assertEqual(self.call("POST", "/api/v1/scan/command", {"command": "abort"}, headers)[0], 200)
        self.assertEqual((self.root / "e2" / "lamedb").read_bytes(), before)

    def test_takeover_needs_approval_and_a_backup(self):
        (self.root / "satellites.xml").write_bytes(XML)
        self.app.satellites = self.root / "satellites.xml"
        found = {"sid": 999, "tsid": 5, "onid": 1, "service_type": 25, "name": "SIM Neu", "provider": "SIM",
                 "encrypted": False, "frequency": 10994000, "polarization": 0, "symbol_rate": 22000000}
        directory = self.root / "data" / "scan"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "status.json").write_text(json.dumps({"updated": time.time(), "services": [found]}))
        before = (self.root / "e2" / "lamedb").read_bytes()
        csrf = self.call("GET", "/api/v1/session")[1]["csrf"]
        headers = {"X-CSRF-Token": csrf}
        body = {"services": [[999, 5, 1]], "approved": False, "no_recording": True}
        self.assertNotEqual(self.call("POST", "/api/v1/scan/takeover", body, headers)[0], 200)
        self.assertFalse((directory / "import.json").exists())
        status, answer, _ = self.call("POST", "/api/v1/scan/takeover", dict(body, approved=True), headers)
        self.assertEqual((status, answer["requested"]), (200, 1), answer)
        request = json.loads((directory / "import.json").read_text())
        self.assertEqual(request["services"][0]["transponder"]["symbol_rate"], 22000000)
        self.assertTrue(self.call("GET", "/api/v1/scan")[1]["takeover"]["pending"])
        self.assertIn(answer["backup"], [s["id"] for s in self.app.snapshots.list()])
        self.assertEqual((self.root / "e2" / "lamedb").read_bytes(), before)
        self.assertIsNone(self.app.auto_takeover())  # off by default
        self.app.save_settings({"scan_auto_take": True})
        (directory / "status.json").write_text(json.dumps(
            {"updated": time.time(), "job": "j", "state": "done", "services": [found]}))
        self.assertIsNone(self.app.auto_takeover())  # the manual request is still pending
        pending = json.loads((directory / "import.json").read_text())["id"]
        (directory / "import-result.json").write_text(json.dumps({"id": pending, "added": [], "skipped": []}))
        self.receiver.state = True
        self.assertIsNone(self.app.auto_takeover())
        self.receiver.state = False
        self.assertEqual(self.app.auto_takeover()["requested"], 1)
        pending = json.loads((directory / "import.json").read_text())["id"]
        (directory / "import-result.json").write_text(json.dumps({"id": pending, "added": [], "skipped": []}))
        self.assertIsNone(self.app.auto_takeover())  # asked once, not again
        self.app.restore_snapshot(answer["backup"], True, True)
        self.assertFalse(self.app.settings()["scan_auto_take"])
        self.assertEqual(json.loads((directory / "import.json").read_text())["action"], "reload")
