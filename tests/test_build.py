import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from rr.build import COMPLETE, MARKER, build
from rr.rawlayer import BuildError
from rr.standard import load_standard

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
              "committed_at": "2026-11-24T14:55:41Z", "files": 3}}
RULES_UPSTREAM = '''[draft]
folder_priority = []
generic = []
groups = []
ads = []
region_cn = "upstream/v/none-cn"
region_global = "upstream/v/none-global"

[[keep]]
match = ["upstream/t/asn", "upstream/t/empty"]
why = "test"
'''
RULES_MISC = '''[folder]
title = "还没归类"

[bundle.all]
members = ["misc/mix"]
match = ["www.example.com"]
no_match = ["example.org"]

[service.mix]
region = "global"
sources = ["upstream/t/mix"]
'''


ROOT = pathlib.Path(__file__).resolve().parent.parent
V2FLY_SOURCE = '''
[sources.v]
repo = "o/v"
branch = "master"
license = "MIT"
license_files = []
[[sources.v.lists]]
root = "data"
include = ["*"]
exclude = []
parser = "v2fly"
strip_suffix = ""
'''


def tree(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class BuildTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = pathlib.Path(self._tmp.name) / "repo"
        self.addCleanup(self._tmp.cleanup)
        (self.repo / "upstream/t").mkdir(parents=True)
        (self.repo / "sources.toml").write_text(SOURCES_TOML)
        (self.repo / "sources.lock.json").write_text(json.dumps(LOCK))
        (self.repo / "upstream/t/Mix.list").write_text(
            "DOMAIN-SUFFIX,example.com\nIP-CIDR,203.0.113.0/24,no-resolve\nUSER-AGENT,Naver TV*\n")
        (self.repo / "upstream/t/Asn.list").write_text("IP-ASN,13335\n")
        (self.repo / "upstream/t/Empty.list").write_text("# nothing\n")
        (self.repo / "rules").mkdir()
        (self.repo / "rules/upstream.toml").write_text(RULES_UPSTREAM)
        (self.repo / "rules/misc.toml").write_text(RULES_MISC)

    def test_outputs_and_catalog(self):
        out = self.repo / "dist"
        catalog = build(self.repo, out, main_commit="abc")
        self.assertEqual(sorted(tree(out)), sorted([
            MARKER, COMPLETE, "SOURCES.md", "binaries.sha256", "catalog.json", "manifest.json", "overview.md",
            "taxonomy.md", "README.md", "index/misc.md", "index/upstream/t.md",
            "standard/upstream/t/asn.list", "standard/upstream/t/mix.list",
            "standard/misc/all.list", "standard/misc/mix.list",
            "surge/upstream/t/asn.list", "surge/upstream/t/mix.list", "surge/misc/all.list", "surge/misc/mix.list",
            "mihomo/upstream/t/asn.list", "mihomo/upstream/t/mix.list", "mihomo/misc/all.list", "mihomo/misc/mix.list",
            *(f"{split}/{name}.list" for split in ("surge-domainset", "surge-ruleset",
                                                   "mihomo-domain", "mihomo-ipcidr", "mihomo-classical")
              for name in ("upstream/t/asn", "upstream/t/mix", "misc/all", "misc/mix")),
            "sing-box/upstream/t/mix.json", "sing-box/misc/all.json", "sing-box/misc/mix.json",
            "provenance/misc/all.tsv", "provenance/misc/mix.tsv",
            "xray/rr-site.dat", "xray/rr-ip.dat"]))
        self.assertEqual(json.loads((out / "catalog.json").read_text()), catalog)
        front = (out / "README.md").read_text()
        for link in ("(index/misc.md)", "(index/upstream/t.md)"):
            with self.subTest(link=link):
                self.assertIn(link, front)
        self.assertIn("| `misc/mix` |", (out / "index/misc.md").read_text())
        self.assertIn("| `upstream/t/asn` |", (out / "index/upstream/t.md").read_text())
        self.assertEqual(catalog["schema"], 2)
        self.assertEqual(catalog["folders"], [
            {"id": "misc", "title": "还没归类", "services": 1, "bundles": ["misc/all"]},
            {"id": "upstream", "title": "原料层", "services": 0, "bundles": []}])
        self.assertEqual(catalog["empty"], ["upstream/t/empty"])
        self.assertEqual([r["name"] for r in catalog["rulesets"]],
                         ["misc/all", "misc/mix", "upstream/t/asn", "upstream/t/mix"])
        formats = {
            "standard": {"path": "standard/misc/mix.list"},
            "surge": {"path": "surge/misc/mix.list"},
            "surge-domainset": {"path": "surge-domainset/misc/mix.list", "rules": 1},
            "surge-ruleset": {"path": "surge-ruleset/misc/mix.list", "rules": 2},
            "mihomo": {"path": "mihomo/misc/mix.list", "omitted": {"USER-AGENT": 1}},
            "mihomo-domain": {"path": "mihomo-domain/misc/mix.list", "rules": 1},
            "mihomo-ipcidr": {"path": "mihomo-ipcidr/misc/mix.list", "rules": 1},
            "mihomo-classical": {"path": "mihomo-classical/misc/mix.list", "rules": 0,
                                 "omitted": {"USER-AGENT": 1}},
            "sing-box": {"path": "sing-box/misc/mix.json", "binary": "sing-box/misc/mix.srs",
                         "omitted": {"USER-AGENT": 1}},
            "xray": {"site": {"file": "rr-site.dat", "tag": "misc/mix"},
                     "ip": {"file": "rr-ip.dat", "tag": "misc/mix"}, "omitted": {"USER-AGENT": 1}}}
        self.assertEqual(catalog["rulesets"][1], {
            "name": "misc/mix", "layer": "merged", "folder": "misc", "region": "global", "aliases": [],
            "members": ["upstream/t/mix"], "sources": [{"id": "t", "license": "MIT"}], "license": "MIT",
            "total": 3, "counts": {"DOMAIN-SUFFIX": 1, "IP-CIDR": 1, "USER-AGENT": 1}, "excluded": 0,
            "provenance": "provenance/misc/mix.tsv", "assert": {"match": [], "no_match": []},
            "formats": formats})
        bundle = catalog["rulesets"][0]
        self.assertEqual((bundle["layer"], bundle["region"], bundle["members"], bundle["assert"]),
                         ("bundle", None, ["misc/mix"], {"match": ["www.example.com"], "no_match": ["example.org"]}))
        self.assertEqual(catalog["rulesets"][3]["folder"], "upstream")
        self.assertEqual(catalog["rulesets"][3]["layer"], "upstream")
        self.assertEqual((out / "provenance/misc/mix.tsv").read_text(),
                         "DOMAIN-SUFFIX\texample.com\tupstream/t/mix\n"
                         "IP-CIDR\t203.0.113.0/24,no-resolve\tupstream/t/mix\n"
                         "USER-AGENT\tNaver TV*\tupstream/t/mix\n")
        self.assertEqual(catalog["rulesets"][3], {
            "name": "upstream/t/mix", "layer": "upstream", "folder": "upstream", "source": "t", "origin": "Mix.list",
            "license": "MIT", "total": 3,
            "counts": {"DOMAIN-SUFFIX": 1, "IP-CIDR": 1, "USER-AGENT": 1}, "notes": {},
            "formats": {
                "standard": {"path": "standard/upstream/t/mix.list"},
                "surge": {"path": "surge/upstream/t/mix.list"},
                "surge-domainset": {"path": "surge-domainset/upstream/t/mix.list", "rules": 1},
                "surge-ruleset": {"path": "surge-ruleset/upstream/t/mix.list", "rules": 2},
                "mihomo": {"path": "mihomo/upstream/t/mix.list", "omitted": {"USER-AGENT": 1}},
                "mihomo-domain": {"path": "mihomo-domain/upstream/t/mix.list", "rules": 1},
                "mihomo-ipcidr": {"path": "mihomo-ipcidr/upstream/t/mix.list", "rules": 1},
                "mihomo-classical": {"path": "mihomo-classical/upstream/t/mix.list", "rules": 0,
                                     "omitted": {"USER-AGENT": 1}},
                "sing-box": {"path": "sing-box/upstream/t/mix.json",
                             "binary": "sing-box/upstream/t/mix.srs", "omitted": {"USER-AGENT": 1}},
                "xray": {"site": {"file": "rr-site.dat", "tag": "upstream/t/mix"},
                         "ip": {"file": "rr-ip.dat", "tag": "upstream/t/mix"},
                         "omitted": {"USER-AGENT": 1}}}})
        self.assertEqual(catalog["rulesets"][2]["formats"]["sing-box"], {"omitted": {"IP-ASN": 1}})
        # The split files are there for every rule set, those without rules included.
        self.assertEqual({key: catalog["rulesets"][2]["formats"][key]
                          for key in ("mihomo-domain", "mihomo-ipcidr", "mihomo-classical")}, {
            "mihomo-domain": {"path": "mihomo-domain/upstream/t/asn.list", "rules": 0},
            "mihomo-ipcidr": {"path": "mihomo-ipcidr/upstream/t/asn.list", "rules": 0},
            "mihomo-classical": {"path": "mihomo-classical/upstream/t/asn.list", "rules": 1}})
        self.assertEqual((out / "mihomo-domain/upstream/t/asn.list").read_text(),
                         "# name: upstream/t/asn\n# origin: t:Asn.list\n# license: MIT\n# rules: 0\n")
        self.assertEqual((out / "mihomo-ipcidr/misc/mix.list").read_text(),
                         "# name: misc/mix\n# sources: t (MIT)\n# rules: 1\n203.0.113.0/24\n")
        self.assertEqual(catalog["rulesets"][2]["formats"]["xray"], {"omitted": {"IP-ASN": 1}})
        self.assertEqual({key: catalog["rulesets"][2]["formats"][key] for key in ("surge-domainset", "surge-ruleset")}, {
            "surge-domainset": {"path": "surge-domainset/upstream/t/asn.list", "rules": 0},
            "surge-ruleset": {"path": "surge-ruleset/upstream/t/asn.list", "rules": 1}})
        self.assertEqual((out / "surge-domainset/misc/mix.list").read_text(),
                         "# name: misc/mix\n# sources: t (MIT)\n# rules: 1\n.example.com\n")
        # The rest is written as in the whole Surge file.
        whole = (out / "surge/misc/mix.list").read_text().splitlines()
        self.assertEqual((out / "surge-ruleset/misc/mix.list").read_text().splitlines()[3:],
                         [line for line in whole[3:] if not line.startswith("DOMAIN-SUFFIX,")])

    def test_manifest_sources_and_overview(self):
        out = self.repo / "dist"
        build(self.repo, out, main_commit="abc", tool_versions={"sing-box": "1.14.2"})
        self.assertEqual(json.loads((out / "manifest.json").read_text()), {
            "schema": 1, "main_commit": "abc",
            "sources": {"t": {"repo": "o/r", "branch": "main", "commit": "1" * 40,
                              "committed_at": "2026-11-24T14:55:41Z", "license": "MIT"}},
            "tools": {"sing-box": "1.14.2"},
            "totals": {"rulesets": 4, "rules": 10, "empty": 1,
                       "layers": {"upstream": 2, "merged": 1, "bundle": 1}}})
        sources_md = (out / "SOURCES.md").read_text()
        self.assertIn("| t | https://github.com/o/r | main | " + "1" * 40 + " | 2026-11-24T14:55:41Z | MIT | 3 |",
                      sources_md)
        overview = (out / "overview.md").read_text()
        for line in ["- 规则集：4 份", "- 规则：10 条", "- 空清单：1 份", "| t | 2 | 4 |",
                     "| sing-box | IP-ASN | 1 |", "| sing-box | USER-AGENT | 3 |",
                     "| surge | — | 0 |", "- upstream/t/empty",
                     "| mihomo-classical | USER-AGENT | 3 |", "| mihomo-domain | — | 0 |",
                     "Surge 和 Clash 的拆分文件例外：每份规则集都有，没有规则的也生成",
                     "| surge-domainset | 0 |", "| mihomo-ipcidr | 0 |"]:
            with self.subTest(line=line):
                self.assertIn(line, overview)
        for line in ["- 规则集：4 份（原料 2、合成 1、全集 1）", "- 规则：10 条", "| t | 2 | 4 |"]:
            with self.subTest(line=line):
                self.assertIn(line, overview)
        taxonomy = (out / "taxonomy.md").read_text()
        for line in ["# 分类总表",
                     "| misc | 还没归类 | 1 | 0 | 1 | 0 | misc/all |",
                     "### misc/all", "规则 3 条；来源：t（MIT）", "- misc/mix",
                     "| upstream/t/mix | misc/mix | 同名 |",
                     "| upstream/t/asn | — | 只留在原料层：test |",
                     "| test | 2 |",
                     "共 1 个：国内 0、国外 1、未定 0"]:
            with self.subTest(line=line):
                self.assertIn(line, taxonomy)
        # Nothing to report: every such section says so instead of being left out.
        self.assertIn("## 排除了但全集里还命中的\n\n（无）\n", overview)
        self.assertIn("## 排除后核对不了的\n\n（无）\n", overview)
        self.assertIn("## 排除后核对不了的\n\n（无）\n", taxonomy)
        self.assertIn("- 去掉了标记规则的合成版和全集：0 份（", overview)
        for title in ["待归位的", "标记还没定的服务", "没起作用的排除", "排除了但全集里还命中的"]:
            with self.subTest(title=title):
                self.assertIn(f"## {title}\n\n（无）\n", taxonomy)

    def test_former_addresses_are_still_published_but_do_not_inflate_service_counts(self):
        (self.repo / "rules/misc.toml").write_text('[folder]\ntitle = "还没归类"\n')
        (self.repo / "rules/tools.toml").write_text(
            RULES_MISC.replace("misc/mix", "tools/mix").replace("还没归类", "工具") + 'formerly = ["misc/mix"]\n')
        out = self.repo / "dist"
        compiled = []

        def compile_srs(source, target):
            compiled.append(target.relative_to(out).as_posix())
            target.write_bytes(source.read_bytes())

        catalog = build(self.repo, out, compile_srs=compile_srs)
        by = {entry["name"]: entry for entry in catalog["rulesets"]}
        self.assertEqual(by["misc/mix"]["alias_of"], "tools/mix")
        self.assertNotIn("alias_of", by["tools/mix"])
        self.assertEqual(catalog["folders"][0]["services"], 1)
        self.assertEqual(catalog["folders"][1]["services"], 0)
        self.assertEqual(by["misc/mix"]["formats"]["xray"]["site"]["tag"], "misc/mix")
        self.assertEqual(by["misc/mix"]["formats"]["xray"]["ip"]["tag"], "misc/mix")
        self.assertIn("sing-box/tools/mix.srs", compiled)
        self.assertNotIn("sing-box/misc/mix.srs", compiled)
        self.assertEqual((out / "sing-box/misc/mix.srs").read_bytes(),
                         (out / "sing-box/tools/mix.srs").read_bytes())

        def content(name, fmt):
            path = by[name]["formats"][fmt]["path"]
            return [line for line in (out / path).read_text().splitlines() if not line.startswith("#")]

        for fmt in ("standard", "surge", "surge-domainset", "surge-ruleset", "mihomo", "mihomo-domain",
                    "mihomo-ipcidr", "mihomo-classical", "sing-box"):
            with self.subTest(fmt=fmt):
                self.assertEqual(content("misc/mix", fmt), content("tools/mix", fmt))
        self.assertIn("| `misc/mix` | `tools/mix` |", (out / "taxonomy.md").read_text())
        self.assertIn("合成 1、全集 1", (out / "overview.md").read_text())
        totals = json.loads((out / "manifest.json").read_text())["totals"]
        self.assertEqual((totals["rulesets"], totals["rules"], totals["former_addresses"]), (5, 13, 1))

    def test_build_is_deterministic(self):
        build(self.repo, self.repo / "d1", main_commit="abc")
        build(self.repo, self.repo / "d2", main_commit="abc")
        self.assertEqual(tree(self.repo / "d1"), tree(self.repo / "d2"))

    def test_rebuild_replaces_old_output_but_never_wipes_a_foreign_directory(self):
        out = self.repo / "dist"
        build(self.repo, out)
        (out / "stale.txt").write_text("old")
        build(self.repo, out)
        self.assertFalse((out / "stale.txt").exists())
        foreign = self.repo / "precious"
        foreign.mkdir()
        (foreign / "keep.txt").write_text("mine")
        with self.assertRaisesRegex(BuildError, "precious"):
            build(self.repo, foreign)
        self.assertTrue((foreign / "keep.txt").exists())

    def test_compile_hook_is_called_for_every_singbox_file(self):
        calls = []
        build(self.repo, self.repo / "dist", compile_srs=lambda j, s: calls.append((j.name, s.name)))
        self.assertEqual(calls, [("all.json", "all.srs"), ("mix.json", "mix.srs"), ("mix.json", "mix.srs")])

    def test_completion_marker_is_written_and_says_what_was_built(self):
        out = self.repo / "dist"
        build(self.repo, out)
        self.assertEqual((out / COMPLETE).read_text(), "text-only\n")
        build(self.repo, out, compile_srs=lambda json_path, srs_path: srs_path.write_bytes(b"SRS"))
        self.assertEqual((out / COMPLETE).read_text(), "binaries\n")

    def test_a_build_that_fails_part_way_is_not_marked_complete(self):
        out = self.repo / "dist"
        build(self.repo, out, compile_srs=lambda json_path, srs_path: srs_path.write_bytes(b"SRS"))

        def crash(json_path, srs_path):
            raise RuntimeError("compiler crashed")

        with self.assertRaises(RuntimeError):
            build(self.repo, out, compile_srs=crash)
        self.assertTrue((out / MARKER).is_file())       # still ours, the next build may empty it
        self.assertFalse((out / COMPLETE).exists())     # but nothing may publish it

    def test_binaries_sha256_lists_every_binary_file_sorted_by_path(self):
        out = self.repo / "dist"
        build(self.repo, out, compile_srs=lambda json_path, srs_path: srs_path.write_bytes(b"SRS1"))
        files = tree(out)
        binaries = ["sing-box/misc/all.srs", "sing-box/misc/mix.srs", "sing-box/upstream/t/mix.srs",
                    "xray/rr-ip.dat", "xray/rr-site.dat"]
        self.assertEqual(files["binaries.sha256"].decode(), "".join(
            f"{hashlib.sha256(files[rel]).hexdigest()}  {rel}\n" for rel in binaries))

    def test_a_list_with_its_own_license_shows_it_everywhere(self):
        (self.repo / "sources.toml").write_text(SOURCES_TOML.replace('include = ["*.list"]', 'include = ["Mix.list"]') + '''
[[sources.t.lists]]
root = ""
include = ["Asn.list"]
exclude = []
parser = "surge"
strip_suffix = ".list"
license = "CC-BY-SA-2.0"
''')
        out = self.repo / "dist"
        catalog = build(self.repo, out)
        self.assertEqual({r["name"]: r["license"] for r in catalog["rulesets"]},
                         {"misc/all": "MIT", "misc/mix": "MIT",
                          "upstream/t/asn": "CC-BY-SA-2.0", "upstream/t/mix": "MIT"})
        for rel in ("standard/upstream/t/asn.list", "surge/upstream/t/asn.list", "mihomo/upstream/t/asn.list"):
            with self.subTest(rel=rel):
                self.assertIn("# license: CC-BY-SA-2.0\n", (out / rel).read_text())
        self.assertIn("# license: MIT\n", (out / "standard/upstream/t/mix.list").read_text())
        self.assertIn("| t | `Asn.list` | CC-BY-SA-2.0 |", (out / "SOURCES.md").read_text())

    def test_output_does_not_depend_on_the_hash_seed(self):
        # Sets of strings iterate in an order that changes with PYTHONHASHSEED; none of it may reach a file.
        (self.repo / "sources.toml").write_text(SOURCES_TOML + V2FLY_SOURCE)
        (self.repo / "sources.lock.json").write_text(json.dumps({**LOCK, "v": {**LOCK["t"], "repo": "o/v"}}))
        (self.repo / "upstream/v/data").mkdir(parents=True)
        domains = [f"site{n}.example.{tld}" for n in range(20) for tld in ("com", "net", "org")]
        (self.repo / "upstream/t/Many.list").write_text("".join(f"DOMAIN-SUFFIX,{d}\n" for d in domains))
        (self.repo / "upstream/v/data/base").write_text("".join(
            f"{d} @{attr}\n" for d, attr in zip(domains, ["ads", "cn", "!cn", "tracker"] * 15)))
        (self.repo / "upstream/v/data/wrapper").write_text("include:base\ninclude:other @-ads\nfull:w.example.io\n")
        (self.repo / "upstream/v/data/other").write_text("keyword:exam @ads\no.example.io &target @cn\n")
        (self.repo / "rules/upstream.toml").write_text(
            RULES_UPSTREAM.replace('"upstream/t/empty"]', '"upstream/t/empty", "upstream/v/*"]'))
        (self.repo / "rules/misc.toml").write_text(
            RULES_MISC + '\n[service.many]\nregion = "none"\n'
                         'sources = ["upstream/t/many", "upstream/v/wrapper"]\n')
        script = ("import pathlib, sys\nfrom rr.build import build\n"
                  "build(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), main_commit='abc')\n")
        for seed in ("1", "2"):
            subprocess.run([sys.executable, "-c", script, str(self.repo), str(self.repo / f"seed{seed}")],
                           check=True, cwd=ROOT, env={**os.environ, "PYTHONHASHSEED": seed})
        first, second = tree(self.repo / "seed1"), tree(self.repo / "seed2")
        self.assertGreater(len(first), 40)
        self.assertEqual(first, second)

    def test_custom_lists_change_the_merged_layer_and_never_the_raw_one(self):
        (self.repo / "custom/add/misc").mkdir(parents=True)
        (self.repo / "custom/add/misc/mix.list").write_text("DOMAIN,added.example\n")
        out = self.repo / "dist"
        build(self.repo, out)
        merged = (out / "standard/misc/mix.list").read_text()
        self.assertIn("# sources: custom (AGPL-3.0), t (MIT)\n", merged)
        self.assertIn("DOMAIN,added.example\n", merged)
        self.assertIn("DOMAIN\tadded.example\tcustom/add/misc/mix\n", (out / "provenance/misc/mix.tsv").read_text())
        self.assertIn("DOMAIN,added.example\n", (out / "standard/misc/all.list").read_text())
        self.assertNotIn("added.example", (out / "standard/upstream/t/mix.list").read_text())

    def test_an_exclusion_that_breaks_an_assertion_fails_the_build(self):
        (self.repo / "custom/exclude/misc").mkdir(parents=True)
        (self.repo / "custom/exclude/misc/mix.list").write_text("DOMAIN-SUFFIX,example.com\n")
        with self.assertRaisesRegex(BuildError, "misc/all: must match 'www.example.com'"):
            build(self.repo, self.repo / "dist")
        self.assertFalse((self.repo / "dist" / COMPLETE).exists())

    def test_a_rule_with_a_tab_cannot_go_into_a_provenance_file(self):
        (self.repo / "upstream/t/Mix.list").write_text("DOMAIN-SUFFIX,example.com\nUSER-AGENT,Naver\tTV*\n")
        with self.assertRaisesRegex(BuildError, "misc/all: .*tab"):   # the first rule set that holds the rule
            build(self.repo, self.repo / "dist")

    def test_a_marker_rule_is_dropped_above_the_raw_layer_and_the_drop_is_counted(self):
        (self.repo / "rules/upstream.toml").write_text(
            RULES_UPSTREAM + '\n[markers]\ndrop = ["USER-AGENT,Naver TV*"]\n')
        out = self.repo / "dist"
        catalog = build(self.repo, out)
        self.assertIn("USER-AGENT,Naver TV*\n", (out / "standard/upstream/t/mix.list").read_text())
        for rel in ("standard/misc/mix.list", "standard/misc/all.list", "provenance/misc/mix.tsv"):
            with self.subTest(rel=rel):
                self.assertNotIn("Naver", (out / rel).read_text())
        self.assertEqual(catalog["report"]["marker_rules_dropped"], 2)      # misc/mix, and misc/all through it

    def run_build_command(self):
        return subprocess.run([sys.executable, "-m", "rr", "build"], cwd=self.repo, text=True,
                              capture_output=True, env={**os.environ, "PYTHONPATH": str(ROOT)})

    def test_the_build_command_says_when_an_exclusion_did_not_reach_a_bundle(self):
        done = self.run_build_command()
        self.assertEqual((done.returncode, done.stdout), (0, "built 4 rulesets (1 empty) -> dist\n"), done.stderr)
        # The bundle now also takes the upstream list itself, so what the service excludes comes back in.
        (self.repo / "rules/misc.toml").write_text(
            RULES_MISC.replace('members = ["misc/mix"]', 'members = ["misc/mix", "upstream/t/mix"]'))
        (self.repo / "custom/exclude/misc").mkdir(parents=True)
        (self.repo / "custom/exclude/misc/mix.list").write_text("DOMAIN-SUFFIX,example.com\n")
        done = self.run_build_command()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), [
            "built 4 rulesets (1 empty) -> dist",
            "note: 1 exclusion line(s) did not carry over to a bundle, which still matches them; "
            "see dist/overview.md"])
        catalog = json.loads((self.repo / "dist/catalog.json").read_text())
        self.assertEqual(catalog["report"]["leaks"], [
            {"ruleset": "misc/mix", "line": "DOMAIN-SUFFIX,example.com", "bundle": "misc/all"}])
        self.assertNotIn("DOMAIN-SUFFIX,example.com\n", (self.repo / "dist/standard/misc/mix.list").read_text())
        self.assertIn("DOMAIN-SUFFIX,example.com\n", (self.repo / "dist/standard/misc/all.list").read_text())

    def test_taxonomy_and_overview_show_where_lists_went_and_what_needs_attention(self):
        (self.repo / "upstream/t/Mix Plus.list").write_text("DOMAIN-SUFFIX,plus.example\n")
        (self.repo / "upstream/t/Other.list").write_text("DOMAIN,other.example\n")
        (self.repo / "upstream/t/Later.list").write_text("DOMAIN,later.example\n")
        (self.repo / "rules/upstream.toml").write_text(
            RULES_UPSTREAM.replace('"upstream/t/asn", ', "")
            + '\n[aliases]\nmixplus = "mix"\n\n[markers]\ndrop = ["USER-AGENT,Naver TV*"]\n'
              '\n[[pending]]\nlist = "upstream/t/later"\nwhy = "generic name; place it by hand"\n')
        (self.repo / "rules/misc.toml").write_text('''[folder]
title = "还没归类"

[bundle.all]
members = ["misc/mix", "upstream/t/asn", "upstream/t/mix-plus"]

[bundle.abroad]
services = "global"
members = ["upstream/t/asn"]
without = ["upstream/t/other"]

[service.mix]
region = "global"
sources = ["upstream/t/mix", "upstream/t/mix-plus"]

[service.odd]
region = "none"
sources = ["upstream/t/other"]
''')
        (self.repo / "custom/exclude/misc").mkdir(parents=True)
        (self.repo / "custom/exclude/misc/mix.list").write_text("DOMAIN-SUFFIX,plus.example\nDOMAIN,absent.example\n")
        out = self.repo / "dist"
        build(self.repo, out)
        taxonomy = (out / "taxonomy.md").read_text()
        for line in ["| misc | 还没归类 | 2 | 0 | 1 | 1 | misc/abroad、misc/all |",
                     "### misc/abroad", "- 本大类全部国外服务，共 1 个",
                     "- 去掉和这些清单相同的规则：upstream/t/other",
                     "- upstream/t/mix-plus",
                     "| upstream/t/mix | misc/mix | 同名 |",
                     "| upstream/t/mix-plus | misc/mix | 别名 |",
                     "| upstream/t/mix-plus | misc/all | 全集 |",
                     "| upstream/t/other | misc/odd | 指定 |",
                     "| upstream/t/asn | misc/abroad | 全集 |",
                     "| upstream/t/empty | — | 只留在原料层：test |",
                     "| upstream/t/later | — | 待归位：generic name; place it by hand |",
                     "| test | 1 |",
                     "- upstream/t/later：generic name; place it by hand",
                     "共 2 个：国内 0、国外 1、未定 1\n\nmix odd\n",
                     "- misc（1 个）：odd",
                     "- misc/mix：`DOMAIN,absent.example`",
                     "| misc/mix | `DOMAIN-SUFFIX,plus.example` | misc/all |"]:
            with self.subTest(line=line):
                self.assertIn(line, taxonomy)
        overview = (out / "overview.md").read_text()
        for line in ["- 规则集：9 份（原料 5、合成 2、全集 2）",
                     "- 去掉了标记规则的合成版和全集：3 份",
                     "| misc/mix | `DOMAIN-SUFFIX,plus.example` | misc/all |"]:
            with self.subTest(line=line):
                self.assertIn(line, overview)

    def test_a_pipe_in_a_reported_line_does_not_break_the_table(self):
        from rr.catalog import render_overview
        catalog = {"rulesets": [], "empty": [], "report": {"marker_rules_dropped": 0, "unused_excludes": [], "leaks": [
            {"ruleset": "misc/mix", "line": "DOMAIN-REGEX,(^|\\.)a\\.example$", "bundle": "misc/all"}]}}
        self.assertIn("| misc/mix | `DOMAIN-REGEX,(^\\|\\.)a\\.example$` | misc/all |", render_overview(catalog, []))

    def test_an_exclusion_that_cannot_be_checked_is_reported_everywhere_and_still_builds(self):
        (self.repo / "upstream/t/Mix.list").write_text(
            "DOMAIN-SUFFIX,example.com\nDOMAIN-SUFFIX,gone.example\nIP-CIDR,203.0.113.0/24,no-resolve\n"
            "IP-CIDR,198.51.100.0/24,no-resolve\nIP-ASN,13335\nIP-ASN,2906\n")
        (self.repo / "custom/exclude/misc").mkdir(parents=True)
        (self.repo / "custom/exclude/misc/mix.list").write_text("IP-CIDR,198.51.100.0/24\nDOMAIN-SUFFIX,gone.example\n")
        done = self.run_build_command()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), [
            "built 4 rulesets (1 empty) -> dist",
            "note: 1 rule set(s) have exclusions that could not be checked against some of the rules left "
            "in them; see dist/overview.md"])
        catalog = json.loads((self.repo / "dist/catalog.json").read_text())
        self.assertEqual(catalog["report"]["unverified"], [
            {"ruleset": "misc/mix", "reason": "IP-ASN", "lines": 1, "rules": 2}])
        row = "| misc/mix | 排除了网段，但规则集里还有按 AS 号匹配的规则（`IP-ASN`） | 1 | 2 |"
        for name in ("overview.md", "taxonomy.md"):
            with self.subTest(name=name):
                self.assertIn(row, (self.repo / "dist" / name).read_text())

    def test_every_kind_of_rule_that_cannot_be_checked_has_its_wording(self):
        from rr.catalog import render_overview
        from rr.exclude import UNVERIFIABLE_KINDS
        self.assertEqual([kind.value for kind in UNVERIFIABLE_KINDS], ["IP-ASN", "DOMAIN-KEYWORD", "DOMAIN-REGEX", "URL-REGEX", "AND"])
        report = {"marker_rules_dropped": 0, "unused_excludes": [], "leaks": [], "unverified": [
            {"ruleset": "misc/mix", "reason": kind.value, "lines": 1, "rules": 2} for kind in UNVERIFIABLE_KINDS]}
        overview = render_overview({"rulesets": [], "empty": [], "report": report}, [])
        for kind in UNVERIFIABLE_KINDS:
            with self.subTest(kind=kind.value):
                self.assertIn(f"（`{kind.value}`） | 1 | 2 |", overview)

    def test_a_rule_from_several_lists_names_them_all_in_the_provenance_file(self):
        (self.repo / "upstream/t/Twin.list").write_text("DOMAIN-SUFFIX,example.com\nDOMAIN,twin.example\n")
        (self.repo / "rules/misc.toml").write_text(RULES_MISC.replace(
            'sources = ["upstream/t/mix"]', 'sources = ["upstream/t/mix", "upstream/t/twin"]'))
        out = self.repo / "dist"
        build(self.repo, out)
        self.assertEqual((out / "provenance/misc/mix.tsv").read_text(),
                         "DOMAIN\ttwin.example\tupstream/t/twin\n"
                         "DOMAIN-SUFFIX\texample.com\tupstream/t/mix,upstream/t/twin\n"
                         "IP-CIDR\t203.0.113.0/24,no-resolve\tupstream/t/mix\n"
                         "USER-AGENT\tNaver TV*\tupstream/t/mix\n")

    def test_no_resolve_follows_upstream_through_every_file_of_a_build(self):
        # Two lists of one service: the same network in both spellings, a no-resolve network inside a
        # resolving one, neighbours in different spellings, and an AS number in both spellings.
        (self.repo / "upstream/t/Mix.list").write_text(
            "DOMAIN-SUFFIX,example.com\nIP-CIDR,203.0.113.0/24,no-resolve\nIP-CIDR,198.51.100.0/25,no-resolve\n"
            "IP-CIDR,192.0.2.0/25\nIP-CIDR6,2001:db8::/32,no-resolve\nIP-ASN,13335,no-resolve\n")
        (self.repo / "upstream/t/Twin.list").write_text(
            "IP-CIDR,203.0.113.0/24\nIP-CIDR,198.51.100.0/24\nIP-CIDR,192.0.2.128/25,no-resolve\n"
            "IP-CIDR6,2001:db8:1::/48,no-resolve\nIP-ASN,13335\n")
        (self.repo / "rules/misc.toml").write_text(RULES_MISC.replace(
            'sources = ["upstream/t/mix"]', 'sources = ["upstream/t/mix", "upstream/t/twin"]'))
        (self.repo / "custom/exclude/misc").mkdir(parents=True)
        (self.repo / "custom/exclude/misc/all.list").write_text("IP-CIDR,192.0.2.0/24,no-resolve\n")
        out = self.repo / "dist"
        catalog = build(self.repo, out)
        by = {entry["name"]: entry for entry in catalog["rulesets"]}
        rules = ("DOMAIN-SUFFIX,example.com\nIP-CIDR,192.0.2.0/25\nIP-CIDR,192.0.2.128/25,no-resolve\n"
                 "IP-CIDR,198.51.100.0/24\nIP-CIDR,203.0.113.0/24\nIP-CIDR6,2001:db8::/32,no-resolve\nIP-ASN,13335\n")
        head = "# name: misc/mix\n# sources: t (MIT)\n# rules: 7\n"
        self.assertEqual((out / "standard/misc/mix.list").read_text(),
                         "# name: misc/mix\n# layer: merged\n# sources: t (MIT)\n# rules: 7\n" + rules)
        self.assertEqual((out / "surge/misc/mix.list").read_text(), head + rules)
        self.assertEqual((out / "mihomo/misc/mix.list").read_text(), head + rules)
        self.assertEqual((out / "provenance/misc/mix.tsv").read_text(),
                         "DOMAIN-SUFFIX\texample.com\tupstream/t/mix\n"
                         "IP-CIDR\t192.0.2.0/25\tupstream/t/mix\n"
                         "IP-CIDR\t192.0.2.128/25,no-resolve\tupstream/t/twin\n"
                         "IP-CIDR\t198.51.100.0/24\tupstream/t/mix,upstream/t/twin\n"
                         "IP-CIDR\t203.0.113.0/24\tupstream/t/mix,upstream/t/twin\n"
                         "IP-CIDR6\t2001:db8::/32,no-resolve\tupstream/t/mix,upstream/t/twin\n"
                         "IP-ASN\t13335\tupstream/t/mix,upstream/t/twin\n")
        self.assertEqual((by["misc/mix"]["total"], by["misc/mix"]["counts"]),
                         (7, {"DOMAIN-SUFFIX": 1, "IP-CIDR": 4, "IP-CIDR6": 1, "IP-ASN": 1}))
        # The raw layer is the upstream list, option and all.
        self.assertEqual((out / "standard/upstream/t/twin.list").read_text().split("# rules: 5\n")[1],
                         "IP-CIDR,192.0.2.128/25,no-resolve\nIP-CIDR,198.51.100.0/24\nIP-CIDR,203.0.113.0/24\n"
                         "IP-CIDR6,2001:db8:1::/48,no-resolve\nIP-ASN,13335\n")
        self.assertEqual(by["upstream/t/twin"]["counts"], {"IP-CIDR": 3, "IP-CIDR6": 1, "IP-ASN": 1})
        # sing-box has no such option: one entry per network, collapsed across the two spellings.
        self.assertEqual(json.loads((out / "sing-box/misc/mix.json").read_text())["rules"], [
            {"domain_suffix": ["example.com"],
             "ip_cidr": ["192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "2001:db8::/32"]}])
        # An excluded network goes in both spellings, however the exclusion line is spelled.
        bundle = (out / "standard/misc/all.list").read_text()
        self.assertNotIn("192.0.2.", bundle)
        self.assertIn("IP-CIDR,198.51.100.0/24\n", bundle)
        self.assertEqual(by["misc/all"]["excluded"], 2)
        # Every file with rules in it can be read back, and says how many lines it has.
        for path in sorted(out.glob("standard/**/*.list")):
            text = path.read_text()
            self.assertEqual(len(load_standard(text, str(path))), int(text.split("# rules: ")[1].split("\n")[0]))
