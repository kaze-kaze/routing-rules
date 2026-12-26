import ipaddress
import pathlib
import re
import unittest
from rr.custom import load_custom
from rr.draft import draft
from rr.layers import build_layers
from rr.match import Matcher
from rr.merge import covering, network_key
from rr.model import Kind, Rule
from rr.parsers.v2fly import include_graph
from rr.rawlayer import build_raw_layer
from rr.recipes import load_recipes
from rr.sources import list_files, load_sources

ROOT = pathlib.Path(__file__).resolve().parent.parent
S = Kind.DOMAIN_SUFFIX
U = "upstream/"


class RealLayersTest(unittest.TestCase):
    """The recipes against today's snapshot.

    These tests must fail when a rule of ours is wrong, and only then: not
    because upstream added or dropped a few lines, or grew another list with
    the name of a service. So they ask for "at least these" and for orders
    of magnitude, never for an exact count taken from one day's snapshot.
    """

    @classmethod
    def setUpClass(cls):
        cls.sources = load_sources(ROOT / "sources.toml")
        cls.raw = build_raw_layer(cls.sources, ROOT / "upstream")
        cls.recipes = load_recipes(ROOT / "rules")
        licenses = {source.id: source.license for source in cls.sources}
        cls.layers = build_layers(cls.raw, cls.recipes, load_custom(ROOT / "custom"), licenses)
        cls.by = {built.ruleset.name: built for built in cls.layers.built}

    def test_scale(self):
        layers = [built.ruleset.layer for built in self.layers.built if not built.alias_of]
        self.assertGreaterEqual(layers.count("bundle"), 40)
        self.assertGreater(layers.count("merged"), 1000)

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
        self.assertLessEqual({U + "dler/media/netflix", U + "v2fly/netflix"},
                             set(self.by["streaming/netflix"].members))
        self.assertLessEqual({U + "dler/telegram", U + "sukka/ip/telegram", U + "sukka/ip/telegram_asn",
                              U + "sukka/ip/teleproto", U + "sukka/non_ip/telegram", U + "v2fly/telegram"},
                             set(self.by["social/telegram"].members))
        self.assertLessEqual({("dler", "NONE"), ("sukka", "AGPL-3.0"), ("v2fly", "MIT")},
                             set(self.by["social/telegram"].ruleset.credits))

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
        misc = [name for name, item in self.by.items() if name.startswith("misc/") and not item.alias_of]
        self.assertLess(len(misc), 410)

    def test_published_misc_services_track_their_new_homes_without_joining_other_bundles(self):
        examples = {"figma": "tools", "notion": "tools", "hcaptcha": "network", "test": "dev",
                    "google-registry-tld": "network", "moonvy": "tools", "oreilly": "scholar"}
        for key, folder in examples.items():
            with self.subTest(key=key):
                old, current = self.by[f"misc/{key}"], self.by[f"{folder}/{key}"]
                self.assertEqual(old.alias_of, current.ruleset.name)
                self.assertEqual(old.ruleset.rules, current.ruleset.rules)
        bundles = [item for item in self.by.values() if item.ruleset.layer == "bundle"]
        members = {member for item in bundles for member in item.members}
        self.assertTrue({"companies/cn-expat", "network/captcha"}.isdisjoint(members))
        for key, folder in examples.items():
            self.assertNotIn(f"{folder}/{key}", members)
        self.assertFalse(any(member.startswith("misc/") for member in members))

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
        cn_ip = self.by["geoip/cn"]
        raw = {rs.name: rs.rules for rs in self.raw.rulesets}
        went_in = {rule for member in cn_ip.members for rule in raw.get(member, ()) if rule.kind is Kind.IP_CIDR}
        collapsed = cn_ip.ruleset.counts()["IP-CIDR"]
        self.assertGreater(collapsed, 3000)
        self.assertLess(collapsed, len(went_in))            # adjacent and overlapping networks must have been merged
        self.assertGreater(self.by["cn/cn"].ruleset.counts()["DOMAIN-SUFFIX"], 50000)
        self.assertLessEqual({f"geoip/isp/{name}" for name in ("cernet", "chinanet", "cmcc", "cstnet", "drpeng",
                                                               "googlecn", "unicom")}, set(self.by))

    def test_no_marker_of_an_upstream_author_is_left_above_the_raw_layer(self):
        # Markers are dropped by exact value. This looks for their shape instead, so that
        # a spelling upstream starts to use tomorrow is noticed here and not in a rule set.
        marker = re.compile(r"m[a4]d[e3][._]by[._][s5]ukk[a4]w")
        left = sorted({f"{built.ruleset.name}: {rule.kind.value},{rule.value}"
                       for built in self.layers.built for rule in built.ruleset.rules if marker.search(rule.value)})
        self.assertEqual(left, [])
        raw = [rs.name for rs in self.raw.rulesets if any(marker.search(rule.value) for rule in rs.rules)]
        # The raw layer keeps them, as long as upstream still writes any: how many files carry
        # one is upstream's choice (sukka took it out of most of them on 2026-12-17).
        written = any(marker.search(path.read_text(encoding="utf-8", errors="replace"))
                      for path in (ROOT / "upstream").rglob("*") if path.is_file())
        self.assertEqual(bool(raw), written)
        # A real domain that merely looks related is not a marker: chinalist lists it.
        self.assertIn(Rule(S, "sukkaw.com"), self.by["cn/cn"].ruleset.rules)

    def test_a_cn_edition_plus_its_overseas_edition_joins_neither_regional_bundle(self):
        # v2fly's `mihoyo` is `mihoyo-cn` and `hoyoverse` in one list. Each of the two is a service
        # of its own; the list of both must not carry HoYoverse's domains into games-cn.
        self.assertEqual(self.by["games/mihoyo"].region, "none")
        cn, abroad = self.by["games/games-cn"], self.by["games/games"]
        self.assertNotIn("games/mihoyo", cn.members + abroad.members)
        self.assertIn("games/mihoyo-cn", cn.members)
        self.assertIn("games/hoyoverse", abroad.members)
        self.assertNotIn(Rule(S, "hoyoverse.com"), cn.ruleset.rules)
        self.assertIn(Rule(S, "hoyoverse.com"), abroad.ruleset.rules)

    def test_on_demand_products_that_live_with_their_brand_are_part_of_streaming(self):
        # BBC iPlayer, FOX NOW, Fox+ and encoreTVB were merged into news/bbc, news/fox and news/tvb
        # through the alias table; the streaming bundle only sweeps in the services of streaming/.
        streaming = self.by["streaming/streaming"]
        raw = {rs.name: rs.rules for rs in self.raw.rulesets}
        for service, product in [("news/bbc", "bbc-iplayer"), ("news/fox", "fox-now"), ("news/fox", "fox-plus"),
                                 ("news/tvb", "encoretvb")]:
            with self.subTest(product=product):
                self.assertIn(service, streaming.members)
                self.assertLessEqual(set(raw[f"{U}dler/media/{product}"]), set(streaming.origins))

    def test_a_list_that_only_repeats_a_category_is_not_a_service(self):
        # v2fly's `archive` is one line, `include:category-web-archive`, and that category is in news/news.
        self.assertNotIn("misc/archive", self.by)
        self.assertTrue(self.recipes.is_kept(U + "v2fly/archive"))
        self.assertIn(U + "v2fly/category-web-archive", self.by["news/news"].members)

    def test_services_placed_by_hand_after_the_review(self):
        for name in ("companies/x", "scholar/wikimedia"):
            with self.subTest(name=name):
                self.assertIn(name, self.by)
                self.assertNotIn("misc/" + name.split("/")[1], self.by)
        self.assertEqual(self.recipes.service_keys()["wikipedia"].name, "scholar/wikimedia")   # the alias follows
        self.assertIn("scholar/wikimedia", self.by["scholar/scholar"].members)
        # The hints say the same, so a draft from scratch would put them in the same place.
        names = {folder.id: folder.names for folder in self.recipes.folders}
        self.assertIn("x", names["companies"])
        self.assertIn("wikimedia", names["scholar"])

    def test_the_china_table_and_the_private_networks_resolve_like_a_geoip_rule(self):
        cn = [rule for rule in self.by["geoip/cn"].ruleset.rules if rule.kind in (Kind.IP_CIDR, Kind.IP_CIDR6)]
        resolving = [rule for rule in cn if not rule.no_resolve]
        self.assertGreater(len(resolving), 5000)
        self.assertGreater(len(resolving), 0.9 * len(cn))
        lan = self.by["direct/lan"].ruleset.rules
        for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"):
            self.assertIn(Rule(Kind.IP_CIDR, network), lan)
        self.assertEqual([rule for rule in lan if rule.no_resolve], [])

    def test_a_no_resolve_network_never_repeats_what_a_resolving_one_of_its_rule_set_says(self):
        for built in self.layers.built:
            rules = built.ruleset.rules
            for kind in (Kind.IP_CIDR, Kind.IP_CIDR6):
                resolving = {network_key(ipaddress.ip_network(rule.value)): rule for rule in rules
                             if rule.kind is kind and not rule.no_resolve}
                for rule in rules:
                    if rule.kind is kind and rule.no_resolve:
                        self.assertIsNone(covering(ipaddress.ip_network(rule.value), resolving),
                                          (built.ruleset.name, rule))

    def test_the_data_fixes_for_the_proxy_hub_recommended_profile_hold(self):
        # What custom/ takes out of, or moves between, the rule sets the proxy-hub recommended profile
        # uses: a few representative names and lines for each fix, never a count.
        hosts = [  # (rule set, host name, matched)
            ("ai/ai", "www.paypal.com", False), ("ai/ai", "js.stripe.com", False), ("ai/ai", "venmo.com", False),
            ("ai/ai", "link.com", False), ("ai/ai", "www.braintreegateway.com", False),
            ("ai/ai", "challenges.cloudflare.com", False), ("ai/ai", "fonts.gstatic.com", False),
            ("ai/ai", "api.cloudflare.com", False), ("ai/ai", "gateway.ai.cloudflare.com", True),
            ("ai/ai", "static.cloudflareinsights.com", False), ("ai/ai", "api.jetbrains.cloud", True),
            ("ai/ai", "pay.google.com", False), ("ai/ai", "account.jetbrains.com", False),
            ("ai/ai", "payments.google.com", False),
            ("ai/ai", "oauth.account.jetbrains.com", False), ("ai/ai", "api.jetbrains.ai", True),
            ("ai/ai", "hcaptcha.com", False), ("ai/ai", "captcha.px-cloud.net", False),
            ("ai/ai", "awswaf.com", False), ("ai/ai", "docs.sentry.io", False),
            ("ai/ai", "client-api.arkoselabs.com", True), ("ai/ai", "openai-api.arkoselabs.com", True),
            ("ai/github-copilot", "production-copilot-host-centralus-02.webpubsub.azure.com", True),
            ("ai/github-copilot", "unrelated.webpubsub.azure.com", False),
            ("ai/cursor", "cursor.blob.core.windows.net", True), ("ai/cursor", "other.blob.core.windows.net", False),
            ("ai/cursor", "agent-stores.s3.amazonaws.com", True), ("ai/cursor", "unrelated.s3.amazonaws.com", False),
            ("ai/cursor", "accounts.spacexsi.com", True),
            ("cn/cn", "amazonaws.com.cn", True), ("cn/cn", "ntp.ntsc.ac.cn", True),
            ("cn/domestic", "www.baidu.com", True), ("cn/domestic", "www.baidu.cn", True),
            ("cn/domestic", "www.example.cn", False),
            ("direct/direct", "avistaz.to", False),
            ("streaming/streaming-cn", "www.bilibili.tv", False), ("streaming/streaming-cn", "www.iq.com", False),
            ("streaming/streaming-cn", "www.bilibili.com", True), ("streaming/streaming-cn", "www.iqiyi.com", True),
            ("streaming/streaming-cn", "www.youku.com", True), ("streaming/streaming-cn", "www.youku.tv", False),
            ("streaming/streaming-cn", "webnovel.com", False), ("streaming/streaming", "www.webnovel.com", True),
            ("streaming/streaming", "youkuplay.com", True), ("streaming/streaming", "wetv.qq.com", True),
            ("streaming/streaming", "client-api.arkoselabs.com", False),
            ("streaming/streaming-tw", "myvideo.net.tw", True), ("streaming/streaming-tw", "www.ptsplus.tv", True),
            ("streaming/wetv", "v.qq.com", False), ("streaming/ptsplus", "www.pts.org.tw", False),
            ("scholar/scholar", "www.mathworks.cn", False), ("scholar/scholar", "www.mathworks.com", True),
            ("scholar/scholar-cn", "ww2.mathworks.cn", True),
            ("scholar/scholar", "leetcode.cn", False), ("scholar/scholar", "www.luogu.com.cn", False),
            ("scholar/scholar", "www.acwing.com", False), ("scholar/scholar-cn", "leetcode.cn", True),
            ("scholar/scholar-cn", "www.luogu.com.cn", True), ("scholar/scholar-cn", "www.acwing.com", True),
            ("companies/microsoft", "51drv.com", False), ("companies/microsoft", "files.1drv.com", True),
            ("streaming/disney", "www.shanghaidisneyresort.com", False),
            ("streaming/streaming", "www.shanghaidisneyresort.com", False),
        ]
        matchers = {name: Matcher(self.by[name].ruleset.rules) for name in {name for name, _host, _hit in hosts}}
        for name, host, matched in hosts:
            with self.subTest(name=name, host=host):
                self.assertEqual(bool(matchers[name].hits(host)), matched)
        gone = [  # (rule set, a line that must not be in it, in either no-resolve spelling)
            ("cn/cn", "DOMAIN-SUFFIX,cn"), ("cn/cn", "DOMAIN-SUFFIX,com.cn"), ("cn/cn", "DOMAIN-SUFFIX,top"),
            ("cn/cn", "DOMAIN-SUFFIX,wang"), ("cn/domestic", "DOMAIN-SUFFIX,cn"), ("cn/domestic", "DOMAIN-SUFFIX,com.cn"),
            ("cn/domestic", "DOMAIN-SUFFIX,baidu"), ("ai/ai", "DOMAIN-KEYWORD,paypal"), ("ai/ai", "DOMAIN-KEYWORD,stripe"),
            ("ai/ai", "IP-ASN,14061"), ("ai/ai", "IP-ASN,20473"), ("direct/direct", "USER-AGENT,Steam*"),
            ("companies/microsoft", "DOMAIN-KEYWORD,1drv"), ("streaming/streaming", "PROCESS-NAME,music"),
            ("streaming/streaming", "PROCESS-NAME,tv"), ("streaming/streaming", "PROCESS-NAME,com.netflix.mediaclient"),
            ("streaming/streaming-cn", "USER-AGENT,bili*"), ("streaming/streaming-cn", "USER-AGENT,bili-inter*"),
            ("streaming/streaming-cn", "USER-AGENT,*QIYI*"), ("streaming/streaming-cn", "USER-AGENT,iQiYi*"),
        ]
        for name, line in gone:
            with self.subTest(name=name, line=line):
                kind, value = line.split(",", 1)
                self.assertNotIn((Kind(kind), value),
                                 {(rule.kind, rule.value) for rule in self.by[name].ruleset.rules})
