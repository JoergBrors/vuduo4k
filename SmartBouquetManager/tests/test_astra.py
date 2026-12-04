import io
import json
import unittest
import zipfile

from sbm import astra

from . import fixtures
from .fixtures import row, xlsx


def load(*rows):
    return astra.catalog(astra.read_xlsx(xlsx(list(rows))))


class ImportTests(unittest.TestCase):
    def test_fields_and_german_thousands(self):
        channels, rejected = load(row("A", frequency="11.347", rate="22.000"))
        self.assertEqual(rejected, [])
        c = channels[0]
        self.assertEqual((c["frequency"], c["rate"], c["fta"], c["quality"], c["kind"]), (11347, 22000, True, "HD", "tv"))

    def test_unknown_and_conflicting_access_is_never_fta(self):
        channels, _ = load(row("empty", encryption=""), row("conflict", encryption="videoguard"),
                           row("blank", access="", encryption=""), row("pay", access="Paket", encryption="videoguard"))
        self.assertEqual([c["fta"] for c in channels], [None, None, None, False])
        self.assertTrue(channels[1]["conflict"])

    def test_real_export_layout(self):
        """Synthetic values in the layout observed in the real export on 2026-12-04."""
        channels, rejected = load(row("A", position="19.20", provider="tv"),
                                  row("R", position="19.20", provider="radio", quality=""),
                                  row("H", position="19.20", provider="hbb tv"), row("UK", position="28.20", provider="tv"))
        self.assertEqual([(c["name"], c["kind"], c["provider"]) for c in channels], [("A", "tv", ""), ("R", "radio", "")])
        self.assertEqual(len(rejected), 2)
        for value, expected in (("19.2°E", True), ("19,2 Ost", True), ("19.20", True), ("19.2°W", False), ("1920", False)):
            self.assertEqual(astra.is_astra_192(value), expected, value)

    def test_json_list(self):
        item = {"title": "A", "serviceType": "tv", "orbitalPosition": "19.20", "frequency": "11494", "symbolRate": "22000",
                "polarity": "h", "qualityName": "hd", "payModel": "Paket", "encryption": ["videoguard"],
                "countries": ["Österreich", "Deutschland"], "packages": ["hd+"]}
        channels, rejected = astra.catalog_json(json.dumps([item, dict(item, orbitalPosition="5.00")]).encode())
        self.assertEqual((len(channels), len(rejected)), (1, 1))
        c = channels[0]
        self.assertEqual((c["countries"], c["packages"], c["fta"]), (["Österreich", "Deutschland"], ["hd+"], False))
        for bad in (b"[", b"[]", b"[1]", b'{"a": {}}'):
            with self.assertRaises(ValueError):
                astra.catalog_json(bad)

    def test_repeated_listing_is_combined(self):
        channels, _ = load(row("A", access="Paket", encryption="videoguard"), row("A", access="Paket", encryption="irdeto"))
        self.assertEqual((len(channels), channels[0]["encryption"]), (1, ["videoguard", "irdeto"]))
        channels, _ = load(row("A"), row("A", access="Paket", encryption="irdeto"))
        self.assertEqual((channels[0]["fta"], channels[0]["conflict"]), (None, True))

    def test_rejections_are_reported(self):
        channels, rejected = load(row("ok"), row("other", position="13.0°E"), row("bad", frequency="x"))
        self.assertEqual(len(channels), 1)
        self.assertEqual([r["row"] for r in rejected], [3, 4])

    def test_header_may_follow_a_title_row(self):
        data = xlsx([fixtures.HEADERS, row("A")], headers=["Senderliste"])
        self.assertEqual(len(astra.catalog(astra.read_xlsx(data))[0]), 1)

    def test_hostile_files(self):
        def archive(name, content):
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr(name, content)
            return out.getvalue()
        sheet = "xl/worksheets/sheet1.xml"
        for data in (b"not a zip", archive(sheet, '<!DOCTYPE x [<!ENTITY a "b">]><x/>'),
                     archive(sheet, '<!DOCTYPE x><x/>'.encode("utf-16")), archive(sheet, "<broken"),
                     archive(sheet, b" " * (astra.MAX_UNPACKED + 1))):
            with self.assertRaises(ValueError):
                list(astra.read_xlsx(data))
        with self.assertRaises(ValueError):
            astra.catalog(astra.read_xlsx(xlsx([["x"]], headers=["Foo"])))

    def test_diff(self):
        old, _ = load(row("A"), row("B"))
        new, _ = load(row("A", frequency="11552"), row("C"))
        result = astra.diff(old, new)
        self.assertEqual((result["added"], result["removed"]), (["C"], ["B"]))
        self.assertEqual(result["changed"], [{"name": "A", "fields": ["frequency"]}])

    def test_detail_page(self):
        page = ("<html><h1>Test Eins HD</h1><div>Herkunftsländer</div><div>Deutschland</div><div>Zielmärkte</div>"
                "<span>Deutschland</span><span>Österreich</span><div>Frequenz (MHz)</div><div>11494</div>"
                "<div>Polarisation</div><div>H</div><script>x</script></html>")
        channels, _ = load(row("Test Eins HD"))
        self.assertEqual(astra.apply_detail(channels, astra.parse_detail(page)), 1)
        self.assertEqual(channels[0]["countries"], ["Deutschland"])
        self.assertEqual(channels[0]["markets"], ["Deutschland", "Österreich"])
        with self.assertRaises(ValueError):
            astra.parse_detail("<html><h1>Nope</h1></html>")
