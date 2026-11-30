import json
import pathlib
import tempfile
import unittest
from rr.sources import FetchLimits, dump_lock, load_lock, load_sources, match_path

ROOT = pathlib.Path(__file__).resolve().parent.parent


class MatchPathTest(unittest.TestCase):
    def test_cases(self):
        cases = [
            ("Media/Netflix.list", ["**/*.list"], [], True),
            ("Netflix.list", ["**/*.list"], [], True),           # ** 可以匹配零层目录
            ("AdBlock.list", ["**/*.list"], ["AdBlock.list"], False),
            ("non_ip/ai.conf", ["non_ip/*.conf", "ip/*.conf"], ["*/reject*"], True),
            ("non_ip/reject.conf", ["non_ip/*.conf"], ["*/reject*"], False),
            ("a/b/c.list", ["*.list"], [], False),               # * 不跨目录
            ("china.txt", ["*.txt"], [".*"], True),
            (".china.registered.txt", ["*.txt"], [".*"], False),
            ("category-ai-!cn", ["*"], [], True),
        ]
        for rel, include, exclude, want in cases:
            with self.subTest(rel=rel):
                self.assertEqual(match_path(rel, include, exclude), want)


class LoadSourcesTest(unittest.TestCase):
    def test_repo_sources_toml(self):
        sources = load_sources(ROOT / "sources.toml")
        self.assertEqual([s.id for s in sources], ["dler", "sukka", "v2fly", "gfwlist",
                                                   "chinalist", "gaoyifan", "chnroutes2", "viewer12"])
        dler, sukka = sources[0], sources[1]
        self.assertEqual((dler.repo, dler.branch, dler.license, dler.license_files),
                         ("dler-io/Rules", "main", "NONE", ()))
        self.assertEqual([spec.parser for spec in sukka.lists], ["surge", "surge", "domainset"])
        self.assertEqual([spec.license for spec in sukka.lists], [None, "CC-BY-SA-2.0", None])
        self.assertEqual(sukka.lists[1].include, ("ip/china_ip.conf", "ip/china_ip_ipv6.conf"))
        for rel in sukka.lists[1].include:      # each file belongs to exactly one list entry
            self.assertFalse(match_path(rel, sukka.lists[0].include, sukka.lists[0].exclude))
        self.assertEqual(dler.lists[0].strip_suffix, ".list")

    def test_a_list_may_declare_its_own_license(self):
        text = ('[sources.t]\nrepo = "o/r"\nbranch = "main"\nlicense = "MIT"\nlicense_files = []\n'
                '[[sources.t.lists]]\nroot = ""\ninclude = ["a"]\nexclude = []\nparser = "cidr"\nstrip_suffix = ""\n'
                '[[sources.t.lists]]\nroot = ""\ninclude = ["b"]\nexclude = []\nparser = "cidr"\nstrip_suffix = ""\n'
                'license = "CC-BY-SA-2.0"\n')
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "sources.toml"
            path.write_text(text)
            self.assertEqual([spec.license for spec in load_sources(path)[0].lists], [None, "CC-BY-SA-2.0"])
            path.write_text(text.replace('license = "CC-BY-SA-2.0"', "license = 2"))
            with self.assertRaisesRegex(ValueError, "license"):
                load_sources(path)

    def test_a_source_may_set_its_own_limits_for_the_fetch(self):
        base = ('[sources.t]\nrepo = "o/r"\nbranch = "main"\nlicense = "MIT"\nlicense_files = []\n{limits}'
                '[[sources.t.lists]]\nroot = ""\ninclude = ["a"]\nexclude = []\nparser = "cidr"\nstrip_suffix = ""\n')
        defaults = FetchLimits()
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "sources.toml"

            def load(limits):
                path.write_text(base.format(limits=limits))
                return load_sources(path)[0].limits

            self.assertEqual(load(""), defaults)
            self.assertEqual(load("limits = { archive_bytes = 1000 }\n"),
                             FetchLimits(archive_bytes=1000, files=defaults.files,
                                         unpacked_bytes=defaults.unpacked_bytes))
            self.assertEqual(load("[sources.t.limits]\narchive_bytes = 9\nfiles = 8\nunpacked_bytes = 7\n"),
                             FetchLimits(archive_bytes=9, files=8, unpacked_bytes=7))
            for bad in ('limits = { files = 0 }', 'limits = { files = -1 }', 'limits = { files = "many" }',
                        'limits = { files = true }', 'limits = { files = 1.5 }', 'limits = { bytes = 5 }',
                        'limits = 5'):
                with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "limits"):
                    load(bad + "\n")

    def test_the_default_limits_leave_room_above_what_the_sources_hold_today(self):
        # Measured on 2026-11-29: the largest archive is 12.1 MB and unpacks to 35.9 MB (sukka),
        # the most files are taken from v2fly (1559).
        lock = json.loads((ROOT / "sources.lock.json").read_text())
        for source in load_sources(ROOT / "sources.toml"):
            with self.subTest(source=source.id):
                taken = [path for path in (ROOT / "upstream" / source.id).rglob("*") if path.is_file()]
                self.assertEqual(len(taken), lock[source.id]["files"])
                self.assertLessEqual(3 * len(taken), source.limits.files)
                self.assertLessEqual(5 * sum(path.stat().st_size for path in taken), source.limits.unpacked_bytes)
        self.assertGreaterEqual(FetchLimits().archive_bytes, 5 * 12_101_880)
        self.assertGreaterEqual(FetchLimits().unpacked_bytes, 5 * 35_852_974)

    def test_the_limits_written_down_for_people_are_the_ones_in_the_code(self):
        limits = FetchLimits()
        said = (f"larger than {limits.archive_bytes // 2 ** 20} MiB, unpacks to more\n"
                f"# than {limits.unpacked_bytes // 2 ** 20} MiB, or selects more than {limits.files} files")
        self.assertIn(said, (ROOT / "sources.toml").read_text())
        self.assertIn(f"默认 {limits.archive_bytes // 2 ** 20} MiB、{limits.unpacked_bytes // 2 ** 20} MiB、"
                      f"{limits.files} 个", (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_unknown_parser_and_missing_key_are_errors(self):
        base = ('[sources.t]\nrepo = "o/r"\nbranch = "main"\nlicense = "MIT"\nlicense_files = []\n'
                '[[sources.t.lists]]\nroot = ""\ninclude = ["*"]\nexclude = []\nstrip_suffix = ""\n')
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "sources.toml"
            path.write_text(base + 'parser = "nope"\n')
            with self.assertRaisesRegex(ValueError, "unknown parser 'nope'"):
                load_sources(path)
            path.write_text(base)
            with self.assertRaisesRegex(ValueError, "parser"):
                load_sources(path)


class LockTest(unittest.TestCase):
    def test_dump_is_sorted_and_round_trips(self):
        lock = {"b": {"commit": "2" * 40}, "a": {"commit": "1" * 40}}
        text = dump_lock(lock)
        self.assertEqual(text, json.dumps(lock, indent=2, sort_keys=True) + "\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "sources.lock.json"
            self.assertEqual(load_lock(path), {})
            path.write_text(text)
            self.assertEqual(load_lock(path), lock)
