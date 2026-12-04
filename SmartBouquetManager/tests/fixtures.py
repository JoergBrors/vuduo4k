"""SYNTHETIC test data only. No real ASTRA or receiver data."""
import io
import json
import zipfile
from xml.sax.saxutils import escape

HEADERS = ["Name", "Provider", "Genre", "Sprache", "Orb Pos.", "Verschlüsselungssystem", "Qualität", "Satellit",
           "Transponder", "Pol.", "SR", "Frequenz", "Paket / frei empfangbar", "MPEG-2/MPEG-4"]


def row(name, frequency="11494", pol="h", quality="hd", access="Frei empfangbar", encryption="none",
        provider="Test", genre="Kultur", language="Deutsch", position="19.2°E", rate="22000"):
    return [name, provider, genre, language, position, encryption, quality, "astra test", "1.019", pol, rate,
            frequency, access, "mpeg-4"]


def xlsx(rows, headers=HEADERS) -> bytes:
    def line(number, values):
        cells = "".join(f'<c r="{chr(65 + i)}{number}" t="inlineStr"><is><t>{escape(v)}</t></is></c>'
                        for i, v in enumerate(values))
        return f'<row r="{number}">{cells}</row>'
    body = "".join(line(i, v) for i, v in enumerate([headers] + rows, 1))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/'
                   f'spreadsheetml/2006/main"><sheetData>{body}</sheetData></worksheet>')
    return out.getvalue()


REF_ONE = "1:0:19:1:2:1:C00000:0:0:0:"
REF_TWO = "1:0:19:2:2:1:C00000:0:0:0:"
REF_PAY = "1:0:1F:3:2:1:C00000:0:0:0:"
REF_RADIO = "1:0:2:4:2:1:C00000:0:0:0:"
SERVICES = [("0001", 25, "Test Eins HD", "p:Test"), ("0002", 25, "Test Zwei HD", "p:Test"),
            ("0003", 31, "Test Pay UHD", "p:HD+,C:098c"), ("0004", 2, "Test Radio", "p:Test")]


def lamedb4() -> str:
    services = "".join(f"{sid}:00c00000:0002:0001:{kind}:0\n{name}\n{data}\n" for sid, kind, name, data in SERVICES)
    return ("eDVB services /4/\ntransponders\n00c00000:0002:0001\n\ts 11494000:22000000:0:3:192:2:0\n/\nend\n"
            "services\n" + services + "end\nHave a lot of bugs!\n")


def lamedb5() -> str:
    services = "".join(f's:{sid}:00c00000:0002:0001:{kind}:0:0,"{name}",{data}\n' for sid, kind, name, data in SERVICES)
    return ("eDVB services /5/\n# comment\nt:00c00000:0002:0001,s:11494000:22000000:0:3:192:2:0:1:2:0:2,MIS/PLS:1:0:0\n"
            + services)


BOUQUETS_TV = ('#NAME User - bouquets (TV)\n'
               '#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.favourites.tv" ORDER BY bouquet\n')


def enigma_dir(path, database=None):
    (path / "lamedb").write_text(database or lamedb4(), encoding="utf-8")
    (path / "bouquets.tv").write_text(BOUQUETS_TV, encoding="utf-8")
    (path / "bouquets.radio").write_text("#NAME User - bouquets (Radio)\n", encoding="utf-8")
    (path / "userbouquet.favourites.tv").write_text("#NAME Mine\n", encoding="utf-8")


CHANNEL_ROWS = [row("Test Eins HD"), row("Test Zwei HD"),
                row("Test Pay UHD", quality="uhd", access="Paket", encryption="videoguard", provider="HD+"),
                row("Test Fehlt HD")]


def listing(names=("Test Eins HD", "Test Zwei HD", "Test Fehlt HD"), html="") -> bytes:
    """SYNTHETIC channel list in the layout of the astra.de JSON."""
    items = [{"title": n, "serviceType": "tv", "genre": "Kultur", "language": "Deutsch", "orbitalPosition": "19.20",
              "encryption": ["none"], "qualityName": "hd", "satellite": "astra test", "transponderNumber": "1.019",
              "polarity": "h", "symbolRate": "22000", "frequency": "11494", "payModel": "Frei empfangbar",
              "encoding": "mpeg-4", "countries": ["Deutschland"], "packages": [], "renderedEntity": html} for n in names]
    return json.dumps(items).encode()
