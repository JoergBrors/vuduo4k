"""Interruptible scan state machine, independent of Enigma2.

The adapter supplies:
  activity()    -> reason why nothing may be scanned now, or None
  candidates()  -> tuner slots that may be used (never the live one)
  tuners()      -> descriptions for the user interface
  standby()     -> True while nobody watches; then no second tuner has to stay free
  blocked()     -> why no tuner can be had right now, or None
  allocate(slot)-> handle or None; handle has tune(tp), status() -> dict,
                   open_reader() -> bool, read() -> SDT section or None, close()
tick() never blocks. The engine never writes lamedb or any Enigma2 setting (takeover: ADR 0015).
"""

LOCK_TIMEOUT = 15
READ_TIMEOUT = 20
PAUSE = 10
MAX_RESULTS = 3000
MAX_LOG = 100


class Engine:
    def __init__(self, adapter):
        self.adapter = adapter
        self.job = None  # id of the job being worked on
        self.queue, self.total, self.services, self.failed, self.log = [], 0, [], [], []
        self.handle = self.current = None
        self.slot = None
        self.state, self.reason = "idle", ""
        self.phase, self.since, self.not_before = "", 0.0, 0.0
        self.signal, self.sections = {}, {}
        self.last_tuner = False  # the user allows scanning without a second free tuner

    def note(self, now, text):
        self.log = (self.log + [{"time": int(now), "text": text}])[-MAX_LOG:]

    def release(self, requeue=True):
        """Give the tuner back immediately."""
        handle, self.handle = self.handle, None
        current, self.current = self.current, None
        self.slot, self.signal, self.sections, self.phase = None, {}, {}, ""
        if current and requeue:
            self.queue.insert(0, current)
        if handle:
            handle.close()

    def interrupt(self, now, why):
        """Called on zap or recording events."""
        if self.handle:
            self.release()
            self.note(now, "Unterbrochen: " + why)
            self.not_before = now + PAUSE

    def _load(self, now, control):
        if control.get("id") != self.job:
            self.release(requeue=False)
            self.job = control.get("id")
            self.queue = list(control.get("queue") or [])
            self.total = len(self.queue)
            self.services, self.failed, self.log = [], [], []
            self.not_before = 0.0
            self.note(now, "Neuer Auftrag: %d Transponder" % self.total)

    def tick(self, now, control):
        command = control.get("command")
        self.last_tuner = control.get("last_tuner") is True
        if command in ("run", "pause"):
            self._load(now, control)
        if command == "abort" and control.get("id") == self.job:
            if self.handle or self.queue:
                self.note(now, "Abgebrochen")
            self.release(requeue=False)
            self.queue = []
        if command != "run":
            self.release()
            self.state, self.reason = ("paused" if command == "pause" else "idle"), ""
            return self.status(now)
        busy = self.adapter.activity()
        if busy:
            self.interrupt(now, busy)
            self.state, self.reason = "waiting", busy
        elif self.handle:
            self._work(now)
        elif not self.queue:
            self.state, self.reason = "done", ""
        elif now >= self.not_before:
            self._start(now)
        return self.status(now)

    def _start(self, now):
        usable = list(self.adapter.candidates())
        for slot in usable:
            handle = self.adapter.allocate(slot)
            if not handle:
                continue
            # Keep a second tuner free for the user: probe it and give it back at once.
            spare = None
            for other in usable:
                if other != slot:
                    spare = self.adapter.allocate(other)
                    if spare:
                        break
            if not spare and not self.last_tuner and not self.adapter.standby():
                handle.close()
                break
            if spare:
                spare.close()
            self.handle, self.slot, self.current = handle, slot, self.queue.pop(0)
            try:
                handle.tune(self.current)
            except Exception:
                self.release()
                raise
            self.phase, self.since, self.state, self.reason = "lock", now, "scanning", ""
            return
        self.state, self.reason = "waiting", self.adapter.blocked() or "Kein freier Tuner mit Reserve"
        self.not_before = now + PAUSE

    def _name(self):
        t = self.current
        return "%d %s" % (t["frequency"] // 1000, "HVLR"[t["polarization"]])

    def _finish(self, now, error=None):
        if error:
            self.failed.append(dict(self.current, error=error))
            self.note(now, "%s: %s" % (self._name(), error))
        self.release(requeue=False)
        self.not_before = now + PAUSE

    def _work(self, now):
        self.signal = self.handle.status()
        tuner = self.signal.get("tuner_state")
        if self.phase == "lock":
            if tuner == "LOCKED":
                if not self.handle.open_reader():
                    return self._finish(now, "Demux nicht verfügbar")
                self.phase, self.since = "read", now
            elif tuner == "FAILED" or now - self.since > LOCK_TIMEOUT:
                self._finish(now, "Kein Signal (kein Lock)")
            return
        for _ in range(50):  # bounded: the GUI thread must stay responsive
            section = self.handle.read()
            if section is None:
                break
            header = section["header"]
            key = (header["transport_stream_id"], header["original_network_id"])
            table = self.sections.get(key)
            if not table or table["version"] != header["version_number"]:
                table = self.sections[key] = {"version": header["version_number"], "read": {},
                                              "last": header["last_section_number"]}
            table["read"][header["section_number"]] = section["content"]
        complete = self.sections and all(len(t["read"]) > t["last"] for t in self.sections.values())
        if complete or now - self.since > READ_TIMEOUT:
            self._collect(now, complete)

    def _collect(self, now, complete):
        found = [service for table in self.sections.values() for part in table["read"].values() for service in part]
        for service in found[: MAX_RESULTS - len(self.services)]:
            self.services.append({
                "sid": service["service_id"], "tsid": service["transport_stream_id"],
                "onid": service["original_network_id"], "service_type": service["service_type"],
                "encrypted": bool(service["free_ca"]), "name": str(service["service_name"])[:200],
                "provider": str(service["provider_name"])[:200], "frequency": self.current["frequency"],
                "polarization": self.current["polarization"], "symbol_rate": self.current["symbol_rate"]})
        if not found:
            return self._finish(now, "Keine Dienstetabelle (SDT) empfangen")
        self.note(now, "%s: %d Dienste%s" % (self._name(), len(found), "" if complete else " (unvollständig)"))
        self._finish(now)

    def status(self, now):
        return {"updated": int(now), "job": self.job, "state": self.state, "reason": self.reason,
                "total": self.total, "remaining": len(self.queue) + (1 if self.current else 0),
                "current": self.current, "slot": self.slot, "signal": self.signal,
                "services": self.services, "failed": self.failed, "log": self.log}
