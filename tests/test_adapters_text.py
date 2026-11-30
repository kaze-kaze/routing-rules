import unittest
from rr.adapters import CAPS, mihomo, split_supported, surge
from rr.model import Kind, Rule, RuleSet, sort_rules

LOGICAL = "((DOMAIN-SUFFIX,sharepoint.com),(SRC-IP,10.0.0.0/8))"
REGEX = "^re[0-9]+\\.example\\.net$"
MIX = RuleSet(name="upstream/t/mix", source="t", origin="mix.list", rules=sort_rules([
    Rule(Kind.DOMAIN, "api.example.com"), Rule(Kind.DOMAIN_SUFFIX, "example.com"),
    Rule(Kind.DOMAIN_KEYWORD, "exam"), Rule(Kind.DOMAIN_WILDCARD, "dl-*.example.com"),
    Rule(Kind.DOMAIN_REGEX, REGEX), Rule(Kind.IP_CIDR, "203.0.113.0/24", True),
    Rule(Kind.IP_CIDR6, "2001:db8::/32", True), Rule(Kind.IP_ASN, "13335", True),
    Rule(Kind.PROCESS_NAME, "Telegram"), Rule(Kind.USER_AGENT, "Naver TV*"),
    Rule(Kind.URL_REGEX, "^https?://x"), Rule(Kind.DEST_PORT, "7680"), Rule(Kind.AND, LOGICAL)]))
REGEX_ONLY = RuleSet(name="upstream/t/re", source="t", origin="re.list",
                     rules=(Rule(Kind.DOMAIN_REGEX, REGEX),))
HEAD = "# name: upstream/t/mix\n# origin: t:mix.list\n# license: MIT\n"
MERGED = RuleSet(name="streaming/netflix", source="", origin="", layer="merged",
                 credits=(("dler", "NONE"), ("v2fly", "MIT")),
                 rules=sort_rules([Rule(Kind.DOMAIN_SUFFIX, "netflix.com"), Rule(Kind.IP_CIDR, "45.57.0.0/17", True)]))
# One upstream list in which some networks resolve and some do not, and one network is written both ways.
BOTH = RuleSet(name="upstream/t/both", source="t", origin="both.list", rules=sort_rules([
    Rule(Kind.IP_CIDR, "10.0.0.0/25"), Rule(Kind.IP_CIDR, "10.0.0.0/25", True),
    Rule(Kind.IP_CIDR, "10.0.0.128/25", True), Rule(Kind.IP_CIDR6, "2001:db8::/32"),
    Rule(Kind.IP_ASN, "13335"), Rule(Kind.IP_ASN, "62041", True)]))


