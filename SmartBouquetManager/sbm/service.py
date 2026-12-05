"""Application operations, independent of HTTP."""
import copy
import difflib
import hashlib
import os
import platform
import re
import secrets
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Dict, Optional

from . import __version__, assistant, astra, astra_source, planner, receiver_bouquets, rules, scan, templates
from .apply import Applier, Conflict
from .enigma2 import check_title, parse_lamedb, render_bouquet
from .fsutil import atomic_write, refuse_symlink
from .matching import Matcher
from .receiver import Receiver
from .snapshots import Snapshots
from .store import Store

SETTING_TYPES: Dict[str, type] = {"openai_model": str, "openai_daily_limit": int, "openai_max_output_tokens": int,
                 "openai_timeout": int, "astra_consent": bool, "astra_interval": str,
                "scan_auto": bool, "scan_last_tuner": bool, "scan_auto_take": bool}
LIMITS: Dict[str, tuple] = {"openai_daily_limit": (0, 100), "openai_max_output_tokens": (256, 32000), "openai_timeout": (5, 180)}
OVERRIDE_KEYS = ("countries", "markets", "languages", "tags", "genre", "quality", "public", "hdplus")


def installed_version() -> str:
    """The version on disk; an upgrade that left the old process running makes it differ."""
    try:
        text = Path(__file__).with_name("__init__.py").read_text(encoding="utf-8")
    except OSError:
        return __version__
    found = re.search(r'__version__ = "([^"]+)"', text)
    return found.group(1) if found else __version__


