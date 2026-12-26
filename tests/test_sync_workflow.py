"""The daily sync workflow. A workflow cannot run here, but its shell can: the
script of every step is taken out of the file and run against a local bare
repository, with a stand-in for `gh` and for the commands that need the network."""

import json
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from rr import publish
from rr.sync import (ABNORMAL, PASS, PENDING_BRANCH, SHOWN_CHANGES, STAGES, WIDE_IPV4, WIDE_IPV6, WIDE_KEYWORD,
                     Limits)
from tests.test_sync import (BASE, BY_PERSON, C1, C2, RULES_UPSTREAM, TITLE, catalog, issue, lock, manifest,
                             pull)

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEXT = (ROOT / ".github/workflows/sync.yml").read_text(encoding="utf-8")
BUILD = (ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8")
TOKEN = "test-token"
REMOTE_URL = f"https://x-access-token:{TOKEN}@github.com/o/r.git"


def steps(text):
    """id -> (the lines of the step before its script, its script), for every step with a run block."""
    found, lines, index = {}, text.splitlines(), 0
    head, step_id = [], None
    while index < len(lines):
        line = lines[index]
        if re.match(r"\s+- (name|uses):", line):
            head, step_id = [], None
        head.append(line)
        if match := re.fullmatch(r"\s+id: (\S+)", line):
            step_id = match.group(1)
        if match := re.fullmatch(r"(\s+)run: \|", line):
            indent, body = len(match.group(1)) + 2, []
            index += 1
            while index < len(lines) and (not lines[index].strip() or lines[index].startswith(" " * indent)):
                body.append(lines[index][indent:])
                index += 1
            assert step_id and step_id not in found, f"a step with a script needs its own id: {head}"
            found[step_id] = ("\n".join(head), "\n".join(body).rstrip() + "\n")
            continue
        index += 1
    return found


STEPS = steps(TEXT)
# The variables every step gets: the branch for a sync that needs a person, and the title that asks for one.
ENV = dict(re.findall(r"^  ([A-Z_]+): (.+)$", TEXT[TEXT.index("\nenv:\n"):TEXT.index("\njobs:\n")], re.MULTILINE))


def condition(step_id):
    match = re.search(r"^\s+if: (.+)$", STEPS[step_id][0], re.MULTILINE)
    return match.group(1) if match else None


class TextTest(unittest.TestCase):
    def test_it_runs_once_a_day_off_the_hour_and_by_hand(self):
        (minute, hour, *rest), = re.findall(r'- cron: "(\S+) (\S+) (\S+) (\S+) (\S+)"', TEXT)
        self.assertEqual(rest, ["*", "*", "*"])
        self.assertTrue(minute.isdigit() and hour.isdigit())
        self.assertNotIn(int(minute), (0, 30))
        self.assertIn("\n  workflow_dispatch:\n", TEXT)
        self.assertNotIn("push:", TEXT)
        self.assertNotIn("pull_request:", TEXT)

    def test_the_actions_are_the_two_of_the_build_workflow_at_the_same_commits(self):
        uses = re.findall(r"uses: (\S+)", TEXT)
        self.assertEqual(len(uses), 2)
        self.assertEqual(set(uses), set(re.findall(r"uses: (\S+)", BUILD)))
        for action in uses:
            self.assertRegex(action, r"^actions/[a-z-]+@[0-9a-f]{40}$")

    def test_main_is_checked_out_without_leaving_the_token_behind_and_python_is_3_13(self):
        checkout = TEXT[TEXT.index("- uses: actions/checkout@"):TEXT.index("- uses: actions/setup-python@")]
        self.assertIn("ref: main\n", checkout)
        self.assertIn("persist-credentials: false\n", checkout)
        self.assertIn('python-version: "3.13"\n', TEXT)

    def test_it_shares_the_concurrency_group_of_a_build_on_main(self):
        (group,) = re.findall(r"^  group: (.+)$", BUILD, re.MULTILINE)
        self.assertIn("${{ github.ref }}", group)
        on_main = group.replace("${{ github.ref }}", "refs/heads/main")
        self.assertIn(f"\nconcurrency:\n  group: {on_main}\n  cancel-in-progress: false\n", TEXT)

    def test_permissions_are_read_only_except_for_what_the_one_job_does(self):
        self.assertIn("\npermissions:\n  contents: read\n\n", TEXT)
        job = TEXT[TEXT.index("\njobs:\n"):TEXT.index("    steps:\n")]
        granted = dict(re.findall(r"^      ([a-z-]+): (\w+)", job[job.index("    permissions:\n"):], re.MULTILINE))
        self.assertEqual(granted, {"contents": "write", "pull-requests": "write", "issues": "write",
                                   "actions": "write"})
        self.assertRegex(job, r"\n    timeout-minutes: \d+\n")  # a run that hangs would hold back every publish

    def test_the_token_is_only_ever_handed_over_in_the_environment(self):
        for line in TEXT.splitlines():
            if "github.token" in line or "secrets." in line:
                self.assertRegex(line, r"^\s+(GH_TOKEN|GITHUB_TOKEN): \$\{\{ github\.token \}\}(\s+#.*)?$")
        for step_id, (_head, script) in STEPS.items():
            with self.subTest(step=step_id):
                self.assertNotIn("${{", script)  # nothing is pasted into a script; values come as variables
                self.assertNotIn("set -x", script)
                self.assertNotRegex(script, r"(echo|printf|tee|>>?)[^\n]*TOKEN")
                self.assertTrue(script.startswith("set -euo pipefail\n"), script)

    def test_the_commit_is_made_as_the_same_bot_that_publishes(self):
        name, email = (value.split("=", 1)[1] for value in publish._GIT if value.startswith("user."))
        script = STEPS["commit"][1]
        self.assertIn(f"user.name='{name}'", script)
        self.assertIn(f"user.email='{email}'", script)

    def test_the_stages_are_the_ones_the_note_knows_and_each_keeps_its_output(self):
        names = [name for name, _label in STAGES]
        for name in names:
            head, script = STEPS[name]
            self.assertIn("continue-on-error: true", head)
            self.assertIn(f'| tee "$RUNNER_TEMP/sync/{name}.log"', script.replace("\\\n", " ").replace("  ", " "))
            self.assertIn("2>&1", script)
        self.assertEqual(re.findall(r'--stage "(\w+)=\$', STEPS["review"][1]), names)
        self.assertIn("python3 -m rr draft", STEPS["draft"][1])
        self.assertIn("python3 -m unittest discover -s tests -t . -v", STEPS["test"][1])
        self.assertIn('python3 -m rr build --with-binaries --main-commit "$(git rev-parse HEAD)"',
                      STEPS["build"][1])
        self.assertIn("python3 -m rr verify", STEPS["verify"][1])

    def test_every_step_waits_for_the_one_before_it(self):
        self.assertIsNone(condition("fetch"))
        self.assertEqual(condition("draft"), "steps.fetch.outputs.changed == 'true'")
        self.assertEqual(condition("test"), "steps.draft.outcome == 'success'")
        # the commit is made whatever the draft and the tests said: it is what a person gets to look at
        self.assertEqual(condition("commit"), "steps.fetch.outputs.changed == 'true'")
        self.assertNotIn("continue-on-error", STEPS["commit"][0])
        self.assertEqual(condition("build"), "steps.test.outcome == 'success'")
        self.assertEqual(condition("verify"), "steps.build.outcome == 'success'")
        self.assertEqual(condition("check"), "steps.verify.outcome == 'success'")
        self.assertNotIn("continue-on-error", STEPS["check"][0])  # an error of the comparison fails the run
        self.assertEqual(condition("push"), "steps.check.outputs.verdict == 'pass'")
        self.assertEqual(condition("close"), "steps.push.outputs.pushed == 'true'")
        needs_review = "steps.commit.outcome == 'success' && steps.check.outputs.verdict != 'pass'"
        self.assertEqual(condition("review"), needs_review)
        # a source that could not be fetched ends the run as a failed one too, but nobody is asked to look
        self.assertEqual(condition("fail"), f"steps.fetch.outputs.failed == 'true' || ({needs_review})")
        self.assertEqual(list(STEPS), ["fetch", "draft", "test", "commit", "build", "verify", "check", "push",
                                       "close", "review", "ensure", "fail"])

    def test_whether_main_is_published_is_looked_at_on_every_run(self):
        # Also when upstream did not move, when a step before it failed, and when a review was asked for:
        # the run that ends as a failure on purpose comes after it.
        self.assertEqual(condition("ensure"), "${{ !cancelled() }}")
        self.assertNotIn("continue-on-error", STEPS["ensure"][0])
        self.assertIn("PUSHED: ${{ steps.push.outputs.pushed }}", STEPS["ensure"][0])

    def test_the_stage_outcomes_reach_the_note(self):
        head = STEPS["review"][0]
        for name, _label in STAGES:
            self.assertIn(f"{name.upper()}: ${{{{ steps.{name}.outcome }}}}", head)

    def test_main_is_never_forced_and_the_pending_branch_always_is(self):
        self.assertEqual(ENV["PENDING"], PENDING_BRANCH)
        pushes = re.findall(r"git push(?:[^\n]*\\\n)*[^\n]*", TEXT)
        self.assertEqual(len(pushes), 2)
        to_main, to_pending = pushes
        self.assertIn("refs/heads/main", to_main)
        self.assertNotIn("--force", to_main)
        self.assertNotIn("+", to_main.replace("++", ""))
        self.assertNotIn(" -f", to_main)
        self.assertIn("--force", to_pending)
        self.assertIn('refs/heads/$PENDING"', to_pending)
        self.assertNotIn("main", to_pending)

    def test_publishing_is_left_to_the_build_workflow(self):
        # One place starts it: the step that looks whether main is published, which comes after the push.
        self.assertEqual([step_id for step_id, (_head, script) in STEPS.items() if "gh workflow run" in script],
                         ["ensure"])
        self.assertIn("gh workflow run build.yml --ref main", STEPS["ensure"][1])
        self.assertLess(list(STEPS).index("push"), list(STEPS).index("ensure"))
        self.assertIn("workflow_dispatch:", BUILD)
        for copied in ("rr publish", "gh release", "release-bin"):
            self.assertNotIn(copied, TEXT)


# Whatever git setup the machine has (signing, hooks, another default branch) stays out of these repositories.
GIT_ENV = {**{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}


def git(*args, cwd):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=cwd,
                          check=True, capture_output=True, text=True, env=GIT_ENV).stdout.strip()


FAKE_PYTHON = """#!/bin/sh
# Stands in for python3 in a step: the commands that need the network or take minutes are played.
for word in "$@"; do
  [ "$word" != "${FAKE_FAIL:-}" ] || { echo "boom from $word"; echo "on stderr" >&2; exit 1; }
done
for word in "$@"; do
  case "$word" in
    fetch) [ -z "${FAKE_FETCH:-}" ] || sh "$FAKE_FETCH" || exit $?; echo "fetched"; exit 0 ;;
    draft)
      if [ "$4" = "--check" ] && [ "$5" = "--review" ] && [ "$7" = "--routes" ] && [ "$8" = "checks/recommended.json" ]; then
        printf '### 分类复查\n### 推荐配置域名分流\n' > "$6"
      fi
      echo "played $word"; exit 0 ;;
    unittest|build|verify|publish) echo "played $word"; exit 0 ;;
  esac
done
exec "$REAL_PYTHON" "$@"
"""

FAKE_GH = """#!{python}
# Stands in for gh: writes down how it was called and answers what the test told it to.
import json, os, sys
args = sys.argv[1:]
call = {{"args": args, "token": os.environ.get("GH_TOKEN"), "repo": os.environ.get("GH_REPO")}}
for index, arg in enumerate(args):
    if arg == "--body-file":
        call["body"] = open(args[index + 1], encoding="utf-8").read()
    if arg.startswith("body=@"):
        call["body"] = open(arg[len("body=@"):], encoding="utf-8").read()
with open(os.environ["GH_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(call) + "\\n")
answers = json.load(open(os.environ["GH_ANSWERS"], encoding="utf-8"))
answer = answers.get(" ".join(args[:2]), answers.get(args[0], ""))
if isinstance(answer, dict):
    sys.stderr.write(answer["stderr"])
    sys.exit(answer["exit"])
sys.stdout.write(answer)
"""


class Harness(unittest.TestCase):
    """What it takes to run the script of a workflow step for real: a repository like the one the
    runner checks out, a remote that is a local bare repository, and stand-ins for gh and python3."""

    STEPS = STEPS  # of the workflow whose steps are run
    ENV = ENV

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.remote = self.tmp / "remote.git"
        git("init", "-q", "--bare", "-b", "main", str(self.remote), cwd=self.tmp)
        seed = self.tmp / "seed"
        git("init", "-q", "-b", "main", str(seed), cwd=self.tmp)
        (seed / "upstream/a").mkdir(parents=True)
        (seed / "rules").mkdir()
        (seed / "checks").mkdir()
        (seed / "checks/recommended.json").write_text(json.dumps({
            "rules": [{"type": "domain", "value": "raw.githubusercontent.com", "to": "proxy"},
                      {"type": "ruleset", "value": "ai/ai", "to": "ai"},
                      {"type": "ruleset", "value": "streaming/netflix", "to": "netflix"}],
            "netflix": {"group": "netflix", "domains": ["netflix.com"]},
            "critical": {"ai": ["api.openai.com"]}, "watch": []}))
        (seed / "upstream/a/x.list").write_text("DOMAIN,a.com\n")
        (seed / "rules/upstream.toml").write_text(RULES_UPSTREAM)
        (seed / "sources.lock.json").write_text(json.dumps(lock(a=C1)))
        (seed / ".gitignore").write_text("dist/\n")
        git("add", "-A", cwd=seed)
        git("commit", "-q", "-m", "first", cwd=seed)
        git("push", "-q", str(self.remote), "main", cwd=seed)
        self.seed = seed
        # What actions/checkout leaves: a shallow clone on main whose origin has no credentials.
        self.repo = self.tmp / "repo"
        git("clone", "-q", "--depth", "1", f"file://{self.remote}", str(self.repo), cwd=self.tmp)
        self.base = git("rev-parse", "HEAD", cwd=self.repo)

        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        for name, text in (("python3", FAKE_PYTHON), ("gh", FAKE_GH.format(python=sys.executable)),
                           ("sleep", "#!/bin/sh\n")):  # nothing here is worth waiting for
            (bin_dir / name).write_text(text)
            (bin_dir / name).chmod(stat.S_IRWXU)
        self.work = self.tmp / "runner"
        (self.work / "sync").mkdir(parents=True)
        self.answers = {}
        config = self.tmp / "gitconfig"
        # The address the workflow pushes to leads to the local repository.
        git("config", "--file", str(config), f"url.file://{self.remote}.insteadOf", REMOTE_URL, cwd=self.tmp)
        self.env = {
            **GIT_ENV, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "HOME": str(self.tmp),
            "GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
            "REAL_PYTHON": sys.executable, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1",
            "RUNNER_TEMP": str(self.work), "GITHUB_OUTPUT": str(self.work / "output"),
            "GITHUB_STEP_SUMMARY": str(self.work / "summary"), "GITHUB_REPOSITORY": "o/r",
            "GITHUB_SERVER_URL": "https://github.com", "GITHUB_RUN_ID": "7",
            "GH_LOG": str(self.work / "gh.log"), "GH_ANSWERS": str(self.work / "answers.json"), **self.ENV}

    def run_step(self, step_id, **env):
        """Run the script of a step as the runner does. Returns (exit code, what it printed, its outputs)."""
        for name in ("output", "summary"):
            (self.work / name).write_text("")
        # Asked for a list, gh answers with JSON; an empty list when the test says nothing else.
        (self.work / "answers.json").write_text(json.dumps({"pr list": "[]", "issue list": "[]", **self.answers}))
        (self.work / "gh.log").write_text("")
        script = self.tmp / f"{step_id}.sh"
        script.write_text(self.STEPS[step_id][1])
        result = subprocess.run(["bash", "--noprofile", "--norc", "-e", str(script)], cwd=self.repo,
                                env={**self.env, **env}, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        outputs = dict(line.split("=", 1) for line in (self.work / "output").read_text().splitlines())
        return result.returncode, result.stdout + result.stderr, outputs

    def summary(self):
        return (self.work / "summary").read_text(encoding="utf-8")

    def gh_calls(self):
        return [json.loads(line) for line in (self.work / "gh.log").read_text().splitlines()]

    def remote_ref(self, name):
        found = subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/heads/{name}"], cwd=self.remote,
                               capture_output=True, text=True, env=GIT_ENV)
        return found.stdout.strip() or None


class ScriptTest(Harness):
    """Every step's script of the sync workflow, run for real."""

    def upstream_moves(self):
        """What a fetch that found news leaves in the working tree."""
        (self.repo / "upstream/a/x.list").write_text("DOMAIN,a.com\nDOMAIN,b.com\n")
        (self.repo / "sources.lock.json").write_text(json.dumps(lock(a=C2)))

    def commit(self):
        self.upstream_moves()
        code, out, outputs = self.run_step("commit")
        self.assertEqual(code, 0, out)
        return outputs["commit"]

    def main_moves(self):
        """Somebody pushes to main while the sync is running."""
        (self.seed / "other.txt").write_text("x\n")
        git("add", "-A", cwd=self.seed)
        git("commit", "-q", "-m", "second", cwd=self.seed)
        git("push", "-q", str(self.remote), "main", cwd=self.seed)
        return git("rev-parse", "HEAD", cwd=self.seed)

    # fetch

    def test_fetch_without_news_ends_the_run_quietly(self):
        code, out, outputs = self.run_step("fetch")
        self.assertEqual(code, 0, out)
        self.assertEqual(outputs, {"base": self.base, "changed": "false"})
        self.assertEqual(self.summary(), "上游没有更新。\n### 分类复查\n### 推荐配置域名分流\n")

    def test_fetch_with_news_goes_on(self):
        news = self.tmp / "news.sh"
        news.write_text("echo DOMAIN,b.com >> upstream/a/x.list\n")
        code, out, outputs = self.run_step("fetch", FAKE_FETCH=str(news))
        self.assertEqual(code, 0, out)
        self.assertEqual(outputs, {"base": self.base, "changed": "true"})
        self.assertEqual(self.summary(), "")

    def test_a_source_that_cannot_be_fetched_does_not_hold_back_the_others(self):
        error = "error: b: https://api.github.com/repos/o/b/commits/main: HTTP Error 404: Not Found"
        news = self.tmp / "news.sh"  # what `rr fetch` does then: the others are updated, and it exits with 1
        news.write_text(f"echo DOMAIN,b.com >> upstream/a/x.list\necho 'a: updated to 222222222222'\n"
                        f"echo '{error}' >&2\nexit 1\n")
        code, out, outputs = self.run_step("fetch", FAKE_FETCH=str(news))
        self.assertEqual(code, 0, out)
        self.assertEqual(outputs, {"base": self.base, "changed": "true", "failed": "true"})
        self.assertIn(error, out)  # in the log of the step as before
        self.assertIn("没能取到", self.summary())
        self.assertIn(f"\n    {error}\n", self.summary())  # indented: whatever an error quotes stays text
        self.assertNotIn("updated to", self.summary())

    def test_a_fetch_that_got_nothing_is_marked_as_well(self):
        code, out, outputs = self.run_step("fetch", FAKE_FAIL="fetch")
        self.assertEqual(code, 0, out)
        self.assertEqual(outputs, {"base": self.base, "changed": "false", "failed": "true"})
        self.assertIn("没能取到", self.summary())
        self.assertIn("上游没有更新。\n", self.summary())

    # the stages

    def test_a_stage_that_fails_fails_its_step_although_its_output_is_piped(self):
        for name, _label in STAGES:
            word = "unittest" if name == "test" else name
            with self.subTest(stage=name):
                code, out, _outputs = self.run_step(name, FAKE_FAIL=word)
                self.assertNotEqual(code, 0)
                log = (self.work / f"sync/{name}.log").read_text()
                self.assertEqual(log, f"boom from {word}\non stderr\n")
                self.assertIn("boom from", out)
                code, out, _outputs = self.run_step(name)
                self.assertEqual(code, 0, out)
                self.assertEqual((self.work / f"sync/{name}.log").read_text(), f"played {word}\n")

    # commit

    def test_the_commit_holds_the_snapshots_and_recipes_and_nothing_else(self):
        (self.repo / "rules/upstream.toml").write_text(RULES_UPSTREAM + "# drafted\n")
        (self.repo / "stray.txt").write_text("left by something\n")
        commit = self.commit()
        self.assertEqual(git("rev-parse", "HEAD", cwd=self.repo), commit)
        self.assertEqual(git("rev-parse", "HEAD^", cwd=self.repo), self.base)
        self.assertEqual(sorted(git("show", "--name-only", "--format=", "HEAD", cwd=self.repo).splitlines()),
                         ["rules/upstream.toml", "sources.lock.json", "upstream/a/x.list"])
        bot = dict(value.split("=", 1) for value in publish._GIT if value.startswith("user."))
        self.assertEqual(bot["user.name"], "github-actions[bot]")
        self.assertEqual(git("log", "-1", "--format=%an|%ae|%cn|%ce", cwd=self.repo),
                         "|".join([bot["user.name"], bot["user.email"]] * 2))
        self.assertEqual(git("log", "-1", "--format=%B", cwd=self.repo),
                         f"sync: upstream snapshots of a\n\na: {C1[:12]} -> {C2[:12]} (o/a)")

    # check

    def publish_release(self, rulesets, files=("catalog.json", "manifest.json")):
        release = self.tmp / "release"
        git("init", "-q", "-b", "release", str(release), cwd=self.tmp)
        data = {"catalog.json": catalog(rulesets), "manifest.json": manifest({"a": C1, "b": C1})}
        for name in files:
            (release / name).write_text(json.dumps(data[name]))
        (release / "other.txt").write_text("x\n")
        git("add", "-A", cwd=release)
        git("commit", "-q", "-m", "release: x", cwd=release)
        git("push", "-q", str(self.remote), "release", cwd=release)

    def build_dist(self, rulesets):
        from tests.test_sync import lines
        (self.repo / "dist").mkdir()
        self.with_rules(self.repo / "dist", {name: lines("example", size) for name, size in rulesets.items()})
        (self.repo / "dist/manifest.json").write_text(json.dumps(manifest({"a": C2, "b": C1})))

    def with_rules(self, root, contents):
        """The catalog, the manifest and the standard files of a build made of these rules, written under root."""
        contents = {"streaming/netflix": ["DOMAIN-SUFFIX,netflix.com"], **contents}
        (root / "catalog.json").write_text(json.dumps(catalog({name: len(rules) for name, rules in contents.items()})))
        (root / "manifest.json").write_text(json.dumps(manifest({"a": C1, "b": C1})))
        for name, rules in contents.items():
            path = root / "standard" / f"{name}.list"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"# name: {name}\n" + "".join(line + "\n" for line in rules))

    def publish_rules(self, contents):
        release = self.tmp / "release"
        git("init", "-q", "-b", "release", str(release), cwd=self.tmp)
        self.with_rules(release, contents)
        (release / "surge").mkdir()
        (release / "surge/other.list").write_text("x\n")     # the rest of a release is not needed and not taken
        git("add", "-A", cwd=release)
        git("commit", "-q", "-m", "release: x", cwd=release)
        git("push", "-q", str(self.remote), "release", cwd=release)

    def test_check_takes_the_published_rules_along_and_compares_rule_by_rule(self):
        from tests.test_sync import PUBLISHED_RULES, lines
        self.publish_rules(PUBLISHED_RULES)
        (self.repo / "dist").mkdir()
        self.with_rules(self.repo / "dist", {**PUBLISHED_RULES, "ai/openai": lines("fresh", 30)})
        code, out, outputs = self.run_step("check")
        self.assertEqual(code, 0, out)
        self.assertEqual(outputs, {"verdict": "pass"})
        baseline = self.work / "sync/baseline"
        self.assertEqual((baseline / "standard/ai/ai.list").read_text().count("\n"), 1001)
        self.assertFalse((baseline / "surge").exists())
        self.assertNotIn("没有逐条比较", self.summary())
        self.assertIn("| `ai/openai` | 合成 | 30 | 30 | 0 | 30 | 30 |", self.summary())

    def test_check_asks_for_a_review_of_one_new_rule_that_is_very_wide(self):
        from tests.test_sync import PUBLISHED_RULES
        self.publish_rules(PUBLISHED_RULES)
        (self.repo / "dist").mkdir()
        wide = "IP-CIDR6,::/0"                          # instead of another rule: no count moves
        self.with_rules(self.repo / "dist", {**PUBLISHED_RULES,
                                             "direct/direct": [*PUBLISHED_RULES["direct/direct"][1:], wide]})
        code, out, outputs = self.run_step("check")
        self.assertEqual(code, 0, out)
        self.assertEqual(outputs, {"verdict": "abnormal"})
        self.assertIn(f"`{wide}`", self.summary())
        self.assertIn("范围极大", self.summary())

    def test_check_blocks_a_critical_host_lost_even_when_no_rule_count_changes(self):
        self.publish_rules({"ai/ai": ["DOMAIN,api.openai.com"]})
        (self.repo / "dist").mkdir()
        self.with_rules(self.repo / "dist", {"ai/ai": ["DOMAIN,other.example"]})
        code, out, outputs = self.run_step("check")
        self.assertEqual(code, 0, out)
        self.assertEqual(outputs, {"verdict": "abnormal"})
        self.assertIn("关键域名回归 1 项", self.summary())
        self.assertIn("api.openai.com", self.summary())

    def test_check_passes_a_build_like_the_published_one(self):
        self.publish_release(BASE)
        self.build_dist({**BASE, "upstream/a/big": 990})
        code, out, outputs = self.run_step("check")
        self.assertEqual(code, 0, out)
        self.assertEqual(outputs, {"verdict": "pass"})
        self.assertIn("**放行。**", self.summary())
        self.assertIn("| 1040 → 1030 |", self.summary())
        self.assertIn("没有逐条比较", self.summary())      # this release has no standard files: counts only
        self.assertEqual(self.summary(), (self.work / "sync/report.md").read_text(encoding="utf-8"))

    def test_check_asks_for_a_review_without_failing_the_step(self):
        self.publish_release(BASE)
        self.build_dist({**BASE, "ai/ai": 500})
        code, out, outputs = self.run_step("check")
        self.assertEqual(code, 0, out)
        self.assertEqual(outputs, {"verdict": "abnormal"})
        self.assertIn("**需要过目，不自动发布。**", self.summary())

    def test_check_fails_the_step_when_there_is_no_release_branch_to_compare_with(self):
        # The branch was deleted, or the repository is new: either way nothing goes out unseen.
        self.build_dist(BASE)
        code, _out, outputs = self.run_step("check")
        self.assertNotIn(code, (0, 3))
        self.assertEqual(outputs, {})                        # no verdict: nothing is pushed, nobody is asked
        self.assertIn("`release`", self.summary())
        self.assertIn("没有", self.summary())
        self.assertIn("build", self.summary())               # what to do about it
        self.assertFalse((self.work / "sync/report.md").exists())

    def test_the_workflow_never_asks_for_a_first_publish(self):
        self.assertNotIn("--first-publish", TEXT)

    def test_check_fails_the_step_when_the_comparison_cannot_be_made(self):
        self.publish_release(BASE)
        code, _out, outputs = self.run_step("check")  # nothing was built
        self.assertNotIn(code, (0, 3))
        self.assertEqual(outputs, {})

    def test_check_fails_the_step_when_the_published_build_has_no_catalog(self):
        self.publish_release(BASE, files=("manifest.json",))
        self.build_dist(BASE)
        code, _out, outputs = self.run_step("check")
        self.assertNotEqual(code, 0)
        self.assertEqual(outputs, {})

    def test_check_fails_the_step_when_the_remote_cannot_be_asked(self):
        self.build_dist(BASE)
        git("remote", "set-url", "origin", f"file://{self.tmp}/not-there.git", cwd=self.repo)
        code, _out, outputs = self.run_step("check")
        self.assertNotEqual(code, 0)   # not "nothing is published yet"
        self.assertEqual(outputs, {})

    # push

    def test_push_fast_forwards_main_and_starts_the_build(self):
        commit = self.commit()
        code, out, outputs = self.run_step("push", GH_TOKEN=TOKEN, GH_REPO="o/r", BASE=self.base, COMMIT=commit)
        self.assertEqual(code, 0, out)
        self.assertEqual(outputs, {"pushed": "true"})
        self.assertEqual(self.remote_ref("main"), commit)
        self.assertEqual(self.gh_calls(), [])              # the build is started by the step that follows
        self.assertIn(commit[:12], self.summary())
        self.assertNotIn(TOKEN, out + self.summary())

    def fake_git(self, text):
        """git as the step sees it; the real one is still there as $REAL_GIT."""
        path = pathlib.Path(self.env["PATH"].split(os.pathsep)[0]) / "git"
        path.write_text("#!/bin/sh\n" + text)
        path.chmod(stat.S_IRWXU)
        return {"REAL_GIT": shutil.which("git")}

    def test_a_push_that_arrived_although_the_client_was_told_it_failed_counts_as_pushed(self):
        commit = self.commit()
        # The server takes the push; the connection breaks before the client hears of it.
        lost = self.fake_git('for word in "$@"; do\n'
                             '  if [ "$word" = push ]; then\n'
                             '    "$REAL_GIT" "$@" || exit 97\n'
                             '    echo "error: RPC failed; HTTP 502" >&2\n    exit 1\n  fi\ndone\n'
                             'exec "$REAL_GIT" "$@"\n')
        code, out, outputs = self.run_step("push", GH_TOKEN=TOKEN, GH_REPO="o/r", BASE=self.base, COMMIT=commit,
                                           **lost)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_ref("main"), commit)
        self.assertEqual(outputs, {"pushed": "true"})     # so the review is closed and the build is started
        self.assertIn("RPC failed", out)
        self.assertIn(commit[:12], self.summary())
        self.assertNotIn("放弃", self.summary())
        self.assertNotIn(TOKEN, out + self.summary())

    def test_push_fails_when_nobody_can_say_where_main_is_afterwards(self):
        commit = self.commit()
        gone = self.fake_git('for word in "$@"; do\n'
                             '  [ "$word" != push ] || { echo "fatal: unable to access" >&2; exit 128; }\n'
                             'done\n'
                             'count=$(cat "$RUNNER_TEMP/asked" 2>/dev/null || echo 0)\n'
                             'echo $((count + 1)) > "$RUNNER_TEMP/asked"\n'
                             '[ "$count" -lt 1 ] || { echo "fatal: unable to access" >&2; exit 128; }\n'
                             'exec "$REAL_GIT" "$@"\n')
        code, _out, outputs = self.run_step("push", GH_TOKEN=TOKEN, GH_REPO="o/r", BASE=self.base, COMMIT=commit,
                                            **gone)
        self.assertNotEqual(code, 0)
        self.assertEqual(outputs, {})
        self.assertNotIn("放弃", self.summary())

    def test_push_gives_up_without_failing_when_main_moved(self):
        commit = self.commit()
        moved = self.main_moves()
        code, out, outputs = self.run_step("push", GH_TOKEN=TOKEN, GH_REPO="o/r", BASE=self.base, COMMIT=commit)
        self.assertEqual(code, 0, out)
        self.assertEqual(outputs, {})
        self.assertEqual(self.remote_ref("main"), moved)
        self.assertEqual(self.gh_calls(), [])
        self.assertIn("放弃", self.summary())
        self.assertIn(moved[:12], self.summary())

    def hook(self, text):
        path = self.remote / "hooks/pre-receive"
        path.write_text("#!/bin/sh\n" + text)
        path.chmod(stat.S_IRWXU)

    def test_push_gives_up_when_main_moves_at_the_last_moment(self):
        commit = self.commit()
        (self.seed / "other.txt").write_text("x\n")
        git("add", "-A", cwd=self.seed)
        git("commit", "-q", "-m", "second", cwd=self.seed)
        git("push", "-q", str(self.remote), "main:refs/heads/elsewhere", cwd=self.seed)
        moved = git("rev-parse", "HEAD", cwd=self.seed)
        # main is where it was when the script looks, and somewhere else once the push arrives
        self.hook("unset GIT_QUARANTINE_PATH GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES\n"
                  f"git update-ref refs/heads/main {moved}\nexit 1\n")
        code, out, outputs = self.run_step("push", GH_TOKEN=TOKEN, GH_REPO="o/r", BASE=self.base, COMMIT=commit)
        self.assertEqual(code, 0, out)
        self.assertEqual(outputs, {})
        self.assertEqual(self.remote_ref("main"), moved)
        self.assertEqual(self.gh_calls(), [])
        self.assertIn("放弃", self.summary())

    def test_push_fails_when_it_is_refused_although_main_did_not_move(self):
        commit = self.commit()
        self.hook("echo 'protected branch' >&2\nexit 1\n")
        code, out, outputs = self.run_step("push", GH_TOKEN=TOKEN, GH_REPO="o/r", BASE=self.base, COMMIT=commit)
        self.assertNotEqual(code, 0)
        self.assertEqual(outputs, {})
        self.assertEqual(self.remote_ref("main"), self.base)
        self.assertEqual(self.gh_calls(), [])
        self.assertIn("被拒绝", self.summary())
        self.assertNotIn(TOKEN, out + self.summary())

    # ensure

    def build_runs(self, *items):
        from tests.test_sync import runs
        self.answers = {**self.answers, "api": json.dumps(runs(*items))}

    def ensure(self, **env):
        return self.run_step("ensure", GH_TOKEN=TOKEN, GH_REPO="o/r", **{"PUSHED": "", **env})

    def started(self):
        return [call["args"] for call in self.gh_calls() if call["args"][0] == "workflow"]

    def test_ensure_asks_for_the_builds_of_the_commit_main_is_at(self):
        from tests.test_sync import run
        self.build_runs(run(head=self.base))
        code, out, _outputs = self.ensure()
        self.assertEqual(code, 0, out)
        (asked,) = self.gh_calls()
        self.assertEqual(asked["args"], [
            "api", f"repos/o/r/actions/workflows/build.yml/runs?branch=main&head_sha={self.base}&per_page=100"])
        self.assertEqual(asked["token"], TOKEN)
        self.assertEqual(self.started(), [])
        self.assertIn(self.base[:12], self.summary())
        self.assertIn("已经有成功的 build 运行", self.summary())
        self.assertNotIn(TOKEN, out + self.summary())

    def test_ensure_leaves_a_build_that_is_waiting_or_running_alone(self):
        from tests.test_sync import run
        self.build_runs(run(head=self.base, conclusion="failure"), run(head=self.base, status="queued"))
        code, out, _outputs = self.ensure()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.started(), [])
        self.assertIn("正在排队或运行", self.summary())

    def test_ensure_starts_the_build_a_failed_one_left_undone_although_upstream_did_not_move(self):
        from tests.test_sync import run
        # Yesterday: pushed to main, the build failed. Today: no news upstream.
        self.build_runs(run(head=self.base, conclusion="failure"), run(head=self.base, conclusion="cancelled"),
                        run(head="f" * 40), run(head=self.base, event="pull_request"))
        code, out, _outputs = self.ensure()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.started(), [["workflow", "run", "build.yml", "--ref", "main"]])
        self.assertIn(self.base[:12], self.summary())
        self.assertIn("2 次 build 运行都没有成功", self.summary())
        self.assertIn("启动", self.summary())

    def test_ensure_starts_the_build_that_was_never_started(self):
        self.build_runs()
        code, out, _outputs = self.ensure()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.started(), [["workflow", "run", "build.yml", "--ref", "main"]])
        self.assertIn("没有找到它的 build 运行", self.summary())

    def test_ensure_starts_the_build_for_the_commit_this_run_pushed(self):
        commit = self.commit()
        code, out, outputs = self.run_step("push", GH_TOKEN=TOKEN, GH_REPO="o/r", BASE=self.base, COMMIT=commit)
        self.assertEqual((code, outputs), (0, {"pushed": "true"}), out)
        self.build_runs()
        code, out, _outputs = self.ensure(PUSHED="true")
        self.assertEqual(code, 0, out)
        asked, started = self.gh_calls()
        self.assertIn(f"head_sha={commit}&", asked["args"][1])
        self.assertEqual(started["args"], ["workflow", "run", "build.yml", "--ref", "main"])
        self.assertIn(commit[:12], self.summary())
        self.assertIn("刚推到 main", self.summary())

    def test_ensure_tries_twice_and_fails_when_the_build_cannot_be_started(self):
        self.build_runs()
        self.answers["workflow run"] = {"exit": 1, "stderr": "HTTP 500\n"}
        code, _out, _outputs = self.ensure()
        self.assertNotEqual(code, 0)
        self.assertEqual(len(self.started()), 2)  # tried again once
        self.assertIn("build", self.summary())
        self.assertIn("手动", self.summary())

    def test_ensure_fails_and_starts_nothing_when_the_runs_cannot_be_listed(self):
        for answer in ({"exit": 1, "stderr": "HTTP 502\n"}, "<html>oops</html>", json.dumps({"message": "Not Found"})):
            with self.subTest(answer=answer):
                self.answers = {"api": answer}
                code, _out, _outputs = self.ensure()
                self.assertNotEqual(code, 0)
                self.assertEqual(self.started(), [])
                self.assertEqual(self.summary(), "")

    def test_ensure_fails_when_it_cannot_tell_where_main_is(self):
        self.build_runs()
        elsewhere = self.tmp / "gitconfig-elsewhere"
        git("config", "--file", str(elsewhere), f"url.file://{self.tmp}/not-there.git.insteadOf", REMOTE_URL,
            cwd=self.tmp)
        code, _out, _outputs = self.ensure(GIT_CONFIG_GLOBAL=str(elsewhere))
        self.assertNotEqual(code, 0)
        self.assertEqual(self.gh_calls(), [])

    # close

    def test_close_closes_the_pull_request_and_the_issue_that_asked_for_a_review(self):
        self.answers = {"pr list": json.dumps([pull(12)]), "issue list": json.dumps([issue(31), issue(30)])}
        code, out, _outputs = self.run_step("close", GH_TOKEN=TOKEN, GH_REPO="o/r", COMMIT="c" * 40)
        self.assertEqual(code, 0, out)
        calls = [call["args"] for call in self.gh_calls()]
        self.assertEqual(calls[0], ["pr", "list", "--head", "sync/pending", "--base", "main", "--state", "open",
                                    "--json", "number,author,isCrossRepository"])
        self.assertEqual(calls[1][:3], ["pr", "close", "12"])
        self.assertEqual(calls[2][:4], ["issue", "list", "--state", "open"])
        self.assertEqual(calls[2][-2:], ["--json", "number,title,author"])
        self.assertEqual([call[:3] for call in calls[3:]], [["issue", "close", "31"], ["issue", "close", "30"]])
        for call in (calls[1], calls[3], calls[4]):
            self.assertEqual(call[3], "--comment")
            self.assertIn("c" * 12, call[4])
            self.assertIn("自动", call[4])

    def test_close_leaves_alone_what_the_bot_did_not_open(self):
        # A person's issue with the very same title, a person's pull request from the pending branch,
        # and a pull request from a fork whose branch has that name.
        self.answers = {"pr list": json.dumps([pull(13, BY_PERSON), pull(14, BY_PERSON, fork=True), pull(12)]),
                        "issue list": json.dumps([issue(7, BY_PERSON), issue(30),
                                                  issue(8, title="Something else")])}
        code, out, _outputs = self.run_step("close", GH_TOKEN=TOKEN, GH_REPO="o/r", COMMIT="c" * 40)
        self.assertEqual(code, 0, out)
        closed = [call["args"][:3] for call in self.gh_calls() if call["args"][1] == "close"]
        self.assertEqual(closed, [["pr", "close", "12"], ["issue", "close", "30"]])

    def test_close_does_nothing_when_nothing_is_open(self):
        code, out, _outputs = self.run_step("close", GH_TOKEN=TOKEN, GH_REPO="o/r", COMMIT="c" * 40)
        self.assertEqual(code, 0, out)
        self.assertEqual([call["args"][:2] for call in self.gh_calls()], [["pr", "list"], ["issue", "list"]])

    # review

    def review(self, commit, **env):
        (self.work / "sync/lock.json").write_text(json.dumps(lock(a=C1)))
        (self.work / "sync/test.log").write_text("FAIL: test_known_content\nFAILED (failures=1)\n")
        outcomes = {"DRAFT": "success", "TEST": "failure", "BUILD": "skipped", "VERIFY": "skipped"}
        return self.run_step("review", GH_TOKEN=TOKEN, GH_REPO="o/r", COMMIT=commit, **{**outcomes, **env})

    def test_review_puts_the_commit_on_the_pending_branch_and_opens_a_pull_request(self):
        commit = self.commit()
        self.answers = {"pr create": "https://github.com/o/r/pull/5\n"}
        code, out, _outputs = self.review(commit)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_ref("sync/pending"), commit)
        self.assertEqual(self.remote_ref("main"), self.base)
        listed, created = self.gh_calls()
        self.assertEqual(listed["args"][:8], ["pr", "list", "--head", "sync/pending", "--base", "main",
                                              "--state", "open"])
        self.assertEqual(created["args"][:8], ["pr", "create", "--base", "main", "--head", "sync/pending",
                                               "--title", ENV["TITLE"]])
        self.assertIn("“测试”这一步失败了", created["body"])
        self.assertIn("FAILED (failures=1)", created["body"])
        self.assertIn(f"`{C1[:12]}` → `{C2[:12]}`", created["body"])
        self.assertIn("https://github.com/o/r/actions/runs/7", created["body"])
        self.assertNotIn("compare/main", created["body"])
        self.assertEqual(self.summary().strip(), "这次同步没有自动发布，等人过目：https://github.com/o/r/pull/5")
        self.assertNotIn(TOKEN, out + created["body"])

    def test_review_carries_the_report_when_the_comparison_found_something(self):
        commit = self.commit()
        (self.work / "sync/report.md").write_text("## 上游同步检查\n\n**需要过目，不自动发布。**\n", encoding="utf-8")
        code, out, _outputs = self.review(commit, TEST="success", BUILD="success", VERIFY="success")
        self.assertEqual(code, 0, out)
        body = self.gh_calls()[1]["body"]
        self.assertIn("## 上游同步检查", body)
        self.assertIn("和线上的版本比较", body)
        self.assertIn("合并这个 PR", body)

    def test_review_overwrites_what_an_earlier_sync_left_on_the_pending_branch(self):
        stale = self.main_moves()
        git("push", "-q", str(self.remote), f"{stale}:refs/heads/sync/pending", cwd=self.seed)
        git("push", "-q", "--force", str(self.remote), f"{self.base}:refs/heads/main", cwd=self.seed)
        commit = self.commit()
        code, out, _outputs = self.review(commit)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_ref("sync/pending"), commit)

    def test_review_updates_the_pull_request_that_is_already_open(self):
        commit = self.commit()
        self.answers = {"pr list": json.dumps([pull(12)])}
        code, out, _outputs = self.review(commit)
        self.assertEqual(code, 0, out)
        _listed, patched = self.gh_calls()
        self.assertEqual(patched["args"][:5], ["api", "--silent", "--method", "PATCH", "repos/o/r/pulls/12"])
        self.assertIn("“测试”这一步失败了", patched["body"])
        self.assertIn("https://github.com/o/r/pull/12", self.summary())

    def test_review_opens_an_issue_when_no_pull_request_may_be_opened(self):
        commit = self.commit()
        self.answers = {"pr create": {"exit": 1, "stderr": "GitHub Actions is not permitted to create or "
                                                            "approve pull requests (createPullRequest)\n"},
                        "issue create": "https://github.com/o/r/issues/9\n"}
        code, out, _outputs = self.review(commit)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_ref("sync/pending"), commit)
        _listed, _refused, issues, created = self.gh_calls()
        self.assertEqual(issues["args"][:4], ["issue", "list", "--state", "open"])
        self.assertEqual(issues["args"][-2:], ["--json", "number,title,author"])
        self.assertEqual(created["args"][:4], ["issue", "create", "--title", ENV["TITLE"]])
        self.assertIn("](https://github.com/o/r/compare/main...sync/pending?expand=1)", created["body"])
        self.assertIn("开的是 issue", created["body"])
        self.assertIn("https://github.com/o/r/issues/9", self.summary())

    def test_review_comments_on_the_issue_that_is_already_open(self):
        commit = self.commit()
        self.answers = {"pr create": {"exit": 1, "stderr": "not permitted\n"},
                        "issue list": json.dumps([issue(7, BY_PERSON), issue(9)])}
        code, out, _outputs = self.review(commit)
        self.assertEqual(code, 0, out)
        *_, commented = self.gh_calls()
        self.assertEqual(commented["args"][:3], ["issue", "comment", "9"])
        self.assertIn("compare/main...sync/pending", commented["body"])
        self.assertEqual([call["args"][:2] for call in self.gh_calls()],
                         [["pr", "list"], ["pr", "create"], ["issue", "list"], ["issue", "comment"]])
        self.assertIn("https://github.com/o/r/issues/9", self.summary())

    def test_review_does_not_write_into_a_pull_request_or_an_issue_of_somebody_else(self):
        commit = self.commit()
        # Somebody opened a pull request from a fork branch named like the pending one, and an issue
        # with the title of ours. Neither is where the review is asked for.
        self.answers = {"pr list": json.dumps([pull(66, BY_PERSON, fork=True), pull(67, BY_PERSON)]),
                        "pr create": {"exit": 1, "stderr": "not permitted\n"},
                        "issue list": json.dumps([issue(7, BY_PERSON)]),
                        "issue create": "https://github.com/o/r/issues/9\n"}
        code, out, _outputs = self.review(commit)
        self.assertEqual(code, 0, out)
        self.assertEqual([call["args"][:2] for call in self.gh_calls()],
                         [["pr", "list"], ["pr", "create"], ["issue", "list"], ["issue", "create"]])
        self.assertIn("https://github.com/o/r/issues/9", self.summary())

    def test_the_title_is_the_one_the_tests_of_the_comparison_use(self):
        self.assertEqual(ENV["TITLE"], TITLE)

    def test_review_fails_when_nobody_could_be_told(self):
        commit = self.commit()
        self.answers = {"pr create": {"exit": 1, "stderr": "no\n"}, "issue create": {"exit": 1, "stderr": "no\n"}}
        code, _out, _outputs = self.review(commit)
        self.assertNotEqual(code, 0)

    def test_a_sync_that_needs_a_review_ends_as_a_failed_run(self):
        code, _out, _outputs = self.run_step("fail")
        self.assertEqual(code, 1)


