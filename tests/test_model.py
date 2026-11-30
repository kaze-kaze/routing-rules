import unittest
from rr.model import Kind, ParseError, Rule, RuleError, RuleSet, make_rule, sort_rules

D, S, K, W, R = Kind.DOMAIN, Kind.DOMAIN_SUFFIX, Kind.DOMAIN_KEYWORD, Kind.DOMAIN_WILDCARD, Kind.DOMAIN_REGEX


class MakeRuleTest(unittest.TestCase):
    def test_kind_order_is_the_standard_order(self):
        self.assertEqual([k.value for k in Kind], [
            "DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD", "DOMAIN-WILDCARD", "DOMAIN-REGEX",
            "IP-CIDR", "IP-CIDR6", "IP-ASN", "PROCESS-NAME", "USER-AGENT", "URL-REGEX",
            "DEST-PORT", "AND"])

    def test_domain_is_lowercased_and_trailing_dot_removed(self):
        self.assertEqual(make_rule(S, " XiaoQiang ").value, "xiaoqiang")
        self.assertEqual(make_rule(D, "Api.Example.COM.").value, "api.example.com")

    def test_domain_accepts_underscore_ip_literal_and_idn(self):
        self.assertEqual(make_rule(D, "_dmarc.example.com").value, "_dmarc.example.com")
        self.assertEqual(make_rule(D, "118.89.204.198").value, "118.89.204.198")
        self.assertEqual(make_rule(S, "例子.中国").value, "xn--fsqu00a.xn--fiqs8s")

    def test_domain_rejects_bad_syntax(self):
        for bad in ["", ".example.com", "a..b", "exa mple.com", "example.com/path",
                    "*.example.com", "-a.example.com", "a" * 64 + ".com"]:
            with self.subTest(bad=bad), self.assertRaises(RuleError):
                make_rule(S, bad)

    def test_keyword_and_wildcard(self):
        self.assertEqual(make_rule(K, "OpenAI").value, "openai")
        self.assertEqual(make_rule(W, "CDN-msp?.18comic.VIP").value, "cdn-msp?.18comic.vip")
        self.assertEqual(make_rule(W, "Video-Thumbnail2.FC2.com").value, "video-thumbnail2.fc2.com")
        with self.assertRaises(RuleError):
            make_rule(W, "bad pattern*.example.com")
        with self.assertRaises(RuleError):
            make_rule(K, "has space")

    def test_cidr_is_canonical_and_family_checked(self):
        self.assertEqual(make_rule(Kind.IP_CIDR, "1.2.3.4").value, "1.2.3.4/32")
        self.assertEqual(make_rule(Kind.IP_CIDR6, "2001:0DB8::/32").value, "2001:db8::/32")
        for kind, bad in [(Kind.IP_CIDR, "1.2.3.4/24"), (Kind.IP_CIDR, "2001:db8::/32"),
                          (Kind.IP_CIDR6, "1.2.3.0/24"), (Kind.IP_CIDR, "nope")]:
            with self.subTest(bad=bad), self.assertRaises(RuleError):
                make_rule(kind, bad)

    def test_asn_port_and_verbatim_kinds(self):
        self.assertEqual(make_rule(Kind.IP_ASN, "AS13335").value, "13335")
        self.assertEqual(make_rule(Kind.DEST_PORT, "7680").value, "7680")
        self.assertEqual(make_rule(Kind.DEST_PORT, "1000-2000").value, "1000-2000")
        self.assertEqual(make_rule(Kind.USER_AGENT, " Naver TV* ").value, "Naver TV*")
        self.assertEqual(make_rule(R, r"^re[0-9]+\.example\.net$").value, r"^re[0-9]+\.example\.net$")
        logical = "((DOMAIN-SUFFIX,sharepoint.com),(SRC-IP,10.0.0.0/8))"
        self.assertEqual(make_rule(Kind.AND, logical).value, logical)
        for kind, bad in [(Kind.IP_ASN, "0"), (Kind.IP_ASN, "x1"), (Kind.DEST_PORT, "70000"),
                          (Kind.DEST_PORT, "2000-1000"), (Kind.PROCESS_NAME, " "),
                          (Kind.AND, "((DOMAIN,a.com)"), (R, "")]:
            with self.subTest(kind=kind, bad=bad), self.assertRaises(RuleError):
                make_rule(kind, bad)

    def test_logical_rules_are_checked_for_structure_and_sub_rule_types(self):
        for good in ["((DOMAIN-SUFFIX,sharepoint.com),(PROCESS-NAME,*CloudMounter))",
                     "((NOT,((DEST-PORT,21))),(NOT,((DEST-PORT,22))))",
                     "((OR,((DOMAIN,a.com),(DOMAIN-KEYWORD,b))),(SRC-IP,10.0.0.0/8))",
                     "((USER-AGENT,Foo (bar)*),(IP-CIDR,10.0.0.0/8))"]:
            with self.subTest(good=good):
                self.assertEqual(make_rule(Kind.AND, f" {good} ").value, good)
        for bad in ["((FOO,bar),(NOPE,1))", "(())(())", "((DOMAIN,a.com))x", "((DOMAIN,a.com),)",
                    "((DOMAIN,))", "((NOT,(DEST-PORT,21)))", "((DOMAIN,a.com)(DOMAIN,b.com))",
                    "((URL-REGEX,^https://a))", "((DOMAIN,a.com),(GEOIP,CN))"]:
            with self.subTest(bad=bad), self.assertRaises(RuleError):
                make_rule(Kind.AND, bad)

    def test_the_value_of_a_sub_rule_is_checked_like_that_of_a_rule_of_its_type(self):
        # Surge skips a line it cannot read and the other programs get no logical rules at all,
        # so nothing downstream would notice a port that is no port.
        for bad in ["((DEST-PORT,invalid),(DOMAIN,a.com))", "((DEST-PORT,70000),(DOMAIN,a.com))",
                    "((DEST-PORT,2000-1000))", "((IP-CIDR,300.0.0.0/8),(DEST-PORT,443))",
                    "((IP-CIDR,10.0.0.1/8),(DEST-PORT,443))", "((IP-CIDR6,10.0.0.0/8))", "((IP-CIDR,2001:db8::/32))",
                    "((IP-ASN,x1))", "((IP-ASN,0))", "((DOMAIN-SUFFIX,exa mple.com))", "((DOMAIN,a..b))",
                    "((DOMAIN-KEYWORD,has space))", "((DOMAIN-WILDCARD,bad pattern*))", "((PROCESS-NAME, ))",
                    "((NOT,((DEST-PORT,http))))", "((OR,((DOMAIN,a.com),(IP-CIDR,nope))),(DEST-PORT,443))",
                    "((DOMAIN,a.com),(NOT,((OR,((DEST-PORT,1),(DEST-PORT,0))))))"]:
            with self.subTest(bad=bad), self.assertRaises(RuleError):
                make_rule(Kind.AND, bad)
        with self.assertRaisesRegex(RuleError, r"sub-rule DEST-PORT,invalid: invalid port 'invalid'"):
            make_rule(Kind.AND, "((DEST-PORT,invalid),(DOMAIN,a.com))")

    def test_a_sub_rule_may_carry_the_options_a_rule_may_and_is_kept_as_written(self):
        for good in ["((IP-CIDR,10.0.0.0/8,no-resolve),(DEST-PORT,443))", "((IP-ASN,AS13335,no-resolve))",
                     "((DOMAIN,a.com,extended-matching),(DEST-PORT,443))",
                     "((DOMAIN-SUFFIX,SharePoint.com),(DEST-PORT,1000-2000))",   # not rewritten, only checked
                     "((DOMAIN-SUFFIX, sharepoint.com),(PROCESS-NAME,*CloudMounter))"]:
            with self.subTest(good=good):
                self.assertEqual(make_rule(Kind.AND, good).value, good)
        for bad in ["((IP-CIDR,10.0.0.0/8,nope))", "((DOMAIN,a.com,b.com))", "((DEST-PORT,443,))"]:
            with self.subTest(bad=bad), self.assertRaises(RuleError):
                make_rule(Kind.AND, bad)

    def test_a_sub_rule_of_a_type_that_is_no_rule_type_here_only_needs_a_value(self):
        for good in ["((DOMAIN,a.com),(SRC-IP,10.0.0.0/8))", "((DOMAIN,a.com),(SRC-IP,192.168.1.110))",
                     "((SRC-IP,anything that is written there))"]:
            with self.subTest(good=good):
                self.assertEqual(make_rule(Kind.AND, good).value, good)
        with self.assertRaises(RuleError):
            make_rule(Kind.AND, "((SRC-IP,))")

    def test_logical_rule_error_names_the_sub_rule_type(self):
        with self.assertRaisesRegex(RuleError, "'FOO'"):
            make_rule(Kind.AND, "((FOO,bar),(NOPE,1))")
        with self.assertRaisesRegex(RuleError, "'GEOIP'"):
            make_rule(Kind.AND, "((DOMAIN,a.com),(NOT,((GEOIP,CN))))")


