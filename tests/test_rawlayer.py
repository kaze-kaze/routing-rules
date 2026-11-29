import pathlib
import tempfile
import unittest
from rr.model import Kind, ParseError, Rule
from rr.rawlayer import BuildError, build_raw_layer
from rr.sources import ListSpec, Source


def source(id_, parser, root="Provider", suffix=".list", include=("**/*.list",)):
    return Source(id=id_, repo="o/r", branch="main", license="MIT", license_files=(),
                  lists=(ListSpec(root=root, include=include, exclude=(), parser=parser, strip_suffix=suffix),))


class RawLayerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.up = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def write(self, rel, text):
        path = self.up / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_names_origins_and_order(self):
        self.write("t/Provider/Media/Disney Plus.list", "DOMAIN-SUFFIX,disneyplus.com\n")
        self.write("t/Provider/AI Suite.list", "DOMAIN-SUFFIX,openai.com\n")
        raw = build_raw_layer([source("t", "surge")], self.up)
        self.assertEqual([r.name for r in raw.rulesets],
                         ["upstream/t/ai-suite", "upstream/t/media/disney-plus"])
        disney = raw.rulesets[1]
        self.assertEqual((disney.source, disney.origin), ("t", "Provider/Media/Disney Plus.list"))
        self.assertEqual(disney.rules, (Rule(Kind.DOMAIN_SUFFIX, "disneyplus.com"),))
        self.assertEqual(raw.empty, ())

    def test_empty_and_comment_only_lists_are_recorded_not_emitted(self):
        self.write("t/Provider/Empty.list", "")
        self.write("t/Provider/Comments.list", "# nothing\n")
        self.write("t/Provider/Real.list", "DOMAIN,a.com\n")
        raw = build_raw_layer([source("t", "surge")], self.up)
        self.assertEqual([r.name for r in raw.rulesets], ["upstream/t/real"])
        self.assertEqual(raw.empty, ("upstream/t/comments", "upstream/t/empty"))

    def test_name_collision_names_both_files(self):
        self.write("t/Provider/Fox+.list", "DOMAIN,a.com\n")
        self.write("t/Provider/Fox Plus.list", "DOMAIN,b.com\n")
        with self.assertRaises(BuildError) as cm:
            build_raw_layer([source("t", "surge")], self.up)
        self.assertIn("Provider/Fox+.list", str(cm.exception))
        self.assertIn("Provider/Fox Plus.list", str(cm.exception))

    def test_parse_errors_keep_source_file_and_line(self):
        self.write("t/Provider/Bad.list", "# c\n# c\nGEOIP,CN\n")
        with self.assertRaises(ParseError) as cm:
            build_raw_layer([source("t", "surge")], self.up)
        self.assertEqual(str(cm.exception), "t:Provider/Bad.list:3: unknown rule type 'GEOIP'")

    def test_directory_parser(self):
        self.write("v/data/base", "example.com\ncn.example.com @cn\n")
        self.write("v/data/wrapper", "include:base\n")
        raw = build_raw_layer([source("v", "v2fly", root="data", suffix="", include=("*",))], self.up)
        self.assertEqual([r.name for r in raw.rulesets], [
            "upstream/v/base", "upstream/v/base@cn", "upstream/v/wrapper", "upstream/v/wrapper@cn"])
        self.assertEqual(raw.rulesets[1].origin, "data/base@cn")

    def test_missing_snapshot_directory_is_an_error(self):
        with self.assertRaisesRegex(BuildError, "upstream/t"):
            build_raw_layer([source("t", "surge")], self.up)

    def test_control_characters_in_a_file_path_are_an_error(self):
        self.write("t/Provider/Good.list", "DOMAIN,a.com\n")
        self.write("t/Provider/Bad\nName.list", "DOMAIN,b.com\n")
        with self.assertRaisesRegex(BuildError, "control character"):
            build_raw_layer([source("t", "surge")], self.up)

    def test_a_rule_set_carries_the_license_of_its_list(self):
        self.write("t/Provider/Own.list", "DOMAIN,a.com\n")
        self.write("t/Provider/Other.list", "DOMAIN,b.com\n")
        src = Source(id="t", repo="o/r", branch="main", license="MIT", license_files=(), lists=(
            ListSpec(root="Provider", include=("Own.list",), exclude=(), parser="surge",
                     strip_suffix=".list", license="CC-BY-SA-2.0"),
            ListSpec(root="Provider", include=("Other.list",), exclude=(), parser="surge", strip_suffix=".list")))
        raw = build_raw_layer([src], self.up)
        self.assertEqual([(r.name, r.license) for r in raw.rulesets],
                         [("upstream/t/other", None), ("upstream/t/own", "CC-BY-SA-2.0")])
        self.assertEqual([r.license_in({"t": "MIT"}) for r in raw.rulesets], ["MIT", "CC-BY-SA-2.0"])
