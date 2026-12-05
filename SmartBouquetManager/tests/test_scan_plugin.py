"""The Enigma2 adapter against FAKE Enigma2 modules.

The fakes copy signatures read from openatv/enigma2 8.0 and AutoBouquetsMaker. They
find mistakes in our code, not differences between those sources and a receiver.
"""
import gzip
import importlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from enigma2plugin.SmartBouquetScan import takeover

TP = {"frequency": 10994000, "symbol_rate": 22000000, "polarization": 0, "fec": 4, "system": 1,
      "modulation": 2, "inversion": 2, "rolloff": 0, "pilot": 2}


# synthetic: one transponder on 19.2E with one service
LAMEDB = ("eDVB services /4/\ntransponders\n00c00000:03fb:0001\n"
          "\ts 10994000:22000000:0:4:192:2:0\n/\nend\nservices\n"
          "0064:00c00000:03fb:0001:25:0\nSIM Old\np:SIM\nend\n")


def found(sid, **changes):
    return dict({"sid": sid, "tsid": 1019, "onid": 1, "service_type": 25, "name": "SIM %d" % sid,
                 "provider": "SIM", "transponder": TP}, **changes)


class Obj:
    def __init__(self, **values):
        self.__dict__.update(values)


def module(name, **values):
    result = types.ModuleType(name)
    result.__dict__.update(values)
    return result


class Reference:
    def __init__(self, text):
        self.text, self.name, self.provider = text, "", ""

    def setName(self, name):
        self.name = name

    def setProvider(self, provider):
        self.provider = provider


class Database:
    def __init__(self, path):
        self.path, self.calls = path, []

    def saveServicelist(self):
        self.calls.append("save")

    def reloadServicelist(self):
        self.calls.append("reload")

    def addChannelToDB(self, reference, parameters, pids, caids, flags):
        self.calls.append(("add", reference.text, reference.name))
        return 0


def fake_modules(slots, sections):
    standby = module("Screens.Standby", inStandby=None)
    notifiers = []
    counter = Obj(addNotifier=lambda callback, initial_call=True: notifiers.append(callback), notifiers=notifiers)
    class Frontend:
        def tune(self, parameters):
            self.parameters = parameters

        def getFrontendStatus(self, target):
            target.update(tuner_state="LOCKED", tuner_signal_quality=50000)

    class Channel:
        def getFrontend(self):
            return Frontend()

        def reserveDemux(self):
            return 3

        def requestTsidOnid(self):
            return 0

    class Parameters:
        No_Stream_Id_Filter = PLS_Gold = PLS_Default_Gold_Code = No_T2MI_PLP_Id = T2MI_Default_Pid = 0

    class Timer:
        def __init__(self):
            self.callback = []

        def start(self, *args):
            pass

    manager = Obj(allocateRawChannel=lambda slot: Channel())
    nims = Obj(nim_slots=slots, getSatListForNim=lambda slot: [(192, "Astra 19.2E", 1), (130, "Hotbird", 1)])
    reader = module("dvbreader", open=lambda *a: 7, close=lambda fd: None,
                    read_sdt=lambda fd, current, other: sections.pop(0) if sections else None)
    names = {
        "Components": module("Components"),
        "Components.config": module("Components.config", config=Obj(misc=Obj(standbyCounter=counter))),
        "Screens": module("Screens", Standby=standby),
        "Screens.Standby": standby,
        "Components.NimManager": module("Components.NimManager", nimmanager=nims),
        "enigma": module("enigma", eDVBDB=None, eServiceReference=Reference,
                         eDVBFrontendParameters=lambda: Obj(setDVBS=lambda *a: None),
                         eDVBFrontendParametersSatellite=Parameters, eTimer=Timer,
                         eDVBResourceManager=Obj(getInstance=lambda: manager),
                         eStreamServer=Obj(getInstance=lambda: Obj(getConnectedClients=lambda: [])),
                         iPlayableService=Obj(evStart=1, evEnd=2)),
        "Plugins": module("Plugins"),
        "Plugins.Plugin": module("Plugins.Plugin", PluginDescriptor=Obj),
        "Plugins.SystemPlugins": module("Plugins.SystemPlugins"),
        "Plugins.SystemPlugins.AutoBouquetsMaker": module("abm"),
        "Plugins.SystemPlugins.AutoBouquetsMaker.scanner": module("scanner", dvbreader=reader),
    }
    return names


def slot(number, mode="advanced"):
    return Obj(slot=number, config_mode_dvbs=mode, canBeCompatible=lambda kind: True)


class TakeoverAdapterTests(unittest.TestCase):
    def test_adds_only_new_services_once_and_not_while_recording(self):
        modules = fake_modules([slot(0)], [])
        with tempfile.TemporaryDirectory() as temp, mock.patch.dict(sys.modules, modules):
            sys.modules.pop("enigma2plugin.SmartBouquetScan.plugin", None)
            plugin = importlib.import_module("enigma2plugin.SmartBouquetScan.plugin")
            plugin.DIRECTORY, plugin.LAMEDB = temp, str(Path(temp, "lamedb"))
            Path(temp, "lamedb").write_text(LAMEDB)
            database = Database(plugin.LAMEDB)
            plugin.eDVBDB = Obj(getInstance=lambda: database)
            runner = plugin.Runner(Obj(nav=Obj(record_event=[], event=[])))
            request = {"id": "r1", "action": "add", "services": [found(7), found(100)]}
            Path(temp, "import.json").write_text(json.dumps(request))
            runner.receiver.activity = lambda: "Aufnahme läuft"
            runner.apply_request(1)
            self.assertEqual(database.calls, [])
            runner.receiver.activity = lambda: ""
            runner.apply_request(2)
            runner.apply_request(3)
            result = json.loads(Path(temp, "import-result.json").read_text())
            self.assertEqual(database.calls, ["save", ("add", "1:0:19:7:3FB:1:C00000:0:0:0:", "SIM 7"), "save"])
            self.assertEqual((result["id"], result["added"], len(result["skipped"])), ("r1", ["SIM 7"], 1))
            self.assertEqual(gzip.decompress(Path(temp, "lamedb.before-takeover.gz").read_bytes()).decode(), LAMEDB)
            Path(temp, "import.json").write_text(json.dumps({"id": "r2", "action": "reload"}))
            runner.apply_request(4)
            self.assertEqual(database.calls[-1], "reload")
            sys.modules.pop("enigma2plugin.SmartBouquetScan.plugin", None)


