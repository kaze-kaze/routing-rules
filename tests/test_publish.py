import json
import os
import pathlib
import re
import subprocess
import tempfile
import unittest
from unittest import mock
from rr.build import build
from rr.cli import main
from rr.publish import PACKAGE_MISSING, PACKAGE_PRESENT, PublishError, _add_all, package_state, publish


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


CATALOG = {"schema": 1, "empty": [], "rulesets": [{"name": "upstream/t/a", "formats": {
    "standard": {"path": "standard/upstream/t/a.list"}, "surge": {}, "mihomo": {},
    "sing-box": {"path": "sing-box/upstream/t/a.json", "binary": "sing-box/upstream/t/a.srs"},
    "xray": {"site": {"file": "rr-site.dat", "tag": "upstream/t/a"}}}}]}


class PublishTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.remote = tmp / "remote.git"
        git("init", "--bare", str(self.remote))
        self.dist = tmp / "dist"
        for rel, data in {".rr-dist": "", ".rr-complete": "binaries\n",
                          "standard/upstream/t/a.list": "DOMAIN,a.com\n",
                          "sing-box/upstream/t/a.json": "{}\n", "sing-box/upstream/t/a.srs": "SRS1",
                          "xray/rr-site.dat": "DAT1", "catalog.json": json.dumps(CATALOG) + "\n",
                          "manifest.json": '{"main_commit": "c1"}\n'}.items():
            path = self.dist / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data)

    def files(self, branch):
        return sorted(git("ls-tree", "-r", "--name-only", branch, cwd=self.remote).splitlines())

    def count(self, branch):
        return int(git("rev-list", "--count", branch, cwd=self.remote))

    def stamp(self, commit):
        """Say in manifest.json that dist was built from this commit."""
        (self.dist / "manifest.json").write_text(json.dumps({"main_commit": commit}) + "\n")

    def refs(self):
        return git("for-each-ref", "--format=%(refname) %(objectname)", cwd=self.remote)

    def assert_refused(self, pattern, commit="c2"):
        before = self.refs()
        self.assertIn("refs/heads/release-bin", before)
        with self.assertRaisesRegex(PublishError, pattern):
            publish(self.dist, str(self.remote), main_commit=commit)
        self.assertEqual(self.refs(), before)

    def test_first_publish_splits_text_and_binaries(self):
        self.assertTrue(publish(self.dist, str(self.remote), main_commit="c1"))
        self.assertEqual(self.files("release"), ["catalog.json", "manifest.json",
                                                 "sing-box/upstream/t/a.json", "standard/upstream/t/a.list"])
        self.assertEqual(self.files("release-bin"), ["sing-box/upstream/t/a.srs", "xray/rr-site.dat"])
        self.assertEqual(git("log", "-1", "--format=%s", "release", cwd=self.remote), "release: c1")

    def test_manifest_only_change_is_not_published(self):
        publish(self.dist, str(self.remote), main_commit="c1")
        head = git("rev-parse", "release", cwd=self.remote)
        (self.dist / "manifest.json").write_text('{"main_commit": "c2"}\n')
        self.assertFalse(publish(self.dist, str(self.remote), main_commit="c2"))
        self.assertEqual(git("rev-parse", "release", cwd=self.remote), head)

    def test_release_keeps_history_and_release_bin_does_not(self):
        publish(self.dist, str(self.remote), main_commit="c1")
        (self.dist / "standard/upstream/t/a.list").write_text("DOMAIN,b.com\n")
        (self.dist / "sing-box/upstream/t/a.srs").write_text("SRS2")
        (self.dist / "standard/upstream/t/gone.list").write_text("DOMAIN,c.com\n")
        self.stamp("c2")
        self.assertTrue(publish(self.dist, str(self.remote), main_commit="c2"))
        (self.dist / "standard/upstream/t/gone.list").unlink()
        self.stamp("c3")
        self.assertTrue(publish(self.dist, str(self.remote), main_commit="c3"))
        self.assertEqual(self.count("release"), 3)
        self.assertEqual(self.count("release-bin"), 1)
        self.assertNotIn("standard/upstream/t/gone.list", self.files("release"))
        self.assertEqual(git("show", "release-bin:sing-box/upstream/t/a.srs", cwd=self.remote), "SRS2")

    def test_failed_binary_push_leaves_release_untouched_so_a_rerun_repairs_it(self):
        publish(self.dist, str(self.remote), main_commit="c1")
        head = git("rev-parse", "release", cwd=self.remote)
        hook = self.remote / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\nwhile read old new ref; do\n'
                        '  [ "$ref" = refs/heads/release-bin ] && exit 1\ndone\nexit 0\n')
        hook.chmod(0o755)
        (self.dist / "standard/upstream/t/a.list").write_text("DOMAIN,b.com\n")
        (self.dist / "sing-box/upstream/t/a.srs").write_text("SRS2")
        self.stamp("c2")
        with self.assertRaisesRegex(PublishError, "git push failed"):
            publish(self.dist, str(self.remote), main_commit="c2")
        # The text branch must not get ahead of the binaries: otherwise the next
        # run would see "nothing changed" and the binaries would stay stale.
        self.assertEqual(git("rev-parse", "release", cwd=self.remote), head)
        hook.unlink()
        self.assertTrue(publish(self.dist, str(self.remote), main_commit="c2"))
        self.assertEqual(git("show", "release-bin:sing-box/upstream/t/a.srs", cwd=self.remote), "SRS2")
        self.assertEqual(git("show", "release:standard/upstream/t/a.list", cwd=self.remote), "DOMAIN,b.com")

    def test_errors_never_show_the_remote(self):
        remote = str(self.remote.parent / "token-s3cr3t" / "missing.git")
        with self.assertRaises(PublishError) as cm:
            publish(self.dist, remote, main_commit="c1")
        self.assertNotIn("s3cr3t", str(cm.exception))
        self.assertIn("<remote>", str(cm.exception))

    def test_a_directory_that_is_not_a_build_output_is_never_published(self):
        publish(self.dist, str(self.remote), main_commit="c1")
        head = git("rev-parse", "release", cwd=self.remote)
        stray = self.dist.parent / "not-a-build"
        stray.mkdir()
        (stray / "notes.txt").write_text("mine")
        with self.assertRaisesRegex(PublishError, "not-a-build"):
            publish(stray, str(self.remote), main_commit="c2")
        self.assertEqual(git("rev-parse", "release", cwd=self.remote), head)
        self.assertEqual(self.files("release-bin"), ["sing-box/upstream/t/a.srs", "xray/rr-site.dat"])

    def test_git_variables_in_the_environment_do_not_redirect_the_publish(self):
        other = self.dist.parent / "other"
        git("init", "-q", str(other))
        (other / "mine.txt").write_text("mine")

        def snapshot():
            return sorted((str(path.relative_to(other)), path.read_bytes() if path.is_file() else None)
                          for path in other.rglob("*"))

        before = snapshot()
        with mock.patch.dict(os.environ, {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other),
                                          "GIT_INDEX_FILE": str(other / ".git" / "index")}):
            self.assertTrue(publish(self.dist, str(self.remote), main_commit="c1"))
        self.assertEqual(snapshot(), before)
        self.assertEqual(self.files("release"), ["catalog.json", "manifest.json",
                                                 "sing-box/upstream/t/a.json", "standard/upstream/t/a.list"])
        self.assertEqual(self.files("release-bin"), ["sing-box/upstream/t/a.srs", "xray/rr-site.dat"])

    def test_the_users_ignore_rules_do_not_drop_files(self):
        home = self.dist.parent / "home"
        (home / ".config/git").mkdir(parents=True)
        (home / ".config/git/ignore").write_text("*.json\n*.srs\n")
        (home / "ignore-too").write_text("*.list\n*.dat\n")
        (home / ".gitconfig").write_text(f"[core]\n\texcludesFile = {home / 'ignore-too'}\n")
        with mock.patch.dict(os.environ, {"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config")}):
            self.assertTrue(publish(self.dist, str(self.remote), main_commit="c1"))
        self.assertEqual(self.files("release"), ["catalog.json", "manifest.json",
                                                 "sing-box/upstream/t/a.json", "standard/upstream/t/a.list"])
        self.assertEqual(self.files("release-bin"), ["sing-box/upstream/t/a.srs", "xray/rr-site.dat"])

    def test_staging_anything_else_than_the_expected_files_is_an_error(self):
        work = self.dist.parent / "work"
        work.mkdir()
        git("init", "-q", str(work))
        (work / "a.txt").write_text("a")
        with self.assertRaisesRegex(PublishError, "1 missing, 0 unexpected, e.g. ghost.txt"):
            _add_all(work, "unused", ["a.txt", "ghost.txt"])
        with self.assertRaisesRegex(PublishError, "0 missing, 1 unexpected, e.g. a.txt"):
            _add_all(work, "unused", [])
        _add_all(work, "unused", ["a.txt"])

    def test_a_build_that_did_not_finish_is_never_published(self):
        publish(self.dist, str(self.remote), main_commit="c1")
        self.stamp("c2")
        (self.dist / ".rr-complete").unlink()       # what an interrupted build leaves behind
        self.assert_refused("not a complete build")

    def test_a_build_without_binaries_is_never_published(self):
        publish(self.dist, str(self.remote), main_commit="c1")
        self.stamp("c2")
        (self.dist / ".rr-complete").write_text("text-only\n")
        self.assert_refused("without binaries")

    def test_a_catalog_that_names_a_missing_file_is_never_published(self):
        publish(self.dist, str(self.remote), main_commit="c1")
        self.stamp("c2")
        for rel in ["standard/upstream/t/a.list", "sing-box/upstream/t/a.json",
                    "sing-box/upstream/t/a.srs", "xray/rr-site.dat"]:
            with self.subTest(rel=rel):
                saved = (self.dist / rel).read_bytes()
                (self.dist / rel).unlink()
                self.assert_refused(re.escape(rel))
                (self.dist / rel).write_bytes(saved)

    def test_a_catalog_that_names_a_missing_provenance_file_is_never_published(self):
        publish(self.dist, str(self.remote), main_commit="c1")
        self.stamp("c2")
        merged = {"name": "misc/mix", "provenance": "provenance/misc/mix.tsv",
                  "formats": {"standard": {"path": "standard/upstream/t/a.list"}}}
        (self.dist / "catalog.json").write_text(
            json.dumps({**CATALOG, "rulesets": [*CATALOG["rulesets"], merged]}) + "\n")
        self.assert_refused(re.escape("provenance/misc/mix.tsv"))
        (self.dist / "provenance/misc").mkdir(parents=True)
        (self.dist / "provenance/misc/mix.tsv").write_text("DOMAIN\ta.com\tupstream/t/a\n")
        self.assertTrue(publish(self.dist, str(self.remote), main_commit="c2"))
        self.assertIn("provenance/misc/mix.tsv", self.files("release"))

    def test_a_build_of_another_commit_is_never_published(self):
        publish(self.dist, str(self.remote), main_commit="c1")
        self.assert_refused("built from c1, not c2")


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
              "committed_at": "2026-11-24T14:55:41Z", "files": 1}}