class NoResolveTest(unittest.TestCase):
    """Whether an IP rule may make the program look a host name up is part of the rule."""

    IP = [(Kind.IP_CIDR, "10.0.0.0/8"), (Kind.IP_CIDR6, "2001:db8::/32"), (Kind.IP_ASN, "13335")]

    def test_an_ip_rule_resolves_unless_it_says_no_resolve(self):
        for kind, value in self.IP:
            with self.subTest(kind=kind):
                plain, literal = make_rule(kind, value), make_rule(kind, value, no_resolve=True)
                self.assertFalse(plain.no_resolve)
                self.assertTrue(literal.no_resolve)
                self.assertEqual(plain, Rule(kind, value))
                self.assertNotEqual(plain, literal)             # two rules: they match different requests
                self.assertEqual(len({plain, literal, Rule(kind, value, True)}), 2)

    def test_no_other_kind_can_be_no_resolve(self):
        for kind, value in [(D, "a.com"), (S, "a.com"), (K, "a"), (W, "*.a.com"), (R, "^a$"),
                            (Kind.PROCESS_NAME, "a"), (Kind.USER_AGENT, "a"), (Kind.URL_REGEX, "^a"),
                            (Kind.DEST_PORT, "80"), (Kind.AND, "((DOMAIN,a.com),(DEST-PORT,80))")]:
            with self.subTest(kind=kind):
                with self.assertRaises(RuleError):
                    make_rule(kind, value, no_resolve=True)
                with self.assertRaises(RuleError):
                    Rule(kind, value, True)

    def test_a_rule_prints_as_its_line_in_the_standard_format(self):
        self.assertEqual(str(Rule(Kind.IP_CIDR, "10.0.0.0/8")), "IP-CIDR,10.0.0.0/8")
        self.assertEqual(str(Rule(Kind.IP_CIDR, "10.0.0.0/8", True)), "IP-CIDR,10.0.0.0/8,no-resolve")
        self.assertEqual(str(Rule(Kind.IP_ASN, "13335", True)), "IP-ASN,13335,no-resolve")
        self.assertEqual(str(Rule(S, "a.com")), "DOMAIN-SUFFIX,a.com")

    def test_the_two_spellings_of_one_network_sort_next_to_each_other_the_resolving_one_first(self):
        rules = [Rule(Kind.IP_CIDR, "10.0.0.0/8", True), Rule(Kind.IP_CIDR, "9.0.0.0/8", True),
                 Rule(Kind.IP_CIDR, "10.0.0.0/8"), Rule(Kind.IP_CIDR, "10.0.0.0/8", True)]
        self.assertEqual(sort_rules(rules), (Rule(Kind.IP_CIDR, "10.0.0.0/8"), Rule(Kind.IP_CIDR, "10.0.0.0/8", True),
                                             Rule(Kind.IP_CIDR, "9.0.0.0/8", True)))