@unittest.skipUnless(shutil.which("bash"), "the scripts of the workflow are bash")
class BashTest(unittest.TestCase):
    def test_every_script_is_valid_bash(self):
        for step_id, (_head, script) in STEPS.items():
            with self.subTest(step=step_id):
                checked = subprocess.run(["bash", "-n"], input=script, capture_output=True, text=True)
                self.assertEqual((checked.returncode, checked.stderr), (0, ""))


class ReadmeTest(unittest.TestCase):
    """What the README promises about the daily sync is what the workflow and the comparison do."""

    def test_the_time_the_limits_and_the_names_are_the_real_ones(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme[readme.index("\n## 每日同步\n"):readme.index("\n## 本地怎么跑\n")]
        (minute, hour), = re.findall(r'- cron: "(\d+) (\d+) \* \* \*"', TEXT)
        self.assertIn(f"每天 UTC {hour}:{minute}（北京时间 {(int(hour) + 8) % 24}:{minute}）", section)
        limits = Limits()
        self.assertEqual(section.count(f"被删掉的超过线上条数的 {limits.max_drop:g}%"), 2)    # a source, and a bundle
        self.assertEqual(section.count(f"新增的超过线上条数的 {limits.max_growth:g}%"), 2)
        self.assertIn(f"条数比线上少了 {limits.max_drop:g}% 以上，或者多了 {limits.max_growth:g}% 以上", section)
        self.assertIn(f"增删不到 {limits.min_change} 条的不算", section)
        self.assertIn(f"增删最多的 {SHOWN_CHANGES} 份规则集", section)
        for wide in (f"IPv4 前缀短于 /{WIDE_IPV4} 的网段", f"IPv6 前缀短于 /{WIDE_IPV6} 的网段",
                     f"不到 {WIDE_KEYWORD} 个字符的关键字", "只有一段的域名后缀", "线上同名规则集里已经有的不算",
                     "能命中多个互不相干域名的关键字、通配符或正则"):
            self.assertIn(wide, section)
        self.assertIn(f"`{PENDING_BRANCH}`", section)
        self.assertIn(f"“{ENV['TITLE']}”", section)
        self.assertIn("gh workflow run sync.yml", section)
        self.assertIn("没有一次成功的 `build` 运行，也没有正在排队或运行的", section)   # what the ensure step acts on
        self.assertIn("某个上游取不到时", section)                                       # the others still go on
        self.assertIn("其余的照常同步", section)
        self.assertIn("新仓库第一次要先让 `build` 发布一次", section)                     # a baseline is required
        self.assertIn("gh workflow run build.yml --ref main", section)
        local = readme[readme.index("\n## 本地怎么跑\n"):]
        self.assertIn("只更新、评论和关闭它自己开的 PR 和 issue", section)
        for command in ("sync-message", "sync-note", "sync-pushed", "sync-published", "sync-own"):
            self.assertIn(f"`{command}`", local)
        self.assertIn("python3 -m rr sync-check --baseline DIR", local)
        self.assertIn("git archive FETCH_HEAD catalog.json manifest.json standard", local)
        self.assertIn(f"`--max-drop {limits.max_drop:g}`、`--max-growth {limits.max_growth:g}`", local)
        self.assertIn(f"`--min-change {limits.min_change}`", local)
        self.assertIn(f"退出码 {PASS} 是放行，{ABNORMAL} 是有异常", local)
        self.assertIn("`--first-publish`", local)
