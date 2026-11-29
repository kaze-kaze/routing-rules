import io
import json
import pathlib
import tarfile
import tempfile
import unittest
from rr.fetch import FetchError, extract_snapshot, resolve_head, update_source
from rr.sources import ListSpec, Source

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
                                     "committed_at": "2026-11-24T14:55:41Z", "files": 3})
        self.assertTrue((self.root / "upstream/t/LICENSE").is_file())
        calls = len(opener.requests)
        self.assertFalse(update_source(SRC, self.root, lock, opener=opener, token=None))
        self.assertEqual(len(opener.requests), calls + 1)       # 只多问了一次提交号，没有再下载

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
