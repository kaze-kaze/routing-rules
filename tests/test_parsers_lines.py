import unittest
from rr.model import Kind, ParseError, Rule, sort_rules
from rr.parsers import FILE_PARSERS, cidr, dnsmasq, domainset, surge

LOGICAL = "((DOMAIN-SUFFIX,sharepoint.com),(SRC-IP,10.0.0.0/8))"
SURGE = "\r\n".join([
    "﻿# > Telegram", "// second comment style", "; third comment style", "",
    "DOMAIN-SUFFIX,Telegram.org", "DOMAIN,api.telegram.org,extended-matching",
    "IP-CIDR,91.108.4.0/22,no-resolve", "IP-CIDR6,2001:67c:4e8::/48,no-resolve",
    "IP-ASN,AS62041,no-resolve", "DOMAIN-KEYWORD,telegram", "DOMAIN-WILDCARD,dl-*.mypikpak.com",
    "DOMAIN-REGEX,^re[0-9]+\\.example\\.net$", "PROCESS-NAME,Telegram", "USER-AGENT,Naver TV*",
    "URL-REGEX,^https?://a\\.example\\.com/x,y", "DEST-PORT,7680", f"AND,{LOGICAL}", ""])
WANT = sort_rules([
    Rule(Kind.DOMAIN_SUFFIX, "telegram.org"), Rule(Kind.DOMAIN, "api.telegram.org"),
    Rule(Kind.IP_CIDR, "91.108.4.0/22", True), Rule(Kind.IP_CIDR6, "2001:67c:4e8::/48", True),
    Rule(Kind.IP_ASN, "62041", True), Rule(Kind.DOMAIN_KEYWORD, "telegram"),
    Rule(Kind.DOMAIN_WILDCARD, "dl-*.mypikpak.com"),
    Rule(Kind.DOMAIN_REGEX, "^re[0-9]+\\.example\\.net$"), Rule(Kind.PROCESS_NAME, "Telegram"),
    Rule(Kind.USER_AGENT, "Naver TV*"), Rule(Kind.URL_REGEX, "^https?://a\\.example\\.com/x,y"),
    Rule(Kind.DEST_PORT, "7680"), Rule(Kind.AND, LOGICAL)])