class App:
    def __init__(self, enigma_dir: Path, data_dir: Path, receiver: Optional[Receiver] = None):
        self.enigma_dir = Path(enigma_dir)
        self.store = Store(data_dir)
        self.applier = Applier(self.enigma_dir, data_dir)
        self.snapshots = Snapshots(self.enigma_dir, data_dir)
        self.receiver = receiver or Receiver(None)
        self.lock = threading.RLock()
        self._cache = None
        self._refreshing = threading.Lock()
        self.astra_fetch = astra_source.download
        self.assist_send = assistant.transport
        self.scanner = scan.Control(data_dir)
        self.satellites = Path(os.environ.get("SBM_SATELLITES", "/etc/tuxbox/satellites.xml"))
        self.scan_plugin = Path("/usr/lib/enigma2/python/Plugins/Extensions/SmartBouquetScan")
        self.recovered = self.applier.recover()

    def database(self):
        for name in ("lamedb", "lamedb5"):
            path = self.enigma_dir / name
            if path.is_file():
                stat = path.stat()
                key = (name, stat.st_mtime_ns, stat.st_size)
                if not self._cache or self._cache[0] != key:
                    self._cache = (key, parse_lamedb(path))
                return self._cache[1]
        raise ValueError("Keine lamedb gefunden")

    def matches(self) -> dict:
        matcher = Matcher(self.database().services, self.store.load("aliases"), self.store.load("mappings"))
        return matcher.match_all(self.store.load("catalog")["channels"])

    def rows(self) -> list:
        return rules.view(self.database().services, self.store.load("catalog")["channels"],
                          self.matches(), self.store.load("overrides"))

    def status(self) -> dict:
        catalog = self.store.load("catalog")
        result = {"version": __version__, "installed": installed_version(),
                  "channels": len(catalog["channels"]), "rejected": len(catalog["rejected"]),
                  "source": catalog["source"], "recovered": self.recovered,
                  "bouquets": len(self.store.load("bouquets")["items"])}
        try:
            db = self.database()
            counts: Dict[str, int] = {}
            for match in self.matches().values():
                counts[match["status"]] = counts.get(match["status"], 0) + 1
            result.update(lamedb_version=db.version, services=len(db.services), skipped=db.skipped, matches=counts)
        except (OSError, ValueError) as error:
            result["error"] = str(error) if isinstance(error, ValueError) else "lamedb nicht lesbar"
        return result

    def import_xlsx(self, data: bytes, commit: bool, provenance: Optional[dict] = None) -> dict:
        is_json = data.lstrip(b"\xef\xbb\xbf \r\n\t")[:1] in (b"[", b"{")
        channels, rejected = astra.catalog_json(data) if is_json else astra.catalog(astra.read_xlsx(data))
        if not channels:
            raise ValueError("Keine gültigen Astra-19,2°-Sender in der Datei")
        with self.lock:
            old = self.store.load("catalog")
            # Origin/market from detail pages survive a re-import.
            known = {c["id"]: c for c in old["channels"]}
            for channel in channels:
                for key in ("countries", "markets"):
                    if not channel[key] and channel["id"] in known:
                        channel[key] = known[channel["id"]][key]
            changes = astra.diff(old["channels"], channels)
            source = {"type": "json" if is_json else "xlsx", "sha256": hashlib.sha256(data).hexdigest(), "schema": astra.SCHEMA,
                      "imported": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "origin": "manual"}
            source.update(provenance or {})
            if commit:
                self.store.save("catalog", {"channels": channels, "rejected": rejected[:500],
                                            "source": source, "diff": changes})
        return {"committed": commit, "channels": len(channels), "rejected": rejected[:100],
                "rejected_total": len(rejected), "diff": changes}

    def astra_status(self) -> dict:
        settings = self.store.load("settings")
        state = self.store.load("astra")
        interval = settings.get("astra_interval", "off")
        consent = settings.get("astra_consent") is True
        due = astra_source.next_due(state, interval) if consent else float("inf")
        return {"consent": consent, "interval": interval, "running": self._refreshing.locked(),
                "next_due": None if due == float("inf") else int(max(due, time.time())),
                "state": state, "source": self.store.load("catalog")["source"], "terms": astra_source.TERMS_URL}

    def refresh_astra(self) -> dict:
        """Download, verify and import the list. Any failure keeps the previous catalogue."""
        if self.store.load("settings").get("astra_consent") is not True:
            raise ValueError("Automatischer Abruf ist nicht aktiviert (Nutzungsbedingungen bestätigen)")
        if not self._refreshing.acquire(blocking=False):
            raise Conflict("Eine Aktualisierung läuft bereits")
        try:
            now = time.time()
            state = dict(self.store.load("astra"), last_attempt=int(now))
            try:
                result = self._refresh(now)
            except (OSError, ValueError) as error:
                message = str(error) if isinstance(error, ValueError) else "Speichern fehlgeschlagen"
                self.store.save("astra", dict(state, result="error", error=message,
                                              failures=state.get("failures", 0) + 1))
                raise ValueError(message) from None
            self.store.save("astra", dict(state, result=result["result"], error=None, failures=0,
                                          last_success=int(now), sha256=result["sha256"]))
            return result
        finally:
            self._refreshing.release()

    def _refresh(self, now: float) -> dict:
        body, provenance = self.astra_fetch()
        sha256 = hashlib.sha256(body).hexdigest()
        old = self.store.load("catalog")
        # The response contains rendered HTML, so also compare the parsed channels.
        unchanged = sha256 == self.store.load("astra").get("sha256") or sha256 == (old["source"] or {}).get("sha256")
        preview = self.import_xlsx(body, False)
        if old["channels"] and preview["channels"] * 2 < len(old["channels"]):
            raise ValueError(f"Nur {preview['channels']} statt bisher {len(old['channels'])} Sender; "
                             "Liste nicht übernommen (bei Bedarf manuell importieren)")
        changes = preview["diff"]
        if old["channels"] and (unchanged or not any(changes.values())) and preview["channels"] == len(old["channels"]):
            return {"result": "unchanged", "sha256": sha256, "channels": len(old["channels"])}
        name = astra_source.archive(self.store.directory / "astra-archive", body, sha256, now)
        retrieved = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
        done = self.import_xlsx(body, True, dict(provenance, origin="download", retrieved=retrieved, file=name))
        if self.store.load("settings").get("scan_auto") is True:
            try:
                self.scan_start("missing")
            except (OSError, ValueError):
                pass  # nothing missing, or no satellites.xml
        return {"result": "updated", "sha256": sha256, "channels": done["channels"], "diff": done["diff"]}

    def refresh_if_due(self) -> Optional[dict]:
        status = self.astra_status()
        if status["next_due"] is None or status["next_due"] > time.time():
            return None
        return self.refresh_astra()

    def import_detail(self, page: str) -> dict:
        detail = astra.parse_detail(page)
        with self.lock:
            catalog = self.store.load("catalog")
            hits = astra.apply_detail(catalog["channels"], detail)
            self.store.save("catalog", catalog)
        return {"name": detail["name"], "updated": hits, "detail": detail}

    def set_mapping(self, channel_id: str, ref) -> None:
        with self.lock:
            if channel_id not in {c["id"] for c in self.store.load("catalog")["channels"]}:
                raise ValueError("Unbekannter Katalogsender")
            mappings = self.store.load("mappings")
            if ref is None:
                mappings.pop(channel_id, None)
            elif ref in self.database().services:
                mappings[channel_id] = ref
            else:
                raise ValueError("Unbekannte Senderreferenz")
            self.store.save("mappings", mappings)

    def set_override(self, ref: str, values: dict) -> None:
        if ref not in self.database().services or not isinstance(values, dict) or set(values) - set(OVERRIDE_KEYS):
            raise ValueError("Ungültige Korrektur")
        for key, value in values.items():
            if key in ("public", "hdplus"):
                ok = isinstance(value, bool)
            elif key in ("genre", "quality"):
                ok = isinstance(value, str) and len(value) <= 100
            else:
                ok = isinstance(value, list) and len(value) <= 50 and all(isinstance(v, str) and len(v) <= 100 for v in value)
            if not ok:
                raise ValueError("Ungültiger Wert: " + key)
        with self.lock:
            overrides = self.store.load("overrides")
            if values:
                overrides[ref] = values
            else:
                overrides.pop(ref, None)
            self.store.save("overrides", overrides)

    def save_bouquets(self, revision: int, items: list) -> dict:
        if not isinstance(items, list) or len(items) > 100:
            raise ValueError("Ungültige Bouquetliste")
        clean, ids = [], set()
        for item in items:
            ident = item.get("id") or secrets.token_hex(6)
            refs = item.get("refs")
            if not isinstance(ident, str) or not re.fullmatch(r"[a-z0-9]{1,32}", ident) or ident in ids:
                raise ValueError("Ungültige Bouquet-ID")
            if item.get("kind") not in ("tv", "radio") or not isinstance(refs, list) or len(refs) > 5000 \
                    or not all(isinstance(r, str) and len(r) < 100 for r in refs):
                raise ValueError("Ungültiges Bouquet")
            ids.add(ident)
            clean.append({"id": ident, "name": check_title(item.get("name")), "kind": item["kind"],
                          "refs": list(dict.fromkeys(refs))})
        with self.lock:
            current = self.store.load("bouquets")
            if revision != current["revision"]:
                raise Conflict("Bouquets wurden an anderer Stelle geändert; bitte neu laden")
            state = {"revision": revision + 1, "items": clean}
            self.store.save("bouquets", state)
        return state

    def generate(self, definitions: list) -> list:
        return rules.generate(self.rows(), definitions)

    def template(self, name: str, state: str) -> list:
        return [templates.build(self.rows(), name, state)]

    def create_snapshot(self) -> dict:
        with self.lock, self.applier.lock():
            return self.snapshots.create()

    def restore_snapshot(self, ident: str, approved: bool, no_recording_confirmed: bool) -> dict:
        if approved is not True:
            raise ValueError("Ausdrückliche Freigabe fehlt")
        self._guard_recording(no_recording_confirmed)
        with self.lock, self.applier.lock():
            before = self.snapshots.restore(ident)
            # or the next finished scan would add again what was just removed
            self.store.save("settings", dict(self.store.load("settings"), scan_auto_take=False))
            self._cache = None
        if self.scanner.status()["plugin"]:
            self.scanner.request("reload")  # or Enigma2 would write its old list back
        return {"restored": ident, "previous": before, "reloaded": self.receiver.reload_bouquets()}

    def scan_targets(self) -> list:
        try:
            transponders = scan.satellite_transponders(self.satellites)
        except (OSError, SyntaxError):
            raise ValueError("satellites.xml fehlt oder ist unlesbar") from None
        return scan.targets(transponders, self.store.load("catalog")["channels"], self.matches(),
                            self.database().services.values())

    def _last_tuner(self) -> bool:
        return self.store.load("settings").get("scan_last_tuner") is True

    def scan_start(self, mode: str, keys=None) -> dict:
        """mode: missing (new or incomplete transponders), all, or selected."""
        available = self.scan_targets()
        if mode == "missing":
            chosen = [t for t in available if t["reason"]]
        elif mode == "all":
            chosen = available
        elif mode == "selected" and isinstance(keys, list):
            chosen = [t for t in available if t["key"] in keys]
        else:
            raise ValueError("Unbekannte Auswahl")
        if not chosen:
            raise ValueError("Kein passender Transponder")
        self.scanner.write("run", [t["params"] for t in chosen], self._last_tuner())
        return {"queued": len(chosen)}

    def scan_command(self, command: str) -> dict:
        self.scanner.write("run" if command == "resume" else command, last_tuner=self._last_tuner())
        return {"command": command}

    def scan_takeover(self, keys, approved: bool, no_recording: bool) -> dict:
        """Hand new services from the scan results to the plugin, after a full backup."""
        if approved is not True:
            raise ValueError("Übernahme nicht bestätigt")
        if not isinstance(keys, list) or not keys or len(keys) > 500:
            raise ValueError("Keine Sender ausgewählt")
        status = self.scanner.status()
        if not status["plugin"]:
            raise ValueError("Suchlauf-Plugin ist nicht aktiv")
        found = {(s["sid"], s["tsid"], s["onid"]): s for s in status.get("services", [])}
        known = {(s.sid, s.tsid, s.onid) for s in self.database().services.values()}
        transponders = scan.satellite_transponders(self.satellites)
        services = []
        for key in keys:
            item = found.get(tuple(key)) if isinstance(key, list) else None
            if not item or tuple(key) in known:
                raise ValueError("Auswahl passt nicht mehr zu den Suchergebnissen")
            polarization = "HVLR"[item["polarization"]]
            tp = next((t for t in transponders if scan.same(t, item["frequency"] / 1000, polarization,
                                                           item["symbol_rate"] / 1000)), None)
            if not tp:
                raise ValueError("Transponder fehlt in satellites.xml")
            services.append({k: item[k] for k in ("sid", "tsid", "onid", "service_type", "name", "provider")}
                            | {"transponder": tp})
        backup = self.create_snapshot()
        self._guard_recording(no_recording)
        self.scanner.request("add", services)
        return {"requested": len(services), "backup": backup["id"]}

    def auto_takeover(self) -> Optional[dict]:
        """Take over what a finished scan found, if the user switched that on. Each service is asked for once."""
        with self.lock:
            if self.store.load("settings").get("scan_auto_take") is not True:
                return None
            status = self.scanner.status()
            if not status["plugin"] or status.get("state") != "done" or self.scanner.takeover().get("pending"):
                return None
            if self.receiver.recording() is not False:  # running or unknown: later
                return None
            done = self.store.load("autotake")
            asked = done.get("keys", []) if done.get("job") == status.get("job") else []
            known = {(s.sid, s.tsid, s.onid) for s in self.database().services.values()}
            transponders = scan.satellite_transponders(self.satellites)
            keys: list = []
            for item in status.get("services", []):
                key = [item["sid"], item["tsid"], item["onid"]]
                if tuple(key) in known or key in asked or key in keys or len(keys) == 500:
                    continue
                if any(scan.same(t, item["frequency"] / 1000, "HVLR"[item["polarization"]], item["symbol_rate"] / 1000)
                       for t in transponders):
                    keys.append(key)
            if not keys:
                return None
            self.store.save("autotake", {"job": status.get("job"), "keys": asked + keys})
            return self.scan_takeover(keys, True, False)

    def scan_status(self) -> dict:
        status = self.scanner.status()
        found = status.pop("services", [])
        try:
            reviewed = scan.review(found, self.database().services.values(), self.store.load("catalog")["channels"])
        except (OSError, ValueError, KeyError, TypeError):
            reviewed = []
        installed = any((self.scan_plugin / name).is_file() for name in ("plugin.py", "plugin.pyc"))
        return dict(status, installed=installed, takeover=self.scanner.takeover(), results=reviewed,
                    command=self.scanner.control().get("command"),
                    auto=self.store.load("settings").get("scan_auto") is True,
                    auto_take=self.store.load("settings").get("scan_auto_take") is True, last_tuner=self._last_tuner())

    def export(self, bouquet_id: str):
        for item in self.store.load("bouquets")["items"]:
            if item["id"] == bouquet_id:
                text = render_bouquet(item["name"], item["refs"], self.database().services)
                return f"userbouquet.sbm_{item['id']}.{item['kind']}", text
        raise ValueError("Unbekanntes Bouquet")

    def _plan(self) -> dict:
        items = self.store.load("bouquets")["items"]
        return self.applier.plan(items, self.database().services)

    def plan(self) -> dict:
        """Plan with a printable diff; file contents stay on the server."""
        plan = self._plan()
        files = []
        for entry in plan["files"]:
            old = (entry["old"] or "").splitlines()
            new = (entry["new"] or "").encode("utf-8", "replace").decode().splitlines()
            files.append({"name": entry["name"], "action": entry["action"],
                          "diff": list(difflib.unified_diff(old, new, lineterm="", n=1))[2:2000]})
        return {"id": plan["id"], "files": files, "recording": self.receiver.recording()}

    def apply(self, plan_id: str, approved: bool, no_recording_confirmed: bool) -> dict:
        if approved is not True:
            raise ValueError("Ausdrückliche Freigabe fehlt")
        with self.lock:
            plan = copy.deepcopy(self._plan())
            if plan["id"] != plan_id:
                raise Conflict("Plan veraltet; bitte neu erstellen")
            self._guard_recording(no_recording_confirmed)
            backup = self.applier.apply(plan)
        return {"backup": backup, "reloaded": self.receiver.reload_bouquets()}

    def restore(self, backup_id: str, approved: bool, no_recording_confirmed: bool, force: bool) -> dict:
        if approved is not True:
            raise ValueError("Ausdrückliche Freigabe fehlt")
        self._guard_recording(no_recording_confirmed)
        with self.lock:
            self.applier.restore(backup_id, force=force is True)
        return {"restored": backup_id, "reloaded": self.receiver.reload_bouquets()}

    def _guard_recording(self, confirmed: bool) -> None:
        state = self.receiver.recording()
        if state is True:
            raise Conflict("Eine Aufnahme läuft; Übernahme gesperrt")
        if state is None and confirmed is not True:
            raise Conflict("Aufnahmestatus unbekannt; bitte bestätigen, dass keine Aufnahme läuft")

    def settings(self) -> dict:
        try:
            configured = bool(self.api_key())
        except ValueError:
            configured = False
        return dict(self.store.load("settings"), openai_key_present=configured,
                    openai_key_from_environment=bool(os.environ.get("OPENAI_API_KEY")))

    def set_api_key(self, key) -> dict:
        """Write-only: the key is stored with mode 600 and never returned. Empty deletes it."""
        if not isinstance(key, str) or (key and not re.fullmatch(r"[!-~]{20,300}", key)):
            raise ValueError("Ungültiger API-Schlüssel")
        path = self.store.directory / "openai.key"
        with self.lock:
            if key:
                atomic_write(path, key.encode("ascii"), 0o600)
            elif path.exists():
                refuse_symlink(path)
                path.unlink()
        return self.settings()

    def models(self) -> dict:
        return {"items": assistant.list_models(self.api_key())}

    def save_settings(self, values: dict) -> dict:
        if not isinstance(values, dict) or set(values) - set(SETTING_TYPES):
            raise ValueError("Unbekannte Einstellung")
        for key, value in values.items():
            if type(value) is not SETTING_TYPES[key]:
                raise ValueError("Falscher Typ: " + key)
            if key in LIMITS and not LIMITS[key][0] <= value <= LIMITS[key][1]:
                raise ValueError("Außerhalb des Bereichs: " + key)
            if key == "openai_model" and len(str(value)) > 100:
                raise ValueError("Modellname zu lang")
            if key == "astra_interval" and value not in astra_source.INTERVALS:
                raise ValueError("Unbekanntes Intervall")
        with self.lock:
            self.store.save("settings", dict(self.store.load("settings"), **values))
        return self.settings()

    def api_key(self) -> str:
        return os.environ.get("OPENAI_API_KEY", "") or self.store.secret("openai.key")

    def profile(self) -> dict:
        try:
            return planner.clean_profile(self.store.load("profile"))
        except ValueError:
            return planner.default_profile()

    def plan_bouquets(self, raw, use_ai: bool, consent: bool) -> dict:
        profile = planner.clean_profile(raw)
        self.store.save("profile", profile)
        wish = profile["wish"].strip()
        profile = planner.locate(profile)
        if use_ai:
            if consent is not True:
                raise ValueError("Einwilligung zur Übertragung an OpenAI fehlt")
        elif wish:
            profile = planner.locate(planner.from_text(wish, profile))
        if use_ai and planner.from_text(wish, profile)["hdplus"]:
            profile = dict(profile, hdplus=True)  # an entitlement named in the wish also counts with AI
        rows = self.rows()
        kept = []
        if profile["keep_bouquet"] and profile["keep_first"]:
            names = {r["ref"]: r["name"] for r in rows}
            bouquet = next((b for b in self.store.load("bouquets")["items"] if b["id"] == profile["keep_bouquet"]), None)
            if not bouquet:
                raise ValueError("Zu erhaltendes Bouquet nicht gefunden")
            kept = [(ref, names.get(ref, ref)) for ref in bouquet["refs"][: profile["keep_first"]]]
        pool, blocked = planner.candidates(rows, profile)
        if not use_ai:
            return planner.finish(planner.local_plan(pool, profile), rows, pool, blocked, profile, kept, "local")
        # most relevant first, so that the cap never cuts the main programmes
        ranked = [entry for entry, _ in planner.local_plan(pool, dict(profile, scope="all", themes=[]))[0]["items"]]
        prompt = wish or "Erstelle eine Senderliste passend zu meinem Profil."
        answer = assistant.run(self.store, prompt, ranked, profile, self.api_key(), self.assist_send)
        result = planner.finish(answer.pop("plan"), rows, pool, blocked, profile, kept, "ai")
        return dict(result, ai=answer)

    def sort_habitual(self, refs, raw) -> dict:
        if not isinstance(refs, list) or len(refs) > 5000 or not all(isinstance(r, str) for r in refs):
            raise ValueError("Ungültige Senderliste")
        profile = planner.locate(planner.clean_profile(raw))
        return {"refs": planner.habitual_sort({r["ref"]: r for r in self.rows()}, refs, profile)}

    def existing_bouquets(self) -> list:
        return receiver_bouquets.read(self.enigma_dir, self.database().services)

    def diagnostics(self) -> dict:
        usage = shutil.disk_usage(str(self.store.directory))
        return {"version": __version__, "python": sys.version.split()[0], "machine": platform.machine(),
                "free_mib": usage.free // 1048576, "lamedb_present": (self.enigma_dir / "lamedb").is_file(),
                "recording": self.receiver.recording(), "backups": len(self.applier.list())}
