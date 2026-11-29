import unittest
from rr.match import Matcher, parse_probe
from rr.model import Kind, Rule

D, S, K, W, R = Kind.DOMAIN, Kind.DOMAIN_SUFFIX, Kind.DOMAIN_KEYWORD, Kind.DOMAIN_WILDCARD, Kind.DOMAIN_REGEX


class MatcherTest(unittest.TestCase):
    def test_suffix_matches_on_label_boundaries_only(self):
        rule = Rule(S, "baidu.com")
        m = Matcher([rule])
        self.assertEqual(m.hits("baidu.com"), (rule,))
        self.assertEqual(m.hits("www.baidu.com"), (rule,))
        self.assertEqual(m.hits("notbaidu.com"), ())
        self.assertEqual(m.hits("baidu.com.evil.net"), ())

    def test_exact_keyword_wildcard_and_regex(self):
        exact, keyword = Rule(D, "api.openai.com"), Rule(K, "openai")
        wildcard, regex = Rule(W, "cdn-*.example.co?"), Rule(R, r"^re[0-9]+\.example\.net$")
        m = Matcher([regex, wildcard, keyword, exact])
        self.assertEqual(m.hits("api.openai.com"), (exact, keyword))
        self.assertEqual(m.hits("x.api.openai.com"), (keyword,))
        self.assertEqual(m.hits("cdn-a.b.example.com"), (wildcard,))
        self.assertEqual(m.hits("cdn-a.example.co"), ())
        self.assertEqual(m.hits("re12.example.net"), (regex,))
        self.assertEqual(m.hits("xre12.example.net"), ())

    def test_regex_is_not_anchored(self):
        self.assertEqual(len(Matcher([Rule(R, r"tracker[0-9]")]).hits("a.tracker7.example.org")), 1)

    def test_ip_probes_match_networks_of_their_own_family_only(self):
        v4, v6 = Rule(Kind.IP_CIDR, "114.114.0.0/15"), Rule(Kind.IP_CIDR6, "2001:db8::/32")
        m = Matcher([v4, v6, Rule(D, "114.114.114.114")])
        self.assertEqual(m.hits("114.114.114.114"), (v4,))
        self.assertEqual(m.hits("8.8.8.8"), ())
        self.assertEqual(m.hits("2001:db8::1"), (v6,))

    def test_kinds_that_need_more_than_a_host_never_match(self):
        m = Matcher([Rule(Kind.IP_ASN, "13335"), Rule(Kind.PROCESS_NAME, "example.com"),
                     Rule(Kind.USER_AGENT, "example.com*"), Rule(Kind.URL_REGEX, r"^https://example\.com/"),
                     Rule(Kind.DEST_PORT, "443"),
                     Rule(Kind.AND, "((DOMAIN-SUFFIX,example.com),(DEST-PORT,443))")])
        self.assertEqual(m.hits("example.com"), ())
        self.assertEqual(m.hits("1.1.1.1"), ())

    def test_parse_probe(self):
        self.assertEqual(parse_probe(" WWW.Baidu.com. "), "www.baidu.com")
        self.assertEqual(parse_probe("114.114.114.114"), "114.114.114.114")
        self.assertEqual(parse_probe("2001:DB8::1"), "2001:db8::1")
        for bad in ["", "exa mple.com", "*.example.com", "10.0.0.0/8", "example.com/path"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_probe(bad)

    def test_a_regex_python_cannot_compile_is_reported_not_guessed(self):
        bad = Rule(R, r"^\pL+\.example\.com$")      # valid in Go, not in Python's re
        m = Matcher([bad, Rule(S, "example.org")])
        self.assertEqual(m.unevaluated, (bad,))
        self.assertEqual(m.hits("abc.example.com"), ())

    def test_a_keyword_matches_anywhere_in_the_name_not_only_as_a_whole_label(self):
        keyword = Rule(K, "goog")
        self.assertEqual(Matcher([keyword]).hits("www.google.com"), (keyword,))
        self.assertEqual(Matcher([keyword]).hits("www.example.com"), ())
