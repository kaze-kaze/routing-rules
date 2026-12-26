import unittest
from rr.model import Kind, ParseError, Rule, sort_rules
from rr.parsers import DIR_PARSERS, v2fly

D, S, K, R = Kind.DOMAIN, Kind.DOMAIN_SUFFIX, Kind.DOMAIN_KEYWORD, Kind.DOMAIN_REGEX
REGEX = "^re[0-9]+\\.example\\.net$"
FILES = {
    "base": ("# c\nexample.com\nfull:www.example.com @ads\nkeyword:exam\n"
             f"regexp:{REGEX}\ncn.example.com @cn\n"
             "domain:Tele.Example.com @telemetry @ads  # trailing comment\n"),
    "wrapper": "include:base\nwrapper.example.org\n",
    "only-ads": "include:base @ads\n",
    "no-ads": "include:base @-ads\n",
    "ads-not-tel": "include:base @ads @-telemetry\n",
    "aff-src": "shared.example.io &aff-target\n",
    "empty": "# nothing here\n",
}
BASE = [Rule(D, "www.example.com"), Rule(S, "cn.example.com"), Rule(S, "example.com"),
        Rule(S, "tele.example.com"), Rule(K, "exam"), Rule(R, REGEX)]


class V2flyTest(unittest.TestCase):
    def setUp(self):
        self.out = v2fly.parse_dir(FILES, "v2fly:data")

    def test_names_include_attribute_variants_and_affiliation_targets(self):
        self.assertEqual(sorted(self.out), sorted([
            "base", "base@ads", "base@cn", "base@telemetry",
            "wrapper", "wrapper@ads", "wrapper@cn", "wrapper@telemetry",
            "only-ads", "only-ads@ads", "only-ads@telemetry",
            "no-ads", "no-ads@cn", "ads-not-tel", "ads-not-tel@ads",
            "aff-src", "aff-target"]))

    def test_rule_types_and_full_list(self):
        self.assertEqual(self.out["base"].rules, sort_rules(BASE))

    def test_attribute_variant_keeps_only_tagged_rules(self):
        self.assertEqual(self.out["base@ads"].rules,
                         sort_rules([Rule(D, "www.example.com"), Rule(S, "tele.example.com")]))
        self.assertEqual(self.out["base@cn"].rules, (Rule(S, "cn.example.com"),))

    def test_include_and_selective_include(self):
        self.assertEqual(self.out["wrapper"].rules, sort_rules(BASE + [Rule(S, "wrapper.example.org")]))
        self.assertEqual(self.out["only-ads"].rules, self.out["base@ads"].rules)
        self.assertEqual(self.out["no-ads"].rules, sort_rules([
            Rule(S, "cn.example.com"), Rule(S, "example.com"), Rule(K, "exam"), Rule(R, REGEX)]))
        self.assertEqual(self.out["ads-not-tel"].rules, (Rule(D, "www.example.com"),))

    def test_affiliation_adds_the_rule_to_the_target_list(self):
        self.assertEqual(self.out["aff-target"].rules, (Rule(S, "shared.example.io"),))
        self.assertEqual(self.out["aff-src"].rules, (Rule(S, "shared.example.io"),))

    def test_errors(self):
        cases = {
            "include:nope\n": "v2fly:data/x:1: include of unknown list 'nope'",
            "example.com junk\n": "v2fly:data/x:1: unexpected token 'junk'",
            "include:base &t\n": "v2fly:data/x:1: affiliation is not allowed on include",
        }
        for text, message in cases.items():
            with self.subTest(text=text), self.assertRaises(ParseError) as cm:
                v2fly.parse_dir({"base": "a.com\n", "x": text}, "v2fly:data")
            self.assertEqual(str(cm.exception), message)
        with self.assertRaisesRegex(ParseError, "include cycle"):
            v2fly.parse_dir({"a": "include:b\n", "b": "include:a\n"}, "v2fly:data")
        with self.assertRaises(ParseError):
            v2fly.parse_dir({"x": "exa_mple..com\n"}, "v2fly:data")

    def test_registered(self):
        self.assertIs(DIR_PARSERS["v2fly"], v2fly.parse_dir)

    def test_include_graph(self):
        from rr.parsers.v2fly import Include, include_graph
        files = {"a": "include:b\ninclude:c @ads\ninclude:d @-cn\nexample.com\n", "b": "b.example\n",
                 "c": "c.example @ads\n", "d": "d.example\n"}
        graph = include_graph(files, "v:data")
        self.assertEqual(graph["a"], (Include("b", False), Include("c", True, frozenset(["ads"])), Include("d", True)))
        self.assertEqual(graph["b"], ())
