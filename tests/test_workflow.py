"""The CI workflow is configuration, but a few of its properties are promises
other parts rely on. They are checked on the text, without a YAML parser."""

import pathlib
import re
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

    def test_checkouts_do_not_leave_the_token_in_the_working_copy(self):
        checkouts = re.findall(r"- uses: actions/checkout@[0-9a-f]{40}[^\n]*\n(?: +with:\n +persist-credentials: false\n)?", TEXT)
        self.assertEqual(len(checkouts), 2)
        for step in checkouts:
            self.assertIn("persist-credentials: false", step)

    def test_only_the_newest_commit_of_main_publishes(self):
        check = TEXT.index("git ls-remote origin refs/heads/main")
        self.assertLess(check, TEXT.index("python3 -m rr publish"))
        self.assertIn('if [ "$head" != "$GITHUB_SHA" ]; then', TEXT)

    def test_every_action_is_an_official_one_pinned_to_a_full_commit(self):
        uses = re.findall(r"uses: (\S+)", TEXT)
        self.assertEqual(len(uses), 4)
        for action in uses:
            self.assertRegex(action, r"^actions/[a-z-]+@[0-9a-f]{40}$")
