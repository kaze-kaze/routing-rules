import unittest
from rr.names import normalize_segment, raw_name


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
