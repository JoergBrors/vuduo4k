import tempfile
import unittest
from pathlib import Path

from sbm import astra, rules
from sbm.enigma2 import parse_lamedb
from sbm.matching import Matcher
from sbm.textutil import contains

from . import fixtures
from .fixtures import row


class Base(unittest.TestCase):
    def setUp(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "lamedb"
            path.write_text(fixtures.lamedb4(), encoding="utf-8")
            self.services = parse_lamedb(path).services
        self.channels = self.load(*fixtures.CHANNEL_ROWS)

    def load(self, *rows):
        return astra.catalog(astra.read_xlsx(fixtures.xlsx(list(rows))))[0]


class MatchingTests(Base):
    def test_statuses(self):
        results = Matcher(self.services).match_all(self.channels)
        self.assertEqual([results[c["id"]]["status"] for c in self.channels],
                         ["matched", "matched", "matched", "unmatched"])
        self.assertIn(fixtures.REF_ONE, results[self.channels[3]["id"]]["suggestions"])

    def test_tolerance(self):
        matcher = Matcher(self.services)
        for kwargs, status in (({"frequency": "11496"}, "matched"), ({"frequency": "11497"}, "unmatched"),
                               ({"pol": "v"}, "unmatched"), ({"rate": "27500"}, "unmatched")):
            channel = self.load(row("Test Eins HD", **kwargs))[0]
            self.assertEqual(matcher.match(channel)["status"], status, kwargs)

    def test_alias_review_and_duplicate_claim(self):
        channel = self.load(row("Eins"))[0]
        self.assertEqual(Matcher(self.services, aliases={"Eins": ["Test Eins HD"]}).match(channel)["reference"],
                         fixtures.REF_ONE)
        self.assertEqual(Matcher(self.services, mappings={channel["id"]: fixtures.REF_TWO}).match(channel)["status"],
                         "reviewed")
        self.assertEqual(Matcher(self.services, mappings={channel["id"]: "gone"}).match(channel)["status"], "unmatched")
        two = self.load(row("Test Eins HD"), row("Test Eins HD", quality="sd"))
        self.assertEqual({r["status"] for r in Matcher(self.services).match_all(two).values()}, {"ambiguous"})

    def test_quality_suffix_is_second_tier(self):
        matcher = Matcher(self.services)
        self.assertEqual(matcher.match(self.load(row("Test Eins"))[0])["reference"], fixtures.REF_ONE)
        for quality in ("sd", "uhd", ""):
            self.assertEqual(matcher.match(self.load(row("Test Eins", quality=quality))[0])["status"], "unmatched")

    def test_plus_is_significant(self):
        self.assertEqual(Matcher(self.services).match(self.load(row("Test Eins+ HD"))[0])["status"], "unmatched")


class RuleTests(Base):
    def rows(self, overrides=None):
        matches = Matcher(self.services).match_all(self.channels)
        return rules.view(self.services, self.channels, matches, overrides or {})

    def names(self, **f):
        return [r["name"] for r in self.rows() if rules.matches_filter(r, f)]

    def test_filters_keep_unknown_unknown(self):
        self.assertEqual(self.names(access="fta"), ["Test Eins HD", "Test Zwei HD"])
        self.assertEqual(self.names(access="encrypted"), ["Test Pay UHD"])
        self.assertEqual(self.names(access="unknown"), ["Test Radio"])
        self.assertEqual(self.names(countries=["Deutschland"]), [])
        self.assertEqual(self.names(hdplus=True), ["Test Pay UHD"])

    def test_override_and_generate(self):
        rows = self.rows({fixtures.REF_TWO: {"countries": ["Österreich"], "public": True}})
        result = rules.generate(rows, [{"name": "Frei", "filter": {"access": "fta"}, "sort": ["public_first"]},
                                       {"name": "AT", "filter": {"countries": ["österreich"]}}])
        self.assertEqual(result[0]["refs"], [fixtures.REF_TWO, fixtures.REF_ONE])
        self.assertEqual(result[1]["refs"], [fixtures.REF_TWO])

    def test_invalid_rules(self):
        for definition in ({"name": "x", "filter": {"shell": "rm"}}, {"name": "x", "sort": ["random"]},
                           {"name": "x", "kind": "data"}, {"name": "x", "filter": {"categories": ["nope"]}}):
            with self.assertRaises(ValueError):
                rules.generate(self.rows(), [definition])

    def test_public_heuristic(self):
        for name, expected in (("ZDF HD", True), ("ORF1 HD", True), ("BR Fernsehen", True), ("one HD", True),
                               ("BRAVO TV", False), ("SRTL", False)):
            self.assertEqual(rules.is_public(name, ""), expected, name)


class RegionalSpellingTests(unittest.TestCase):
    def test_third_programme_spellings_match_on_the_same_transponder(self):
        from sbm.matching import _regional
        for receiver, source in (("WDR HD Köln", "WDR Fernsehen Köln"), ("WDR HD Aachen", "WDR Studio Aachen"),
                                 ("NDR FS HH HD", "NDR Fernsehen Hamburg"), ("MDR S-Anhalt HD", "MDR Fernsehen Sachsen-Anhalt"),
                                 ("BR Süd HD", "BR Fernsehen Süd"), ("SWR BW HD", "SWR Fernsehen Baden-Württemberg"),
                                 ("arte HD", "ARTE Deutsch"), ("Radio Bremen HD", "Radio Bremen Fernsehen")):
            self.assertEqual(_regional(receiver), _regional(source), receiver)
        self.assertNotEqual(_regional("arte HD"), _regional("ARTE Français"))


class TextSearchTests(unittest.TestCase):
    def test_no_hit_across_word_ends(self):
        self.assertFalse(contains("Kabel Eins Doku HD", "uhd"))
        for text, query in (("RTL UHD", "uhd"), ("ProSieben HD", "sieben"), ("Das Erste HD", "daserste"),
                            ("Kabel Eins Doku HD", "doku hd"), ("anything", "")):
            self.assertTrue(contains(text, query), (text, query))

