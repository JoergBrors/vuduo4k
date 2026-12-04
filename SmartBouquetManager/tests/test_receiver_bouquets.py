"""Reading existing receiver bouquets (synthetic files)."""
import tempfile
import unittest
from pathlib import Path

from sbm import receiver_bouquets
from sbm.enigma2 import parse_lamedb

from . import fixtures


class ReadTests(unittest.TestCase):
    def test_reads_without_changing_anything(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixtures.enigma_dir(root)
            services = parse_lamedb(root / "lamedb").services
            ref = next(iter(services))
            content = ("#NAME Mine\n#SERVICE " + ref + "\n#DESCRIPTION x\n#SERVICE 1:64:0:0:0:0:0:0:0:0::Marker\n"
                       "#SERVICE 4097:0:1:0:0:0:0:0:0:0:http%3a//example.invalid/x:Stream\n")
            (root / "userbouquet.favourites.tv").write_text(content)
            (root / "bouquets.radio").write_text('#SERVICE 1:7:2:0:0:0:0:0:0:0:FROM BOUQUET "../evil.radio"\n')
            result = receiver_bouquets.read(root, services)
            self.assertEqual([(b["name"], b["refs"], b["skipped"], b["managed"]) for b in result],
                             [("Mine", [ref], 2, False)])
            self.assertEqual((root / "userbouquet.favourites.tv").read_text(), content)
