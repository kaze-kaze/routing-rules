import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from rr.draft import draft, upstream_folders, write_draft
from rr.parsers.v2fly import include_graph
from rr.rawlayer import build_raw_layer
from rr.recipes import load_recipes
from rr.review import review
from rr.sources import ListSpec, Source

REPO = pathlib.Path(__file__).resolve().parent.parent
V_FILES = {
    "category-entertainment": "include:netflix\ninclude:disney\ninclude:category-games\nstray.example\n",
    "category-games": "include:steam\n",
    "category-ads-all": "include:adnet\ninclude:netflix @ads\n",
    "geolocation-cn": "include:bilibili\n",
    "geolocation-!cn": "include:category-entertainment\n",
    "netflix": "netflix.com\nnflxads.example @ads\n",
    "disney": "disney.com\n", "steam": "steampowered.com\n", "bilibili": "bilibili.com\n",
    "adnet": "adnet.example\n", "orphan": "orphan.example\n",
}
D_FILES = {"Media/Netflix.list": "DOMAIN-SUFFIX,nflxvideo.net\n",
           "Media/Disney Plus.list": "DOMAIN-SUFFIX,disneyplus.com\n",
           "Proxy.list": "DOMAIN-SUFFIX,example.org\n", "Joox.list": "DOMAIN-SUFFIX,joox.com\n"}
SOURCES = (
    Source(id="d", repo="o/d", branch="main", license="NONE", license_files=(), lists=(
        ListSpec(root="", include=("**/*.list",), exclude=(), parser="surge", strip_suffix=".list"),)),
    Source(id="v", repo="o/v", branch="master", license="MIT", license_files=(), lists=(
        ListSpec(root="data", include=("*",), exclude=(), parser="v2fly", strip_suffix=""),)),
)
UPSTREAM = '''[draft]
folder_priority = ["games", "streaming"]
generic = ["proxy"]
groups = ["category-*", "geolocation-*"]
ads = ["category-ads-all"]
region_cn = "upstream/v/geolocation-cn"
region_global = "upstream/v/geolocation-!cn"

[aliases]
disneyplus = "disney"

[[keep]]
match = ["upstream/v/*@*"]
why = "attribute variants"
'''
HEADS = {
    "upstream.toml": UPSTREAM,
    "streaming.toml": ('[folder]\ntitle = "流媒体"\n\n[draft]\nv2fly = ["category-entertainment"]\nnames = ["joox"]\n\n'
                       '[bundle.streaming]\nservices = "global"\nmembers = ["upstream/v/category-entertainment"]\n'),
    "games.toml": '[folder]\ntitle = "游戏"\n\n[draft]\nv2fly = ["category-games"]\n',
    "misc.toml": '[folder]\ntitle = "其他"\n',
}
STREAMING_APPEND = '''
[service.disney]
region = "global"
sources = ["upstream/d/media/disney-plus", "upstream/v/disney"]

[service.joox]
region = "none"
sources = ["upstream/d/joox"]

[service.netflix]
region = "global"
sources = ["upstream/d/media/netflix", "upstream/v/netflix"]
'''
MISC_APPEND = '''
[service.bilibili]
region = "cn"
sources = ["upstream/v/bilibili"]

[service.orphan]
region = "none"
sources = ["upstream/v/orphan"]
'''
GROUP_WHY = "v2fly group list; add it to a bundle or to [[keep]]"
UPSTREAM_APPEND = ('\n[[keep]]\nmatch = ["upstream/v/adnet"]\nwhy = "ads or telemetry only"\n'
                   '\n[[pending]]\nlist = "upstream/d/proxy"\nwhy = "generic name; place it by hand"\n'
                   + "".join(f'\n[[pending]]\nlist = "upstream/v/{name}"\nwhy = "{GROUP_WHY}"\n'
                             for name in ("category-ads-all", "category-games", "geolocation-!cn", "geolocation-cn")))


class DraftTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.rules = self.root / "rules"
        self.rules.mkdir()
        for name, text in HEADS.items():
            (self.rules / name).write_text(text, encoding="utf-8")
        self.v_files = dict(V_FILES)
        self.d_files = dict(D_FILES)

    def run_draft(self, *, today=None):
        for rel, text in self.d_files.items():
            path = self.root / "upstream/d" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        for name, text in self.v_files.items():
            path = self.root / "upstream/v/data" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        raw = build_raw_layer(SOURCES, self.root / "upstream")
        return draft(load_recipes(self.rules, check_aliases=False), raw,
                     {"v": include_graph(self.v_files, "v:data")}, today=today)

    def texts(self):
        return {path.name: path.read_text(encoding="utf-8") for path in sorted(self.rules.iterdir())}

    def test_first_draft_places_every_list(self):
        result = self.run_draft()
        self.assertEqual(dict(result.appends), {
            "streaming.toml": STREAMING_APPEND,
            "games.toml": '\n[service.steam]\nregion = "global"\nsources = ["upstream/v/steam"]\n',
            "misc.toml": MISC_APPEND,
            "upstream.toml": UPSTREAM_APPEND})
        for line in ["new service games/steam <- upstream/v/steam",
                     "new service streaming/netflix <- upstream/v/netflix",
                     "source upstream/d/media/netflix -> streaming/netflix",
                     "source upstream/d/media/disney-plus -> streaming/disney",
                     "keep upstream/v/adnet (ads or telemetry only)",
                     "pending upstream/d/proxy (generic name; place it by hand)"]:
            with self.subTest(line=line):
                self.assertIn(line, result.actions)
        self.assertEqual(list(result.actions), sorted(result.actions))

    def test_writing_only_appends_and_a_second_run_changes_nothing(self):
        before = self.texts()
        write_draft(self.rules, self.run_draft())
        after = self.texts()
        for name in before:
            with self.subTest(name=name):
                self.assertTrue(after[name].startswith(before[name]))
                self.assertGreater(len(after[name]), len(before[name]))
        load_recipes(self.rules)                              # strict: the alias target exists now
        again = self.run_draft()
        self.assertEqual((dict(again.appends), again.actions), ({}, ()))

    def test_ads_alone_do_not_change_the_service_folder_but_regional_includes_still_count(self):
        self.v_files["category-games"] += "include:netflix @ads\ninclude:orphan @cn\ninclude:disney @telemetry\n"
        self.v_files["orphan"] += "orphan.cn @cn\n"
        self.v_files["disney"] += "events.example @telemetry\n"
        write_draft(self.rules, self.run_draft())
        services = load_recipes(self.rules).service_keys()
        self.assertEqual(services["netflix"].folder, "streaming")
        self.assertEqual(services["disney"].folder, "streaming")
        self.assertEqual(services["orphan"].folder, "games")

    def test_existing_services_are_reviewed_again_without_moving_them_or_resetting_their_age(self):
        self.d_files["Hollow.list"] = "# empty\n"
        write_draft(self.rules, self.run_draft(today=date(2026, 12, 2)))
        recipes, original = load_recipes(self.rules), self.texts()
        self.assertEqual(recipes.pending_since["upstream/d/hollow"], date(2026, 12, 2))
        old = upstream_folders(recipes, {"v": include_graph(self.v_files, "old")})
        self.v_files["category-games"] += "include:orphan\ninclude:netflix\n"
        self.v_files["category-entertainment"] = self.v_files["category-entertainment"].replace("include:disney\n", "")
        self.d_files["Hollow.list"] = "DOMAIN,now.example\n"
        new = upstream_folders(recipes, {"v": include_graph(self.v_files, "new")})
        today = date(2026, 12, 25)
        again = self.run_draft(today=today)
        self.assertEqual(again.actions, ())
        write_draft(self.rules, again)
        self.assertEqual(self.texts(), original)
        known = frozenset(service.name for service in recipes.services())
        text = "\n".join(review(recipes, new, previous=old, empty=frozenset(), today=today, known=known))
        self.assertIn("`misc/orphan`（2026-12-02 首次发现，已等 23 天）", text)
        self.assertIn("建议核对 `games/orphan`", text)
        self.assertIn("清单现在已有规则", text)
        self.assertIn("`streaming/netflix` 同时属于 `games`、`streaming`", text)
        self.assertIn("`streaming/disney` 的 `upstream/v/disney` 由 `streaming` 变为 无上游分类", text)
        later = "\n".join(review(recipes, new, previous=new, empty=frozenset(), today=today, known=known))
        self.assertIn("建议核对 `games/orphan`", later)
        self.assertNotIn("新出现或有变化的跨类重叠", later)
        self.assertNotIn("已有服务的上游分类变化", later)

    def test_manual_choice_wins_and_an_old_catalog_is_not_a_day_of_new_conflicts(self):
        write_draft(self.rules, self.run_draft())
        recipes = load_recipes(self.rules)
        claims = {"upstream/d/joox": ("games", "streaming")}
        text = "\n".join(review(recipes, claims, empty=frozenset(), today=date(2026, 12, 2),
                                known=frozenset(["streaming/joox"])))
        self.assertNotIn("建议核对 `games/joox`", text)
        self.assertNotIn("新出现或有变化的跨类重叠", text)
        self.assertIn("本次建立比较基线", text)
        self.assertIn("`games/steam` ← `upstream/v/steam`", text)
        self.assertNotIn("`misc/orphan` ←", text)
        self.assertIn("按地区自动收入 `streaming/streaming`", text)

    def test_a_former_name_is_reserved_for_subscribers(self):
        write_draft(self.rules, self.run_draft())
        with (self.rules / "misc.toml").open("a") as out:
            out.write('formerly = ["misc/old-name"]\n')
        self.d_files["Old Name.list"] = "DOMAIN,new.example\n"
        result = self.run_draft()
        self.assertIn("pending upstream/d/old-name (its key is taken in the folder it belongs to; place it by hand)",
                      result.actions)
        write_draft(self.rules, result)
        self.assertIn("upstream/d/old-name", dict(load_recipes(self.rules).pending))

    def test_a_new_list_for_an_existing_service_is_appended_at_the_end(self):
        write_draft(self.rules, self.run_draft())
        before = self.texts()
        self.d_files["Media/Steam.list"] = "DOMAIN-SUFFIX,steamcontent.com\n"
        result = self.run_draft()
        self.assertEqual(dict(result.appends), {
            "games.toml": '\n[[added]]\nservice = "steam"\nsource = "upstream/d/media/steam"\n'})
        write_draft(self.rules, result)
        self.assertTrue(self.texts()["games.toml"].startswith(before["games.toml"]))
        recipes = load_recipes(self.rules)
        steam = recipes.service_keys()["steam"]
        self.assertEqual(steam.sources, ("upstream/d/media/steam", "upstream/v/steam"))
        text = "\n".join(review(recipes, {}, today=date(2026, 12, 25), empty=frozenset(),
                                known=frozenset(["games/steam", "upstream/v/steam"])))
        self.assertIn("并入已有服务的新清单（1 项）", text)
        self.assertIn("`upstream/d/media/steam` → `games/steam`", text)

    def test_a_file_rewritten_by_hand_is_appended_to_without_touching_it(self):
        write_draft(self.rules, self.run_draft())
        by_hand = ('# 我自己整理过的\n[folder]\ntitle = "流媒体"\n[draft]\nnames = ["joox"]\n'
                   'v2fly = [\n  "category-entertainment",   # 影音\n]\n\n'
                   '[service.netflix]\nsources = [\n  "upstream/v/netflix",\n  "upstream/d/media/netflix",\n]\n'
                   'region = "global"\n\n[bundle.streaming]\nmembers = ["upstream/v/category-entertainment"]\n'
                   'services = "global"\n\n[service.joox]\nregion = "global"\nsources = ["upstream/d/joox"]\n'
                   '[service.disney]\nregion = "global"\n'
                   'sources = ["upstream/d/media/disney-plus", "upstream/v/disney"]')     # no newline at the end
        (self.rules / "streaming.toml").write_text(by_hand, encoding="utf-8")
        self.v_files["hulu"] = "hulu.com\n"
        self.v_files["category-entertainment"] += "include:hulu\n"
        result = self.run_draft()
        self.assertEqual(dict(result.appends), {
            "streaming.toml": '\n[service.hulu]\nregion = "global"\nsources = ["upstream/v/hulu"]\n'})
        write_draft(self.rules, result)
        self.assertTrue(self.texts()["streaming.toml"].startswith(by_hand))
        keys = load_recipes(self.rules).service_keys()
        self.assertEqual(keys["hulu"].name, "streaming/hulu")
        self.assertEqual(keys["netflix"].sources, ("upstream/d/media/netflix", "upstream/v/netflix"))

    def test_when_appending_would_break_the_file_nothing_is_written(self):
        write_draft(self.rules, self.run_draft())
        closed = ('service = { steam = { region = "global", sources = ["upstream/v/steam"] } }\n'
                  '[folder]\ntitle = "游戏"\n[draft]\nv2fly = ["category-games"]\n')
        (self.rules / "games.toml").write_text(closed, encoding="utf-8")     # an inline table cannot be extended
        self.v_files["doom"] = "doom.example\n"
        self.v_files["category-games"] += "include:doom\n"
        result = self.run_draft()
        before = self.texts()
        with self.assertRaisesRegex(ValueError, "rules/games.toml"):
            write_draft(self.rules, result)
        self.assertEqual(self.texts(), before)

    def test_an_alias_that_leads_nowhere_is_an_error(self):
        (self.rules / "upstream.toml").write_text(UPSTREAM.replace('"disney"', '"nowhere"'), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "alias disneyplus points to 'nowhere'"):
            self.run_draft()

    def test_attribute_variants_and_empty_lists_are_left_for_a_person(self):
        (self.rules / "upstream.toml").write_text(UPSTREAM.replace("upstream/v/*@*", "upstream/v/*@nothing"),
                                                  encoding="utf-8")
        self.d_files["Hollow.list"] = "# no rules yet\n"
        result = self.run_draft()
        for line in ["pending upstream/v/netflix@ads (attribute variant)",
                     "pending upstream/d/hollow (empty list; place it when it has rules)"]:
            with self.subTest(line=line):
                self.assertIn(line, result.actions)
        self.assertNotIn("hollow", result.appends["misc.toml"])

    def test_an_empty_list_still_joins_the_service_of_its_name(self):
        self.d_files["Steam.list"] = "# no rules yet\n"
        result = self.run_draft()
        self.assertIn("source upstream/d/steam -> games/steam", result.actions)

    def test_keys_are_quoted_and_underscores_become_hyphens(self):
        self.v_files["tiktok-!cn"] = "tiktok.example\n"
        self.d_files["Apple_Music.list"] = "DOMAIN-SUFFIX,music.example\n"
        result = self.run_draft()
        self.assertIn('\n[service."tiktok-!cn"]\nregion = "none"\nsources = ["upstream/v/tiktok-!cn"]\n',
                      result.appends["misc.toml"])
        self.assertIn('\n[service.apple-music]\nregion = "none"\nsources = ["upstream/d/apple_music"]\n',
                      result.appends["misc.toml"])
        write_draft(self.rules, result)
        self.assertEqual(load_recipes(self.rules).service_keys()["applemusic"].name, "misc/apple-music")

    def test_a_name_that_is_also_a_bundle_is_not_placed_by_the_machine(self):
        self.d_files["Streaming.list"] = "DOMAIN-SUFFIX,stream.example\n"
        self.assertIn("pending upstream/d/streaming (generic name; place it by hand)", self.run_draft().actions)

    def test_a_folder_without_a_file_is_an_error(self):
        (self.rules / "misc.toml").unlink()
        with self.assertRaisesRegex(ValueError, r"rules/misc\.toml does not exist; create it with a \[folder\] table"):
            self.run_draft()

    def test_an_alias_may_point_at_a_service_that_sorts_after_it(self):
        text = UPSTREAM.replace('disneyplus = "disney"', 'disneyplus = "disney"\nadnetflix = "netflix"')
        (self.rules / "upstream.toml").write_text(text, encoding="utf-8")
        self.v_files["ad-netflix"] = "adnetflix.example\n"            # sorts before "netflix", its target
        result = self.run_draft()
        self.assertIn("source upstream/v/ad-netflix -> streaming/netflix", result.actions)


    def test_a_list_that_is_as_much_cn_as_global_is_marked_cn(self):
        self.v_files["tie"] = "tie-cn.example\ntie-global.example\n"
        self.v_files["geolocation-cn"] += "tie-cn.example\n"
        self.v_files["geolocation-!cn"] += "tie-global.example\n"
        result = self.run_draft()
        self.assertIn('\n[service.tie]\nregion = "cn"\nsources = ["upstream/v/tie"]\n', result.appends["misc.toml"])


    def test_leftovers_of_a_killed_run_do_not_stop_the_next_one_and_are_cleaned_up(self):
        (self.rules / ".games.toml.tmp").write_text("[folder\n", encoding="utf-8")     # half a file
        (self.rules / ".upstream.toml.tmp").write_text("", encoding="utf-8")
        (self.rules / ".DS_Store").write_bytes(b"\x00")
        result = self.run_draft()                                      # loading the recipes is not disturbed
        self.assertIn("new service games/steam <- upstream/v/steam", result.actions)
        write_draft(self.rules, result)
        self.assertEqual(sorted(path.name for path in self.rules.iterdir() if path.name.startswith(".")),
                         [".DS_Store"])                                # its own leftovers are gone, nothing else
        load_recipes(self.rules)

    def test_leftovers_are_cleaned_up_even_when_there_is_nothing_to_append(self):
        write_draft(self.rules, self.run_draft())
        (self.rules / ".misc.toml.tmp").write_text("x", encoding="utf-8")
        again = self.run_draft()
        self.assertEqual(dict(again.appends), {})
        write_draft(self.rules, again)
        self.assertFalse((self.rules / ".misc.toml.tmp").exists())


