#!/usr/bin/env python3
"""Fail if private receiver data, source data or secrets are tracked by git."""
import fnmatch
import subprocess
import sys

FORBIDDEN = ("lamedb*", "satellites.xml", "bouquets.tv", "bouquets.radio", "userbouquet.*", "*.xlsx", "listing.json",
             "*.key", "*.pem", ".env", "oscam*", "auth.json", "VU-Duo4K-Setup.md", "*.ipk", "rootfs.tar*")


def offending(paths):
    result = []
    for path in paths:
        name = path.rsplit("/", 1)[-1].lower()
        if path.startswith("local-data/") and path != "local-data/README.md":
            result.append(path)
        elif any(fnmatch.fnmatch(name, pattern.lower()) for pattern in FORBIDDEN):
            result.append(path)
    return result


if __name__ == "__main__":
    tracked = subprocess.run(["git", "ls-files", "--cached"], capture_output=True, text=True, check=True).stdout.splitlines()
    bad = offending(tracked)
    if bad:
        sys.exit("Private Dateien im Git-Index: " + ", ".join(bad))
    print(f"Keine privaten Dateien unter {len(tracked)} versionierten Dateien (nur Namensprüfung)")
