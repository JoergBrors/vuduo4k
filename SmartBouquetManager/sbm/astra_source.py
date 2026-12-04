"""Opt-in download of the public ASTRA channel list, and the local archive of originals.

The "XLSX Herunterladen" button on astra.de builds its file in the browser from this
JSON endpoint (analysed 2026-12-04, ADR 0010). There is no server side XLSX. The
endpoint is undocumented and may change without notice. Terms of use: private use only.
"""
import http.client
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__
from .astra import MAX_UPLOAD
from .fsutil import atomic_write

URL = "https://astra.de/channel-finder/listing"
TERMS_URL = "https://astra.de/nutzungsbedingungen-1"
USER_AGENT = f"SmartBouquetManager/{__version__} (private use)"
HOSTS = ("astra.de", "www.astra.de")
INTERVALS = {"off": 0, "daily": 86400, "weekly": 7 * 86400, "monthly": 30 * 86400}
KEEP = 10


class DownloadError(ValueError):
    pass


def check_url(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in HOSTS:
        raise DownloadError("Weiterleitung auf ein fremdes Ziel abgelehnt")


class _SameSite(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(request, timeout):
    return urllib.request.build_opener(_SameSite).open(request, timeout=timeout)


def download(opener=_open, attempts: int = 3, sleep=time.sleep, timeout: int = 60) -> tuple:
    """Return (body, provenance). Retries network errors, 429 and 5xx with back-off."""
    request = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    message = ""
    for attempt in range(attempts):
        if attempt:
            sleep(5 * 3 ** (attempt - 1))
        try:
            with opener(request, timeout) as response:
                check_url(response.geturl())
                kind = response.headers.get("Content-Type", "")
                if "json" not in kind.lower():
                    raise DownloadError("ASTRA lieferte kein JSON; die Schnittstelle hat sich vermutlich geändert")
                body = response.read(MAX_UPLOAD + 1)
                if len(body) > MAX_UPLOAD:
                    raise DownloadError("Antwort größer als erlaubt")
                return body, {"url": URL, "final_url": response.geturl(), "content_type": kind,
                              "last_modified": response.headers.get("Last-Modified"),
                              "etag": response.headers.get("ETag"), "user_agent": USER_AGENT,
                              "terms": TERMS_URL}
        except urllib.error.HTTPError as error:
            message = f"HTTP {error.code}"
            if error.code != 429 and error.code < 500:
                break
        except (OSError, http.client.HTTPException) as error:
            message = f"Netzwerkfehler ({type(error).__name__})"
    raise DownloadError("Abruf fehlgeschlagen: " + message)


def archive(directory: Path, body: bytes, sha256: str, now: float, keep: int = KEEP) -> str:
    """Store the unmodified original (mode 600) and drop the oldest ones."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = f"astra-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime(now))}-{sha256[:12]}.json"
    atomic_write(directory / name, body, 0o600)
    for old in sorted(directory.glob("astra-*.json"))[:-keep]:
        old.unlink()
    return name


def next_due(state: dict, interval: str) -> float:
    """Time of the next scheduled attempt; 0 means now. After failures retry sooner, backing off."""
    period = INTERVALS.get(interval, 0)
    if not period:
        return float("inf")
    last = state.get("last_attempt", 0)
    if not last:
        return 0
    failures = state.get("failures", 0)
    return last + (min(period, 3600 * 2 ** min(failures - 1, 10)) if failures else period)
