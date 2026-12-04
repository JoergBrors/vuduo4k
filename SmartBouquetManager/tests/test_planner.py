"""Planner acceptance tests with a SYNTHETIC channel list and a faked model."""
import json
import tempfile
import unittest
from pathlib import Path

from sbm import assistant, planner, rules
from sbm import knowledge as k
from sbm.store import Store

PUBLIC = ("Das Erste HD", "ZDF HD", "BR Fernsehen Süd HD", "BR Fernsehen Nord HD", "WDR HD Köln",
          "WDR HD Düsseldorf", "NDR FS HH HD", "MDR Sachsen HD", "hr-fernsehen HD", "SWR BW HD", "SR Fernsehen HD",
          "rbb Berlin HD", "Radio Bremen HD", "3sat HD", "arte HD", "phoenix HD", "KiKA HD", "ONE HD", "zdf_neo HD",
          "ORF1 HD", "ORF2 W HD", "ORF III HD", "SRF 1 HD", "SRF zwei HD", "tagesschau24 HD")
PRIVATE = ("RTL HD", "SAT.1 HD", "ProSieben HD", "VOX HD", "RTLZWEI HD", "kabel eins HD")
SD = ("RTL", "SAT.1", "ProSieben", "Das Erste", "WELT", "ServusTV Deutschland", "ServusTV Austria")
GENRES = {"tagesschau24 HD": "Nachrichten", "WELT": "News", "KiKA HD": "Kinder"}


def row(number, name, quality, fta, public):
    return {"ref": f"REF{number}", "name": name, "kind": "tv", "quality": quality, "fta": fta, "hdplus": None,
            "public": public, "genre": GENRES.get(name, "")}


ROWS = [row(n, name, "HD", True, True) for n, name in enumerate(PUBLIC)]
ROWS += [row(100 + n, name, "HD", False, False) for n, name in enumerate(PRIVATE)]
ROWS += [row(200 + n, name, "SD", True, name == "Das Erste") for n, name in enumerate(SD)]


def plan(wish="", **values):
    profile = planner.clean_profile(dict(values, wish=wish))
    if wish:
        profile = planner.from_text(wish, profile)
    pool, blocked = planner.candidates(ROWS, profile)
    return planner.finish(planner.local_plan(pool, profile), ROWS, pool, blocked, profile, [], "local")


def names(result, bouquet=0):
    return [i["name"] for i in result["bouquets"][bouquet]["items"]]


