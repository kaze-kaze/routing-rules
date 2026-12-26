import json
import pathlib
import posixpath
import re
import tempfile
import unittest
from rr.build import build
from rr.index import REPO, SPLIT_ABOVE, render_index

ROOT = pathlib.Path(__file__).resolve().parent.parent

RAW = "https://raw.githubusercontent.com/o/r"
OTHER_FILES = {"taxonomy.md", "overview.md", "SOURCES.md", "catalog.json"}  # written by the build, not by the index
_LINK = re.compile(r'\]\(([^)\s]+)\)|href="([^"]+)"')


def entry(name, layer, folder, *, total=1, surge=True, mihomo=True, singbox=True, **more):
    """One rule set the way catalog.json describes it."""
    formats = {
        "standard": {"path": f"standard/{name}.list"},
        "surge": {"path": f"surge/{name}.list"} if surge else {"omitted": {"DOMAIN-REGEX": total}},
        "mihomo": {"path": f"mihomo/{name}.list"} if mihomo else {"omitted": {"USER-AGENT": total}},
        "sing-box": ({"path": f"sing-box/{name}.json", "binary": f"sing-box/{name}.srs"} if singbox
                     else {"omitted": {"USER-AGENT": total}}),
    }
    return {"name": name, "layer": layer, "folder": folder, "total": total, "formats": formats, **more}


def service(name, region, sources, **more):
    return entry(name, "merged", name.split("/")[0], region=region, members=[],
                 sources=[{"id": source, "license": "MIT"} for source in sources], **more)


def bundle(name, members, **more):
    return entry(name, "bundle", name.split("/")[0], region=None, members=members,
                 sources=[{"id": "a", "license": "MIT"}], **more)


def upstream(name, license="MIT", **more):
    return entry(name, "upstream", "upstream", source=name.split("/")[1], license=license, **more)


def links(text):
    return [first or second for first, second in _LINK.findall(text)]


BIG = ["9news", "_odd", *(f"a{number:03}" for number in range(200)),
       *(f"b{number:03}" for number in range(SPLIT_ABOVE - 201))]  # one more than fits on a page
CATALOG = {
    "schema": 2,
    "folders": [
        {"id": "ai", "title": "AI 服务", "services": 4, "bundles": ["ai/ai", "ai/everything"]},
        {"id": "misc", "title": "还没归类", "services": 0, "bundles": []},
        {"id": "extra", "title": "别的", "services": 0, "bundles": []},
        {"id": "upstream", "title": "原料层", "services": 0, "bundles": []},
    ],
    "rulesets": sorted([
        # the last member is what custom/add/ai/ai.list puts in: rules of our own, not a rule set
        bundle("ai/ai", ["ai/moo", "ai/openai", "upstream/small/apple@cn", "custom/add/ai/ai"], total=1300),
        bundle("ai/everything", ["ai/ai", "ai/deepseek"], total=1305),
        service("ai/openai", "global", ["a", "b"], total=1234),
        service("ai/moo", "global", ["a"], total=2, mihomo=False, singbox=False),
        service("ai/deepseek", "cn", ["a"], total=5),
        service("ai/tld-!cn", "none", ["b"], total=7),
        upstream("upstream/small/apple@cn", "NONE", total=3),
        upstream("upstream/small/media/netflix", "CC-BY-SA-2.0", total=4, surge=False),
        upstream("upstream/ghost/x"), upstream("upstream/zeta/x"), upstream("upstream/yak/x"),  # not in the manifest
        *(upstream(f"upstream/big/{name}") for name in BIG),
    ], key=lambda item: item["name"]),
    "empty": [],
    "report": {},
}
MANIFEST = {
    "schema": 1,
    "main_commit": "c" * 40,
    "sources": {
        "big": {"repo": "o/big", "branch": "main", "commit": "1" * 40,
                "committed_at": "2026-11-24T14:55:41Z", "license": "MIT"},
        "small": {"repo": "o/small", "branch": "main", "commit": "1" * 40,
                  "committed_at": "2026-11-24T14:55:41Z", "license": "NONE"},
    },
    "tools": {},
}


class RenderIndexTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = render_index(CATALOG, MANIFEST, repo="o/r")

    def test_pages(self):
        self.assertEqual(sorted(self.pages), sorted([
            "README.md", "index/ai.md", "index/misc.md", "index/extra.md",
            "index/upstream/big.md", "index/upstream/big/0-9.md", "index/upstream/big/a.md",
            "index/upstream/big/b.md", "index/upstream/big/other.md",
            "index/upstream/small.md", "index/upstream/ghost.md", "index/upstream/yak.md",
            "index/upstream/zeta.md"]))
        for path, text in self.pages.items():
            with self.subTest(path=path):
                self.assertTrue(text.endswith("\n"))
                self.assertFalse(text.endswith("\n\n"))

    def test_every_rule_set_is_listed_once(self):
        self.assertEqual(len(BIG), SPLIT_ABOVE + 1)
        for item in CATALOG["rulesets"]:
            with self.subTest(name=item["name"]):
                found = sum(text.count(f"`{item['name']}` |")
                            for path, text in self.pages.items() if path != "README.md")
                self.assertEqual(found, 1)

    def test_a_rule_set_links_to_the_addresses_a_program_is_given(self):
        self.assertIn(f"| `ai/openai` | 1,234 | [.list]({RAW}/release/surge/ai/openai.list) | "
                      f"[.list]({RAW}/release/mihomo/ai/openai.list) | "
                      f"[.srs]({RAW}/release-bin/sing-box/ai/openai.srs) | a · b |", self.pages["index/ai.md"])

    def test_an_upstream_list_links_the_same_way(self):
        self.assertIn(f"| `upstream/ghost/x` | 1 | [.list]({RAW}/release/surge/upstream/ghost/x.list) | "
                      f"[.list]({RAW}/release/mihomo/upstream/ghost/x.list) | "
                      f"[.srs]({RAW}/release-bin/sing-box/upstream/ghost/x.srs) |",
                      self.pages["index/upstream/ghost.md"])

    def test_at_signs_and_exclamation_marks_stay_in_the_address(self):
        self.assertIn(f"({RAW}/release/surge/upstream/small/apple@cn.list)", self.pages["index/upstream/small.md"])
        self.assertIn(f"({RAW}/release-bin/sing-box/ai/tld-!cn.srs)", self.pages["index/ai.md"])

    def test_a_program_without_a_file_gets_a_dash_instead_of_a_link(self):
        self.assertIn(f"| `ai/moo` | 2 | [.list]({RAW}/release/surge/ai/moo.list) | — | — | a |",
                      self.pages["index/ai.md"])
        self.assertIn("| `upstream/small/media/netflix` | 4 | — | [.list](", self.pages["index/upstream/small.md"])

    def test_a_bundle_says_what_it_is_made_of(self):
        for path, start in (("README.md", "| 🤖 `ai/ai` |"), ("index/ai.md", "| `ai/ai` |")):
            with self.subTest(path=path):
                self.assertIn(f"{start} 2 个服务 + 1 份上游清单 + 自己加的规则 | 1,300 | "
                              f"[.list]({RAW}/release/surge/ai/ai.list) |", self.pages[path])
        self.assertIn("| `ai/everything` | 1 个服务 + 1 个全集 | 1,305 |", self.pages["index/ai.md"])

    def test_services_are_grouped_into_abroad_china_and_undecided(self):
        page = self.pages["index/ai.md"]
        order = ['## <a name="bundles"></a>⭐ 全集（2）', "`ai/ai` |", "`ai/everything` |",
                 '## <a name="global"></a>🌍 国外（2）', "`ai/moo` |", "`ai/openai` |",
                 '## <a name="cn"></a>🐼 国内（1）', "`ai/deepseek` |",
                 '## <a name="undecided"></a>❔ 还没定国内国外（1）', "`ai/tld-!cn` |"]
        positions = [page.index(text) for text in order]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("[全集 2](#bundles) · [国外 2](#global) · [国内 1](#cn) · [还没定 1](#undecided)", page)

    def test_the_front_page_leads_to_every_folder_and_every_source(self):
        front = self.pages["README.md"]
        for line in ["| 🤖 **AI 服务** | `ai/` | 2 | 4 | [全部 6 份 →](index/ai.md) |",
                     "| 🧩 **还没归类** | `misc/` | 0 | 0 | [全部 0 份 →](index/misc.md) |",
                     "| 📁 **别的** | `extra/` | 0 | 0 | [全部 0 份 →](index/extra.md) |",
                     f"| `big` | [o/big](https://github.com/o/big) | MIT | {SPLIT_ABOVE + 1} | {SPLIT_ABOVE + 1} | "
                     f"[全部 {SPLIT_ABOVE + 1} 份 →](index/upstream/big.md) |",
                     "| `small` | [o/small](https://github.com/o/small) | 未声明 · CC-BY-SA-2.0 | 2 | 7 | "
                     "[全部 2 份 →](index/upstream/small.md) |",
                     "| `ghost` | — | MIT | 1 | 1 | [全部 1 份 →](index/upstream/ghost.md) |"]:
            with self.subTest(line=line):
                self.assertIn(line, front)
        self.assertNotIn("原料层", front.split("按大类找")[2].split("上游原样")[0])  # upstream is not a folder row

    def test_sources_come_in_the_order_of_the_manifest_and_then_by_name(self):
        front = self.pages["README.md"]
        positions = [front.index(f"| `{source}` |") for source in ("big", "small", "ghost", "yak", "zeta")]
        self.assertEqual(positions, sorted(positions))

    def test_the_front_page_counts_what_is_published(self):
        front = self.pages["README.md"]
        rules = sum(item["total"] for item in CATALOG["rulesets"])
        self.assertGreater(rules, 1000)
        self.assertIn(f"**{len(CATALOG['rulesets'])}** 份规则集 · **{rules:,}** 条规则 · **5** 家上游", front)

    def test_a_moved_service_counts_under_its_new_folder_and_keeps_its_old_address(self):
        moved = service("tools/figma", "global", ["a"], total=37, mihomo=False)
        alias = service("misc/figma", None, ["a"], total=37, mihomo=False, alias_of=moved["name"])
        catalog = {**CATALOG,
                   "folders": [*CATALOG["folders"], {"id": "tools", "title": "工具", "services": 1, "bundles": []}],
                   "rulesets": [*CATALOG["rulesets"], moved, alias]}
        pages = render_index(catalog, MANIFEST, repo="o/r")
        front = pages["README.md"]
        rules = sum(item["total"] for item in CATALOG["rulesets"]) + moved["total"]
        self.assertIn(f"**{len(CATALOG['rulesets']) + 1}** 份规则集 · **{rules:,}** 条规则", front)
        self.assertIn("| 🛠️ **工具** | `tools/` | 0 | 1 | [全部 1 份 →](index/tools.md) |", front)
        self.assertIn("| 🧩 **还没归类** | `misc/` | 0 | 0 | [旧地址 1 个 →](index/misc.md#aliases) |", front)

        tools_page, misc_page = pages["index/tools.md"], pages["index/misc.md"]
        self.assertIn('[国外 1](#global)', tools_page)
        self.assertIn(f"| `tools/figma` | 37 | [.list]({RAW}/release/surge/tools/figma.list) |", tools_page)
        self.assertIn('## <a name="aliases"></a>🔗 兼容地址（1）', misc_page)
        self.assertIn("共 0 份规则集，保留 1 个旧地址：[旧地址 1](#aliases)", misc_page)
        self.assertIn("[怎么引用](../README.md#use)", misc_page)
        self.assertIn(f"| `misc/figma` | `tools/figma` | [.list]({RAW}/release/surge/misc/figma.list) | — | "
                      f"[.srs]({RAW}/release-bin/sing-box/misc/figma.srs) |", misc_page)
        self.assertNotIn('name="undecided"', misc_page)

    def test_the_front_page_says_how_an_address_is_written(self):
        front = self.pages["README.md"]
        for line in [f"`{RAW}/release/surge/<名字>.list`", f"`{RAW}/release/mihomo/<名字>.list`",
                     f"`{RAW}/release/surge-domainset/<名字>.list`（`DOMAIN-SET`）",
                     f"`{RAW}/release/surge-ruleset/<名字>.list`（`RULE-SET`）",
                     "(https://github.com/o/r#surge-用拆分文件)",
                     f"`{RAW}/release/mihomo-domain/<名字>.list`（`behavior: domain`，`format: text`）",
                     f"`{RAW}/release/mihomo-ipcidr/<名字>.list`（`behavior: ipcidr`，`format: text`）",
                     f"`{RAW}/release/mihomo-classical/<名字>.list`（`behavior: classical`，`format: text`）",
                     f"`{RAW}/release-bin/sing-box/<名字>.srs`", "`ext:rr-site.dat:<名字>`", "`_at_`",
                     "(https://github.com/o/r#怎么引用)"]:
            with self.subTest(line=line):
                self.assertIn(line, front)

    def test_a_big_source_is_split_by_the_first_character_of_the_name(self):
        hub = self.pages["index/upstream/big.md"]
        for line in ["| `0-9` | 1 | [打开 →](big/0-9.md) |", "| `a` | 200 | [打开 →](big/a.md) |",
                     f"| `b` | {SPLIT_ABOVE - 201} | [打开 →](big/b.md) |", "| 其他 | 1 | [打开 →](big/other.md) |"]:
            with self.subTest(line=line):
                self.assertIn(line, hub)
        self.assertNotIn("`upstream/big/", hub)
        self.assertIn("`upstream/big/9news` |", self.pages["index/upstream/big/0-9.md"])
        self.assertIn("`upstream/big/_odd` |", self.pages["index/upstream/big/other.md"])
        page = self.pages["index/upstream/big/a.md"]
        self.assertIn("[0-9](0-9.md) · **a** · [b](b.md) · [其他](other.md)", page)
        self.assertIn("[← 总目录](../../../README.md) · [← big](../big.md)", page)
        self.assertEqual(page.count("`upstream/big/a"), 200)

    def test_a_small_source_is_one_page(self):
        page = self.pages["index/upstream/small.md"]
        self.assertIn("[← 总目录](../../README.md)", page)
        self.assertIn("来自 [o/small](https://github.com/o/small)，许可证：未声明；"
                      "其中 1 份是 CC-BY-SA-2.0，见 [`SOURCES.md`](../../SOURCES.md)。共 2 份", page)

    def test_a_source_whose_lists_all_have_its_license_says_it_once(self):
        self.assertIn("来自 [o/big](https://github.com/o/big)，许可证：MIT。共", self.pages["index/upstream/big.md"])
        self.assertIn("\n许可证：MIT。共 1 份", self.pages["index/upstream/ghost.md"])

    def test_a_folder_without_rule_sets_and_a_source_the_manifest_does_not_know_still_get_a_page(self):
        self.assertIn("[← 总目录](../README.md)", self.pages["index/misc.md"])
        self.assertIn("（无）", self.pages["index/misc.md"])
        self.assertNotIn("github.com", self.pages["index/upstream/ghost.md"])

    def test_every_link_between_pages_leads_to_a_page_that_is_written(self):
        for path, text in self.pages.items():
            for target in links(text):
                if target.startswith(("https://", "#")):
                    continue
                with self.subTest(path=path, target=target):
                    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(path), target.split("#")[0]))
                    self.assertIn(resolved, {*self.pages, *OTHER_FILES})

    def test_every_link_within_a_page_has_its_anchor(self):
        for path, text in self.pages.items():
            for target in links(text):
                if target.startswith("#"):
                    with self.subTest(path=path, target=target):
                        self.assertIn(f'<a name="{target[1:]}"></a>', text)
        self.assertIn("#", "".join(links(self.pages["README.md"])))  # the front page does have such links

    def test_every_address_is_one_of_ours_or_a_repository(self):
        allowed = (f"{RAW}/release/", f"{RAW}/release-bin/", "https://github.com/o/")
        for path, text in self.pages.items():
            for target in links(text):
                if target.startswith("https://"):
                    with self.subTest(path=path, target=target):
                        self.assertTrue(target.startswith(allowed))
        self.assertNotIn("![", "".join(self.pages.values()))  # no images: nothing is loaded from elsewhere

    def test_nothing_in_it_changes_from_one_build_to_the_next(self):
        for path, text in self.pages.items():
            for needle in ("c" * 40, "1" * 40, "2026-11-24"):
                with self.subTest(path=path, needle=needle):
                    self.assertNotIn(needle, text)
        self.assertEqual(self.pages, render_index(CATALOG, MANIFEST, repo="o/r"))

    def test_another_commit_of_ours_or_of_an_upstream_changes_no_page(self):
        later = {"schema": 1, "main_commit": "d" * 40, "tools": {"sing-box": "9.9.9"}, "sources": {
            source: {**info, "commit": "2" * 40, "committed_at": "2027-01-02T03:04:05Z", "branch": "next"}
            for source, info in MANIFEST["sources"].items()}}
        self.assertEqual(self.pages, render_index(CATALOG, later, repo="o/r"))

    def test_the_repository_is_ours_unless_told_otherwise(self):
        front = render_index(CATALOG, MANIFEST)["README.md"]
        self.assertIn("https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/ai/ai.list", front)


