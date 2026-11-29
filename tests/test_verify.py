import json
import pathlib
import tempfile
import unittest
from rr.build import build
from rr.model import Kind, Rule
from rr.tools import ToolPaths
from rr.verify import probe_for, verify, wildcard_probe, xray_test_config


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


SOURCES_TOML = '''
[sources.t]
repo = "o/r"
branch = "main"
license = "MIT"
license_files = []
[[sources.t.lists]]
root = ""
include = ["*.list"]
exclude = []
parser = "surge"
strip_suffix = ".list"
'''
LOCK = {"t": {"repo": "o/r", "branch": "main", "commit": "1" * 40,
              "committed_at": "2026-11-24T14:55:41Z", "files": 2}}
RULES_UPSTREAM = '''[draft]
folder_priority = []
generic = []
groups = []
ads = []
region_cn = "upstream/v/none-cn"
region_global = "upstream/v/none-global"

[[keep]]
match = ["upstream/t/plain", "upstream/t/re"]
why = "test"
'''
# Stand-ins for the official programs: `sing-box rule-set match --format binary <srs> <probe>`
# prints "match rules..." when the probe matches, and `xray run -test` prints "Configuration OK.".
GOOD_SING_BOX = '#!/bin/sh\n[ "$6" = rr-load-check.invalid ] && exit 0\necho "match rules.[0]" >&2\n'
BAD_REGEX_SING_BOX = ('#!/bin/sh\ncase "$5" in */re.srs) echo "FATAL: error parsing regexp" >&2; exit 1;; esac\n'
                      '[ "$6" = rr-load-check.invalid ] && exit 0\necho "match rules.[0]" >&2\n')
GOOD_XRAY = '#!/bin/sh\necho "Configuration OK."\n'
NOISY_XRAY = '#!/bin/sh\necho "{} app/router: ignore invalid geosite entry"\necho "Configuration OK."\n'


class VerifyRunTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        repo = self.tmp / "repo"
        (repo / "upstream/t").mkdir(parents=True)
        (repo / "sources.toml").write_text(SOURCES_TOML)
        (repo / "sources.lock.json").write_text(json.dumps(LOCK))
        (repo / "upstream/t/Plain.list").write_text("DOMAIN-SUFFIX,example.com\n")
        # No domain or network to probe with, and not picked by the one-in-ten sample either.
        (repo / "upstream/t/Re.list").write_text("DOMAIN-REGEX,^re[0-9]+\\.example\\.net$\n")
        (repo / "rules").mkdir()
        (repo / "rules/upstream.toml").write_text(RULES_UPSTREAM)
        self.dist = self.tmp / "dist"
        build(repo, self.dist, compile_srs=lambda json_path, srs_path: srs_path.write_bytes(b"SRS"))

    def tools(self, sing_box, xray):
        paths = {}
        for name, script in (("sing-box", sing_box), ("xray", xray)):
            paths[name] = self.tmp / name
            paths[name].write_text(script)
            paths[name].chmod(0o755)
        return ToolPaths(sing_box=paths["sing-box"], xray=paths["xray"], versions={})

    def run_verify(self, sing_box=GOOD_SING_BOX, xray=GOOD_XRAY):
        return verify(self.dist, self.tools(sing_box, xray), work_dir=self.tmp / "work")

    def test_healthy_programs_report_nothing(self):
        self.assertEqual(self.run_verify(), [])

    def test_xray_error_or_warning_lines_fail_even_with_configuration_ok(self):
        for level in ("[Error]", "[Warning]"):
            with self.subTest(level=level):
                problems = self.run_verify(xray=NOISY_XRAY.format(level))
                self.assertEqual(len(problems), 1)
                self.assertIn("xray", problems[0])
                self.assertIn("ignore invalid geosite entry", problems[0])

    def test_every_rule_set_with_a_regex_is_loaded_by_sing_box(self):
        problems = self.run_verify(sing_box=BAD_REGEX_SING_BOX)
        self.assertEqual(len(problems), 1)
        self.assertIn("upstream/t/re", problems[0])
