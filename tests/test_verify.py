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
match = ["upstream/t/re"]
why = "test"
'''
RULES_MISC = '''[folder]
title = "还没归类"

[bundle.all]
members = ["upstream/t/plain"]
match = ["www.example.com"]
no_match = ["other.example"]
'''
# Stand-ins for the official programs: `sing-box rule-set match --format binary <srs> <probe>`
# prints "match rules..." when the probe matches, and `xray run -test` prints "Configuration OK.".
GOOD_SING_BOX = '#!/bin/sh\n[ "$6" = rr-load-check.invalid ] && exit 0\necho "match rules.[0]" >&2\n'
BAD_REGEX_SING_BOX = ('#!/bin/sh\ncase "$5" in */re.srs) echo "FATAL: error parsing regexp" >&2; exit 1;; esac\n'
                      'case "$6" in other.example|rr-load-check.invalid) exit 0;; esac\n'
                      'echo "match rules.[0]" >&2\n')
# The healthy stand-in: matches everything except what the recipe says must not match.
PICKY_SING_BOX = ('#!/bin/sh\ncase "$6" in other.example|rr-load-check.invalid) exit 0;; esac\n'
                  'echo "match rules.[0]" >&2\n')
DEAF_SING_BOX = '#!/bin/sh\nexit 0\n'
BROKEN_SING_BOX = '#!/bin/sh\necho "FATAL: cannot read the rule set" >&2\nexit 1\n'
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
        (repo / "rules/misc.toml").write_text(RULES_MISC)
        self.dist = self.tmp / "dist"
        build(repo, self.dist, compile_srs=lambda json_path, srs_path: srs_path.write_bytes(b"SRS"))

    def tools(self, sing_box, xray):
        paths = {}
        for name, script in (("sing-box", sing_box), ("xray", xray)):
            paths[name] = self.tmp / name
            paths[name].write_text(script)
            paths[name].chmod(0o755)
        return ToolPaths(sing_box=paths["sing-box"], xray=paths["xray"], versions={})

    def run_verify(self, sing_box=PICKY_SING_BOX, xray=GOOD_XRAY):
        return verify(self.dist, self.tools(sing_box, xray), work_dir=self.tmp / "work")

    def test_healthy_programs_report_nothing(self):
        self.assertEqual(self.run_verify(), [])

    def test_a_former_name_must_not_reuse_the_current_xray_tag(self):
        catalog_file = self.dist / "catalog.json"
        catalog = json.loads(catalog_file.read_text())
        original = next(item for item in catalog["rulesets"] if item["name"] == "misc/all")
        catalog["rulesets"].append(dict(original, name="misc/old", alias_of="misc/all"))
        catalog_file.write_text(json.dumps(catalog))
        self.assertIn("misc/old: inconsistent former Xray site address for misc/all", self.run_verify())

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

    def test_assertions_are_checked_against_the_real_program(self):
        self.assertEqual(self.run_verify(sing_box=PICKY_SING_BOX), [])
        too_eager = self.run_verify(sing_box=GOOD_SING_BOX)       # matches everything, also what it must not
        self.assertEqual([p for p in too_eager if "must not" in p],
                         ["misc/all: sing-box matches 'other.example' although the recipe says it must not"])
        deaf = self.run_verify(sing_box=DEAF_SING_BOX)
        self.assertIn("misc/all: sing-box does not match 'www.example.com' although the recipe says it must", deaf)

    def test_a_must_not_match_assertion_does_not_pass_because_the_program_failed(self):
        broken = self.run_verify(sing_box=BROKEN_SING_BOX)
        self.assertIn("misc/all: sing-box could not check 'other.example' against sing-box/misc/all.srs "
                      "(exit 1): FATAL: cannot read the rule set", broken)