class DraftCommandTest(unittest.TestCase):
    SOURCES_TOML = '''
[sources.d]
repo = "o/d"
branch = "main"
license = "NONE"
license_files = []
[[sources.d.lists]]
root = ""
include = ["**/*.list"]
exclude = []
parser = "surge"
strip_suffix = ".list"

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

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        (self.root / "sources.toml").write_text(self.SOURCES_TOML, encoding="utf-8")
        (self.root / "rules").mkdir()
        for name, text in HEADS.items():
            (self.root / "rules" / name).write_text(text, encoding="utf-8")
        for rel, text in D_FILES.items():
            path = self.root / "upstream/d" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        for name, text in V_FILES.items():
            path = self.root / "upstream/v/data" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "rr", "draft", *args], cwd=self.root, text=True,
                              capture_output=True, env={**os.environ, "PYTHONPATH": str(REPO)})

    def test_check_reports_without_writing_and_a_run_writes(self):
        before = {path.name: path.read_text(encoding="utf-8") for path in (self.root / "rules").iterdir()}
        checked = self.run_cli("--check")
        self.assertEqual(checked.returncode, 1, checked.stderr)
        self.assertIn("new service games/steam <- upstream/v/steam\n", checked.stdout)
        self.assertTrue(checked.stdout.endswith("draft: 14 change(s)\n"), checked.stdout)
        self.assertEqual({path.name: path.read_text(encoding="utf-8")
                          for path in (self.root / "rules").iterdir()}, before)
        written = self.run_cli()
        self.assertEqual(written.returncode, 0, written.stderr)
        self.assertEqual(written.stdout, checked.stdout)
        again = self.run_cli("--check")
        self.assertEqual((again.returncode, again.stdout), (0, "draft: 0 change(s)\n"))

    def test_review_writes_a_summary_even_on_a_day_without_new_lists(self):
        report = self.root / "review.md"
        self.assertEqual(self.run_cli().returncode, 0)
        before = {path.name: path.read_bytes() for path in (self.root / "rules").iterdir()}
        profile = self.root / "profile.json"
        profile.write_text(json.dumps({
            "rules": [{"type": "domain", "value": "raw.githubusercontent.com", "to": "proxy"},
                      {"type": "ruleset", "value": "games/steam", "to": "games"}],
            "netflix": {"group": "netflix", "domains": ["netflix.com"]},
            "critical": {"games": ["steampowered.com"]}, "watch": ["cdn.netflix.com"]}))
        done = self.run_cli("--check", "--review", str(report), "--routes", str(profile))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("`upstream/d/proxy`", report.read_text())
        self.assertIn("`misc/orphan`", report.read_text())
        self.assertIn("首次发现，已等", report.read_text())
        self.assertIn("关键域名回归 0 项，关键域名提醒 0 项", report.read_text())
        self.assertIn("Netflix 内置名单", report.read_text())
        self.assertFalse((self.root / "dist").exists())
        self.assertEqual({path.name: path.read_bytes() for path in (self.root / "rules").iterdir()}, before)

    def test_a_recipe_that_cannot_be_read_is_reported_as_an_error(self):
        (self.root / "rules" / "sports.toml").write_text("", encoding="utf-8")
        failed = self.run_cli("--check")
        self.assertEqual(failed.returncode, 1)
        self.assertIn("error: rules/sports.toml", failed.stderr)
