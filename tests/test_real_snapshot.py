import pathlib
import unittest
from rr.model import Kind, Rule
from rr.rawlayer import build_raw_layer
from rr.sources import load_sources

ROOT = pathlib.Path(__file__).resolve().parent.parent


class RealSnapshotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = build_raw_layer(load_sources(ROOT / "sources.toml"), ROOT / "upstream")
        cls.by = {r.name: r for r in cls.raw.rulesets}

    def test_scale_and_uniqueness(self):
        self.assertGreater(len(self.raw.rulesets), 2000)
        self.assertEqual(len(self.by), len(self.raw.rulesets))
        self.assertTrue(all(r.rules for r in self.raw.rulesets))

    def test_known_content(self):
        by = self.by
        self.assertIn(Rule(Kind.DOMAIN_SUFFIX, "openai.com"), by["upstream/v2fly/openai"].rules)
        self.assertIn("upstream/v2fly/apple@cn", by)
        self.assertIn("upstream/v2fly/category-ai-!cn", by)
        self.assertGreater(by["upstream/chinalist/accelerated-domains.china"].counts()["DOMAIN-SUFFIX"], 100000)
        self.assertGreater(by["upstream/gaoyifan/china"].counts()["IP-CIDR"], 5000)
        self.assertGreater(by["upstream/gaoyifan/china6"].counts()["IP-CIDR6"], 3000)
        self.assertGreater(by["upstream/chnroutes2/chnroutes"].counts()["IP-CIDR"], 3000)
        self.assertGreater(len(by["upstream/gfwlist/gfwlist"].rules), 4000)
        for name in ["upstream/dler/ai-suite", "upstream/dler/media/netflix", "upstream/sukka/non_ip/ai",
                     "upstream/sukka/ip/ai", "upstream/sukka/domainset/cdn", "upstream/viewer12/overseasai"]:
            self.assertIn(name, by)

    def test_lists_with_their_own_license(self):
        for name in ("upstream/sukka/ip/china_ip", "upstream/sukka/ip/china_ip_ipv6"):
            self.assertEqual(self.by[name].license, "CC-BY-SA-2.0")
        self.assertIsNone(self.by["upstream/sukka/ip/ai"].license)

    def test_ad_lists_we_excluded_are_not_included(self):
        self.assertNotIn("upstream/dler/adblock", self.by)
        self.assertEqual([n for n in self.by if n.startswith("upstream/sukka/") and "reject" in n], [])
