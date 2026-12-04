"""Live contract with astra.de: ONE request. Only with SBM_LIVE_ASTRA=1 (`make astra-live-test`)."""
import os
import unittest

from sbm import astra, astra_source


@unittest.skipUnless(os.environ.get("SBM_LIVE_ASTRA") == "1", "live test not requested")
class LiveContractTests(unittest.TestCase):
    def test_listing(self):
        body, provenance = astra_source.download(attempts=1)
        channels, rejected = astra.catalog_json(body)
        self.assertGreater(len(channels), 300)
        self.assertTrue(any(c["quality"] == "UHD" for c in channels))
        self.assertTrue(any(c["countries"] for c in channels))
        print(f"\n{len(channels)} Sender auf 19,2°, {len(rejected)} abgelehnt, "
              f"{sum(c['quality'] == 'UHD' for c in channels)} UHD, {provenance['content_type']}")
