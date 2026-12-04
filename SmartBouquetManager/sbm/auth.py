"""Password hashing, in-memory sessions and login throttling."""
import hashlib
import hmac
import secrets
import threading
import time
from typing import Optional

ITERATIONS = 200_000
IDLE_TIMEOUT = 30 * 60
MAX_SESSIONS = 20
MIN_PASSWORD = 10


def hash_password(password: str, iterations: int = ITERATIONS) -> dict:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Passwort braucht mindestens {MIN_PASSWORD} Zeichen")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return {"salt": salt.hex(), "hash": digest.hex(), "iterations": iterations}


def verify_password(password: str, record: dict) -> bool:
    try:
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(record["salt"]), record["iterations"])
        return hmac.compare_digest(digest.hex(), record["hash"])
    except (KeyError, ValueError, TypeError):
        return False


class Sessions:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.items = {}
        self.failures = []
        self.lock = threading.Lock()

    def create(self):
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with self.lock:
            while len(self.items) >= MAX_SESSIONS:
                del self.items[min(self.items, key=lambda k: self.items[k][1])]
            self.items[token] = [csrf, self.clock()]
        return token, csrf

    def csrf(self, token: str) -> Optional[str]:
        with self.lock:
            item = self.items.get(token)
            if not item or self.clock() - item[1] > IDLE_TIMEOUT:
                self.items.pop(token, None)
                return None
            item[1] = self.clock()
            return item[0]

    def drop(self, token: str) -> None:
        with self.lock:
            self.items.pop(token, None)

    def attempt(self) -> bool:
        """Allow at most 5 login attempts per minute (counted globally)."""
        with self.lock:
            now = self.clock()
            self.failures = [t for t in self.failures if now - t < 60]
            if len(self.failures) >= 5:
                return False
            self.failures.append(now)
            return True
