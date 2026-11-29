import json
import unittest
from rr.adapters import singbox
from rr.model import Kind, Rule, RuleSet, sort_rules
from tests.test_adapters_text import MERGED, MIX, REGEX

ASN_ONLY = RuleSet(name="upstream/t/asn", source="t", origin="asn.list", rules=(Rule(Kind.IP_ASN, "13335"),))
PORTS = RuleSet(name="upstream/t/ports", source="t", origin="ports.list", rules=sort_rules([
    Rule(Kind.DEST_PORT, "7680"), Rule(Kind.DEST_PORT, "1000-2000"), Rule(Kind.DOMAIN, "a.com")]))


class SingboxTest(unittest.TestCase):
    def test_document_structure(self):
        out = singbox.emit_all([MIX], {"t": "MIT"})
        text = out.files["sing-box/upstream/t/mix.json"].decode()
        doc = json.loads(text)
        self.assertEqual(doc, {"version": 2, "rules": [
            {"domain": ["api.example.com"], "domain_suffix": ["example.com"],
             "domain_keyword": ["exam"],
             "domain_regex": ["^dl-.*\\.example\\.com$", REGEX],
             "ip_cidr": ["203.0.113.0/24", "2001:db8::/32"]},
            {"process_name": ["Telegram"]},
            {"port": [7680]}]})
        self.assertEqual(text, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
        self.assertEqual(out.refs, {"upstream/t/mix": {
            "path": "sing-box/upstream/t/mix.json", "binary": "sing-box/upstream/t/mix.srs"}})
        self.assertEqual(out.omitted, {"upstream/t/mix": {
            "IP-ASN": 1, "USER-AGENT": 1, "URL-REGEX": 1, "AND": 1}})

    def test_only_non_empty_keys_and_port_ranges(self):
        doc = json.loads(singbox.emit_all([PORTS], {"t": "MIT"}).files["sing-box/upstream/t/ports.json"])
        self.assertEqual(doc["rules"], [{"domain": ["a.com"]},
                                        {"port": [7680], "port_range": ["1000:2000"]}])

    def test_nothing_expressible(self):
        out = singbox.emit_all([ASN_ONLY], {"t": "MIT"})
        self.assertEqual((out.files, out.refs), ({}, {}))
        self.assertEqual(out.omitted, {"upstream/t/asn": {"IP-ASN": 1}})

    def test_process_names_with_wildcards_are_left_out_and_counted(self):
        # sing-box matches process_name exactly, so a pattern would be a rule that never fires.
        procs = RuleSet(name="upstream/t/procs", source="t", origin="procs.list", rules=sort_rules([
            Rule(Kind.PROCESS_NAME, "Telegram"), Rule(Kind.PROCESS_NAME, "qbittorrent*"),
            Rule(Kind.PROCESS_NAME, "foo?bar"), Rule(Kind.IP_ASN, "13335"), Rule(Kind.USER_AGENT, "x")]))
        out = singbox.emit_all([procs], {"t": "MIT"})
        doc = json.loads(out.files["sing-box/upstream/t/procs.json"])
        self.assertEqual(doc["rules"], [{"process_name": ["Telegram"]}])
        self.assertEqual(out.omitted["upstream/t/procs"], {"IP-ASN": 1, "PROCESS-NAME": 2, "USER-AGENT": 1})
        self.assertEqual(list(out.omitted["upstream/t/procs"]), ["IP-ASN", "PROCESS-NAME", "USER-AGENT"])

    def test_only_wildcard_process_names_means_no_file(self):
        only = RuleSet(name="upstream/t/only", source="t", origin="only.list",
                       rules=(Rule(Kind.PROCESS_NAME, "qbittorrent*"),))
        out = singbox.emit_all([only], {"t": "MIT"})
        self.assertEqual((out.files, out.refs), ({}, {}))
        self.assertEqual(out.omitted, {"upstream/t/only": {"PROCESS-NAME": 1}})

    def test_merged_rule_set_paths(self):
        out = singbox.emit_all([MERGED], {})
        self.assertEqual(out.refs["streaming/netflix"], {"path": "sing-box/streaming/netflix.json",
                                                         "binary": "sing-box/streaming/netflix.srs"})