class RequestExamples(unittest.TestCase):
    def test_bavaria_2000(self):
        result = plan("Ich komme aus Bayern und bin mit dem Fernsehprogramm um 2000 aufgewachsen.")
        self.assertEqual((result["profile"]["state"], result["profile"]["era"]), ("BY", "2000"))
        self.assertEqual(names(result)[:6], ["Das Erste HD", "ZDF HD", "BR Fernsehen Süd HD", "RTL", "SAT.1", "ProSieben"])

    def test_duesseldorf_1980_public(self):
        result = plan("Ich wohne in Düsseldorf und möchte meine öffentlich-rechtlichen Sender "
                      "wie in den 1980er-Jahren sortiert haben.")
        self.assertEqual(names(result)[:3], ["Das Erste HD", "ZDF HD", "WDR HD Düsseldorf"])
        self.assertNotIn("RTL", names(result))

    def test_austria(self):
        result = plan("Ich komme aus Österreich und möchte österreichische Programme zuerst.")
        self.assertEqual(names(result)[:3], ["ORF1 HD", "ORF2 W HD", "ORF III HD"])
        self.assertIn("ServusTV Austria", names(result))
        self.assertNotIn("ServusTV Deutschland", names(result))

    def test_simple_list_limit_and_hdplus(self):
        self.assertEqual(len(names(plan("Eine einfache Liste mit maximal 5 wichtigen Sendern."))), 5)
        result = plan("Ich habe HD+.", era="2000", state="BY")
        self.assertEqual(names(result)[3:6], ["RTL HD", "SAT.1 HD", "ProSieben HD"])
        without = plan(era="2000", state="BY")
        self.assertNotIn("RTL HD", names(without))

    def test_pinned_quality_exclude_themes_and_missing(self):
        result = plan(pinned=["Das Erste", "ZDF", "Bayerisches Fernsehen", "Premiere"], exclude=["WELT"],
                      themes=["news", "kids"], quality="sd")
        self.assertEqual(names(result)[:3], ["Das Erste", "ZDF HD", "BR Fernsehen Nord HD"])
        self.assertEqual(result["missing"], ["Premiere"])
        self.assertNotIn("WELT", names(result))
        self.assertIn("tagesschau24 HD", names(result, 1))
        self.assertIn("KiKA HD", names(result, 2))
        self.assertEqual(len(names(result)), len(set(names(result))))

    def test_town_selects_the_local_edition_also_for_ai(self):
        for text in ("Ich komme aus Düsseldorf", "Düsseldorf in NRW", "aus NRW, genauer Düsseldorf"):
            profile = planner.locate(planner.clean_profile({"wish": text}))
            self.assertEqual((profile["state"], profile["city"]), ("NW", "düsseldorf"), text)
        profile = planner.locate(planner.clean_profile({"state": "NW", "city": "Düsseldorf"}))
        pool = planner.candidates(ROWS, profile)[0]
        self.assertEqual([e["name"] for e in pool if e["family"] == "wdr"], ["WDR HD Düsseldorf"])

    def test_habitual_sort_keeps_third_programmes_together(self):
        rows = {r["ref"]: r for r in ROWS}
        by_name = sorted(rows, key=lambda ref: rows[ref]["name"])
        profile = planner.locate(planner.clean_profile({"wish": "Düsseldorf", "era": "1980", "state": "NW"}))
        result = [rows[ref]["name"] for ref in planner.habitual_sort(rows, by_name, profile)]
        self.assertEqual(result[:3], ["Das Erste HD", "ZDF HD", "WDR HD Düsseldorf"])
        self.assertEqual(result[3], "WDR HD Köln")
        thirds = [n for n, name in enumerate(result) if planner.programme(name)[1] in k.THIRDS]
        self.assertEqual(thirds, list(range(thirds[0], thirds[0] + len(thirds))))
        self.assertEqual(sorted(result), sorted(r["name"] for r in ROWS))

    def test_better_picture_quality_first(self):
        result = plan(hdplus=True, themes=["news"], scope="all")
        self.assertIn("RTL HD", names(result))
        self.assertNotIn("RTL", names(result))
        self.assertEqual(names(result, 1)[-1], "WELT")  # the SD channel comes after HD news
        variants = next(b for b in result["bouquets"] if b["name"] == "Weitere Varianten und Sender")
        qualities = [i["quality"] for i in variants["items"]]
        self.assertEqual(qualities, sorted(qualities, key=["UHD", "HD", "", "SD"].index))
        self.assertFalse(planner.from_text("Ich habe kein HD+", planner.default_profile())["hdplus"])

    def test_every_service_ends_up_in_a_group(self):
        radio = dict(row(900, "Sim Radio", "", True, False), kind="radio")
        profile = planner.clean_profile({"scope": "main", "max_channels": 3, "exclude": ["WELT"]})
        rows = ROWS + [radio]
        pool, blocked = planner.candidates(rows, profile)
        result = planner.finish(planner.local_plan(pool, profile), rows, pool, blocked, profile, [], "local")
        placed = [ref for b in result["bouquets"] for ref in b["refs"]]
        self.assertEqual(set(placed), {r["ref"] for r in rows if r["name"] != "WELT"})
        self.assertEqual((result["diagnostics"]["unassigned"], result["diagnostics"]["excluded"]), (1, 1))
        self.assertIn(("radio", "Radio"), [(b["kind"], b["name"]) for b in result["bouquets"]])
        self.assertEqual(len(result["bouquets"][0]["refs"]), 3)

    def test_every_region_puts_its_third_programme_third(self):
        for state, (family, _) in k.REGIONS.items():
            with self.subTest(state):
                third = names(plan(state=state, era="1990"))[2]
                self.assertEqual(planner.programme(third)[1], family)
        self.assertEqual(names(plan(country="CH"))[:2], ["SRF 1 HD", "SRF zwei HD"])
        for era in planner.ERAS:
            self.assertEqual(names(plan(era=era))[:2], ["Das Erste HD", "ZDF HD"])

    def test_hyphenated_third_programme_is_public(self):
        self.assertTrue(rules.is_public("hr-fernsehen HD", ""))

    def test_former_names_and_empty_diagnosis(self):
        self.assertEqual([planner.resolve_family(n) for n in ("West 3", "Einsfestival", "EinsPlus")], ["wdr", "one", None])
        empty = planner.finish([{"name": "Hauptprogramme", "items": []}], [], [], [], planner.default_profile(), [], "local")
        self.assertEqual((empty["bouquets"], empty["diagnostics"]["hint"]), ([], "lamedb enthält keine TV-Sender"))
        with self.assertRaises(ValueError):
            planner.clean_profile({"state": "XX"})

    def test_rule_diagnosis_names_the_blocking_criterion(self):
        full = [dict(r, markets=[], countries=[], languages=[], tags=[], provider="") for r in ROWS]
        result = rules.generate(full, [{"name": "x", "filter": {"public": True, "markets": ["Deutschland"]}}])[0]
        self.assertEqual(result["refs"], [])
        self.assertEqual(result["diagnosis"]["markets"], sum(r["public"] for r in ROWS))


