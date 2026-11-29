import unittest
from rr.names import match_key, normalize_segment, raw_name


class NamesTest(unittest.TestCase):
    def test_normalize_segment(self):
        cases = {"AI Suite": "ai-suite", "Disney Plus": "disney-plus", "Fox+": "fox-plus",
                 "myTV SUPER": "mytv-super", "miHoYo": "mihoyo", "apple_cdn": "apple_cdn",
                 "category-ai-!cn": "category-ai-!cn", "apple@cn": "apple@cn",
                 "accelerated-domains.china": "accelerated-domains.china",
                 "Assassin's Creed": "assassins-creed", "  A  B  ": "a-b"}
        for raw, want in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_segment(raw), want)

    def test_normalize_segment_rejects_what_becomes_empty(self):
        for bad in ["", "   ", "中文", "..."]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                normalize_segment(bad)

    def test_raw_name(self):
        self.assertEqual(raw_name("dler", "Media/Disney Plus"), "upstream/dler/media/disney-plus")
        self.assertEqual(raw_name("sukka", "non_ip/ai"), "upstream/sukka/non_ip/ai")
        self.assertEqual(raw_name("v2fly", "category-ai-!cn"), "upstream/v2fly/category-ai-!cn")

    def test_match_key(self):
        cases = {"upstream/dler/media/disney-plus": "disneyplus", "upstream/v2fly/disney": "disney",
                 "upstream/sukka/non_ip/apple_intelligence": "appleintelligence",
                 "upstream/v2fly/apple-intelligence": "appleintelligence",
                 "upstream/v2fly/bytedance-ai-!cn": "bytedanceaicn", "isp/chinanet": "chinanet",
                 "upstream/chinalist/accelerated-domains.china": "accelerateddomainschina"}
        for name, want in cases.items():
            with self.subTest(name=name):
                self.assertEqual(match_key(name), want)
        with self.assertRaises(ValueError):
            match_key("upstream/x/---")
