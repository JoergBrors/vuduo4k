"""HTTP API v1 and static UI."""
import hmac
import json
import secrets
import socket
import ssl
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import __version__, astra, auth, rules, updates
from .apply import Conflict

STATIC = Path(__file__).with_name("static")
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}
LOOPBACK = ("127.0.0.1", "localhost", "::1")
MAX_JSON = 2 * 1024 * 1024
COOKIE = "sbm_session"
CSP = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"


class HttpError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _int(query, key, default, upper):
    try:
        return max(0, min(upper, int(query.get(key, [default])[0])))
    except ValueError:
        raise HttpError(400, "invalid", "Ungültiger Zahlenwert") from None


def services_page(app, query) -> dict:
    f = {}
    for key in rules.LIST_FILTERS + ("exclude_names",):
        if query.get(key):
            f[key] = query[key]
    for key in ("kind", "access", "text"):
        if query.get(key):
            f[key] = query[key][0]
    for key in ("public", "hdplus"):
        if query.get(key):
            f[key] = query[key][0] == "true"
    f = rules.clean_filter(f)
    all_rows = app.rows()
    rows = [r for r in all_rows if rules.matches_filter(r, f)]
    sort = [s for s in query.get("sort", []) if s]
    if sort:
        rows = rules.sort_rows(rows, sort)
    offset, limit = _int(query, "offset", 0, 100000), _int(query, "limit", 100, 5000)
    options = {key: sorted({v for r in all_rows for v in (r[key] if isinstance(r[key], list) else [r[key]]) if v})
               for key in ("genre", "provider", "languages", "countries")}
    return {"total": len(rows), "items": rows[offset:offset + limit], "options": options,
            "duplicates": rules.duplicates(all_rows)}


def channels_page(app, query) -> dict:
    catalog = app.store.load("catalog")
    try:
        matches = app.matches()
        services = app.database().services
    except (OSError, ValueError):
        matches, services = {}, {}
    text = query.get("text", [""])[0].casefold()
    status = query.get("status", [""])[0]
    items = []
    for channel in catalog["channels"]:
        match = matches.get(channel["id"], {"status": "unmatched", "candidates": [], "suggestions": [], "reference": None})
        if text in channel["name"].casefold() and (not status or match["status"] == status):
            items.append(dict(channel, match=match))
    items.sort(key=lambda c: c["name"].casefold())
    offset, limit = _int(query, "offset", 0, 100000), _int(query, "limit", 100, 500)
    page = items[offset:offset + limit]
    refs = {r for c in page for r in c["match"]["candidates"] + c["match"]["suggestions"]}
    return {"total": len(items), "items": page, "names": {r: services[r].name for r in refs if r in services},
            "source": catalog["source"], "diff": catalog["diff"]}


GET_ROUTES = {
    "/api/v1/status": lambda app, q: app.status(),
    "/api/v1/services": services_page,
    "/api/v1/channels": channels_page,
    "/api/v1/bouquets": lambda app, q: app.store.load("bouquets"),
    "/api/v1/backups": lambda app, q: {"items": app.applier.list()},
    "/api/v1/settings": lambda app, q: app.settings(),
    "/api/v1/diagnostics": lambda app, q: app.diagnostics(),
}


def _post_bouquet_export(app, body):
    name, text = app.export(body.get("id"))
    return {"filename": name, "content": text}


POST_ROUTES = {
    "/api/v1/mappings": lambda app, b: app.set_mapping(b.get("channel_id"), b.get("ref")) or {},
    "/api/v1/overrides": lambda app, b: app.set_override(b.get("ref"), b.get("values")) or {},
    "/api/v1/bouquets": lambda app, b: app.save_bouquets(b.get("revision"), b.get("items")),
    "/api/v1/bouquets/generate": lambda app, b: {"items": app.generate(b.get("rules"))},
    "/api/v1/export": _post_bouquet_export,
    "/api/v1/plans": lambda app, b: app.plan(),
    "/api/v1/apply": lambda app, b: app.apply(b.get("plan_id"), b.get("approved"), b.get("no_recording")),
    "/api/v1/restore": lambda app, b: app.restore(b.get("backup_id"), b.get("approved"), b.get("no_recording"), b.get("force")),
    "/api/v1/assistant": lambda app, b: app.assist(b.get("prompt"), b.get("consent")),
    "/api/v1/settings": lambda app, b: app.save_settings(b),
    "/api/v1/update-check": lambda app, b: updates.check(),
}


