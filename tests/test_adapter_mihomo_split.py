import unittest
from rr.adapters import mihomo, mihomo_split
from rr.model import Kind, Rule, RuleSet, sort_rules

LOGICAL = "((DOMAIN-SUFFIX,sharepoint.com),(SRC-IP,10.0.0.0/8))"
REGEX = "^re[0-9]+\\.example\\.net$"
MIX = RuleSet(name="upstream/t/mix", source="t", origin="mix.list", rules=sort_rules([
    Rule(Kind.DOMAIN, "api.example.com"), Rule(Kind.DOMAIN_SUFFIX, "example.com"), Rule(Kind.DOMAIN_SUFFIX, "cn"),
    Rule(Kind.DOMAIN_KEYWORD, "exam"), Rule(Kind.DOMAIN_WILDCARD, "dl-*.example.com"),
    Rule(Kind.DOMAIN_REGEX, REGEX), Rule(Kind.IP_CIDR, "203.0.113.0/24", True), Rule(Kind.IP_CIDR, "10.0.0.0/8"),
    Rule(Kind.IP_CIDR6, "2001:db8::/32", True), Rule(Kind.IP_ASN, "13335", True),
    Rule(Kind.PROCESS_NAME, "Telegram"), Rule(Kind.PROCESS_NAME, "qbittorrent*"), Rule(Kind.USER_AGENT, "Naver TV*"),
    Rule(Kind.URL_REGEX, "^https?://x"), Rule(Kind.DEST_PORT, "7680"), Rule(Kind.AND, LOGICAL)]))
HEAD = "# name: upstream/t/mix\n# origin: t:mix.list\n# license: MIT\n"
PATHS = {name: f"{name}/upstream/t/mix.list" for name in mihomo_split.NAMES}


def ruleset(name, *rules):
    return RuleSet(name=f"upstream/t/{name}", source="t", origin=f"{name}.list", rules=sort_rules(rules))


def body(data):
    """The rule lines of a text file, without its header."""
    return [line for line in data.decode().splitlines() if not line.startswith("#")]


