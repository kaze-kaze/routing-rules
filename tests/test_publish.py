import pathlib
import subprocess
import tempfile
import unittest
from rr.publish import PublishError, publish


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class PublishTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.remote = tmp / "remote.git"
        git("init", "--bare", str(self.remote))
        self.dist = tmp / "dist"
        for rel, data in {".rr-dist": "", "standard/upstream/t/a.list": "DOMAIN,a.com\n",
                          "sing-box/upstream/t/a.json": "{}\n", "sing-box/upstream/t/a.srs": "SRS1",
                          "xray/rr-site.dat": "DAT1", "catalog.json": "{}\n",
                          "manifest.json": '{"main_commit": "c1"}\n'}.items():
            path = self.dist / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data)

    def files(self, branch):
        return sorted(git("ls-tree", "-r", "--name-only", branch, cwd=self.remote).splitlines())

    def count(self, branch):
        return int(git("rev-list", "--count", branch, cwd=self.remote))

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
        self.assertTrue(publish(self.dist, str(self.remote), main_commit="c2"))
        (self.dist / "standard/upstream/t/gone.list").unlink()
        self.assertTrue(publish(self.dist, str(self.remote), main_commit="c3"))
        self.assertEqual(self.count("release"), 3)
        self.assertEqual(self.count("release-bin"), 1)
        self.assertNotIn("standard/upstream/t/gone.list", self.files("release"))
        self.assertEqual(git("show", "release-bin:sing-box/upstream/t/a.srs", cwd=self.remote), "SRS2")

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
