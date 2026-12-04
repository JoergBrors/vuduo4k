import tempfile
import unittest
from pathlib import Path

from app import read_services, render_bouquet
from sbm.enigma2 import parse_lamedb

from . import fixtures


class LamedbTests(unittest.TestCase):
    def parse(self, text):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "lamedb"
            path.write_text(text, encoding="utf-8")
            return parse_lamedb(path)

    def test_v4_and_v5_agree(self):
        four, five = self.parse(fixtures.lamedb4()), self.parse(fixtures.lamedb5())
        self.assertEqual((four.version, five.version), (4, 5))
        self.assertEqual(four.services, five.services)
        self.assertEqual(set(four.services), {fixtures.REF_ONE, fixtures.REF_TWO, fixtures.REF_PAY, fixtures.REF_RADIO})
        pay = four.services[fixtures.REF_PAY]
        self.assertEqual((pay.frequency, pay.rate, pay.polarization, pay.caids), (11494, 22000, "H", ["098C"]))
        self.assertEqual(four.services[fixtures.REF_RADIO].kind, "radio")

    def test_foreign_position_and_unknown_type(self):
        text = fixtures.lamedb4().replace(":192:2:0", ":130:2:0")
        self.assertEqual(self.parse(text).skipped["position"], 4)
        self.assertEqual(self.parse(fixtures.lamedb4().replace(":25:0\n", ":12:0\n")).skipped["type"], 2)

    def test_west_position(self):
        text = fixtures.lamedb4().replace(":192:2:0", ":-300:2:0")
        self.assertEqual(self.parse(text).transponders[(0xC00000, 2, 1)].position, -300)

    def test_rejects_other_version_and_truncation(self):
        for text in ("eDVB services /3/\n", "eDVB services /4/\nservices\n0001:00c00000:0002:0001:25:0\n"):
            with self.assertRaises(ValueError):
                self.parse(text)

    def test_compat_reader_is_tv_only(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "lamedb"
            path.write_text(fixtures.lamedb4())
            self.assertEqual(len(read_services(path)), 3)

    def test_export(self):
        ref = fixtures.REF_ONE
        self.assertEqual(render_bouquet("Test", [ref, ref], {ref: "x"}), "#NAME Test\n#SERVICE " + ref + "\n")
        for name, refs in (("Test", ["unknown"]), ("Bad\nname", [ref]), ("Test", [])):
            with self.assertRaises(ValueError):
                render_bouquet(name, refs, {ref: "x"})