class SurgeTest(unittest.TestCase):
    def test_every_kind_with_bom_and_crlf(self):
        result = surge.parse(SURGE, "t:x.list")
        self.assertEqual(result.rules, WANT)
        self.assertEqual(result.notes, {})

    def test_lf_and_crlf_give_the_same_result(self):
        self.assertEqual(surge.parse(SURGE.replace("\r\n", "\n"), "t:x.list").rules, WANT)

    def test_errors_carry_location(self):
        cases = {"# c\nGEOIP,CN\n": "t:x.list:2: unknown rule type 'GEOIP'",
                 "IP-CIDR,1.2.3.0/24,foo\n": "t:x.list:1: unknown option 'foo'"}
        for text, message in cases.items():
            with self.subTest(text=text), self.assertRaises(ParseError) as cm:
                surge.parse(text, "t:x.list")
            self.assertEqual(str(cm.exception), message)
        for text in ["DOMAIN-SUFFIX,exa mple.com\n", "DOMAIN-SUFFIX\n", "DOMAIN,a.com,b.com\n"]:
            with self.subTest(text=text), self.assertRaises(ParseError):
                surge.parse(text, "t:x.list")

    def test_a_logical_rule_with_a_bad_sub_rule_is_an_error_with_its_location(self):
        with self.assertRaises(ParseError) as cm:
            surge.parse("DOMAIN,a.com\nAND,((DEST-PORT,invalid),(DOMAIN,a.com))\n", "t:x.list")
        self.assertIn("t:x.list:2: ", str(cm.exception))
        self.assertIn("DEST-PORT,invalid", str(cm.exception))

    def test_trailing_options_are_not_part_of_the_value(self):
        text = ("PROCESS-NAME,Thunder,extended-matching\n"
                "URL-REGEX,^a{1,3}$,extended-matching\n"
                "DOMAIN-REGEX,^b{2,3}\\.example\\.com$,extended-matching,no-resolve\n"
                "USER-AGENT,Foo*\n")
        self.assertEqual(surge.parse(text, "t:x.list").rules, sort_rules([
            Rule(Kind.PROCESS_NAME, "Thunder"), Rule(Kind.URL_REGEX, "^a{1,3}$"),
            Rule(Kind.DOMAIN_REGEX, "^b{2,3}\\.example\\.com$"), Rule(Kind.USER_AGENT, "Foo*")]))

    def test_no_resolve_is_kept_on_ip_rules_exactly_as_upstream_wrote_it(self):
        # The two lists of one upstream differ in nothing but this: one resolves, the other does not.
        resolving = "IP-CIDR,24.199.123.28/32\nIP-CIDR6,2001:db8::/32\nIP-ASN,14061\n"
        literal = ("IP-CIDR,24.199.123.28/32,no-resolve\nIP-CIDR6,2001:db8::/32 , no-resolve\n"
                   "IP-ASN,14061,extended-matching,no-resolve\n")
        self.assertEqual(surge.parse(resolving, "t:x.list").rules, (
            Rule(Kind.IP_CIDR, "24.199.123.28/32"), Rule(Kind.IP_CIDR6, "2001:db8::/32"), Rule(Kind.IP_ASN, "14061")))
        self.assertEqual(surge.parse(literal, "t:x.list").rules, (
            Rule(Kind.IP_CIDR, "24.199.123.28/32", True), Rule(Kind.IP_CIDR6, "2001:db8::/32", True),
            Rule(Kind.IP_ASN, "14061", True)))
        # Both spellings in one list are two rules.
        both = surge.parse("IP-CIDR,10.0.0.0/8,no-resolve\nIP-CIDR,10.0.0.0/8\n", "t:x.list").rules
        self.assertEqual(both, (Rule(Kind.IP_CIDR, "10.0.0.0/8"), Rule(Kind.IP_CIDR, "10.0.0.0/8", True)))

    def test_no_resolve_on_a_rule_that_is_not_about_addresses_is_dropped_as_before(self):
        text = "DOMAIN,a.com,no-resolve\nPROCESS-NAME,Thunder,no-resolve\nDEST-PORT,80,no-resolve\n"
        self.assertEqual(surge.parse(text, "t:x.list").rules, sort_rules([
            Rule(Kind.DOMAIN, "a.com"), Rule(Kind.PROCESS_NAME, "Thunder"), Rule(Kind.DEST_PORT, "80")]))

    def test_unknown_options_on_process_name_and_user_agent_are_errors(self):
        cases = {"USER-AGENT,Foo*,PROXY\n": "t:x.list:1: unknown option 'PROXY'",
                 "PROCESS-NAME,Thunder,nope\n": "t:x.list:1: unknown option 'nope'"}
        for text, message in cases.items():
            with self.subTest(text=text), self.assertRaises(ParseError) as cm:
                surge.parse(text, "t:x.list")
            self.assertEqual(str(cm.exception), message)


class OtherLineParsersTest(unittest.TestCase):
    def test_domainset(self):
        result = domainset.parse("# c\n.esm.sh\n0x0.st\n", "t:cdn.conf")
        self.assertEqual(result.rules, (Rule(Kind.DOMAIN, "0x0.st"), Rule(Kind.DOMAIN_SUFFIX, "esm.sh")))

    def test_dnsmasq(self):
        text = "# c\nserver=/qq.com/114.114.114.114\nserver=/Example.CN/114.114.114.114\n"
        self.assertEqual(dnsmasq.parse(text, "t:a.conf").rules,
                         (Rule(Kind.DOMAIN_SUFFIX, "example.cn"), Rule(Kind.DOMAIN_SUFFIX, "qq.com")))
        with self.assertRaises(ParseError) as cm:
            dnsmasq.parse("address=/x.com/1.1.1.1\n", "t:a.conf")
        self.assertEqual(str(cm.exception), "t:a.conf:1: not a server=/domain/dns line")

    def test_cidr(self):
        self.assertEqual(cidr.parse("# c\n1.0.1.0/24\n2001:250::/35\n", "t:china.txt").rules,
                         (Rule(Kind.IP_CIDR, "1.0.1.0/24"), Rule(Kind.IP_CIDR6, "2001:250::/35")))
        with self.assertRaises(ParseError):
            cidr.parse("4134\n", "t:asns.txt")

    def test_a_plain_network_list_knows_no_option_so_its_networks_resolve(self):
        rules = cidr.parse("1.0.1.0/24\n2001:250::/35\n", "t:china.txt").rules
        self.assertEqual([rule.no_resolve for rule in rules], [False, False])
        with self.assertRaises(ParseError):
            cidr.parse("1.0.1.0/24,no-resolve\n", "t:china.txt")

    def test_registry(self):
        self.assertLessEqual({"surge", "domainset", "dnsmasq", "cidr"}, set(FILE_PARSERS))