def make_handler(app, hosts, password_record, secure):
    sessions = auth.Sessions()
    open_csrf = secrets.token_urlsafe(32)  # used only without a password (loopback)
    allowed_hosts = {h.lower() for h in hosts}

    class Handler(BaseHTTPRequestHandler):
        server_version = "SmartBouquetManager"
        sys_version = ""
        timeout = 20

        def log_message(self, fmt, *args):
            pass  # request lines may contain search terms

        def reply(self, status, body, mime="application/json", headers=()):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8", "replace")
            self.send_response(status)
            for name, value in (("Content-Type", mime + "; charset=utf-8"), ("Content-Length", str(len(body))),
                                ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                                ("Content-Security-Policy", CSP), ("Referrer-Policy", "no-referrer")) + tuple(headers):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def check_host(self):
            host = self.headers.get("Host", "")
            name = urlsplit("//" + host).hostname or ""
            if name.lower() not in allowed_hosts:
                raise HttpError(421, "host", "Unbekannter Host-Header")
            return host

        def session(self):
            """Return the CSRF token of an authenticated request, else None."""
            if not password_record:
                return open_csrf
            for part in self.headers.get("Cookie", "").split(";"):
                name, _, value = part.strip().partition("=")
                if name == COOKIE:
                    return sessions.csrf(value)
            return None

        def token(self):
            for part in self.headers.get("Cookie", "").split(";"):
                name, _, value = part.strip().partition("=")
                if name == COOKIE:
                    return value
            return ""

        def body(self, limit):
            try:
                size = int(self.headers.get("Content-Length", ""))
            except ValueError:
                raise HttpError(411, "length", "Content-Length fehlt") from None
            if not 0 <= size <= limit:
                self.close_connection = True
                raise HttpError(413, "too_large", "Anfrage zu groß")
            data = self.rfile.read(size)
            if len(data) != size:
                raise HttpError(400, "invalid", "Unvollständige Anfrage")
            return data

        def json_body(self, limit=MAX_JSON):
            if self.headers.get_content_type() != "application/json":
                raise HttpError(415, "type", "application/json erforderlich")
            try:
                value = json.loads(self.body(limit) or b"{}")
            except (ValueError, RecursionError):
                raise HttpError(400, "invalid", "Ungültiges JSON") from None
            if not isinstance(value, dict):
                raise HttpError(400, "invalid", "JSON-Objekt erforderlich")
            return value

        def dispatch(self, action):
            try:
                self.check_host()
                action()
            except HttpError as error:
                self.fail(error.status, error.code, error.message)
            except Conflict as error:
                self.fail(409, "conflict", str(error))
            except ValueError as error:
                self.fail(400, "invalid", str(error))
            except (TypeError, AttributeError, KeyError):
                self.fail(400, "invalid", "Ungültige Anfrage")
            except (socket.timeout, ConnectionError):
                self.close_connection = True
            except OSError:
                self.fail(503, "unavailable", "Datei oder Dienst nicht verfügbar")

        def fail(self, status, code, message):
            request_id = secrets.token_hex(4)
            print(f"error request_id={request_id} status={status} code={code}", file=sys.stderr)
            self.close_connection = True
            self.reply(status, {"code": code, "message": message, "request_id": request_id})

        def do_GET(self):
            self.dispatch(self.get)

        def do_POST(self):
            self.dispatch(self.post)

        def get(self):
            url = urlsplit(self.path)
            if url.path in ASSETS:
                filename, mime = ASSETS[url.path]
                return self.reply(200, (STATIC / filename).read_bytes(), mime)
            if url.path == "/api/v1/health":
                return self.reply(200, {"status": "ok", "version": __version__})
            csrf = self.session()
            if url.path == "/api/v1/session":
                return self.reply(200, {"authenticated": bool(csrf), "csrf": csrf, "password": bool(password_record)})
            if not csrf:
                raise HttpError(401, "auth", "Anmeldung erforderlich")
            route = GET_ROUTES.get(url.path)
            if not route:
                raise HttpError(404, "not_found", "Nicht gefunden")
            self.reply(200, route(app, parse_qs(url.query, max_num_fields=100)))

        def post(self):
            url = urlsplit(self.path)
            origin = self.headers.get("Origin")
            if origin and origin != f"{'https' if secure else 'http'}://{self.headers.get('Host')}":
                raise HttpError(403, "origin", "Fremde Herkunft")
            if url.path == "/api/v1/login" and password_record:
                body = self.json_body(4096)
                if not sessions.attempt():
                    raise HttpError(429, "rate", "Zu viele Versuche; eine Minute warten")
                password = body.get("password")
                if not isinstance(password, str) or len(password) > 256 or not auth.verify_password(password, password_record):
                    raise HttpError(401, "auth", "Anmeldung fehlgeschlagen")
                token, csrf = sessions.create()
                cookie = f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/" + ("; Secure" if secure else "")
                return self.reply(200, {"csrf": csrf}, headers=(("Set-Cookie", cookie),))
            csrf = self.session()
            if not csrf:
                raise HttpError(401, "auth", "Anmeldung erforderlich")
            if not hmac.compare_digest(self.headers.get("X-CSRF-Token", "").encode(), csrf.encode()):
                raise HttpError(403, "csrf", "CSRF-Token ungültig")
            if url.path == "/api/v1/logout":
                sessions.drop(self.token())
                return self.reply(200, {})
            if url.path == "/api/v1/imports/xlsx":
                commit = parse_qs(url.query).get("commit") == ["1"]
                return self.reply(200, app.import_xlsx(self.body(astra.MAX_UPLOAD), commit))
            if url.path == "/api/v1/imports/detail":
                return self.reply(200, app.import_detail(self.body(MAX_JSON).decode("utf-8", "replace")))
            route = POST_ROUTES.get(url.path)
            if not route:
                raise HttpError(404, "not_found", "Nicht gefunden")
            self.reply(200, route(app, self.json_body()))

    return Handler