class SortAndSetTest(unittest.TestCase):
    RULES = [Rule(Kind.IP_CIDR, "1.0.0.0/8"), Rule(S, "b.com"), Rule(D, "z.com"),
             Rule(S, "a.com"), Rule(S, "b.com")]

    def test_sort_rules_dedupes_and_orders_by_kind_then_value(self):
        self.assertEqual(sort_rules(self.RULES), (
            Rule(D, "z.com"), Rule(S, "a.com"), Rule(S, "b.com"), Rule(Kind.IP_CIDR, "1.0.0.0/8")))

    def test_ruleset_counts(self):
        rs = RuleSet(name="upstream/x/y", source="x", origin="y.list", rules=sort_rules(self.RULES))
        self.assertEqual(rs.counts(), {"DOMAIN": 1, "DOMAIN-SUFFIX": 2, "IP-CIDR": 1})
        self.assertEqual(list(rs.counts()), ["DOMAIN", "DOMAIN-SUFFIX", "IP-CIDR"])

    def test_counts_are_per_rule_so_both_spellings_of_a_network_count(self):
        rs = RuleSet(name="upstream/x/y", source="x", origin="y.list", rules=sort_rules([
            Rule(Kind.IP_CIDR, "1.0.0.0/8"), Rule(Kind.IP_CIDR, "1.0.0.0/8", True), Rule(Kind.IP_ASN, "1", True)]))
        self.assertEqual(rs.counts(), {"IP-CIDR": 2, "IP-ASN": 1})

    def test_parse_error_message(self):
        self.assertEqual(str(ParseError("dler:x.list", 2, "unknown rule type 'GEOIP'")),
                         "dler:x.list:2: unknown rule type 'GEOIP'")
