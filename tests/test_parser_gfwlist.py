import base64
import pathlib
import unittest
from rr.match import Matcher
from rr.model import Kind, ParseError, Rule, sort_rules
from rr.parsers import FILE_PARSERS, gfwlist

S, W = Kind.DOMAIN_SUFFIX, Kind.DOMAIN_WILDCARD
DECODED = "\n".join([
    "[AutoProxy 0.2.9]", "! Title: test", "",
    "||factchecklab.org", "||cdn*.i-scmp.com",
    "||addons.mozilla.org/*-*/firefox/addon/ublock-origin/*",
    "|http://ht.ly", "|https://zh.wikipedia.org/wiki/Foo", "|http://*2.bahamut.com.tw",
    "|http://85.17.73.31/", "www.aolnews.com", ".example-dot.com",
    "@@||www.gov.tw", "/^https?:\\/\\/[^\\/]+blogspot\\.(.*)/", "falundafa", "||google", ""])
ENCODED = base64.encodebytes(DECODED.encode()).decode()   # 和真实文件一样是折行的 base64


class GfwlistTest(unittest.TestCase):
    def test_extracts_domains_and_counts_what_it_skips(self):
        result = gfwlist.parse(ENCODED, "gfwlist:gfwlist.txt")
        self.assertEqual(result.rules, sort_rules([
            Rule(S, "factchecklab.org"), Rule(W, "cdn*.i-scmp.com"), Rule(S, "addons.mozilla.org"),
            Rule(S, "ht.ly"), Rule(S, "zh.wikipedia.org"), Rule(W, "*2.bahamut.com.tw"),
            Rule(S, "www.aolnews.com"), Rule(S, "example-dot.com"), Rule(S, "google")]))
        self.assertEqual(result.notes, {"skipped_whitelist": 1, "skipped_regex": 1,
                                        "skipped_ip": 1, "skipped_other": 1})

    def test_the_result_matches_more_than_the_list_does_and_the_front_page_says_so(self):
        # A rule for one path becomes the whole domain, and an exception is not kept:
        # the two ways in which gfw/gfw is wider than the list it is made from.
        decoded = "\n".join(["|https://w3s.link/ipfs", "||android.com", "@@||ci.android.com"])
        result = gfwlist.parse(base64.encodebytes(decoded.encode()).decode(), "gfwlist:gfwlist.txt")
        self.assertEqual(result.rules, (Rule(S, "android.com"), Rule(S, "w3s.link")))
        self.assertEqual(Matcher(result.rules).hits("ci.android.com"), (Rule(S, "android.com"),))
        self.assertEqual(Matcher(result.rules).hits("other.w3s.link"), (Rule(S, "w3s.link"),))
        self.assertEqual(result.notes, {"skipped_whitelist": 1})
        readme = (pathlib.Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("`gfw` 就是 GFW list", readme)
        for said in ("`gfw` 是 GFW list 的域名近似版", "带路径的条目放宽成了整个域名", "白名单例外没有保留",
                     "`skipped_whitelist`"):
            self.assertIn(said, readme)

    def test_not_base64_is_an_error(self):
        with self.assertRaises(ParseError):
            gfwlist.parse("||not-base64!!\n", "gfwlist:gfwlist.txt")

    def test_registered(self):
        self.assertIs(FILE_PARSERS["gfwlist"], gfwlist.parse)