class Server(ThreadingHTTPServer):
    """Threaded server with a hard cap on concurrent requests."""
    daemon_threads = True

    def __init__(self, address, handler, context=None, workers=8):
        self.slots = threading.BoundedSemaphore(workers)
        self.context = context
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self.slots.acquire(timeout=5):
            return self.shutdown_request(request)
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            if self.context:  # handshake in the worker, never in the accept loop
                request.settimeout(20)
                try:
                    request = self.context.wrap_socket(request, server_side=True)
                except (OSError, ssl.SSLError):
                    return self.shutdown_request(request)
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


def create_server(app, bind="127.0.0.1", port=8090, hosts=(), certfile=None, keyfile=None, allow_plaintext=False):
    record = app.store.load("auth")
    context = None
    if certfile:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(certfile, keyfile)
    if bind not in LOOPBACK:
        if not record:
            raise ValueError("Netzwerkzugriff erfordert ein Passwort (set-password)")
        if not context and not allow_plaintext:
            raise ValueError("Netzwerkzugriff erfordert TLS (--certfile) oder ausdrücklich --allow-plaintext-lan")
        if not hosts:
            raise ValueError("Netzwerkzugriff erfordert --host-name (Name oder IP im Browser)")
    handler = make_handler(app, set(LOOPBACK) | set(hosts), record or None, bool(context))
    return Server((bind, port), handler, context)