class RealIndexTest(unittest.TestCase):
    """The directory of a build of today's snapshot, as it is written to disk."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.out = pathlib.Path(tmp.name) / "dist"
        cls.catalog = build(ROOT, cls.out)
        cls.pages = {path.relative_to(cls.out).as_posix(): path.read_text(encoding="utf-8")
                     for path in [cls.out / "README.md", *sorted((cls.out / "index").rglob("*.md"))]}

    def test_the_build_writes_exactly_the_pages_of_the_directory(self):
        manifest = json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(self.pages, render_index(self.catalog, manifest))
        self.assertEqual(sorted(path.relative_to(self.out).as_posix() for path in (self.out / "index").rglob("*")
                                if path.is_file()), sorted(set(self.pages) - {"README.md"}))

    def test_every_published_rule_set_is_listed_once(self):
        listed = sorted(name for path, text in self.pages.items() if path != "README.md"
                        # a rule set name has a slash in it; the first-character labels of a split source do not
                        for name in re.findall(r"^\| `([^`]+/[^`]+)` \|", text, flags=re.MULTILINE))
        self.assertEqual(listed, sorted(item["name"] for item in self.catalog["rulesets"]))

    def test_the_front_page_lists_every_bundle(self):
        front = self.pages["README.md"]
        for item in self.catalog["rulesets"]:
            if item["layer"] == "bundle":
                with self.subTest(name=item["name"]):
                    self.assertEqual(front.count(f" `{item['name']}` | "), 1)

    def test_every_address_leads_to_a_file_of_this_build(self):
        raw = f"https://raw.githubusercontent.com/{REPO}"
        checked = 0
        for path, text in self.pages.items():
            for target in links(text):
                if target.startswith(f"{raw}/release/"):
                    file = self.out / target.removeprefix(f"{raw}/release/")
                elif target.startswith(f"{raw}/release-bin/"):
                    # Binaries are not compiled here; every .srs is compiled from the .json next to it.
                    file = (self.out / target.removeprefix(f"{raw}/release-bin/")).with_suffix(".json")
                else:
                    continue
                checked += 1
                if not file.is_file():
                    self.fail(f"{path}: {target} is not a file of this build")
        self.assertGreater(checked, 10000)

    def test_every_link_between_pages_leads_to_a_page_that_is_written(self):
        for path, text in self.pages.items():
            for target in links(text):
                if not target.startswith(("https://", "#")):
                    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(path), target.split("#")[0]))
                    if not (self.out / resolved).is_file():
                        self.fail(f"{path}: {target} leads nowhere")

    def test_no_page_is_too_big_for_github_to_show(self):
        # GitHub cuts a README off after 500 KiB.
        for path, text in self.pages.items():
            with self.subTest(path=path):
                self.assertLess(len(text.encode()), 400_000)

    def test_the_one_big_source_is_split(self):
        self.assertIn("index/upstream/v2fly/a.md", self.pages)
        self.assertIn("index/upstream/v2fly/0-9.md", self.pages)
        self.assertNotIn("`upstream/v2fly/", self.pages["index/upstream/v2fly.md"])
        self.assertIn("| `upstream/v2fly/openai` |", self.pages["index/upstream/v2fly/o.md"])
        self.assertIn("| `upstream/dler/media/netflix` |", self.pages["index/upstream/dler.md"])

    def test_no_page_carries_a_date(self):
        for path, text in self.pages.items():
            with self.subTest(path=path):
                self.assertIsNone(re.search(r"\d{4}-\d{2}-\d{2}", text))

    def test_lists_with_their_own_license_are_pointed_out(self):
        page = self.pages["index/upstream/sukka.md"]
        self.assertIn("许可证：AGPL-3.0；其中 2 份是 CC-BY-SA-2.0，见 [`SOURCES.md`](../../SOURCES.md)。", page)
        self.assertIn("| AGPL-3.0 · CC-BY-SA-2.0 |", self.pages["README.md"])


if __name__ == "__main__":
    unittest.main()
