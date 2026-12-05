"""The Enigma2 adapter against FAKE Enigma2 modules.

The fakes copy signatures read from openatv/enigma2 8.0 and AutoBouquetsMaker. They
find mistakes in our code, not differences between those sources and a receiver.
"""
import importlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

TP = {"frequency": 10994000, "symbol_rate": 22000000, "polarization": 0, "fec": 4, "system": 1,
      "modulation": 2, "inversion": 2, "rolloff": 0, "pilot": 2}


class Obj:
    def __init__(self, **values):
        self.__dict__.update(values)


def module(name, **values):
    result = types.ModuleType(name)
    result.__dict__.update(values)
    return result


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
        "enigma": module("enigma", eDVBFrontendParameters=lambda: Obj(setDVBS=lambda *a: None),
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
