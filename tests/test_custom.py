import pathlib
import tempfile
import unittest
from rr.custom import load_custom
from rr.model import Kind, ParseError, Rule


class CustomTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._tmp.name) / "custom"
        self.addCleanup(self._tmp.cleanup)

    def write(self, rel, text):
        path = self.dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_a_missing_directory_is_empty(self):
        custom = load_custom(self.dir)
        self.assertEqual((dict(custom.add), dict(custom.exclude), dict(custom.drop)), ({}, {}, {}))

    def test_lists_are_keyed_by_rule_set_name(self):
        self.write("README.md", "说明\n")
        self.write("add/ai/openai.list", "# mine\nDOMAIN-SUFFIX,example-ai.com\n")
        self.write("exclude/geoip/isp/chinanet.list", "IP-CIDR,10.0.0.0/8\n")
        self.write("drop/cn/cn.list", "# whole suffixes\nDOMAIN-SUFFIX,cn\n")
        custom = load_custom(self.dir)
        self.assertEqual(dict(custom.add), {"ai/openai": (Rule(Kind.DOMAIN_SUFFIX, "example-ai.com"),)})
        self.assertEqual(dict(custom.exclude), {"geoip/isp/chinanet": (Rule(Kind.IP_CIDR, "10.0.0.0/8"),)})
        self.assertEqual(dict(custom.drop), {"cn/cn": (Rule(Kind.DOMAIN_SUFFIX, "cn"),)})

    def test_anything_unexpected_is_an_error(self):
        for rel in ["notes.txt", "add/ai/openai.txt", "remove/ai/openai.list", "add/README.md", "drop/cn.txt"]:
            with self.subTest(rel=rel):
                self.write(rel, "DOMAIN,a.com\n")
                with self.assertRaisesRegex(ValueError, f"custom/{rel}"):
                    load_custom(self.dir)
                (self.dir / rel).unlink()

    def test_a_bad_line_keeps_its_file_and_line(self):
        self.write("add/ai/openai.list", "DOMAIN,a.com\nGEOIP,CN\n")
        with self.assertRaises(ParseError) as cm:
            load_custom(self.dir)
        self.assertEqual(str(cm.exception), "custom/add/ai/openai.list:2: unknown rule type 'GEOIP'")

    def test_an_empty_list_is_allowed_and_names_use_forward_slashes(self):
        self.write("exclude/geoip/isp/chinanet.list", "# nothing yet\n")
        self.assertEqual(dict(load_custom(self.dir).exclude), {"geoip/isp/chinanet": ()})

    def test_a_file_that_is_not_utf8_is_an_error(self):
        (self.dir / "add").mkdir(parents=True)
        (self.dir / "add" / "x.list").write_bytes(b"DOMAIN,\xff.com\n")
        with self.assertRaisesRegex(ValueError, "custom/add/x.list"):
            load_custom(self.dir)

    def test_files_whose_name_starts_with_a_dot_are_ignored(self):
        self.write("add/ai/openai.list", "DOMAIN,a.com\n")
        for rel in [".DS_Store", "add/.DS_Store", "add/ai/.DS_Store", "exclude/.gitkeep", "add/ai/.openai.list.swp"]:
            self.write(rel, "\x00")
        custom = load_custom(self.dir)
        self.assertEqual((dict(custom.add), dict(custom.exclude)), ({"ai/openai": (Rule(Kind.DOMAIN, "a.com"),)}, {}))
