"""The CI workflow is configuration, but a few of its properties are promises
other parts rely on. They are checked on the text, without a YAML parser."""

import pathlib
import unittest

TEXT = (pathlib.Path(__file__).resolve().parent.parent / ".github/workflows/build.yml").read_text()


class WorkflowTest(unittest.TestCase):
    def test_package_is_named_after_the_commit_and_decided_from_the_release_branch(self):
        self.assertIn('tag="pkg-${GITHUB_SHA::12}"', TEXT)
        self.assertIn('"release: $GITHUB_SHA"', TEXT)
        self.assertIn("git/ref/tags/${tag}", TEXT)          # skip when the package already exists
        self.assertNotIn('"published"', TEXT)                # not decided by this run's output
        self.assertNotIn("date -u", TEXT)

    def test_only_the_newest_thirty_packages_are_kept(self):
        self.assertIn("sort_by(.createdAt) | reverse | .[30:]", TEXT)
