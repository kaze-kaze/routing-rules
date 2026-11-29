import unittest
from rr.wildcard import wildcard_to_regex


class WildcardTest(unittest.TestCase):
    def test_conversion(self):
        cases = {"dl-*.mypikpak.com": r"^dl-.*\.mypikpak\.com$",
                 "cdn-msp?.18comic.vip": r"^cdn-msp.\.18comic\.vip$",
                 "*2.bahamut.com.tw": r"^.*2\.bahamut\.com\.tw$"}
        for pattern, want in cases.items():
            with self.subTest(pattern=pattern):
                self.assertEqual(wildcard_to_regex(pattern), want)