class MihomoSplitTest(unittest.TestCase):
    def test_exact_output(self):
        out = mihomo_split.emit_all([MIX], {"t": "MIT"})
        self.assertEqual(set(out), {"mihomo-domain", "mihomo-ipcidr", "mihomo-classical"})
        self.assertEqual(out["mihomo-domain"].files, {PATHS["mihomo-domain"]: (
            HEAD + "# rules: 3\napi.example.com\n+.cn\n+.example.com\n").encode()})
        self.assertEqual(out["mihomo-ipcidr"].files, {PATHS["mihomo-ipcidr"]: (
            HEAD + "# rules: 3\n10.0.0.0/8\n203.0.113.0/24\n2001:db8::/32\n").encode()})
        self.assertEqual(out["mihomo-classical"].files, {PATHS["mihomo-classical"]: (
            HEAD + "# rules: 6\n"
            "DOMAIN-KEYWORD,exam\nDOMAIN-WILDCARD,dl-*.example.com\n" f"DOMAIN-REGEX,{REGEX}\n"
            "IP-ASN,13335,no-resolve\nPROCESS-NAME,Telegram\nDST-PORT,7680\n").encode()})
        self.assertEqual(out["mihomo-domain"].refs, {"upstream/t/mix": {"path": PATHS["mihomo-domain"], "rules": 3}})
        self.assertEqual(out["mihomo-ipcidr"].refs, {"upstream/t/mix": {"path": PATHS["mihomo-ipcidr"], "rules": 3}})
        self.assertEqual(out["mihomo-classical"].refs,
                         {"upstream/t/mix": {"path": PATHS["mihomo-classical"], "rules": 6}})
        # What none of the three holds is counted once, under the classical file, in kind order.
        self.assertEqual((out["mihomo-domain"].omitted, out["mihomo-ipcidr"].omitted), ({}, {}))
        self.assertEqual(out["mihomo-classical"].omitted,
                         {"upstream/t/mix": {"PROCESS-NAME": 1, "USER-AGENT": 1, "URL-REGEX": 1, "AND": 1}})

    def test_the_three_files_and_omitted_add_up_to_the_whole_and_to_the_mihomo_file(self):
        out = mihomo_split.emit_all([MIX], {"t": "MIT"})
        split = sum(out[name].refs[MIX.name]["rules"] for name in mihomo_split.NAMES)
        self.assertEqual(split + sum(out["mihomo-classical"].omitted[MIX.name].values()), len(MIX.rules))
        whole = mihomo.emit_all([MIX], {"t": "MIT"}).files["mihomo/upstream/t/mix.list"]
        self.assertEqual(split, len(body(whole)) - 1)  # all but the one PROCESS-NAME-WILDCARD line

    def test_every_rule_set_gets_all_three_files_even_without_rules(self):
        asn = ruleset("asn", Rule(Kind.IP_ASN, "13335"))
        agent = ruleset("agent", Rule(Kind.USER_AGENT, "Naver TV*"))  # nothing mihomo can express
        out = mihomo_split.emit_all([asn, agent], {"t": "MIT"})
        for name in mihomo_split.NAMES:
            for rs in (asn, agent):
                with self.subTest(name=name, ruleset=rs.name):
                    path = f"{name}/{rs.name}.list"
                    self.assertIn(path, out[name].files)
                    self.assertEqual(out[name].refs[rs.name]["path"], path)
        self.assertEqual(out["mihomo-domain"].files["mihomo-domain/upstream/t/asn.list"].decode(),
                         "# name: upstream/t/asn\n# origin: t:asn.list\n# license: MIT\n# rules: 0\n")
        self.assertEqual([out[name].refs["upstream/t/asn"]["rules"] for name in mihomo_split.NAMES], [0, 0, 1])
        self.assertEqual([out[name].refs["upstream/t/agent"]["rules"] for name in mihomo_split.NAMES], [0, 0, 0])
        self.assertEqual(out["mihomo-classical"].omitted, {"upstream/t/agent": {"USER-AGENT": 1}})
        # The whole mihomo file of the second one is not made at all; the split files still are.
        self.assertNotIn("mihomo/upstream/t/agent.list", mihomo.emit_all([agent], {"t": "MIT"}).files)

    def test_networks_lose_no_resolve_and_one_network_is_one_line(self):
        both = ruleset("both", Rule(Kind.IP_CIDR, "10.0.0.0/25"), Rule(Kind.IP_CIDR, "10.0.0.0/25", True),
                       Rule(Kind.IP_CIDR, "10.0.0.128/25", True), Rule(Kind.IP_CIDR6, "2001:db8::/32", True),
                       Rule(Kind.IP_ASN, "62041", True))
        out = mihomo_split.emit_all([both], {"t": "MIT"})
        text = out["mihomo-ipcidr"].files["mihomo-ipcidr/upstream/t/both.list"]
        self.assertEqual(body(text), ["10.0.0.0/25", "10.0.0.128/25", "2001:db8::/32"])
        self.assertNotIn(b"no-resolve", text)
        self.assertEqual(out["mihomo-ipcidr"].refs["upstream/t/both"]["rules"], 3)
        self.assertEqual(out["mihomo-ipcidr"].omitted, {"upstream/t/both": {"IP-CIDR": 1}})
        # An AS number is no network: it stays in the classical file, with its option.
        self.assertEqual(body(out["mihomo-classical"].files["mihomo-classical/upstream/t/both.list"]),
                         ["IP-ASN,62041,no-resolve"])

    def test_a_network_merged_into_one_line_is_counted_so_the_files_add_up_to_the_whole(self):
        for kind, network in ((Kind.IP_CIDR, "10.0.0.0/25"), (Kind.IP_CIDR6, "2001:db8::/32")):
            with self.subTest(kind=kind.value):
                rs = ruleset("twice", Rule(kind, network), Rule(kind, network, True), Rule(Kind.DOMAIN, "a.com"))
                whole = body(mihomo.emit_all([rs], {"t": "MIT"}).files["mihomo/upstream/t/twice.list"])
                self.assertEqual(len(whole), 3)  # the network is there twice, once with no-resolve
                out = mihomo_split.emit_all([rs], {"t": "MIT"})
                self.assertEqual(body(out["mihomo-ipcidr"].files["mihomo-ipcidr/upstream/t/twice.list"]), [network])
                self.assertEqual(out["mihomo-ipcidr"].omitted, {"upstream/t/twice": {kind.value: 1}})
                self.assertEqual(out["mihomo-classical"].omitted, {})
                lines = sum(out[name].refs[rs.name]["rules"] for name in mihomo_split.NAMES)
                counted = sum(count for name in mihomo_split.NAMES
                              for count in out[name].omitted.get(rs.name, {}).values())
                self.assertEqual(lines + counted, len(whole))

    def test_process_names_with_wildcards_are_left_out_and_counted(self):
        procs = ruleset("procs", Rule(Kind.PROCESS_NAME, "Telegram"), Rule(Kind.PROCESS_NAME, "qbittorrent*"),
                        Rule(Kind.PROCESS_NAME, "foo?bar"))
        out = mihomo_split.emit_all([procs], {"t": "MIT"})
        for name in mihomo_split.NAMES:
            with self.subTest(name=name):
                self.assertNotIn(b"PROCESS-NAME-WILDCARD", out[name].files[f"{name}/upstream/t/procs.list"])
        self.assertEqual(body(out["mihomo-classical"].files["mihomo-classical/upstream/t/procs.list"]),
                         ["PROCESS-NAME,Telegram"])
        self.assertEqual(out["mihomo-classical"].omitted, {"upstream/t/procs": {"PROCESS-NAME": 2}})
        # The whole mihomo file keeps them, as before.
        self.assertIn(b"PROCESS-NAME-WILDCARD,qbittorrent*",
                      mihomo.emit_all([procs], {"t": "MIT"}).files["mihomo/upstream/t/procs.list"])

    def test_a_merged_rule_set_names_its_sources_in_every_file(self):
        merged = RuleSet(name="streaming/netflix", source="", origin="", layer="merged",
                         credits=(("dler", "NONE"), ("v2fly", "MIT")),
                         rules=sort_rules([Rule(Kind.DOMAIN_SUFFIX, "netflix.com")]))
        out = mihomo_split.emit_all([merged], {})
        for name, rules in (("mihomo-domain", "1\n+.netflix.com\n"), ("mihomo-ipcidr", "0\n"),
                            ("mihomo-classical", "0\n")):
            with self.subTest(name=name):
                self.assertEqual(out[name].files[f"{name}/streaming/netflix.list"].decode(),
                                 "# name: streaming/netflix\n# sources: dler (NONE), v2fly (MIT)\n# rules: " + rules)
