"""Enigma2 adapter. EXPERIMENTAL: never run on a receiver yet.

Calls used here follow openatv/enigma2 (branch 8.0) and oe-alliance/AutoBouquetsMaker:
allocateRawChannel, reserveDemux, requestTsidOnid, frontend.tune, getFrontendStatus.
The dvbreader extension of AutoBouquetsMaker is imported from the receiver, not copied.
Tuners are only taken through the resource manager; live TV is never stopped.
"""
import gzip
import json
import os
import time

from Components.config import config
from Components.NimManager import nimmanager
from enigma import (eDVBFrontendParameters, eDVBFrontendParametersSatellite, eDVBResourceManager,
                    eDVBDB, eServiceReference, eStreamServer, eTimer, iPlayableService)
from Plugins.Plugin import PluginDescriptor
from Screens import Standby

from . import takeover
from .engine import Engine

try:  # without the reader the plugin still loads, so that it can report why
    from Plugins.SystemPlugins.AutoBouquetsMaker.scanner import dvbreader
    READER_ERROR = None
except Exception as error:
    dvbreader, READER_ERROR = None, "dvbreader nicht ladbar: %r" % error

DIRECTORY = "/etc/smartbouquetmanager/scan"
LAMEDB = "/etc/enigma2/lamedb"
ORBITAL = 192
TIMER_GUARD = 15 * 60  # seconds before a timer recording


def parameters_for(tp):
    p = eDVBFrontendParametersSatellite()
    p.orbital_position = ORBITAL
    for key in ("frequency", "symbol_rate", "polarization", "fec", "system", "modulation",
                "inversion", "rolloff", "pilot"):
        setattr(p, "polarisation" if key == "polarization" else key, tp[key])
    for name, constant in (("is_id", "No_Stream_Id_Filter"), ("pls_mode", "PLS_Gold"),
                           ("pls_code", "PLS_Default_Gold_Code"), ("t2mi_plp_id", "No_T2MI_PLP_Id"),
                           ("t2mi_pid", "T2MI_Default_Pid")):
        if hasattr(eDVBFrontendParametersSatellite, constant):
            setattr(p, name, getattr(eDVBFrontendParametersSatellite, constant))
    parameters = eDVBFrontendParameters()
    parameters.setDVBS(p, False)
    return parameters


class Handle:
    def __init__(self, slot, channel):
        self.slot, self.channel = slot, channel
        self.frontend = self.demux = None
        self.fd = -1

    def tune(self, tp):
        self.frontend = self.channel.getFrontend()
        self.demux = self.channel.reserveDemux()
        if not self.frontend or self.demux < 0:
            raise RuntimeError("Frontend oder Demux nicht verfügbar")
        parameters = parameters_for(tp)
        self.channel.requestTsidOnid()
        self.frontend.tune(parameters)

    def status(self):
        values = {}
        if self.frontend:
            self.frontend.getFrontendStatus(values)
        return {k: v for k, v in values.items() if isinstance(v, (int, float, str))}

    def open_reader(self):
        # SDT of the tuned transport stream only: PID 0x11, table 0x42.
        self.fd = dvbreader.open("/dev/dvb/adapter0/demux%d" % self.demux, 0x11, 0x42, 0xff, self.slot)
        return self.fd >= 0

    def read(self):
        return dvbreader.read_sdt(self.fd, 0x42, 0x42)

    def close(self):
        if self.fd >= 0:
            dvbreader.close(self.fd)
            self.fd = -1
        self.frontend = None
        self.channel = None  # dropping the last reference releases the tuner


class Receiver:
    def __init__(self, session):
        self.session = session

    def activity(self):
        nav = self.session.nav
        if nav.getRecordings():
            return "Aufnahme oder Stream aktiv"
        if eStreamServer.getInstance().getConnectedClients():
            return "Streaming-Client verbunden"
        upcoming = nav.RecordTimer.getNextRecordingTime()
        if upcoming > 0 and upcoming - time.time() < TIMER_GUARD:
            return "Timer-Aufnahme steht bevor"
        if getattr(self.session, "pipshown", False):
            return "Bild-in-Bild aktiv"
        return None

    def live_slot(self):
        service = self.session.nav.getCurrentService()
        info = service and service.frontendInfo()
        data = info and info.getAll(True)
        return data.get("tuner_number") if data else None

    def _configured(self):
        """Only tuners the user has configured for this satellite. FBC links without own setup are left out."""
        result = []
        for slot in nimmanager.nim_slots:
            if not slot.canBeCompatible("DVB-S"):
                continue
            if slot.config_mode_dvbs in ("nothing", "loopthrough", "satposdepends", "equal"):
                continue
            # entries are (position, name, flags) on OpenATV 8.0
            if ORBITAL not in [entry[0] for entry in nimmanager.getSatListForNim(slot.slot)]:
                continue
            result.append(slot)
        return result

    def candidates(self):
        live = self.live_slot()
        return [slot.slot for slot in self._configured() if slot.slot != live]

    def standby(self):
        return Standby.inStandby is not None

    @staticmethod
    def _linked(first, second):
        """True if one of the two tuners gets its Unicable signal through the other."""
        for slot in nimmanager.nim_slots:
            if slot.slot in (first, second):
                try:
                    advanced = slot.config.dvbs.advanced
                    other = second if slot.slot == first else first
                    if advanced.unicableconnected.value and int(advanced.unicableconnectedTo.value) == other:
                        return True
                except (AttributeError, KeyError, ValueError):
                    pass
        return False

    def blocked(self):
        live = self.live_slot()
        if live is not None and any(self._linked(slot, live) for slot in self.candidates()):
            return "Tuner ist an den Live-Tuner gekoppelt: der Suchlauf läuft im Standby"
        return None

    def tuners(self):
        live, usable = self.live_slot(), [slot.slot for slot in self._configured()]
        return [{"slot": s.slot, "name": "Tuner %s" % chr(ord("A") + s.slot), "usable": s.slot in usable,
                 "live": s.slot == live,
                 "linked": live is not None and s.slot != live and self._linked(s.slot,
            live)} for s in nimmanager.nim_slots if s.canBeCompatible("DVB-S")]

    def allocate(self, slot):
        manager = eDVBResourceManager.getInstance()
        channel = manager.allocateRawChannel(slot) if manager else None
        return Handle(slot, channel) if channel else None


