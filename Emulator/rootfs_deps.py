"""Run inside the OpenATV rootfs: every loaded module must come from Depends."""
import codecs
import hashlib
import ssl
import subprocess
import sys

sys.path.insert(0, "/opt/smartbouquetmanager")
sys.dont_write_bytecode = True
import getpass  # noqa: E402,F401

import sbm.__main__  # noqa: E402,F401
import sbm.assistant  # noqa: E402,F401
import sbm.updates  # noqa: E402,F401
import sbm.web  # noqa: E402,F401

for name in ("utf-8-sig", "idna", "ascii", "cp437"):
    codecs.lookup(name)
ssl.create_default_context()
hashlib.pbkdf2_hmac("sha256", b"x", b"y", 1)


def opkg(*args):
    return subprocess.run(["opkg", *args], capture_output=True, text=True).stdout


def field(package, name):
    for line in opkg("status", package).splitlines():
        if line.startswith(name + ": "):
            return line.split(": ", 1)[1]
    return ""


def names(text):
    return {part.split()[0] for part in text.split(",") if part.strip()}


allowed, queue = set(), list(names(field("smartbouquetmanager", "Depends")))
while queue:
    package = queue.pop()
    if package not in allowed:
        allowed.add(package)
        queue += names(field(package, "Depends"))
missing = {}
for module in list(sys.modules.values()):
    path = getattr(module, "__file__", None)
    if not path or path.startswith("/opt/") or path == __file__:
        continue
    owner = opkg("search", path).split(" - ")[0].strip()
    if owner and owner not in allowed:
        missing.setdefault(owner, []).append(module.__name__)
if missing:
    sys.exit(f"Nicht in Depends: {missing}")
print(f"DEPENDS-OK ({len(allowed)} Pakete im Abhängigkeitsbaum)")
