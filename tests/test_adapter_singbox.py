import json
import unittest
from rr.adapters import singbox
from rr.model import Kind, Rule, RuleSet, sort_rules
from tests.test_adapters_text import MIX, REGEX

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
