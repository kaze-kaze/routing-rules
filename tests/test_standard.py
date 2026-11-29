import unittest
from rr.model import Kind, ParseError, Rule, RuleSet, sort_rules
from rr.standard import dump_standard, load_standard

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
