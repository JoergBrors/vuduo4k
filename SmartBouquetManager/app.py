"""Read-only bouquet preview for Enigma2 lamedb v4."""
import argparse
import html
import json
import re
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

def read_services(path):
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if not lines or lines[0].strip() != "eDVB services /4/":
        raise ValueError("Nur lamedb Version 4 wird unterstützt")
    start = lines.index("services") + 1
    end = lines.index("end", start)
    if (end-start) % 3:
        raise ValueError("Ungültige Service-Datensätze")
    result = {}
    for i in range(start, end, 3):
        fields = lines[i].split(":")
        if len(fields) < 6 or not all(re.fullmatch(r"[0-9a-fA-F]+", x) for x in fields[:5]):
            raise ValueError("Ungültige Service-ID")
        sid, ns, tsid, onid = (int(x, 16) for x in fields[:4])
        kind = int(fields[4], 10)
        if ns >> 16 != 192 or kind not in (1, 17, 22, 25, 27, 31):
            continue
        ref = f"1:0:{kind:X}:{sid:X}:{tsid:X}:{onid:X}:{ns:X}:0:0:0:"
        result[ref] = lines[i+1]
    return result

def render_bouquet(name, refs, services):
    if not name.strip() or len(name) > 100 or any(ord(c)<32 for c in name):
        raise ValueError("Ungültiger Bouquetname")
    if not refs or any(ref not in services for ref in refs):
        raise ValueError("Keine oder unbekannte Senderreferenzen")
    return "#NAME " + name + "\n" + "".join("#SERVICE "+ref+"\n" for ref in dict.fromkeys(refs))

def handler(directory):
    class Handler(BaseHTTPRequestHandler):
        def send(self, status, body, mime="text/plain; charset=utf-8", download=False):
            body = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if download:
                self.send_header("Content-Disposition", 'attachment; filename="userbouquet.smartbouquet.tv"')
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            try:
                if urlsplit(self.path).path != "/":
                    return self.send(404, "Nicht gefunden")
                services = read_services(directory / "lamedb")
                rows = "".join('<label><input type="checkbox" name="ref" value="'+html.escape(ref, quote=True)+'"> '+html.escape(name)+'</label>' for ref,name in sorted(services.items(), key=lambda x:x[1].casefold()))
                self.send(200, '<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Smart Bouquet Manager</title><style>body{font:16px system-ui;max-width:800px;margin:2rem auto;padding:1rem}label{display:block;padding:.4rem}input,button{font:inherit}</style><h1>Smart Bouquet Manager</h1><p>Astra 19,2° Ost · lokale Sender · Exportvorschau</p><p>HD/FTA noch nicht verifiziert.</p><input placeholder="Sender suchen" oninput="for(const l of document.querySelectorAll(\'label\'))l.hidden=!l.textContent.toLowerCase().includes(this.value.toLowerCase())"><form action="/export" method="post"><p><input name="name" required maxlength="100" value="Meine Favoriten"><button>Auswahl herunterladen</button></p>'+rows+'</form></html>', "text/html; charset=utf-8")
            except (OSError, ValueError):
                self.send(500, "Senderdatenbank fehlt oder wird nicht unterstützt")
        def do_POST(self):
            try:
                if self.path != "/export":
                    return self.send(404, "Nicht gefunden")
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 262144:
                    return self.send(400, "Ungültige Anfrage")
                data = parse_qs(self.rfile.read(size).decode("utf-8"), max_num_fields=10000)
                self.send(200, render_bouquet(data.get("name", [""])[0], data.get("ref", []), read_services(directory/"lamedb")), download=True)
            except (OSError, ValueError):
                self.send(400, "Export nicht möglich")
    return Handler

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, default=Path("/etc/enigma2"))
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args()
    HTTPServer(("127.0.0.1", args.port), handler(args.directory)).serve_forever()
