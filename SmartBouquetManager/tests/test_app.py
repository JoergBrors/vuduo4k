import tempfile
import unittest
from pathlib import Path
from app import read_services, render_bouquet

class BouquetTests(unittest.TestCase):
    def test_parser(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"lamedb"
            p.write_text("eDVB services /4/\ntransponders\nend\nservices\n0001:00c00000:0002:0003:25:0\nTest HD\np:Test\nend\n")
            self.assertEqual(read_services(p), {"1:0:19:1:2:3:C00000:0:0:0:":"Test HD"})
    def test_export(self):
        ref = "1:0:19:1:2:3:C00000:0:0:0:"
        self.assertEqual(render_bouquet("Test",[ref,ref],{ref:"Test HD"}),"#NAME Test\n#SERVICE "+ref+"\n")
        with self.assertRaises(ValueError):
            render_bouquet("Test",["unknown"],{})
        with self.assertRaises(ValueError):
            render_bouquet("Bad\nname",[ref],{ref:"Test"})