def answer(content):
    return {"output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(content)}]}],
            "usage": {"input_tokens": 10, "output_tokens": 5}}


class ModelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name))
        self.store.save("settings", {"openai_model": "m", "openai_daily_limit": 2})
        self.profile = planner.default_profile()
        self.pool = planner.candidates(ROWS, self.profile)[0]
        self.seen = []

    def run_with(self, content):
        def send(request, key, timeout):
            self.seen.append(request)
            return answer(content)
        return assistant.run(self.store, "Wunsch", self.pool, self.profile, "key", send)

    def test_order_is_kept_invented_ids_dropped_no_references_sent(self):
        result = self.run_with({"bouquets": [{"name": "Neu", "reason": "r", "ids": [3, 999, 1, 3]}], "notes": ""})
        self.assertEqual((result["rejected_ids"], result["placed_by_model"]), (1, 2))
        bouquets, _ = planner.enforce(result["plan"], self.pool, dict(self.profile, pinned=["ZDF"]), [])
        self.assertEqual([i["name"] for i in bouquets[0]["items"]],
                         ["ZDF HD", self.pool[2]["name"], self.pool[0]["name"]])
        text = self.seen[0]["input"]
        self.assertNotIn("REF", text)
        self.assertNotIn('"wish"', text)
        self.assertFalse(self.seen[0]["store"])

    def test_table_is_compact_and_cannot_be_broken_by_names(self):
        entry = dict(self.pool[0], name="Evil|x\nid", genre="News", provider="P", languages=["Deutsch"])
        lines = assistant.table([entry, dict(entry, name="Zwei")]).split("\n")
        self.assertIn("provider: 1=P", lines)
        self.assertEqual(lines[-2].split("|")[:5], ["1", "Evil x id", entry["quality"], "1", "1"])
        self.assertEqual(len(lines[-1].split("|")), 8)

    def test_only_invalid_answers_fail_and_limit(self):
        with self.assertRaisesRegex(ValueError, "keinen gültigen Sender"):
            self.run_with({"bouquets": [{"name": "x", "reason": "", "ids": [0]}], "notes": ""})
        with self.assertRaisesRegex(ValueError, "Schema"):
            self.run_with({"x": 1})
        with self.assertRaisesRegex(ValueError, "Tageslimit"):
            self.run_with({})
        for body in ({"status": "incomplete"}, {"output": []},
                     {"output": [{"type": "message", "content": [{"type": "refusal"}]}]}):
            with self.assertRaises(ValueError):
                assistant.parse_response(body, {})
        with self.assertRaises(ValueError):
            assistant.run(self.store, "x", self.pool, self.profile, "")

    def test_every_object_is_closed(self):
        def walk(node):
            if isinstance(node, dict):
                if node.get("type") == "object":
                    self.assertFalse(node["additionalProperties"])
                    self.assertEqual(node["required"], list(node["properties"]))
                for value in node.values():
                    walk(value)
        walk(assistant.schema())