class PublishRealBuildTest(unittest.TestCase):
    """publish() fed by build() itself, not by a hand-made directory."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.remote = tmp / "remote.git"
        git("init", "--bare", str(self.remote))
        self.repo, self.dist = tmp / "repo", tmp / "dist"
        (self.repo / "upstream/t").mkdir(parents=True)
        (self.repo / "sources.toml").write_text(SOURCES_TOML)
        (self.repo / "sources.lock.json").write_text(json.dumps(LOCK))
        (self.repo / "upstream/t/A.list").write_text("DOMAIN-SUFFIX,example.com\n")
        (self.repo / "rules").mkdir()
        (self.repo / "rules/upstream.toml").write_text(
            '[draft]\nfolder_priority = []\ngeneric = []\ngroups = []\nads = []\n'
            'region_cn = "upstream/v/none-cn"\nregion_global = "upstream/v/none-global"\n\n'
            '[[keep]]\nmatch = ["upstream/t/a"]\nwhy = "test"\n')

    def build(self, commit, srs):
        build(self.repo, self.dist, main_commit=commit,
              compile_srs=lambda json_path, srs_path: srs_path.write_bytes(srs))

    def test_a_change_in_binaries_alone_is_published(self):
        self.build("c1", b"compiled by sing-box 1.14.2")
        self.assertTrue(publish(self.dist, str(self.remote), main_commit="c1"))
        text_before = git("ls-tree", "-r", "release", cwd=self.remote)
        self.build("c2", b"compiled by a newer sing-box")    # same rules, different .srs bytes
        self.assertTrue(publish(self.dist, str(self.remote), main_commit="c2"))
        self.assertEqual(git("show", "release-bin:sing-box/upstream/t/a.srs", cwd=self.remote),
                         "compiled by a newer sing-box")
        changed = git("diff", "--name-only", "release~1", "release", cwd=self.remote).splitlines()
        self.assertEqual(changed, ["binaries.sha256", "manifest.json"])
        self.assertNotEqual(git("ls-tree", "-r", "release", cwd=self.remote), text_before)

    def test_the_split_mihomo_files_are_published_with_the_text_files(self):
        self.build("c1", b"SRS")
        self.assertTrue(publish(self.dist, str(self.remote), main_commit="c1"))
        release = set(git("ls-tree", "-r", "--name-only", "release", cwd=self.remote).splitlines())
        for path in ("mihomo-domain/upstream/t/a.list", "mihomo-ipcidr/upstream/t/a.list",
                     "mihomo-classical/upstream/t/a.list"):  # the last two without rules
            with self.subTest(path=path):
                self.assertIn(path, release)
        self.assertEqual(git("show", "release:mihomo-domain/upstream/t/a.list", cwd=self.remote).splitlines()[-1],
                         "+.example.com")

    def test_the_split_surge_files_are_published_with_the_text_files(self):
        self.build("c1", b"SRS")
        self.assertTrue(publish(self.dist, str(self.remote), main_commit="c1"))
        release = set(git("ls-tree", "-r", "--name-only", "release", cwd=self.remote).splitlines())
        for path in ("surge-domainset/upstream/t/a.list", "surge-ruleset/upstream/t/a.list"):  # the last without rules
            with self.subTest(path=path):
                self.assertIn(path, release)
        self.assertEqual(git("show", "release:surge-domainset/upstream/t/a.list", cwd=self.remote).splitlines()[-1],
                         ".example.com")

    def test_both_branches_arrive_in_one_push(self):
        log = self.remote / "pushes.log"
        hook = self.remote / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(f'#!/bin/sh\necho push >> "{log}"\ncat >> "{log}"\n')
        hook.chmod(0o755)
        self.build("c1", b"SRS")
        self.assertTrue(publish(self.dist, str(self.remote), main_commit="c1"))
        lines = log.read_text().splitlines()
        self.assertEqual(lines.count("push"), 1)
        self.assertEqual(sorted(line.split()[2] for line in lines if line != "push"),
                         ["refs/heads/release", "refs/heads/release-bin"])


def release(*assets):
    """A release as the GitHub API describes it."""
    return {"tag_name": "pkg-abc", "assets": [{"name": name, "state": state, "size": size}
                                              for name, state, size in assets]}


class PackageStateTest(unittest.TestCase):
    """A release that exists is not yet a package that can be downloaded."""

    def test_the_package_is_there_when_its_file_is_uploaded_and_not_empty(self):
        self.assertEqual(package_state(release(("pkg-abc.tar.gz", "uploaded", 1234)), "pkg-abc.tar.gz"),
                         PACKAGE_PRESENT)
        self.assertEqual(package_state(release(("notes.txt", "uploaded", 5), ("pkg-abc.tar.gz", "uploaded", 9)),
                                       "pkg-abc.tar.gz"), PACKAGE_PRESENT)

    def test_a_release_without_the_file_or_with_half_of_it_still_needs_it(self):
        for assets in ((), (("other.tar.gz", "uploaded", 9),), (("pkg-abc.tar.gz", "starter", 0),),
                       (("pkg-abc.tar.gz", "uploaded", 0),), (("pkg-abc.tar.gz", "open", 1234),)):
            with self.subTest(assets=assets):
                self.assertEqual(package_state(release(*assets), "pkg-abc.tar.gz"), PACKAGE_MISSING)

    def test_an_answer_that_is_no_release_is_an_error_not_a_reason_to_upload(self):
        for broken in ([], "x", {}, {"message": "Not Found"}, {"assets": {}}, {"assets": ["pkg-abc.tar.gz"]}):
            with self.subTest(broken=broken), self.assertRaises(PublishError):
                package_state(broken, "pkg-abc.tar.gz")

    def test_the_command_prints_the_word_the_workflow_branches_on(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "release.json"
            for answer, printed in ((release(("pkg-abc.tar.gz", "uploaded", 9)), "present\n"), (release(), "missing\n")):
                path.write_text(json.dumps(answer))
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = main(["package-state", "--release", str(path), "--asset", "pkg-abc.tar.gz"])
                self.assertEqual((code, out.getvalue()), (0, printed))
            path.write_text("<html>")
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["package-state", "--release", str(path), "--asset", "pkg-abc.tar.gz"]), 1)
            self.assertEqual(out.getvalue(), "")
