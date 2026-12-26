import pathlib
import tempfile
import unittest
from rr.model import Kind, Rule
from rr.recipes import FOLDERS, load_recipes

UPSTREAM = '''
[draft]
folder_priority = ["ai", "streaming"]
generic = ["proxy"]
groups = ["category-*", "geolocation-*"]
ads = ["category-ads-all"]
region_cn = "upstream/v/geolocation-cn"
region_global = "upstream/v/geolocation-!cn"

[aliases]
disneyplus = "disney"

[[keep]]
match = ["upstream/v/*@*", "upstream/s/non_ip/my_*"]
why = "not merged"

[[pending]]
list = "upstream/d/proxy"
why = "generic name"
'''
STREAMING = '''
[folder]
title = "流媒体与影音"

[draft]
v2fly = ["category-entertainment"]
names = ["joox"]

[bundle.streaming]
services = "global"
members = ["upstream/v/category-entertainment"]
without = ["upstream/v/category-games"]
match = ["Netflix.com."]

[bundle.streaming-cn]
services = "cn"

[service.netflix]
region = "global"
sources = ["upstream/v/netflix"]

[service.disney]
region = "global"
sources = ["upstream/v/disney"]
no_match = ["www.baidu.com"]

[[added]]
service = "netflix"
source = "upstream/d/media/netflix"
'''
GEOIP = '''
[folder]
title = "IP 网段"

[bundle.cn]
members = ["upstream/g/china"]

[service."isp/chinanet"]
region = "cn"
sources = ["upstream/g/chinanet", "upstream/g/chinanet6"]
'''


class RecipesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.rules = pathlib.Path(self._tmp.name) / "rules"
        self.addCleanup(self._tmp.cleanup)
        self.rules.mkdir()
        self.files = {"upstream.toml": UPSTREAM, "streaming.toml": STREAMING, "geoip.toml": GEOIP}

    def load(self, **kwargs):
        for name, text in self.files.items():
            (self.rules / name).write_text(text, encoding="utf-8")
        return load_recipes(self.rules, **kwargs)

    def test_folders_are_the_nineteen_of_the_design(self):
        self.assertEqual(FOLDERS, (
            "gfw", "cn", "proxy", "direct", "geoip", "ai", "streaming", "social", "games", "dev",
            "tools", "companies", "finance", "life", "news", "scholar", "network", "adult", "misc"))

    def test_reads_a_folder_file(self):
        recipes = self.load()
        self.assertEqual([folder.id for folder in recipes.folders], ["geoip", "streaming"])
        streaming = recipes.folders[1]
        self.assertEqual((streaming.title, streaming.v2fly, streaming.names),
                         ("流媒体与影音", ("category-entertainment",), ("joox",)))
        self.assertEqual([service.name for service in streaming.services],
                         ["streaming/disney", "streaming/netflix"])
        netflix = streaming.services[1]
        self.assertEqual((netflix.region, netflix.sources),
                         ("global", ("upstream/d/media/netflix", "upstream/v/netflix")))
        self.assertEqual(streaming.services[0].no_match, ("www.baidu.com",))
        main, cn = streaming.bundles
        self.assertEqual((main.name, main.services, main.members, main.without, main.match),
                         ("streaming/streaming", "global", ("upstream/v/category-entertainment",),
                          ("upstream/v/category-games",), ("netflix.com",)))
        self.assertEqual((cn.name, cn.services, cn.members), ("streaming/streaming-cn", "cn", ()))

    def test_geoip_may_nest_one_level(self):
        geoip = self.load().folders[0]
        self.assertEqual([service.name for service in geoip.services], ["geoip/isp/chinanet"])
        self.assertEqual([bundle.name for bundle in geoip.bundles], ["geoip/cn"])

    def test_reads_the_upstream_file(self):
        recipes = self.load()
        self.assertEqual(recipes.draft.folder_priority, ("ai", "streaming"))
        self.assertEqual((recipes.draft.region_cn, recipes.draft.generic), ("upstream/v/geolocation-cn", ("proxy",)))
        self.assertEqual(recipes.aliases, {"disneyplus": "disney"})
        self.assertEqual(recipes.pending, (("upstream/d/proxy", "generic name"),))
        self.assertTrue(recipes.is_kept("upstream/v/apple@cn"))
        self.assertTrue(recipes.is_kept("upstream/s/non_ip/my_proxy"))
        self.assertFalse(recipes.is_kept("upstream/v/apple"))
        self.assertEqual({key: service.name for key, service in recipes.service_keys().items()},
                         {"netflix": "streaming/netflix", "disney": "streaming/disney",
                          "disneyplus": "streaming/disney", "chinanet": "geoip/isp/chinanet"})

    def test_formerly_keeps_full_names_out_of_draft_matching(self):
        self.files["streaming.toml"] = STREAMING.replace(
            "[service.netflix]\n", '[service.netflix]\nformerly = ["misc/old-netflix", "geoip/isp/old-netflix"]\n')
        recipes = self.load()
        keys = recipes.service_keys()
        self.assertEqual(keys["netflix"].formerly, ("misc/old-netflix", "geoip/isp/old-netflix"))
        self.assertEqual(keys["disney"].formerly, ())
        self.assertNotIn("oldnetflix", keys)
        self.assertEqual(recipes.aliases, {"disneyplus": "disney"})

    def test_regional_selection_requires_a_boolean(self):
        for value in ('"false"', '0', '1'):
            with self.subTest(value=value):
                self.files["streaming.toml"] = STREAMING.replace(
                    "[service.netflix]\n", f"[service.netflix]\nauto_bundle = {value}\n")
                with self.assertRaisesRegex(ValueError, "auto_bundle must be true or false"):
                    self.load()

    def test_first_seen_dates_are_strict_and_pending_cannot_be_duplicated(self):
        self.files["upstream.toml"] = UPSTREAM + 'since = "2026-01-02"\n'
        with self.assertRaisesRegex(ValueError, "since must be a TOML date"):
            self.load()
        self.files["upstream.toml"] = UPSTREAM + '[[pending]]\nlist = "upstream/d/proxy"\nwhy = "again"\n'
        with self.assertRaisesRegex(ValueError, "already pending"):
            self.load()

    def test_formerly_requires_distinct_full_names_with_valid_keys(self):
        for value in (
            '"misc/netflix"', '[1]', '[""]', '["misc/netflix", "misc/netflix"]',
            '["netflix"]', '["unknown/netflix"]', '["upstream/v/netflix"]',
            '["misc/"]', '["misc/Netflix"]', '["misc/sub/netflix"]',
            '["geoip/moon/netflix"]', '["geoip/isp/sub/netflix"]',
        ):
            with self.subTest(value=value):
                self.files["streaming.toml"] = STREAMING.replace(
                    "[service.netflix]\n", f"[service.netflix]\nformerly = {value}\n")
                with self.assertRaisesRegex(ValueError, r"rules/streaming\.toml: service 'netflix': formerly\b"):
                    self.load()

    def test_formerly_cannot_take_a_current_name_or_another_services_former_name(self):
        self.files["geoip.toml"] = GEOIP.replace(
            '[service."isp/chinanet"]\n', '[service."isp/chinanet"]\nformerly = ["misc/old-name"]\n')
        for name in ("streaming/netflix", "streaming/disney", "geoip/isp/chinanet", "geoip/cn", "misc/old-name"):
            with self.subTest(name=name):
                self.files["streaming.toml"] = STREAMING.replace(
                    "[service.netflix]\n", f'[service.netflix]\nformerly = ["{name}"]\n')
                with self.assertRaises(ValueError) as cm:
                    self.load()
                self.assertIn(f"rules/streaming.toml: service 'netflix': formerly: {name!r} is already used by",
                              str(cm.exception))

    def test_everything_that_is_not_valid_is_an_error(self):
        cases = [
            ("streaming.toml", 'region = "global"\nsources = ["upstream/v/netflix"]',
             'region = "global"\ncolour = "red"\nsources = ["upstream/v/netflix"]', "unknown key 'colour'"),
            ("streaming.toml", 'region = "global"\nsources = ["upstream/v/disney"]',
             'region = "abroad"\nsources = ["upstream/v/disney"]', "region"),
            ("streaming.toml", "[bundle.streaming-cn]", "[bundle.netflix]", "netflix"),
            ("streaming.toml", '[bundle.streaming-cn]\nservices = "cn"', "[bundle.streaming-cn]", "services or members"),
            ("streaming.toml", "[folder]", "[folders]", "unknown table 'folders'"),
            ("streaming.toml", 'sources = ["upstream/v/disney"]', 'sources = ["v/disney"]', "upstream/"),
            ("streaming.toml", 'match = ["Netflix.com."]', 'match = ["exa mple.com"]', "exa mple.com"),
            ("streaming.toml", 'service = "netflix"', 'service = "nope"', "nope"),
            ("streaming.toml", 'source = "upstream/d/media/netflix"', 'source = "upstream/v/netflix"', "already"),
            ("streaming.toml", "[service.disney]", '[service."a/b"]', "a/b"),
            ("geoip.toml", '[service."isp/chinanet"]', '[service."moon/chinanet"]', "moon"),
            ("geoip.toml", '[service."isp/chinanet"]', "[service.net-flix]", "netflix"),
            ("upstream.toml", 'disneyplus = "disney"', 'disneyplus = "nope"', "nope"),
            ("upstream.toml", 'disneyplus = "disney"', 'netflix = "disney"', "netflix"),
            ("upstream.toml", 'folder_priority = ["ai", "streaming"]', 'folder_priority = ["ai"]', "streaming"),
            ("upstream.toml", 'why = "not merged"', 'why = ""', "why"),
            ("upstream.toml", 'ads = ["category-ads-all"]', "", "ads"),
        ]
        for file, old, new, fragment in cases:
            with self.subTest(file=file, new=new):
                good = self.files[file]
                self.assertIn(old, good)
                self.files[file] = good.replace(old, new, 1)
                with self.assertRaises(ValueError) as cm:
                    self.load()
                self.assertIn("rules/", str(cm.exception))
                self.assertIn(fragment, str(cm.exception))
                self.files[file] = good

    def test_a_missing_alias_target_passes_only_when_asked(self):
        self.files["upstream.toml"] = UPSTREAM.replace('disneyplus = "disney"', 'disneyplus = "later"')
        self.assertEqual(self.load(check_aliases=False).aliases, {"disneyplus": "later"})

    def test_files_that_do_not_belong_are_an_error(self):
        (self.rules / "sports.toml").write_text('[folder]\ntitle = "x"\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "rules/sports.toml"):
            self.load()

    def test_the_upstream_file_is_required(self):
        del self.files["upstream.toml"]
        with self.assertRaisesRegex(ValueError, "rules/upstream.toml"):
            self.load()

    def test_marker_rules_are_read_strictly(self):
        self.assertEqual(self.load().markers, ())
        good = UPSTREAM + '\n[markers]\ndrop = ["DOMAIN,Mark.Example.org", "IP-CIDR,192.0.2.0/24"]\n'
        self.files["upstream.toml"] = good
        self.assertEqual(self.load().markers, (Rule(Kind.DOMAIN, "mark.example.org"),
                                               Rule(Kind.IP_CIDR, "192.0.2.0/24")))
        for bad in ['"DOMAIN"', '"GEOIP,CN"', '"DOMAIN-SUFFIX,exa mple.com"', '"# DOMAIN,a.com"', "7"]:
            with self.subTest(bad=bad):
                self.files["upstream.toml"] = good.replace('"IP-CIDR,192.0.2.0/24"', bad)
                with self.assertRaisesRegex(ValueError, r"rules/upstream\.toml: \[markers\]"):
                    self.load()
        self.files["upstream.toml"] = UPSTREAM + "\n[markers]\nkeep = []\n"
        with self.assertRaisesRegex(ValueError, "unknown key 'keep'"):
            self.load()

    def test_more_things_that_are_not_valid(self):
        cases = [
            ("streaming.toml", 'title = "流媒体与影音"', 'title = 7', "title"),
            ("streaming.toml", 'sources = ["upstream/v/netflix"]', 'sources = "upstream/v/netflix"', "sources"),
            ("streaming.toml", 'sources = ["upstream/v/netflix"]',
             'sources = ["upstream/v/netflix", "upstream/v/netflix"]', "twice"),
            ("streaming.toml", 'members = ["upstream/v/category-entertainment"]', 'members = ["sports/x"]', "sports/x"),
            ("streaming.toml", 'services = "global"', 'services = "none"', "services"),
            ("streaming.toml", 'names = ["joox"]', 'names = ["Jo-ox"]', "Jo-ox"),
            ("streaming.toml", "[service.disney]", "[service.Disney]", "Disney"),
            ("streaming.toml", "[service.disney]", "[service.netflix]", "rules/streaming.toml"),   # TOML's own error
            ("geoip.toml", "[bundle.cn]", '[bundle."isp/chinanet"]', "isp/chinanet"),
            ("geoip.toml", 'title = "IP 网段"', 'title = "IP 网段"\n\n[draft]\nnames = ["joox"]', "joox"),
            ("upstream.toml", 'folder_priority = ["ai", "streaming"]', 'folder_priority = ["ai", "ai", "streaming"]', "ai"),
            ("upstream.toml", 'folder_priority = ["ai", "streaming"]', 'folder_priority = ["misc", "streaming"]', "misc"),
            ("upstream.toml", 'folder_priority = ["ai", "streaming"]', 'folder_priority = ["sports", "streaming"]', "sports"),
            ("upstream.toml", 'list = "upstream/d/proxy"', 'list = "d/proxy"', "upstream/"),
            ("upstream.toml", 'match = ["upstream/v/*@*", "upstream/s/non_ip/my_*"]', "match = []", "match"),
            ("upstream.toml", 'disneyplus = "disney"', '"disney-plus" = "disney"', "disney-plus"),
            ("upstream.toml", "[aliases]", "[alias]", "unknown table 'alias'"),
            ("upstream.toml", 'region_cn = "upstream/v/geolocation-cn"', 'region_cn = "geolocation-cn"', "region_cn"),
        ]
        for file, old, new, fragment in cases:
            with self.subTest(file=file, new=new):
                good = self.files[file]
                self.assertIn(old, good)
                self.files[file] = good.replace(old, new, 1)
                with self.assertRaises(ValueError) as cm:
                    self.load()
                self.assertIn("rules/", str(cm.exception))
                self.assertIn(fragment, str(cm.exception))
                self.files[file] = good

    def test_a_missing_rules_directory_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "rules/upstream.toml"):
            load_recipes(self.rules / "nope")

    def test_a_value_where_a_table_belongs_is_an_error(self):
        cases = [("streaming.toml", 'service = 3\n[folder]\ntitle = "x"\n', "[service]"),
                 ("streaming.toml", 'bundle = ["x"]\n[folder]\ntitle = "x"\n', "[bundle]"),
                 ("streaming.toml", 'added = 3\n[folder]\ntitle = "x"\n', "[[added]]"),
                 ("streaming.toml", 'folder = "x"\n', "[folder]"),
                 ("upstream.toml", "aliases = 3\n" + UPSTREAM.replace('[aliases]\ndisneyplus = "disney"\n', ""),
                  "[aliases]"),
                 ("upstream.toml", "markers = 3\n" + UPSTREAM, "[markers]")]
        for file, text, fragment in cases:
            with self.subTest(file=file, fragment=fragment):
                self.files = {"upstream.toml": UPSTREAM.replace('disneyplus = "disney"', ""), file: text}
                with self.assertRaises(ValueError) as cm:
                    self.load()
                self.assertIn(f"rules/{file}: ", str(cm.exception))
                self.assertIn(fragment, str(cm.exception))

    def test_files_whose_name_starts_with_a_dot_are_ignored(self):
        # What a Mac leaves behind, and what write_draft leaves when it is killed half-way.
        for name in [".DS_Store", ".misc.toml.tmp", ".streaming.toml.swp"]:
            (self.rules / name).write_bytes(b"\x00not a recipe\xff")
        self.assertEqual([folder.id for folder in self.load().folders], ["geoip", "streaming"])
        (self.rules / ".hidden").mkdir()                      # a directory is still not a file
        with self.assertRaisesRegex(ValueError, r"rules/\.hidden: does not belong here"):
            self.load()
