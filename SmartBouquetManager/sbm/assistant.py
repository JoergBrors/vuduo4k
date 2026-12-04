"""Optional OpenAI assistant: natural language -> validated bouquet rules.

Only the user's instruction and the genre/language/provider vocabulary are
sent. The model never sees service references and cannot create them.
"""
import json
import time
import urllib.error
import urllib.request
from typing import Callable, List

from . import rules

ENDPOINT = "https://api.openai.com/v1/responses"
MODELS = "https://api.openai.com/v1/models"
# Obviously unsuited for text with a JSON schema. Not a guarantee that the rest is suited.
NOT_TEXT = ("embedding", "whisper", "tts", "dall-e", "moderation", "image", "audio", "realtime", "transcribe", "sora")
MAX_PROMPT = 2000


def _nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


def _object(properties: dict) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def schema() -> dict:
    strings = {"type": "array", "items": {"type": "string"}}
    categories = {"type": "array", "items": {"type": "string", "enum": sorted(rules.CATEGORIES)}}
    f = {key: _nullable(categories if "categories" in key else strings)
         for key in rules.LIST_FILTERS + ("exclude_names",)}
    f.update(access=_nullable({"type": "string", "enum": list(rules.ACCESS)}),
             public=_nullable({"type": "boolean"}), hdplus=_nullable({"type": "boolean"}),
             text=_nullable({"type": "string"}))
    bouquet = _object({
        "name": {"type": "string"}, "kind": {"type": "string", "enum": ["tv", "radio"]},
        "filter": _object(f),
        "sort": {"type": "array", "items": {"type": "string", "enum": list(rules.SORT_KEYS)}},
    })
    return _object({"bouquets": {"type": "array", "items": bouquet}})


INSTRUCTIONS = (
    "Translate the German user request into bouquet selection rules for a satellite receiver. "
    "Use null for criteria the user did not ask for. For genres, languages and providers use only "
    "values from the given vocabulary. countries/markets use German country names. "
    "qualities are SD, HD, UHD. Only exclude shopping if requested."
)


def build_request(prompt: str, rows: List[dict], model: str, max_output_tokens: int) -> dict:
    vocabulary = {
        key: sorted({v for r in rows for v in (r[key] if isinstance(r[key], list) else [r[key]]) if v})[:150]
        for key in ("genre", "languages", "provider", "countries")
    }
    return {
        "model": model, "store": False, "max_output_tokens": max_output_tokens,
        "instructions": INSTRUCTIONS,
        "input": json.dumps({"request": prompt, "vocabulary": vocabulary}, ensure_ascii=False),
        "text": {"format": {"type": "json_schema", "name": "bouquet_rules", "strict": True, "schema": schema()}},
    }


def parse_response(body: dict) -> List[dict]:
    if body.get("status") == "incomplete":
        raise ValueError("Antwort unvollständig (Token-Limit oder Filter)")
    for item in body.get("output", []):
        if item.get("type") != "message":
            continue
        for content in item.get("content", []):
            if content.get("type") == "refusal":
                raise ValueError("Die Anfrage wurde vom Modell abgelehnt")
            if content.get("type") == "output_text":
                try:
                    bouquets = json.loads(content["text"])["bouquets"]
                    return [{"name": b["name"], "kind": b["kind"], "sort": b["sort"],
                             "filter": rules.clean_filter(b["filter"])} for b in bouquets]
                except (KeyError, TypeError):
                    raise ValueError("Antwort entspricht nicht dem Schema") from None
    raise ValueError("Keine verwertbare Antwort")


def transport(request: dict, key: str, timeout: float) -> dict:
    http = urllib.request.Request(
        ENDPOINT, data=json.dumps(request).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(http, timeout=timeout) as response:
            return json.loads(response.read(1024 * 1024))
    except urllib.error.HTTPError as error:  # never echo headers or bodies
        raise ValueError(f"OpenAI-Fehler HTTP {error.code}") from None
    except (OSError, ValueError):
        raise ValueError("OpenAI nicht erreichbar oder Zeitlimit überschritten") from None


def fetch_models(key: str) -> dict:
    http = urllib.request.Request(MODELS, headers={"Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(http, timeout=20) as response:
            return json.loads(response.read(2 * 1024 * 1024))
    except urllib.error.HTTPError as error:
        raise ValueError(f"OpenAI-Fehler HTTP {error.code}") from None
    except (OSError, ValueError):
        raise ValueError("OpenAI nicht erreichbar oder Zeitlimit überschritten") from None


def list_models(key: str, fetch: Callable = fetch_models) -> List[str]:
    """Model ids available to this key, as reported by OpenAI."""
    if not key:
        raise ValueError("Zuerst einen API-Schlüssel speichern")
    try:
        ids = [str(m["id"]) for m in fetch(key)["data"]]
    except (KeyError, TypeError):
        raise ValueError("Unerwartete Antwort von OpenAI") from None
    return sorted(i for i in ids if len(i) <= 100 and not any(word in i for word in NOT_TEXT))


def run(store, prompt: str, rows: List[dict], key: str, send: Callable = transport) -> List[dict]:
    settings = store.load("settings")
    model = settings.get("openai_model", "")
    if not key or not model:
        raise ValueError("Assistent nicht konfiguriert (API-Schlüssel und Modell)")
    if not isinstance(prompt, str) or not 0 < len(prompt.strip()) <= MAX_PROMPT:
        raise ValueError("Anweisung fehlt oder ist zu lang")
    usage = store.load("usage")
    today = time.strftime("%Y-%m-%d")
    count = usage.get(today, 0)
    if count >= settings.get("openai_daily_limit", 10):
        raise ValueError("Tageslimit des Assistenten erreicht")
    store.save("usage", {today: count + 1})  # counted even if the call fails
    request = build_request(prompt, rows, model, settings.get("openai_max_output_tokens", 4000))
    return parse_response(send(request, key, settings.get("openai_timeout", 60)))
