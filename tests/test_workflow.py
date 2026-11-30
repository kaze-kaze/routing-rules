"""The CI workflow is configuration, but a few of its properties are promises
other parts rely on. They are checked on the text, without a YAML parser."""

import json
import pathlib
import re
import unittest
from tests.test_sync_workflow import TOKEN, Harness, steps

TEXT = (pathlib.Path(__file__).resolve().parent.parent / ".github/workflows/build.yml").read_text()


class WorkflowTest(unittest.TestCase):
    def test_package_is_named_after_the_commit_and_decided_from_the_release_branch(self):
        self.assertIn('tag="pkg-${GITHUB_SHA::12}"', TEXT)
        self.assertIn('"release: $GITHUB_SHA"', TEXT)
        self.assertIn("releases/tags/${tag}", TEXT)         # the release and its file are looked at, not the tag
        self.assertNotIn("git/ref/tags", TEXT)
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


class PackageTest(Harness):
    """The script of the publish step, run for real up to where the package of binary files is made."""

    STEPS = steps(TEXT)
    ENV = {}
    NOT_FOUND = {"exit": 1, "stderr": "gh: Not Found (HTTP 404)\n"}

    def setUp(self):
        super().setUp()
        self.tag = f"pkg-{self.base[:12]}"
        self.asset = f"{self.tag}.tar.gz"
        for rel in ("sing-box/ai/ai.srs", "xray/rr-ip.dat", "surge/ai/ai.list"):
            path = self.repo / "dist" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x\n")
        self.answers = {"api repos/o/r/commits/heads/release": f"release: {self.base}\n"}

    def release_is(self, answer):
        self.answers[f"api repos/o/r/releases/tags/{self.tag}"] = answer if isinstance(answer, dict) and "exit" in answer \
            else json.dumps(answer)

    def publish(self):
        code, out, _outputs = self.run_step("publish", GH_TOKEN=TOKEN, GITHUB_SHA=self.base)
        return code, out, [call["args"] for call in self.gh_calls() if call["args"][0] == "release"
                           and call["args"][1] in ("create", "upload")]

    def test_no_release_yet_makes_one_with_the_package(self):
        self.release_is(self.NOT_FOUND)
        code, out, made = self.publish()
        self.assertEqual(code, 0, out)
        (created,) = made
        self.assertEqual(created[:3], ["release", "create", self.tag])
        self.assertTrue(created[3].endswith("/" + self.asset))
        self.assertEqual(created[-2:], ["--target", self.base])
        import tarfile
        with tarfile.open(self.work / self.asset) as tar:
            self.assertEqual(sorted(tar.getnames()), ["./sing-box/ai/ai.srs", "./xray/rr-ip.dat"])

    def test_a_release_that_has_its_package_is_left_alone(self):
        self.release_is({"assets": [{"name": self.asset, "state": "uploaded", "size": 99}]})
        code, out, made = self.publish()
        self.assertEqual(code, 0, out)
        self.assertEqual(made, [])
        self.assertIn("already", out)

    def test_a_release_or_a_tag_left_without_its_package_gets_it(self):
        # A run that died between making the release and uploading the file left exactly this behind.
        for assets in ([], [{"name": self.asset, "state": "starter", "size": 0}]):
            with self.subTest(assets=assets):
                self.release_is({"assets": assets})
                code, out, made = self.publish()
                self.assertEqual(code, 0, out)
                (uploaded,) = made
                self.assertEqual(uploaded[:3], ["release", "upload", self.tag])
                self.assertTrue(uploaded[3].endswith("/" + self.asset))
                self.assertIn("--clobber", uploaded)

    def test_not_being_able_to_tell_is_a_failure_and_makes_nothing(self):
        for answer in ({"exit": 1, "stderr": "gh: Server Error (HTTP 502)\n"},
                       {"exit": 1, "stderr": "error connecting to api.github.com\n"}, "<html>"):
            with self.subTest(answer=answer):
                self.answers[f"api repos/o/r/releases/tags/{self.tag}"] = answer
                code, _out, made = self.publish()
                self.assertNotEqual(code, 0)
                self.assertEqual(made, [])

    def test_a_release_branch_that_was_not_published_from_this_commit_gets_no_package(self):
        self.answers["api repos/o/r/commits/heads/release"] = "release: " + "f" * 40 + "\n"
        code, out, made = self.publish()
        self.assertEqual(code, 0, out)
        self.assertEqual(made, [])
        self.assertEqual([call["args"][:2] for call in self.gh_calls()], [["api", "repos/o/r/commits/heads/release"]])