class PlanTests(unittest.TestCase):
    def test_skips_whatever_would_change_or_cannot_be_proven(self):
        other_values = found(8, transponder=dict(TP, frequency=11494000))
        unproven = found(9, onid=133, tsid=5)
        add, skipped = takeover.plan([found(7), found(7), found(100), other_values, unproven,
                                      found(10, name="\n"), found(11, tsid=55)], LAMEDB)
        self.assertEqual([(a["sid"], a["new_transponder"]) for a in add], [(7, False), (11, True)])
        # the existing transponder keeps its values, whatever satellites.xml says
        self.assertEqual((add[0]["transponder"]["system"], add[0]["transponder"]["fec"]), (0, 4))
        self.assertIsNone(takeover.tuning("10994000:22000000:0:4:192:2:0:1:2:0:2,MIS/PLS:1:1:1"))
        self.assertEqual([s["reason"].split()[0] for s in skipped],
                         ["bereits", "bereits", "Transponderkennung", "Namespace", "Name"])

    def test_unknown_format_is_refused(self):
        with self.assertRaises(ValueError):
            takeover.plan([], "eDVB services /5/\n")


class AdapterTests(unittest.TestCase):
    def test_scans_with_two_configured_tuners_while_one_is_live(self):
        header = {"transport_stream_id": 1019, "original_network_id": 1, "version_number": 1,
                  "section_number": 0, "last_section_number": 0, "table_id": 0x42}
        content = [{"service_id": 7, "transport_stream_id": 1019, "original_network_id": 1, "service_type": 31,
                    "free_ca": 0, "service_name": "SIM UHD", "provider_name": "SIM"}]
        slots = [slot(0), slot(1), slot(2, "nothing"), slot(3, "loopthrough")]
        with tempfile.TemporaryDirectory() as temp, \
                mock.patch.dict(sys.modules, fake_modules(slots, [{"header": header, "content": content}])):
            sys.modules.pop("enigma2plugin.SmartBouquetScan.plugin", None)
            plugin = importlib.import_module("enigma2plugin.SmartBouquetScan.plugin")
            plugin.DIRECTORY = temp
            live = Obj(frontendInfo=lambda: Obj(getAll=lambda original: {"tuner_number": 0}))
            nav = Obj(getRecordings=lambda: [], RecordTimer=Obj(getNextRecordingTime=lambda: -1),
                      getCurrentService=lambda: live, record_event=[], event=[])
            Path(temp, "control.json").write_text(json.dumps(
                {"command": "run", "id": "a", "queue": [TP], "last_tuner": True}))
            runner = plugin.Runner(Obj(nav=nav))
            for _ in range(3):
                runner.written = 0
                runner.tick()
            status = json.loads(Path(temp, "status.json").read_text())
            sys.modules.pop("enigma2plugin.SmartBouquetScan.plugin", None)
        self.assertEqual([s["name"] for s in status["services"]], ["SIM UHD"], status)
        self.assertEqual([(t["slot"], t["usable"], t["live"]) for t in status["tuners"]],
                         [(0, True, True), (1, True, False), (2, False, False), (3, False, False)])
        self.assertEqual((status["failed"], status["remaining"]), ([], 0))

    def test_linked_tuner_is_explained_and_waking_up_releases_first(self):
        linked = slot(1)
        advanced = Obj(unicableconnected=Obj(value=True), unicableconnectedTo=Obj(value="0"))
        linked.config = Obj(dvbs=Obj(advanced=advanced))
        modules = fake_modules([slot(0), linked], [])
        calls = []
        with mock.patch.dict(sys.modules, modules):
            sys.modules.pop("enigma2plugin.SmartBouquetScan.plugin", None)
            plugin = importlib.import_module("enigma2plugin.SmartBouquetScan.plugin")
            live = Obj(frontendInfo=lambda: Obj(getAll=lambda original: {"tuner_number": 0}))
            nav = Obj(getCurrentService=lambda: live, record_event=[], event=[])
            runner = plugin.Runner(Obj(nav=nav))
            self.assertIn("Standby", runner.receiver.blocked())
            self.assertEqual([t["linked"] for t in runner.receiver.tuners()], [False, True])
            screen = Obj(onClose=[lambda: calls.append("live service")])
            modules["Screens.Standby"].inStandby = screen
            self.assertTrue(runner.receiver.standby())
            runner.engine.interrupt = lambda now, why: calls.append(why)
            modules["Components.config"].config.misc.standbyCounter.notifiers[0](None)
            for callback in screen.onClose:
                callback()
            sys.modules.pop("enigma2plugin.SmartBouquetScan.plugin", None)
        self.assertEqual(calls, ["Standby beendet", "live service"])
