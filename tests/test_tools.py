import hashlib
import io
import pathlib
import tarfile
import tempfile
import unittest
import zipfile
from rr.tools import ToolError, ensure_tools


def tar_with(member, data):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        info = tarfile.TarInfo(member)
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def zip_with(member, data):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr(member, data)
    return buf.getvalue()


class EnsureToolsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.archives = {"https://x.test/sb.tar.gz": tar_with("sb/sing-box", b"#!/bin/sh\n"),
                         "https://x.test/xray.zip": zip_with("xray", b"#!/bin/sh\n")}
        self.calls = []

    def write_config(self, sb_sha=None):
        sha = {url: hashlib.sha256(data).hexdigest() for url, data in self.archives.items()}
        (self.root / "tools.toml").write_text(
            '[sing-box]\nversion = "1.14.2"\nurl = "https://x.test/sb.tar.gz"\n'
            f'sha256 = "{sb_sha or sha["https://x.test/sb.tar.gz"]}"\nmember = "sb/sing-box"\n'
            '[xray]\nversion = "26.11.9"\nurl = "https://x.test/xray.zip"\n'
            f'sha256 = "{sha["https://x.test/xray.zip"]}"\nmember = "xray"\n')

    def opener(self, request, timeout=None):
        self.calls.append(request.full_url)
        return io.BytesIO(self.archives[request.full_url])

    def test_downloads_verifies_extracts_and_caches(self):
        self.write_config()
        tools = ensure_tools(self.root, opener=self.opener)
        sha = {url: hashlib.sha256(data).hexdigest()[:12] for url, data in self.archives.items()}
        self.assertEqual(tools.sing_box, self.root / f".cache/tools/sing-box-1.14.2-{sha['https://x.test/sb.tar.gz']}/sing-box")
        self.assertEqual(tools.xray, self.root / f".cache/tools/xray-26.11.9-{sha['https://x.test/xray.zip']}/xray")
        self.assertEqual(tools.versions, {"sing-box": "1.14.2", "xray": "26.11.9"})
        self.assertTrue(tools.sing_box.stat().st_mode & 0o100)
        ensure_tools(self.root, opener=self.opener)
        self.assertEqual(len(self.calls), 2)                    # 第二次没有再下载

    def test_checksum_mismatch_is_an_error_and_leaves_nothing(self):
        self.write_config(sb_sha="0" * 64)
        with self.assertRaisesRegex(ToolError, "sha256"):
            ensure_tools(self.root, opener=self.opener)
        self.assertEqual(list((self.root / ".cache").rglob("sing-box")), [])

    def test_a_changed_checksum_never_reuses_the_old_binary(self):
        self.write_config()
        first = ensure_tools(self.root, opener=self.opener).sing_box
        self.archives["https://x.test/sb.tar.gz"] = tar_with("sb/sing-box", b"#!/bin/sh\necho rebuilt\n")
        self.write_config()                     # same version, new pinned checksum
        second = ensure_tools(self.root, opener=self.opener).sing_box
        self.assertNotEqual(first, second)
        self.assertEqual(second.read_bytes(), b"#!/bin/sh\necho rebuilt\n")
