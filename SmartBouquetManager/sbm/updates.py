"""Read-only release check and checksum verification. Never installs."""
import json
import urllib.error
import urllib.request

from . import __version__

LATEST = "https://api.github.com/repos/JoergBrors/vuduo4k/releases/latest"


def version_tuple(text: str):
    return tuple(int(p) for p in text.lstrip("v").split(".")[:3])


def check(fetch=None) -> dict:
    def default():
        request = urllib.request.Request(LATEST, headers={"User-Agent": "smartbouquetmanager",
                                                          "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read(1024 * 1024))
    result = {"current": __version__, "latest": None, "available": False, "message": ""}
    try:
        latest = (fetch or default)()["tag_name"]
        result.update(latest=latest, available=version_tuple(latest) > version_tuple(__version__))
    except urllib.error.HTTPError as error:
        result["message"] = "Noch kein Release veröffentlicht" if error.code == 404 else f"HTTP {error.code}"
    except (OSError, ValueError, KeyError, TypeError):
        result["message"] = "Prüfung nicht möglich"
    return result
