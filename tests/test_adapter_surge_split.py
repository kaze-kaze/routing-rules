import unittest
from rr.adapters import surge, surge_split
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
PATHS = {name: f"{name}/upstream/t/mix.list" for name in surge_split.NAMES}


def ruleset(name, *rules):
    return RuleSet(name=f"upstream/t/{name}", source="t", origin=f"{name}.list", rules=sort_rules(rules))


def body(data):
    """The rule lines of a text file, without its header."""
    return [line for line in data.decode().splitlines() if not line.startswith("#")]


class SurgeSplitTest(unittest.TestCase):
    def test_exact_output(self):
        out = surge_split.emit_all([MIX], {"t": "MIT"})
        self.assertEqual(set(out), {"surge-domainset", "surge-ruleset"})
        self.assertEqual(out["surge-domainset"].files, {PATHS["surge-domainset"]: (
            HEAD + "# rules: 3\napi.example.com\n.cn\n.example.com\n").encode()})
        self.assertEqual(out["surge-domainset"].refs,
                         {"upstream/t/mix": {"path": PATHS["surge-domainset"], "rules": 3}})
        self.assertEqual(out["surge-ruleset"].refs,
                         {"upstream/t/mix": {"path": PATHS["surge-ruleset"], "rules": 12}})
        # What Surge cannot express is counted once, under the rule set file.
        self.assertEqual(out["surge-domainset"].omitted, {})
        self.assertEqual(out["surge-ruleset"].omitted, {"upstream/t/mix": {"DOMAIN-REGEX": 1}})

    def test_the_rest_is_written_as_in_the_whole_surge_file(self):
        out = surge_split.emit_all([MIX], {"t": "MIT"})
        whole = body(surge.emit_all([MIX], {"t": "MIT"}).files["surge/upstream/t/mix.list"])
        rest = body(out["surge-ruleset"].files[PATHS["surge-ruleset"]])
        self.assertEqual(rest, [line for line in whole if not line.startswith(("DOMAIN,", "DOMAIN-SUFFIX,"))])
        for line in ("IP-CIDR,203.0.113.0/24,no-resolve", "IP-CIDR,10.0.0.0/8", "IP-CIDR6,2001:db8::/32,no-resolve",
                     "IP-ASN,13335,no-resolve", "USER-AGENT,Naver TV*", "PROCESS-NAME,qbittorrent*",
                     f"AND,{LOGICAL}"):
            with self.subTest(line=line):
                self.assertIn(line, rest)

    def test_the_two_files_and_omitted_add_up_to_the_whole(self):
        out = surge_split.emit_all([MIX], {"t": "MIT"})
        split = sum(out[name].refs[MIX.name]["rules"] for name in surge_split.NAMES)
        self.assertEqual(split + sum(out["surge-ruleset"].omitted[MIX.name].values()), len(MIX.rules))
        whole = surge.emit_all([MIX], {"t": "MIT"}).files["surge/upstream/t/mix.list"]
        self.assertEqual(split, len(body(whole)))

    def test_every_rule_set_gets_both_files_even_without_rules(self):
        asn = ruleset("asn", Rule(Kind.IP_ASN, "13335"))
        domains = ruleset("domains", Rule(Kind.DOMAIN_SUFFIX, "example.com"))
        regex = ruleset("re", Rule(Kind.DOMAIN_REGEX, REGEX))  # nothing Surge can express
        out = surge_split.emit_all([asn, domains, regex], {"t": "MIT"})
        for name in surge_split.NAMES:
            for rs in (asn, domains, regex):
                with self.subTest(name=name, ruleset=rs.name):
                    path = f"{name}/{rs.name}.list"
                    self.assertIn(path, out[name].files)
                    self.assertEqual(out[name].refs[rs.name]["path"], path)
        self.assertEqual(out["surge-domainset"].files["surge-domainset/upstream/t/asn.list"].decode(),
                         "# name: upstream/t/asn\n# origin: t:asn.list\n# license: MIT\n# rules: 0\n")
        self.assertEqual(out["surge-ruleset"].files["surge-ruleset/upstream/t/domains.list"].decode(),
                         "# name: upstream/t/domains\n# origin: t:domains.list\n# license: MIT\n# rules: 0\n")
        self.assertEqual([out[name].refs["upstream/t/asn"]["rules"] for name in surge_split.NAMES], [0, 1])
        self.assertEqual([out[name].refs["upstream/t/domains"]["rules"] for name in surge_split.NAMES], [1, 0])
        self.assertEqual([out[name].refs["upstream/t/re"]["rules"] for name in surge_split.NAMES], [0, 0])
        self.assertEqual(out["surge-ruleset"].omitted, {"upstream/t/re": {"DOMAIN-REGEX": 1}})
        # The whole Surge file of the last one is not made at all; the split files still are.
        self.assertNotIn("surge/upstream/t/re.list", surge.emit_all([regex], {"t": "MIT"}).files)

    def test_a_merged_rule_set_names_its_sources_in_both_files(self):
        merged = RuleSet(name="streaming/netflix", source="", origin="", layer="merged",
                         credits=(("dler", "NONE"), ("v2fly", "MIT")),
                         rules=sort_rules([Rule(Kind.DOMAIN_SUFFIX, "netflix.com")]))
        out = surge_split.emit_all([merged], {})
        for name, rules in (("surge-domainset", "1\n.netflix.com\n"), ("surge-ruleset", "0\n")):
            with self.subTest(name=name):
                self.assertEqual(out[name].files[f"{name}/streaming/netflix.list"].decode(),
                                 "# name: streaming/netflix\n# sources: dler (NONE), v2fly (MIT)\n# rules: " + rules)
