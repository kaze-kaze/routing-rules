import unittest
from rr.model import Kind, Rule
from rr.verify import probe_for, wildcard_probe, xray_test_config


class VerifyHelpersTest(unittest.TestCase):
    def test_probe_for(self):
        self.assertEqual(probe_for([Rule(Kind.DOMAIN_KEYWORD, "exam"), Rule(Kind.DOMAIN_SUFFIX, "example.com")]),
                         "example.com")
        self.assertEqual(probe_for([Rule(Kind.IP_CIDR6, "2001:db8::/32")]), "2001:db8::")
        self.assertEqual(probe_for([Rule(Kind.IP_CIDR, "203.0.113.0/24")]), "203.0.113.0")
        self.assertIsNone(probe_for([Rule(Kind.PROCESS_NAME, "Telegram")]))

    def test_wildcard_probe(self):
        self.assertEqual(wildcard_probe("dl-*.mypikpak.com"), "dl-x.mypikpak.com")
        self.assertEqual(wildcard_probe("cdn-msp?.18comic.vip"), "cdn-mspy.18comic.vip")

    def test_xray_test_config_chunks_tags(self):
        config = xray_test_config([f"s{i}" for i in range(201)], ["cn"])
        rules = config["routing"]["rules"]
        self.assertEqual([len(r.get("domain", r.get("ip"))) for r in rules], [200, 1, 1])
        self.assertEqual(rules[0]["domain"][0], "ext:rr-site.dat:s0")
        self.assertEqual(rules[2]["ip"], ["ext:rr-ip.dat:cn"])
        self.assertEqual({r["outboundTag"] for r in rules}, {"block"})
        self.assertEqual({o["tag"] for o in config["outbounds"]}, {"direct", "block"})