class TextAdaptersTest(unittest.TestCase):
    def test_surge_exact_output(self):
        out = surge.emit_all([MIX], {"t": "MIT"})
        self.assertEqual(out.files, {"surge/upstream/t/mix.list": (
            HEAD + "# rules: 12\n"
            "DOMAIN,api.example.com\nDOMAIN-SUFFIX,example.com\nDOMAIN-KEYWORD,exam\n"
            "DOMAIN-WILDCARD,dl-*.example.com\n"
            "IP-CIDR,203.0.113.0/24,no-resolve\nIP-CIDR6,2001:db8::/32,no-resolve\n"
            "IP-ASN,13335,no-resolve\nPROCESS-NAME,Telegram\nUSER-AGENT,Naver TV*\n"
            "URL-REGEX,^https?://x\nDEST-PORT,7680\n" f"AND,{LOGICAL}\n").encode()})
        self.assertEqual(out.refs, {"upstream/t/mix": {"path": "surge/upstream/t/mix.list"}})
        self.assertEqual(out.omitted, {"upstream/t/mix": {"DOMAIN-REGEX": 1}})

    def test_mihomo_exact_output(self):
        out = mihomo.emit_all([MIX], {"t": "MIT"})
        self.assertEqual(out.files, {"mihomo/upstream/t/mix.list": (
            HEAD + "# rules: 10\n"
            "DOMAIN,api.example.com\nDOMAIN-SUFFIX,example.com\nDOMAIN-KEYWORD,exam\n"
            "DOMAIN-WILDCARD,dl-*.example.com\n" f"DOMAIN-REGEX,{REGEX}\n"
            "IP-CIDR,203.0.113.0/24,no-resolve\nIP-CIDR6,2001:db8::/32,no-resolve\n"
            "IP-ASN,13335,no-resolve\nPROCESS-NAME,Telegram\nDST-PORT,7680\n").encode()})
        self.assertEqual(out.omitted, {"upstream/t/mix": {"USER-AGENT": 1, "URL-REGEX": 1, "AND": 1}})

    def test_no_resolve_is_written_only_where_the_rule_says_so(self):
        head = "# name: upstream/t/both\n# origin: t:both.list\n# license: MIT\n# rules: 6\n"
        body = ("IP-CIDR,10.0.0.0/25\nIP-CIDR,10.0.0.0/25,no-resolve\nIP-CIDR,10.0.0.128/25,no-resolve\n"
                "IP-CIDR6,2001:db8::/32\nIP-ASN,13335\nIP-ASN,62041,no-resolve\n")
        for adapter in (surge, mihomo):
            with self.subTest(adapter=adapter.NAME):
                out = adapter.emit_all([BOTH], {"t": "MIT"})
                self.assertEqual(out.files[f"{adapter.NAME}/upstream/t/both.list"].decode(), head + body)
                self.assertEqual(out.omitted, {})

    def test_nothing_expressible_means_no_file_and_no_ref(self):
        out = surge.emit_all([REGEX_ONLY], {"t": "MIT"})
        self.assertEqual((out.files, out.refs), ({}, {}))
        self.assertEqual(out.omitted, {"upstream/t/re": {"DOMAIN-REGEX": 1}})

    def test_fully_supported_ruleset_has_no_omitted_entry(self):
        out = mihomo.emit_all([REGEX_ONLY], {"t": "MIT"})
        self.assertEqual(out.omitted, {})
        self.assertIn("mihomo/upstream/t/re.list", out.files)

    def test_split_supported_and_caps(self):
        kept, omitted = split_supported(MIX, CAPS["xray"])
        self.assertEqual(len(kept), 7)
        self.assertEqual(omitted, {"IP-ASN": 1, "PROCESS-NAME": 1, "USER-AGENT": 1,
                                   "URL-REGEX": 1, "DEST-PORT": 1, "AND": 1})
        self.assertEqual(set(CAPS), {"surge", "mihomo", "sing-box", "xray"})
        self.assertNotIn(Kind.DOMAIN_REGEX, CAPS["surge"])
        self.assertNotIn(Kind.IP_ASN, CAPS["sing-box"])

    def test_a_rule_set_with_its_own_license_says_so_in_the_header(self):
        own = RuleSet(name="upstream/t/own", source="t", origin="own.list", license="CC-BY-SA-2.0",
                      rules=(Rule(Kind.DOMAIN, "a.com"),))
        for adapter in (surge, mihomo):
            with self.subTest(adapter=adapter.NAME):
                text = adapter.emit_all([own], {"t": "MIT"}).files[f"{adapter.NAME}/upstream/t/own.list"].decode()
                self.assertIn("# license: CC-BY-SA-2.0\n", text)
                self.assertNotIn("MIT", text)

    def test_process_names_with_wildcards(self):
        procs = RuleSet(name="upstream/t/procs", source="t", origin="procs.list", rules=sort_rules([
            Rule(Kind.PROCESS_NAME, "Telegram"), Rule(Kind.PROCESS_NAME, "qbittorrent*"),
            Rule(Kind.PROCESS_NAME, "foo?bar")]))
        body = "# name: upstream/t/procs\n# origin: t:procs.list\n# license: MIT\n# rules: 3\n"
        out = mihomo.emit_all([procs], {"t": "MIT"})
        self.assertEqual(out.files["mihomo/upstream/t/procs.list"].decode(), body + (
            "PROCESS-NAME,Telegram\nPROCESS-NAME-WILDCARD,foo?bar\nPROCESS-NAME-WILDCARD,qbittorrent*\n"))
        self.assertEqual(out.omitted, {})
        out = surge.emit_all([procs], {"t": "MIT"})         # Surge takes patterns in PROCESS-NAME itself
        self.assertEqual(out.files["surge/upstream/t/procs.list"].decode(), body + (
            "PROCESS-NAME,Telegram\nPROCESS-NAME,foo?bar\nPROCESS-NAME,qbittorrent*\n"))

    def test_merged_rule_sets_get_a_sources_line_and_a_folder_path(self):
        out = surge.emit_all([MERGED], {})
        self.assertEqual(out.refs, {"streaming/netflix": {"path": "surge/streaming/netflix.list"}})
        self.assertEqual(out.files["surge/streaming/netflix.list"].decode(),
                         "# name: streaming/netflix\n"
                         "# sources: dler (NONE), v2fly (MIT)\n"
                         "# rules: 2\n"
                         "DOMAIN-SUFFIX,netflix.com\n"
                         "IP-CIDR,45.57.0.0/17,no-resolve\n")
