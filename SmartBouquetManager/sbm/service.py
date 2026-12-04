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

from . import __version__, assistant, astra, rules
from .apply import Applier, Conflict
from .enigma2 import check_title, parse_lamedb, render_bouquet
from .matching import Matcher
from .receiver import Receiver
from .store import Store

SETTING_TYPES: Dict[str, type] = {"openai_model": str, "openai_daily_limit": int, "openai_max_output_tokens": int,
                 "openai_timeout": int}
LIMITS: Dict[str, tuple] = {"openai_daily_limit": (0, 100), "openai_max_output_tokens": (256, 32000), "openai_timeout": (5, 180)}
OVERRIDE_KEYS = ("countries", "markets", "languages", "tags", "genre", "quality", "public", "hdplus")


class App:
    def __init__(self, enigma_dir: Path, data_dir: Path, receiver: Optional[Receiver] = None):
        self.enigma_dir = Path(enigma_dir)
        self.store = Store(data_dir)
        self.applier = Applier(self.enigma_dir, data_dir)
        self.receiver = receiver or Receiver(None)
        self.lock = threading.RLock()
        self._cache = None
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
        result = {"version": __version__, "channels": len(catalog["channels"]), "rejected": len(catalog["rejected"]),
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

    def import_xlsx(self, data: bytes, commit: bool) -> dict:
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
                      "imported": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            if commit:
                self.store.save("catalog", {"channels": channels, "rejected": rejected[:500],
                                            "source": source, "diff": changes})
        return {"committed": commit, "channels": len(channels), "rejected": rejected[:100],
                "rejected_total": len(rejected), "diff": changes}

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
        return dict(self.store.load("settings"), openai_key_present=configured)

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
        with self.lock:
            self.store.save("settings", dict(self.store.load("settings"), **values))
        return self.settings()

    def api_key(self) -> str:
        return os.environ.get("OPENAI_API_KEY", "") or self.store.secret("openai.key")

    def assist(self, prompt: str, consent: bool) -> dict:
        if consent is not True:
            raise ValueError("Einwilligung zur Übertragung an OpenAI fehlt")
        rows = self.rows()
        definitions = assistant.run(self.store, prompt, rows, self.api_key())
        return {"rules": definitions, "proposal": rules.generate(rows, definitions) if definitions else []}

    def diagnostics(self) -> dict:
        usage = shutil.disk_usage(str(self.store.directory))
        return {"version": __version__, "python": sys.version.split()[0], "machine": platform.machine(),
                "free_mib": usage.free // 1048576, "lamedb_present": (self.enigma_dir / "lamedb").is_file(),
                "recording": self.receiver.recording(), "backups": len(self.applier.list())}