def read_json(name):
    try:
        with open(os.path.join(DIRECTORY, name), encoding="utf-8") as stream:
            value = json.load(stream)
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def write_json(name, value):
    os.makedirs(DIRECTORY, mode=0o700, exist_ok=True)
    temporary = os.path.join(DIRECTORY, "." + name + ".tmp")
    with open(temporary, "w", encoding="utf-8") as stream:
        json.dump(value, stream)
    os.replace(temporary, os.path.join(DIRECTORY, name))


def write_status(status):
    write_json("status.json", status)


def take_over(request):
    """Add the requested services through eDVBDB, inside one step of the GUI thread."""
    database = eDVBDB.getInstance()
    if request.get("action") == "reload":  # after a restored backup
        database.reloadServicelist()
        return {"reloaded": True, "added": [], "skipped": []}
    database.saveServicelist()  # the file now equals what Enigma2 holds in memory
    with open(LAMEDB, encoding="utf-8", errors="surrogateescape") as stream:
        add, skipped = takeover.plan(request["services"], stream.read())
    added = []
    if add:
        with open(LAMEDB, "rb") as source, gzip.open(os.path.join(DIRECTORY, "lamedb.before-takeover.gz"), "wb") as copy:
            copy.write(source.read())
        for item in add:
            reference = eServiceReference(item["reference"])
            reference.setName(item["name"])
            reference.setProvider(item["provider"])
            if database.addChannelToDB(reference, parameters_for(item["transponder"]), [], [], 0):
                skipped.append({"name": item["name"], "reason": "von Enigma2 abgelehnt"})
            else:
                added.append(item["name"])
        database.saveServicelist()
    return {"added": added, "skipped": skipped}


class Runner:
    def __init__(self, session):
        self.receiver = Receiver(session)
        self.engine = Engine(self.receiver)
        self.broken = None  # job that raised: not retried
        self.written = 0.0
        self.timer = eTimer()
        self.timer.callback.append(self.tick)
        session.nav.record_event.append(lambda *args: self.engine.interrupt(time.time(), "Aufnahmeereignis"))
        session.nav.event.append(self.service_event)
        config.misc.standbyCounter.addNotifier(self.standby_entered, initial_call=False)
        self.timer.start(3000, True)

    def standby_entered(self, element):
        # Waking up starts the live service from the screen's own onClose: release before that.
        if Standby.inStandby:
            Standby.inStandby.onClose.insert(0, self.standby_left)

    def standby_left(self):
        self.engine.interrupt(time.time(), "Standby beendet")

    def service_event(self, event):
        # Only a service start or end; EPG and info updates arrive all the time.
        if event in (iPlayableService.evStart, iPlayableService.evEnd):
            self.engine.interrupt(time.time(), "Senderwechsel")

    def report(self, now, reason):
        """Make a failure visible in the web interface."""
        try:
            write_status(dict(self.engine.status(now), state="error", reason=reason[:300]))
        except Exception as error:
            print("[SmartBouquetScan] status:", repr(error))

    def apply_request(self, now):
        request = read_json("import.json")
        if not request.get("id") or read_json("import-result.json").get("id") == request["id"]:
            return
        if self.receiver.activity():
            return  # waits for recordings, streams and timers to end
        # recorded first: a request that fails or crashes is never repeated
        write_json("import-result.json", {"id": request["id"], "error": "unterbrochen"})
        try:
            result = take_over(request)
        except Exception as error:
            print("[SmartBouquetScan] takeover:", repr(error))
            result = {"error": repr(error)[:300]}
        write_json("import-result.json", dict(result, id=request["id"], time=int(now)))

    def tick(self):
        now = time.time()
        try:
            if READER_ERROR:
                raise RuntimeError(READER_ERROR)
            self.apply_request(now)
            control = read_json("control.json")
            if control.get("id") == self.broken and self.broken is not None:
                control = dict(control, command="abort")
            status = self.engine.tick(now, control)
            if now - self.written >= 2:
                write_status(dict(status, tuners=self.receiver.tuners()))
                self.written = now
        except Exception as error:  # a plugin error must never take down the GUI
            self.broken = self.engine.job
            self.engine.release(requeue=False)
            self.engine.note(now, "Fehler, Auftrag beendet: %s" % type(error).__name__)
            print("[SmartBouquetScan]", repr(error))
            self.report(now, repr(error))
        self.timer.start(500 if self.engine.handle else 3000, True)


runner = None


def sessionstart(reason, **kwargs):
    global runner
    if reason == 0 and "session" in kwargs and runner is None:
        runner = Runner(kwargs["session"])


def Plugins(**kwargs):
    return [PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=sessionstart)]
