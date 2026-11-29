import pathlib
import re
import unittest
from rr.custom import load_custom
from rr.draft import draft
from rr.layers import build_layers
from rr.model import Kind, Rule
from rr.parsers.v2fly import include_graph
from rr.rawlayer import build_raw_layer
from rr.recipes import load_recipes
from rr.sources import list_files, load_sources

ROOT = pathlib.Path(__file__).resolve().parent.parent
S = Kind.DOMAIN_SUFFIX
U = "upstream/"


class RealLayersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = load_sources(ROOT / "sources.toml")
        cls.raw = build_raw_layer(cls.sources, ROOT / "upstream")
        cls.recipes = load_recipes(ROOT / "rules")
        licenses = {source.id: source.license for source in cls.sources}
        cls.layers = build_layers(cls.raw, cls.recipes, load_custom(ROOT / "custom"), licenses)
        cls.by = {built.ruleset.name: built for built in cls.layers.built}

    def test_scale(self):
        layers = [built.ruleset.layer for built in self.layers.built]
        self.assertEqual(layers.count("bundle"), 40)
        self.assertGreater(layers.count("merged"), 1400)

    def test_nothing_is_left_for_the_draft_tool(self):
        graphs = {}
        for source in self.sources:
            for spec in source.lists:
                if spec.parser == "v2fly":
                    root = ROOT / "upstream" / source.id / spec.root
                    files = {rel: (root / rel).read_text(encoding="utf-8")
                             for rel in list_files(ROOT / "upstream" / source.id, spec)}
                    graphs[source.id] = include_graph(files, f"{source.id}:{spec.root}")
        self.assertEqual(dict(draft(self.recipes, self.raw, graphs).appends), {})

    def test_lists_with_the_same_name_are_one_service(self):
        self.assertEqual(self.by["streaming/netflix"].members,
                         (U + "dler/media/netflix", U + "v2fly/netflix"))
        self.assertEqual(self.by["social/telegram"].members, (
            U + "dler/telegram", U + "sukka/ip/telegram", U + "sukka/ip/telegram_asn",
            U + "sukka/ip/teleproto", U + "sukka/non_ip/telegram", U + "v2fly/telegram"))
        self.assertEqual(self.by["social/telegram"].ruleset.credits,
                         (("dler", "NONE"), ("sukka", "AGPL-3.0"), ("v2fly", "MIT")))

    def test_aliases_bring_differently_spelled_lists_home(self):
        for service, member in [("streaming/disney", "dler/media/disney-plus"),
                                ("streaming/apple-tvplus", "dler/media/apple-tv"),
                                ("streaming/abema", "dler/media/abema-tv"),
                                ("streaming/hbo", "dler/media/max")]:
            with self.subTest(service=service):
                self.assertIn(U + member, self.by[service].members)

    def test_well_known_services_are_not_left_in_misc(self):
        for name in ["finance/paypal", "companies/alibaba", "companies/baidu", "companies/bytedance",
                     "companies/huawei", "companies/netease", "companies/jd", "games/mihoyo",
                     "ai/google-gemini", "ai/apple-intelligence"]:
            with self.subTest(name=name):
                self.assertIn(name, self.by)
        misc = [name for name in self.by if name.startswith("misc/")]
        self.assertLess(len(misc), 410)

    def test_regions(self):
        expected = {"streaming/netflix": "global", "streaming/tiktok": "global", "streaming/bilibili": "cn",
                    "companies/bytedance": "cn", "companies/aws-cn": "cn", "network/cloudflare-cn": "cn",
                    "finance/hsbc-cn": "cn", "ai/deepseek": "cn", "ai/openai": "global",
                    "geoip/isp/chinanet": "cn", "streaming/biliintl": "global"}
        self.assertEqual({name: self.by[name].region for name in expected}, expected)

    def test_bundles(self):
        ai = self.by["ai/ai"]
        self.assertIn(U + "viewer12/overseasai", ai.origins[Rule(S, "openai.com")])
        self.assertIn("ai/openai", ai.members)
        self.assertNotIn("ai/deepseek", ai.members)
        self.assertIn("ai/deepseek", self.by["ai/ai-cn"].members)
        self.assertNotIn(Rule(S, "steampowered.com"), self.by["streaming/streaming"].ruleset.rules)
        self.assertIn(Rule(S, "netflix.com"), self.by["streaming/streaming"].ruleset.rules)
        cn_ip = self.by["geoip/cn"].ruleset.counts()
        self.assertGreater(cn_ip["IP-CIDR"], 5000)
        self.assertLess(cn_ip["IP-CIDR"], 9124)                 # 9124 networks went in; collapsing must shrink them
        self.assertGreater(self.by["cn/cn"].ruleset.counts()["DOMAIN-SUFFIX"], 110000)
        self.assertEqual(len([name for name in self.by if name.startswith("geoip/isp/")]), 7)

    def test_no_marker_of_an_upstream_author_is_left_above_the_raw_layer(self):
        # Markers are dropped by exact value. This looks for their shape instead, so that
        # a spelling upstream starts to use tomorrow is noticed here and not in a rule set.
        marker = re.compile(r"m[a4]d[e3][._]by[._](5ukk4w|sukkaw)")
        left = sorted({f"{built.ruleset.name}: {rule.kind.value},{rule.value}"
                       for built in self.layers.built for rule in built.ruleset.rules if marker.search(rule.value)})
        self.assertEqual(left, [])
        raw = [rs.name for rs in self.raw.rulesets if any(marker.search(rule.value) for rule in rs.rules)]
        self.assertGreater(len(raw), 50)                   # the raw layer keeps them all
        # A real domain that merely looks related is not a marker: chinalist lists it.
        self.assertIn(Rule(S, "sukkaw.com"), self.by["cn/cn"].ruleset.rules)
