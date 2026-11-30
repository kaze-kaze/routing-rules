import unittest
from rr.model import Kind, ParseError, Rule, RuleError, RuleSet, sort_rules
from rr.standard import dump_standard, load_standard, parse_rule

LOGICAL = "((DOMAIN-SUFFIX,sharepoint.com),(SRC-IP,10.0.0.0/8))"
RS = RuleSet(name="upstream/dler/telegram", source="dler",
             origin="Surge/Surge 3/Provider/Telegram.list",
             rules=sort_rules([Rule(Kind.DOMAIN_SUFFIX, "telegram.org"),
                               Rule(Kind.IP_CIDR, "91.108.4.0/22"), Rule(Kind.AND, LOGICAL)]))
TEXT = ("# name: upstream/dler/telegram\n"
        "# layer: upstream\n"
        "# origin: dler:Surge/Surge 3/Provider/Telegram.list\n"
        "# license: NONE\n"
        "# rules: 3\n"
        "DOMAIN-SUFFIX,telegram.org\n"
        "IP-CIDR,91.108.4.0/22\n"
        f"AND,{LOGICAL}\n")


class StandardTest(unittest.TestCase):
    def test_dump_is_exact(self):
        self.assertEqual(dump_standard(RS, license="NONE"), TEXT)

    def test_round_trip(self):
        self.assertEqual(load_standard(TEXT, "x"), RS.rules)

    def test_load_rejects_unknown_kind_and_bad_value(self):
        with self.assertRaises(ParseError) as cm:
            load_standard("# c\nGEOIP,CN\n", "std:x")
        self.assertEqual(str(cm.exception), "std:x:2: unknown rule type 'GEOIP'")
        with self.assertRaises(ParseError):
            load_standard("DOMAIN-SUFFIX,exa mple.com\n", "std:x")
        with self.assertRaises(ParseError):
            load_standard("DOMAIN-SUFFIX\n", "std:x")


class NoResolveTest(unittest.TestCase):
    """An IP rule that must not make the program look a name up ends in ',no-resolve'."""

    RULES = sort_rules([Rule(Kind.IP_CIDR, "10.0.0.0/8"), Rule(Kind.IP_CIDR, "10.0.0.0/8", True),
                        Rule(Kind.IP_CIDR6, "2001:db8::/32", True), Rule(Kind.IP_ASN, "13335"),
                        Rule(Kind.IP_ASN, "62041", True), Rule(Kind.URL_REGEX, "^https://a/x,no-resolve")])
    LINES = ("IP-CIDR,10.0.0.0/8\nIP-CIDR,10.0.0.0/8,no-resolve\nIP-CIDR6,2001:db8::/32,no-resolve\n"
             "IP-ASN,13335\nIP-ASN,62041,no-resolve\nURL-REGEX,^https://a/x,no-resolve\n")

    def test_dump_writes_the_option_and_counts_every_line(self):
        rs = RuleSet(name="upstream/x/ip", source="x", origin="ip.list", rules=self.RULES)
        self.assertEqual(dump_standard(rs, license="MIT"),
                         "# name: upstream/x/ip\n# layer: upstream\n# origin: x:ip.list\n# license: MIT\n"
                         "# rules: 6\n" + self.LINES)

    def test_round_trip_keeps_the_option(self):
        self.assertEqual(load_standard(self.LINES, "x"), self.RULES)
        self.assertEqual([str(rule) + "\n" for rule in load_standard(self.LINES, "x")],
                         self.LINES.splitlines(keepends=True))

    def test_the_option_belongs_to_ip_rules_only_and_nothing_else_may_follow_one(self):
        for bad in ["DOMAIN-SUFFIX,a.com,no-resolve", "DEST-PORT,80,no-resolve", "IP-CIDR,10.0.0.0/8,extended-matching",
                    "IP-CIDR,10.0.0.0/8,no-resolve,no-resolve", "IP-ASN,13335,", "IP-CIDR,10.0.0.0/8,NO-RESOLVE"]:
            with self.subTest(bad=bad), self.assertRaises(ParseError):
                load_standard(bad + "\n", "std:x")

    def test_one_line(self):
        self.assertEqual(parse_rule("IP-CIDR,10.0.0.0/8,no-resolve"), Rule(Kind.IP_CIDR, "10.0.0.0/8", True))
        self.assertEqual(parse_rule("IP-CIDR, 10.0.0.0/8 "), Rule(Kind.IP_CIDR, "10.0.0.0/8"))
        self.assertEqual(parse_rule("DOMAIN,A.com"), Rule(Kind.DOMAIN, "a.com"))
        for bad, message in [("GEOIP,CN", "unknown rule type 'GEOIP'"), ("DOMAIN", "missing value after 'DOMAIN'")]:
            with self.subTest(bad=bad), self.assertRaisesRegex(RuleError, message):
                parse_rule(bad)


MERGED = RuleSet(name="streaming/netflix", source="", origin="", layer="merged",
                 credits=(("dler", "NONE"), ("v2fly", "MIT")),
                 rules=sort_rules([Rule(Kind.DOMAIN_SUFFIX, "netflix.com"), Rule(Kind.IP_CIDR, "45.57.0.0/17")]))


class MultiSourceTest(unittest.TestCase):
    def test_license_of_a_merged_rule_set(self):
        self.assertEqual(MERGED.license_in({}), "MIT + NONE")

    def test_header_lists_every_source_with_its_license(self):
        self.assertEqual(dump_standard(MERGED, license=MERGED.license_in({})),
                         "# name: streaming/netflix\n"
                         "# layer: merged\n"
                         "# sources: dler (NONE), v2fly (MIT)\n"
                         "# rules: 2\n"
                         "DOMAIN-SUFFIX,netflix.com\n"
                         "IP-CIDR,45.57.0.0/17\n")
