import pathlib
import unittest
from rr.model import Kind, Rule
from rr.recipes import FOLDERS, load_recipes

ROOT = pathlib.Path(__file__).resolve().parent.parent
V = "upstream/v2fly/"
BUNDLES = sorted("""gfw/gfw cn/cn cn/apple-cn cn/google-cn cn/tld-cn proxy/proxy proxy/tld-!cn direct/direct direct/lan
geoip/cn ai/ai ai/ai-cn streaming/streaming streaming/streaming-cn streaming/streaming-us streaming/streaming-hk
streaming/streaming-tw streaming/streaming-jp streaming/streaming-kr streaming/streaming-eu social/social
social/social-cn games/games games/games-cn games/game-download dev/dev dev/dev-cn finance/finance finance/crypto
finance/bank-cn life/shopping news/news news/news-cn scholar/scholar scholar/scholar-cn network/cdn network/cdn-cn
network/download network/speedtest adult/adult""".split())
NETWORK_BUNDLES = {"netdisk": "category-netdisk-!cn", "netdisk-cn": "category-netdisk-cn",
                   "vpn": "category-vpnservices", "doh": "category-doh", "ntp": "category-ntp",
                   "pt": "category-pt", "captcha": "category-captcha"}
# Probes a bundle must at least carry: (must match, must not match). The first six rows are the plan's.
ASSERTIONS = {
    "ai/ai": (("chatgpt.com", "claude.ai", "api.anthropic.com"), ("www.baidu.com",)),
    "cn/cn": (("www.baidu.com",), ("www.google.com", "www.tiktok.com")),
    "cn/domestic": (("www.baidu.com",), ("www.google.com", "www.tiktok.com")),
    "gfw/gfw": (("www.google.com",), ()),
    "proxy/proxy": (("www.google.com",), ("www.baidu.com",)),
    "geoip/cn": (("114.114.114.114",), ("8.8.8.8", "1.1.1.1")),
    "streaming/streaming": (("netflix.com",), ("store.steampowered.com",)),
    "direct/lan": (("192.168.1.1",), ("8.8.8.8",)),
    "games/games": (("store.steampowered.com",), ()),
    "games/games-cn": ((), ("www.hoyoverse.com",)),
    "dev/dev": (("github.com",), ()),
}
# Bundles that have no assertion on purpose: nothing in them is an obvious host name that will
# still be there in a few years (lists one upstream curates by hand, CDN and download hosts).
NO_ASSERTIONS = sorted("""cn/apple-cn cn/google-cn direct/direct network/cdn-cn network/download
streaming/streaming-us streaming/streaming-hk streaming/streaming-tw streaming/streaming-jp
streaming/streaming-kr streaming/streaming-eu""".split())


class RealRecipesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recipes = load_recipes(ROOT / "rules", check_aliases=False)
        cls.bundles = {bundle.name: bundle for bundle in cls.recipes.bundles()}

    def test_every_folder_has_a_file(self):
        self.assertEqual([folder.id for folder in self.recipes.folders], list(FOLDERS))

    def test_the_forty_bundles_of_the_plan_are_all_there(self):
        self.assertEqual(len(BUNDLES), 40)
        self.assertLessEqual(set(BUNDLES), set(self.bundles))

    def test_the_network_bundles_added_in_review_are_made_of_their_category_only(self):
        for key, category in NETWORK_BUNDLES.items():
            with self.subTest(key=key):
                bundle = self.bundles[f"network/{key}"]
                self.assertEqual((bundle.services, bundle.members, bundle.without), (None, (V + category,), ()))
                self.assertFalse(self.recipes.is_kept(V + category))     # used now, so no longer "kept on purpose"

    def test_overseas_offerings_are_available_separately(self):
        bundle = self.bundles["companies/cn-expat"]
        self.assertEqual((bundle.services, bundle.members, bundle.without), (None, (V + "category-cn-expat",), ()))
        for name in ("category-captcha", "category-cn-expat"):
            self.assertNotIn(V + name, dict(self.recipes.pending))

    def test_the_required_assertions_are_written_down(self):
        for name, (match, no_match) in ASSERTIONS.items():
            with self.subTest(name=name):
                self.assertLessEqual(set(match), set(self.bundles[name].match))
                self.assertLessEqual(set(no_match), set(self.bundles[name].no_match))

    def test_a_bundle_without_any_assertion_is_a_decision_not_an_oversight(self):
        bare = sorted(name for name, bundle in self.bundles.items() if not bundle.match and not bundle.no_match)
        self.assertEqual(bare, NO_ASSERTIONS)
        for name, bundle in self.bundles.items():
            with self.subTest(name=name):
                self.assertLessEqual(len(bundle.match) + len(bundle.no_match), 4)      # a few stable probes, not a census

    def test_viewer12_is_part_of_ai(self):
        for name in ("overseasai", "overseasai_custom", "overseasai_resolve"):
            self.assertIn(f"upstream/viewer12/{name}", self.bundles["ai/ai"].members)

    def test_the_curated_direct_list_is_cn_without_the_dns_list(self):
        chinalist = "upstream/chinalist/accelerated-domains.china"
        self.assertIn(chinalist, self.bundles["cn/cn"].members)
        self.assertEqual(self.bundles["cn/domestic"].members,
                         tuple(name for name in self.bundles["cn/cn"].members if name != chinalist))

    def test_streaming_leaves_the_games_out(self):
        self.assertEqual(self.bundles["streaming/streaming"].without, (V + "category-games-!cn",))
        self.assertEqual(self.bundles["streaming/streaming-cn"].without, (V + "category-games-cn",))

    def test_cn_and_proxy_do_not_sweep_services_in(self):
        self.assertIsNone(self.bundles["cn/cn"].services)
        self.assertIsNone(self.bundles["cn/domestic"].services)
        self.assertIsNone(self.bundles["proxy/proxy"].services)

    def test_personal_and_ad_lists_stay_in_the_raw_layer(self):
        used = {name for service in self.recipes.services() for name in service.sources}
        used |= {name for bundle in self.recipes.bundles() for name in bundle.members}
        ads = {V + name for name in ("adjust", "clearbit", "growingio", "ogury", "openx", "pubmatic", "segment",
                                     "supersonic", "taboola", "category-ads-all", "category-telemetry")}
        self.assertEqual([name for name in sorted(used) if "/my_" in name or name in ads], [])
        for name in [*sorted(ads), "upstream/sukka/non_ip/my_proxy", V + "openai@ads"]:
            with self.subTest(name=name):
                self.assertTrue(self.recipes.is_kept(name))

    def test_group_lists_are_kept_by_their_full_names(self):
        wildcards = [pattern for patterns, _why in self.recipes.keep for pattern in patterns
                     if pattern.startswith(V + "category-") and any(char in pattern for char in "*?[")]
        self.assertEqual(wildcards, [])

    def test_the_marker_domains_of_sukka_are_dropped_from_merged_and_bundle_rule_sets(self):
        # The current spelling and the five older ones that are still in some of the files.
        self.assertEqual(self.recipes.markers, tuple(Rule(Kind.DOMAIN, value) for value in (
            "7h15.rul353t.1s.m4d3.by.sukk4w.skk.moe",
            "7h15.ru1353t.1s.m4d3.by.5ukk4w.skk.moe",
            "7h15_ru1353t_1s_m4d3_by_5ukk4w.skk.moe",
            "7h1s_rul35et_i5_mad3_by_5ukk4w-ruleset.skk.moe",
            "th1s_rule5et_1s_m4d3_by_5ukk4w_ruleset.skk.moe",
            "this_ruleset_is_made_by_sukkaw.ruleset.skk.moe")))

    def test_the_custom_readme_says_what_an_exclusion_on_a_service_does_not_do(self):
        readme = (ROOT / "custom" / "README.md").read_text(encoding="utf-8")
        for words in ["custom/add/", "custom/exclude/", "custom/drop/", "按效果", "按字面", "upstream/", "全集",
                      "overview.md", "核对不了", "IP-ASN", "DOMAIN-REGEX", "URL-REGEX", "`AND`"]:
            with self.subTest(words=words):
                self.assertIn(words, readme)

    def test_the_front_page_links_to_every_folder_of_rule_files(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        tree = "https://github.com/kaze-kaze/routing-rules/tree/release"
        for folder in [*FOLDERS, "upstream"]:
            for program in ("surge", "mihomo"):
                with self.subTest(folder=folder, program=program):
                    self.assertIn(f"({tree}/{program}/{folder})", readme)

    def test_the_front_page_links_to_the_full_directory(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        directory = "(https://github.com/kaze-kaze/routing-rules/blob/release/README.md)"
        self.assertLess(readme.index(directory), readme.index("| 大类 | 里面是什么 |"))  # before the folder table
        self.assertGreaterEqual(readme.count(directory), 2)  # and again under "怎么找"

    def test_what_a_mac_leaves_behind_is_not_committed_by_accident(self):
        self.assertIn(".DS_Store", (ROOT / ".gitignore").read_text(encoding="utf-8").split())
