"""Optional receiver adapter using a local OpenWebif, if present.

Without it the recording state is unknown and the user reloads manually.
Fixed loopback URLs only; no shell commands. Unverified on real hardware.
"""
import json
import urllib.request
from typing import Optional


class Receiver:
    def __init__(self, base: Optional[str] = "http://127.0.0.1", timeout: float = 3):
        self.base = base
        self.timeout = timeout

    def _get(self, path: str) -> Optional[bytes]:
        if not self.base:
            return None
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(self.base + path, timeout=self.timeout) as response:
                return response.read(262144)
        except (OSError, ValueError):
            return None

    def recording(self) -> Optional[bool]:
        """True/False if known, otherwise None."""
        try:
            value = json.loads(self._get("/api/statusinfo") or b"")["isRecording"]
        except (ValueError, KeyError, TypeError):
            return None
        return {"true": True, "false": False}.get(str(value).lower())

    def reload_bouquets(self) -> bool:
        body = self._get("/web/servicelistreload?mode=2")
        return body is not None and b"<e2state>True</e2state>" in body
