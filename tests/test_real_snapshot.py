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
        self.assertGreater(by["upstream/gaoyifan/china-rir"].counts()["IP-CIDR"], 5000)
        self.assertGreater(by["upstream/gaoyifan/china-rir6"].counts()["IP-CIDR6"], 3000)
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

    def test_no_resolve_is_what_upstream_wrote(self):
        by = self.by
        ip = (Kind.IP_CIDR, Kind.IP_CIDR6, Kind.IP_ASN)

        def spellings(name):
            return {rule.no_resolve for rule in by[name].rules if rule.kind in ip}

        # One upstream publishes the same list twice; the option is the whole difference between the two.
        self.assertEqual(spellings("upstream/viewer12/overseasai"), {True})
        self.assertEqual(spellings("upstream/viewer12/overseasai_resolve"), {False})
        self.assertEqual({(rule.kind, rule.value) for rule in by["upstream/viewer12/overseasai"].rules},
                         {(rule.kind, rule.value) for rule in by["upstream/viewer12/overseasai_resolve"].rules})
        # Lists made to decide by the address a name leads to: the China tables and the private networks.
        for name in ("upstream/sukka/ip/china_ip", "upstream/sukka/ip/china_ip_ipv6", "upstream/sukka/ip/lan",
                     "upstream/dler/lan", "upstream/gaoyifan/china", "upstream/gaoyifan/china6",
                     "upstream/gaoyifan/china-rir", "upstream/gaoyifan/china-rir6",
                     "upstream/chnroutes2/chnroutes"):
            with self.subTest(name=name):
                self.assertEqual(spellings(name), {False})
        # And one whose author says no-resolve on every line.
        self.assertEqual(spellings("upstream/dler/domestic-ips"), {True})

    def test_the_logical_rules_upstream_writes_today_all_pass_the_check_of_their_sub_rules(self):
        logical = {name: [rule for rule in rs.rules if rule.kind is Kind.AND] for name, rs in self.by.items()}
        self.assertTrue(logical["upstream/dler/common-port"])           # NOT and a port, many times over
        self.assertGreater(len(logical["upstream/sukka/non_ip/cloudmounter"]), 10)   # domains, a process, SRC-IP
        self.assertGreater(sum(map(len, logical.values())), 40)
