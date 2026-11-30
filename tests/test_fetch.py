import contextlib
import dataclasses
import hashlib
import io
import json
import pathlib
import shutil
import tarfile
import tempfile
import unittest
from unittest import mock
from rr.cli import main
from rr.fetch import MEASURED, FetchError, extract_snapshot, resolve_head, spec_hash, update_source
from rr.sources import FetchLimits, ListSpec, Source

SRC = Source(id="t", repo="o/r", branch="main", license="MIT", license_files=("LICENSE",),
             lists=(ListSpec(root="Surge/Surge 3/Provider", include=("**/*.list",),
                             exclude=("AdBlock.list",), parser="surge", strip_suffix=".list"),))
SHA1, SHA2 = "1" * 40, "2" * 40
FILES = {"LICENSE": b"MIT\n",
         "Surge/Surge 3/Provider/Telegram.list": b"DOMAIN-SUFFIX,telegram.org\n",
         "Surge/Surge 3/Provider/AdBlock.list": b"DOMAIN-SUFFIX,ads.example\n",
         "Surge/Surge 3/Provider/Media/Netflix.list": b"DOMAIN-SUFFIX,netflix.com\n",
         "Clash/x.yaml": b"payload: []\n"}


def make_tar(path, files, extra=()):
    with tarfile.open(path, "w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo("r-abc123/" + name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for info in extra:
            tar.addfile(info)


class FakeOpener:
    """Serves the commits API and the codeload tarball; records every URL."""
    def __init__(self, sha, tar_bytes, fail_tarball=False):
        self.sha, self.tar_bytes, self.fail_tarball, self.requests = sha, tar_bytes, fail_tarball, []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        url = request.full_url
        if url == "https://api.github.com/repos/o/r/commits/main":
            body = {"sha": self.sha, "commit": {"committer": {"date": "2026-11-24T14:55:41Z"}}}
            return io.BytesIO(json.dumps(body).encode())
        if url == f"https://codeload.github.com/o/r/tar.gz/{self.sha}":
            if self.fail_tarball:
                raise OSError("connection reset")
            return io.BytesIO(self.tar_bytes)
        raise AssertionError(f"unexpected url {url}")


class ExtractTest(unittest.TestCase):
    def test_extracts_only_declared_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            make_tar(tmp / "s.tar.gz", FILES)
            written = extract_snapshot(tmp / "s.tar.gz", SRC, tmp / "out")
            self.assertEqual(written, ["LICENSE", "Surge/Surge 3/Provider/Media/Netflix.list",
                                       "Surge/Surge 3/Provider/Telegram.list"])
            self.assertEqual((tmp / "out/Surge/Surge 3/Provider/Telegram.list").read_bytes(),
                             b"DOMAIN-SUFFIX,telegram.org\n")
            self.assertFalse((tmp / "out/Clash").exists())

    def test_rejects_symlinks_and_path_traversal(self):
        link = tarfile.TarInfo("r-abc123/Surge/Surge 3/Provider/Evil.list")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        escape = tarfile.TarInfo("r-abc123/Surge/Surge 3/Provider/../../../../evil.list")
        for extra in (link, escape):
            with self.subTest(name=extra.name), tempfile.TemporaryDirectory() as tmp:
                tmp = pathlib.Path(tmp)
                make_tar(tmp / "s.tar.gz", FILES, extra=[extra])
                with self.assertRaises(FetchError):
                    extract_snapshot(tmp / "s.tar.gz", SRC, tmp / "out")

    def test_rejects_control_characters_in_selected_paths(self):
        for char in ("\n", "\t", "\x1b", "\x7f"):
            with self.subTest(char=repr(char)), tempfile.TemporaryDirectory() as tmp:
                tmp = pathlib.Path(tmp)
                make_tar(tmp / "s.tar.gz", {**FILES, f"Surge/Surge 3/Provider/Bad{char}Name.list": b"DOMAIN,a.com\n"})
                with self.assertRaisesRegex(FetchError, "control character"):
                    extract_snapshot(tmp / "s.tar.gz", SRC, tmp / "out")

    def test_control_characters_in_files_we_do_not_take_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            make_tar(tmp / "s.tar.gz", {**FILES, "Clash/Bad\nName.yaml": b"payload: []\n"})
            self.assertEqual(len(extract_snapshot(tmp / "s.tar.gz", SRC, tmp / "out")), 3)


class UpdateTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        make_tar(self.root / "fixture.tar.gz", FILES)
        self.tar_bytes = (self.root / "fixture.tar.gz").read_bytes()

    def test_first_update_then_no_op(self):
        lock, opener = {}, FakeOpener(SHA1, self.tar_bytes)
        self.assertTrue(update_source(SRC, self.root, lock, opener=opener, token=None))
        self.assertEqual(lock["t"], {"repo": "o/r", "branch": "main", "commit": SHA1,
                                     "committed_at": "2026-11-24T14:55:41Z", "files": 3,
                                     "spec": spec_hash(SRC)})
        self.assertTrue((self.root / "upstream/t/LICENSE").is_file())
        calls = len(opener.requests)
        self.assertFalse(update_source(SRC, self.root, lock, opener=opener, token=None))
        self.assertEqual(len(opener.requests), calls + 1)       # 只多问了一次提交号，没有再下载

    def test_spec_hash_covers_exactly_what_decides_which_files_are_taken(self):
        canonical = ('{"branch":"main","license_files":["LICENSE"],"lists":[{"exclude":["AdBlock.list"],'
                     '"include":["**/*.list"],"root":"Surge/Surge 3/Provider"}],"repo":"o/r"}')
        self.assertEqual(spec_hash(SRC), hashlib.sha256(canonical.encode()).hexdigest())
        spec = SRC.lists[0]
        same = [dataclasses.replace(SRC, id="other", license="GPL-2.0"),
                dataclasses.replace(SRC, lists=(dataclasses.replace(spec, parser="domainset", strip_suffix="",
                                                                    license="MIT"),))]
        different = [dataclasses.replace(SRC, repo="o/other"), dataclasses.replace(SRC, branch="dev"),
                     dataclasses.replace(SRC, license_files=()),
                     dataclasses.replace(SRC, lists=(dataclasses.replace(spec, root="Surge"),)),
                     dataclasses.replace(SRC, lists=(dataclasses.replace(spec, include=("*.list",)),)),
                     dataclasses.replace(SRC, lists=(dataclasses.replace(spec, exclude=()),)),
                     dataclasses.replace(SRC, lists=(spec, spec))]
        for source in same:
            self.assertEqual(spec_hash(source), spec_hash(SRC))
        for source in different:
            self.assertNotEqual(spec_hash(source), spec_hash(SRC))

    def test_the_limits_do_not_decide_which_files_are_taken(self):
        tighter = dataclasses.replace(SRC, limits=FetchLimits(archive_bytes=10_000, files=10, unpacked_bytes=10_000))
        self.assertEqual(spec_hash(tighter), spec_hash(SRC))
        lock, opener = {}, FakeOpener(SHA1, self.tar_bytes)
        self.assertTrue(update_source(SRC, self.root, lock, opener=opener, token=None))
        self.assertFalse(update_source(tighter, self.root, lock, opener=opener, token=None))   # not taken again

    def limited(self, **limits):
        return dataclasses.replace(SRC, limits=dataclasses.replace(FetchLimits(), **limits))

    def assert_refused(self, source, pattern, tar_bytes=None):
        """A snapshot that is there stays as it is, and so does its lock entry; nothing is left lying around."""
        lock = {}
        update_source(SRC, self.root, lock, opener=FakeOpener(SHA1, self.tar_bytes), token=None)
        before = dict(lock["t"])
        opener = FakeOpener(SHA2, self.tar_bytes if tar_bytes is None else tar_bytes)
        with self.assertRaisesRegex(FetchError, pattern) as caught:
            update_source(source, self.root, lock, opener=opener, token=None)
        self.assertTrue(str(caught.exception).startswith("t: "))            # which source
        self.assertEqual(lock["t"], before)
        self.assertEqual((self.root / "upstream/t/Surge/Surge 3/Provider/Telegram.list").read_bytes(),
                         b"DOMAIN-SUFFIX,telegram.org\n")
        self.assertEqual(sorted(path.name for path in (self.root / ".cache/fetch").iterdir()), [])

    def test_an_archive_larger_than_allowed_is_refused_and_its_size_is_said(self):
        size = len(self.tar_bytes)
        self.assert_refused(self.limited(archive_bytes=size - 1),
                            f"the archive is {size} bytes, more than the {size - 1} allowed.*archive_bytes")
        self.assertTrue(update_source(self.limited(archive_bytes=size), self.root, {},
                                      opener=FakeOpener(SHA1, self.tar_bytes), token=None))

    def test_an_endless_archive_is_not_read_to_its_end_to_say_how_large_it_is(self):
        class Endless(io.RawIOBase):
            served = 0

            def readable(self):
                return True

            def readinto(self, buffer):
                Endless.served += len(buffer)
                buffer[:] = bytes(len(buffer))
                return len(buffer)

        class Opener(FakeOpener):
            def __call__(self, request, timeout=None):
                if "codeload" in request.full_url:
                    return io.BufferedReader(Endless())
                return super().__call__(request, timeout)

        source = self.limited(archive_bytes=100_000)
        with self.assertRaisesRegex(FetchError, f"t: the archive is more than {MEASURED * 100_000} bytes.*100000"):
            update_source(source, self.root, {}, opener=Opener(SHA1, b""), token=None)
        self.assertLess(Endless.served, (MEASURED + 2) * 100_000)
        self.assertFalse((self.root / "upstream/t").exists())

    def test_more_selected_files_than_allowed_are_refused_and_counted(self):
        self.assert_refused(self.limited(files=2), "selects 3 files, more than the 2 allowed.*files")
        self.assertTrue(update_source(self.limited(files=3), self.root, {},
                                      opener=FakeOpener(SHA1, self.tar_bytes), token=None))

    def test_an_archive_that_unpacks_to_more_than_allowed_is_refused_whatever_is_selected(self):
        # Everything in the archive is read past on the way to the files that are taken.
        total = sum(len(data) for data in FILES.values())
        self.assert_refused(self.limited(unpacked_bytes=total - 1),
                            f"unpacks to {total} bytes, more than the {total - 1} allowed.*unpacked_bytes")
        self.assertTrue(update_source(self.limited(unpacked_bytes=total), self.root, {},
                                      opener=FakeOpener(SHA1, self.tar_bytes), token=None))

    def test_an_archive_that_unpacks_to_far_more_is_not_read_to_its_end(self):
        make_tar(self.root / "bomb.tar.gz", {**FILES, **{f"junk/{n}.bin": bytes(50_000) for n in range(40)}})
        bomb = (self.root / "bomb.tar.gz").read_bytes()
        self.assertLess(len(bomb), 20_000)                                   # 2 MB that travel as a few kB
        self.assert_refused(self.limited(unpacked_bytes=100_000),
                            f"unpacks to more than {MEASURED * 100_000} bytes.*100000", tar_bytes=bomb)

    def test_same_commit_but_changed_selection_is_fetched_again(self):
        lock, opener = {}, FakeOpener(SHA1, self.tar_bytes)
        update_source(SRC, self.root, lock, opener=opener, token=None)
        self.assertTrue((self.root / "upstream/t/Surge/Surge 3/Provider/Media/Netflix.list").is_file())
        top_level_only = dataclasses.replace(SRC, lists=(dataclasses.replace(SRC.lists[0], include=("*.list",)),))
        self.assertTrue(update_source(top_level_only, self.root, lock, opener=opener, token=None))
        self.assertFalse((self.root / "upstream/t/Surge/Surge 3/Provider/Media").exists())
        self.assertEqual((lock["t"]["commit"], lock["t"]["files"], lock["t"]["spec"]),
                         (SHA1, 2, spec_hash(top_level_only)))
        self.assertFalse(update_source(top_level_only, self.root, lock, opener=opener, token=None))

    def test_same_commit_but_missing_snapshot_is_fetched_again(self):
        lock, opener = {}, FakeOpener(SHA1, self.tar_bytes)
        update_source(SRC, self.root, lock, opener=opener, token=None)
        shutil.rmtree(self.root / "upstream/t")
        self.assertTrue(update_source(SRC, self.root, lock, opener=opener, token=None))
        self.assertTrue((self.root / "upstream/t/LICENSE").is_file())

    def test_a_lock_entry_without_spec_is_fetched_again(self):
        lock, opener = {}, FakeOpener(SHA1, self.tar_bytes)
        update_source(SRC, self.root, lock, opener=opener, token=None)
        del lock["t"]["spec"]       # a lock file written before the key existed
        self.assertTrue(update_source(SRC, self.root, lock, opener=opener, token=None))
        self.assertEqual(lock["t"]["spec"], spec_hash(SRC))

    def test_failed_download_leaves_snapshot_and_lock_untouched(self):
        lock = {}
        update_source(SRC, self.root, lock, opener=FakeOpener(SHA1, self.tar_bytes), token=None)
        before = dict(lock["t"])
        with self.assertRaises(FetchError):
            update_source(SRC, self.root, lock,
                          opener=FakeOpener(SHA2, self.tar_bytes, fail_tarball=True), token=None)
        self.assertEqual(lock["t"], before)
        self.assertEqual((self.root / "upstream/t/Surge/Surge 3/Provider/Telegram.list").read_bytes(),
                         b"DOMAIN-SUFFIX,telegram.org\n")

    def test_token_goes_only_to_the_api(self):
        opener = FakeOpener(SHA1, self.tar_bytes)
        update_source(SRC, self.root, {}, opener=opener, token="secret")
        by_host = {r.host: r.get_header("Authorization") for r in opener.requests}
        self.assertEqual(by_host, {"api.github.com": "Bearer secret", "codeload.github.com": None})

    def test_token_is_not_sent_along_when_the_api_redirects(self):
        opener = FakeOpener(SHA1, b"")
        resolve_head("o/r", "main", opener=opener, token="secret")
        request = opener.requests[0]
        self.assertEqual(request.unredirected_hdrs.get("Authorization"), "Bearer secret")
        self.assertNotIn("Authorization", request.headers)   # these are copied to a redirect target

    def test_resolve_head(self):
        self.assertEqual(resolve_head("o/r", "main", opener=FakeOpener(SHA1, b""), token=None),
                         (SHA1, "2026-11-24T14:55:41Z"))

    def test_snapshot_without_any_list_file_is_an_error(self):
        lock = {}
        update_source(SRC, self.root, lock, opener=FakeOpener(SHA1, self.tar_bytes), token=None)
        before = dict(lock["t"])
        make_tar(self.root / "moved.tar.gz", {"LICENSE": b"MIT\n", "Clash/x.yaml": b"payload: []\n"})
        opener = FakeOpener(SHA2, (self.root / "moved.tar.gz").read_bytes())
        with self.assertRaisesRegex(FetchError, "no list files"):
            update_source(SRC, self.root, lock, opener=opener, token=None)
        self.assertEqual(lock["t"], before)
        self.assertTrue((self.root / "upstream/t/Surge/Surge 3/Provider/Telegram.list").is_file())


class RepoOpener:
    """Serves several repositories; a repository mapped to None fails at the commits API."""
    def __init__(self, heads, tar_bytes):
        self.heads, self.tar_bytes = heads, tar_bytes

    def __call__(self, request, timeout=None):
        url = request.full_url
        for repo, sha in self.heads.items():
            if url == f"https://api.github.com/repos/{repo}/commits/main":
                if sha is None:
                    raise OSError("connection reset")
                body = {"sha": sha, "commit": {"committer": {"date": "2026-11-24T14:55:41Z"}}}
                return io.BytesIO(json.dumps(body).encode())
            if url == f"https://codeload.github.com/{repo}/tar.gz/{sha}":
                return io.BytesIO(self.tar_bytes)
        raise AssertionError(f"unexpected url {url}")


class FetchCommandTest(unittest.TestCase):
    """`python3 -m rr fetch`: one failing source must not hold back the others."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        (self.root / "sources.toml").write_text("".join(
            f'[sources.{name}]\nrepo = "o/{name}"\nbranch = "main"\nlicense = "MIT"\nlicense_files = []\n'
            f'[[sources.{name}.lists]]\nroot = ""\ninclude = ["*.list"]\nexclude = []\n'
            'parser = "surge"\nstrip_suffix = ".list"\n' for name in ("a", "b", "c")))
        make_tar(self.root / "fixture.tar.gz", {"x.list": b"DOMAIN,a.com\n"})
        self.tar_bytes = (self.root / "fixture.tar.gz").read_bytes()

    def fetch(self, heads):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.chdir(self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch("urllib.request.urlopen", RepoOpener(heads, self.tar_bytes)):
            code = main(["fetch"])
        return code, out.getvalue().splitlines(), err.getvalue().splitlines()

    def test_a_failing_source_is_reported_and_the_others_are_still_updated(self):
        code, out, err = self.fetch({"o/a": SHA1, "o/b": None, "o/c": SHA2})
        self.assertEqual(code, 1)
        self.assertEqual(out, ["a: updated to 111111111111", "c: updated to 222222222222"])
        self.assertEqual(err, ["error: b: https://api.github.com/repos/o/b/commits/main: connection reset"])
        lock = json.loads((self.root / "sources.lock.json").read_text())
        self.assertEqual({name: entry["commit"] for name, entry in lock.items()}, {"a": SHA1, "c": SHA2})
        self.assertTrue((self.root / "upstream/a/x.list").is_file())
        self.assertTrue((self.root / "upstream/c/x.list").is_file())
        self.assertFalse((self.root / "upstream/b").exists())

    def test_a_source_beyond_its_own_limit_is_named_and_the_others_are_still_updated(self):
        text = (self.root / "sources.toml").read_text()
        (self.root / "sources.toml").write_text(text.replace(
            '[[sources.b.lists]]', 'limits = { archive_bytes = 100 }\n[[sources.b.lists]]'))
        self.assertTrue(100 < len(self.tar_bytes) < 400)
        code, out, err = self.fetch({"o/a": SHA1, "o/b": SHA1, "o/c": SHA2})
        self.assertEqual(code, 1)
        self.assertEqual(out, ["a: updated to 111111111111", "c: updated to 222222222222"])
        (line,) = err
        self.assertIn("error: b: b: the archive is ", line)
        self.assertIn(f"{len(self.tar_bytes)} bytes, more than the 100 allowed", line)
        self.assertIn("limits.archive_bytes", line)
        self.assertFalse((self.root / "upstream/b").exists())

    def test_all_sources_succeeding_returns_zero(self):
        code, out, err = self.fetch({"o/a": SHA1, "o/b": SHA1, "o/c": SHA2})
        self.assertEqual((code, err), (0, []))
        self.assertEqual(len(out), 3)
