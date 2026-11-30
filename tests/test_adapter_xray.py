import unittest
from rr.adapters import xray
from rr.model import Kind, Rule, RuleSet, sort_rules
from rr.rawlayer import BuildError
from tests.test_adapter_singbox import ASN_ONLY
from tests.test_adapters_text import BOTH, MERGED, MIX, REGEX


def varint(data, i):
    n = shift = 0
    while True:
        byte = data[i]
        i += 1
        n |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x80:
            return n, i


def fields(data):
    """Minimal protobuf reader: [(field number, int or bytes)]."""
    i, out = 0, []
    while i < len(data):
        key, i = varint(data, i)
        if key & 7 == 0:
            value, i = varint(data, i)
        else:
            size, i = varint(data, i)
            value, i = data[i:i + size], i + size
        out.append((key >> 3, value))
    return out


def decode(data, leaf):
    entries = []
    for _, entry in fields(data):
        parts = fields(entry)
        code = next(v for f, v in parts if f == 1).decode()
        entries.append((code, [leaf(dict(fields(v))) for f, v in parts if f == 2]))
    return entries


def tiny(kind, value):
    return RuleSet(name="x", source="s", origin="o", rules=(Rule(kind, value),))


APPLE_CN = RuleSet(name="upstream/v/apple@cn", source="v", origin="data/apple@cn",
                   rules=(Rule(Kind.DOMAIN_SUFFIX, "apple.com.cn"),))


class XrayTest(unittest.TestCase):
    def test_exact_bytes_for_one_domain_and_one_cidr(self):
        site = xray.emit_all([tiny(Kind.DOMAIN_SUFFIX, "a.io")], {"s": "MIT"})
        self.assertEqual(site.files, {"xray/rr-site.dat": bytes.fromhex("0a0d0a0158120808021204612e696f")})
        ip = xray.emit_all([tiny(Kind.IP_CIDR, "1.0.0.0/8")], {"s": "MIT"})
        self.assertEqual(ip.files, {"xray/rr-ip.dat": bytes.fromhex("0a0d0a015812080a04010000001008")})

    def test_entries_types_and_tags(self):
        out = xray.emit_all([MIX, APPLE_CN, ASN_ONLY], {"t": "MIT", "v": "MIT"})
        site = decode(out.files["xray/rr-site.dat"], lambda d: (d.get(1, 0), d[2].decode()))
        self.assertEqual(site, [
            ("UPSTREAM/T/MIX", [(3, "api.example.com"), (2, "example.com"), (0, "exam"),
                                (1, "^dl-.*\\.example\\.com$"), (1, REGEX)]),
            ("UPSTREAM/V/APPLE_AT_CN", [(2, "apple.com.cn")])])
        ip = decode(out.files["xray/rr-ip.dat"], lambda d: (d[1], d[2]))
        self.assertEqual(ip, [("UPSTREAM/T/MIX", [
            (bytes([203, 0, 113, 0]), 24), (bytes.fromhex("20010db8" + "00" * 12), 32)])])
        self.assertEqual(out.refs, {
            "upstream/t/mix": {"site": {"file": "rr-site.dat", "tag": "upstream/t/mix"},
                               "ip": {"file": "rr-ip.dat", "tag": "upstream/t/mix"}},
            "upstream/v/apple@cn": {"site": {"file": "rr-site.dat", "tag": "upstream/v/apple_at_cn"}}})
        self.assertEqual(out.omitted["upstream/t/mix"], {
            "IP-ASN": 1, "PROCESS-NAME": 1, "USER-AGENT": 1, "URL-REGEX": 1, "DEST-PORT": 1, "AND": 1})
        self.assertEqual(out.omitted["upstream/t/asn"], {"IP-ASN": 1})

    def test_tag_mapping_and_collision(self):
        self.assertEqual(xray.xray_tag("upstream/v2fly/apple@!cn"), "upstream/v2fly/apple_at_!cn")
        clash = RuleSet(name="upstream/v/apple_at_cn", source="v", origin="o2",
                        rules=(Rule(Kind.DOMAIN, "a.com"),))
        with self.assertRaisesRegex(BuildError, "apple_at_cn"):
            xray.emit_all([APPLE_CN, clash], {"v": "MIT"})

    def test_no_entries_means_no_file(self):
        self.assertEqual(xray.emit_all([ASN_ONLY], {"t": "MIT"}).files, {})

    def test_merged_rule_set_tags(self):
        out = xray.emit_all([MERGED], {})
        self.assertEqual(out.refs["streaming/netflix"], {"site": {"file": "rr-site.dat", "tag": "streaming/netflix"},
                                                         "ip": {"file": "rr-ip.dat", "tag": "streaming/netflix"}})

    def test_the_two_spellings_of_a_network_are_one_entry(self):
        halves = [Rule(Kind.IP_CIDR, "10.0.0.0/25"), Rule(Kind.IP_CIDR, "10.0.0.128/25", True)]
        merged = RuleSet(name="geoip/x", source="", origin="", layer="merged", credits=(("t", "MIT"),),
                         rules=sort_rules(halves))
        out = xray.emit_all([BOTH, merged], {"t": "MIT"})
        ip = decode(out.files["xray/rr-ip.dat"], lambda d: (d[1], d[2]))
        self.assertEqual(ip, [
            ("GEOIP/X", [(bytes([10, 0, 0, 0]), 24)]),                                  # collapsed above the raw layer
            ("UPSTREAM/T/BOTH", [(bytes([10, 0, 0, 0]), 25), (bytes([10, 0, 0, 128]), 25),
                                 (bytes.fromhex("20010db8" + "00" * 12), 32)])])
        self.assertEqual(out.omitted["upstream/t/both"], {"IP-ASN": 2})
