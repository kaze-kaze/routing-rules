"""Command line: python3 -m rr <command>. Run it from the repository root."""

from __future__ import annotations

import argparse
import functools
import json
import os
import sys
import urllib.request
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from rr.build import build
from rr.custom import load_custom
from rr.draft import draft, load_graphs, upstream_folders, write_draft
from rr.fetch import FetchError, update_source
from rr.layers import build_layers
from rr.model import ParseError
from rr.publish import PublishError, package_state, publish
from rr.rawlayer import BuildError, build_raw_layer
from rr.recipes import load_recipes
from rr.review import review
from rr.routing import DEFAULT_PROFILE, check_profile, compare_routes
from rr.sources import dump_lock, load_lock, load_sources
from rr.sync import (ABNORMAL, OUTCOMES, PASS, STAGES, Limits, SyncError, commit_message, compare, load_snapshot,
                     lock_changes, own_requests, publish_state, push_outcome, render_report, review_note,
                     rule_reader)
from rr.tools import ToolError, compile_srs, ensure_tools
from rr.verify import verify


def _cmd_fetch(args: argparse.Namespace) -> int:
    root = Path.cwd()
    sources = load_sources(root / "sources.toml")
    if args.only:
        unknown = sorted(set(args.only) - {source.id for source in sources})
        if unknown:
            print(f"error: unknown source id: {', '.join(unknown)}", file=sys.stderr)
            return 2
        sources = tuple(source for source in sources if source.id in args.only)
    lock_path = root / "sources.lock.json"
    lock = load_lock(lock_path)
    token = os.environ.get("GITHUB_TOKEN") or None
    failures = []
    try:
        for source in sources:
            try:
                changed = update_source(source, root, lock, opener=urllib.request.urlopen, token=token)
            except FetchError as exc:
                # One upstream in trouble must not hold back the others: it stays on
                # its old snapshot and lock entry, and the rest are still processed.
                failures.append((source.id, str(exc)))
                continue
            if changed:
                print(f"{source.id}: updated to {lock[source.id]['commit'][:12]}")
            else:
                print(f"{source.id}: up to date")
    finally:
        # Every source that was updated has a new snapshot on disk, so its lock entry must be written.
        lock_path.write_text(dump_lock(lock), encoding="utf-8")
    for source_id, reason in failures:
        print(f"error: {source_id}: {reason}", file=sys.stderr)
    return 1 if failures else 0


def _cmd_build(args: argparse.Namespace) -> int:
    root = Path.cwd()
    extra = {}
    if args.with_binaries:
        tools = ensure_tools(root)
        # One .srs after another; the official compiler is fast enough that parallelism is not worth it.
        extra = {"compile_srs": functools.partial(compile_srs, tools.sing_box),
                 "tool_versions": tools.versions}
    catalog = build(root, Path(args.out), main_commit=args.main_commit, **extra)
    former = sum(1 for entry in catalog["rulesets"] if entry.get("alias_of"))
    copies = f", {former} former addresses" if former else ""
    print(f"built {len(catalog['rulesets']) - former} rulesets ({len(catalog['empty'])} empty{copies}) -> {args.out}")
    leaks = catalog["report"]["leaks"]
    if leaks:
        # An exclusion list only governs its own rule set: say so where nobody can miss it.
        print(f"note: {len(leaks)} exclusion line(s) did not carry over to a bundle, which still matches them; "
              f"see {args.out}/overview.md")
    unverified = {item["ruleset"] for item in catalog["report"]["unverified"]}
    if unverified:
        print(f"note: {len(unverified)} rule set(s) have exclusions that could not be checked against some of "
              f"the rules left in them; see {args.out}/overview.md")
    return 0


def _cmd_draft(args: argparse.Namespace) -> int:
    if args.routes and not args.review:
        raise ValueError("draft --routes requires --review FILE")
    root = Path.cwd()
    sources = load_sources(root / "sources.toml")
    raw = build_raw_layer(sources, root / "upstream")
    # An alias may name a service this very run is about to create.
    recipes = load_recipes(root / "rules", check_aliases=False)
    graphs = load_graphs(sources, root / "upstream")
    today = datetime.now(UTC).date()
    result = draft(recipes, raw, graphs, today=today)
    for action in result.actions:
        print(action)
    print(f"draft: {len(result.actions)} change(s)")
    if not args.check:
        write_draft(root / "rules", result)
    code = 1 if args.check and result.actions else 0
    if args.review:
        if not args.check and result.actions:
            recipes = load_recipes(root / "rules")
        lines = review(recipes, upstream_folders(recipes, graphs), today=today, empty=frozenset(raw.empty))
        if args.routes and not code:
            # An unchanged snapshot needs only the in-memory layers. Do not
            # write a complete build or download binaries for the daily check.
            licenses = {source.id: source.license for source in sources}
            layers = build_layers(raw, recipes, load_custom(root / "custom"), licenses)
            sets = {rs.name: rs for rs in raw.rulesets}
            sets.update((item.ruleset.name, item.ruleset) for item in layers.built)

            def read(name: str) -> frozenset[str]:
                return frozenset(str(rule) for rule in sets[name].rules)

            routes = compare_routes(Path(args.routes), None, read, after_names=sets.keys())
            lines.extend(["", *routes.lines])
            if routes.problems:
                code = ABNORMAL
        report = Path(args.review)
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return code


def _cmd_verify(args: argparse.Namespace) -> int:
    root = Path.cwd()
    problems = verify(Path(args.out), ensure_tools(root), work_dir=root / ".cache" / "verify")
    for problem in problems:
        print(problem)
    if problems:
        return 1
    print("verify: OK")
    return 0


def _cmd_publish(args: argparse.Namespace) -> int:
    # The remote may carry an access token: it is never printed.
    published = publish(Path(args.out), args.remote, main_commit=args.main_commit)
    print("published" if published else "unchanged")
    return 0


def _cmd_package_state(args: argparse.Namespace) -> int:
    try:
        release = json.loads(Path(args.release).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PublishError(f"{args.release}: cannot be read: {exc}") from None
    print(package_state(release, args.asset))
    return 0


def _cmd_check_profile(args: argparse.Namespace) -> int:
    check_profile(Path(args.reference))
    print("profile: ordered rules and Netflix domains match")
    return 0


def _cmd_sync_check(args: argparse.Namespace) -> int:
    out = Path(args.out)
    current = load_snapshot(out)
    if current is None:
        raise SyncError(f"{out} has no catalog.json and manifest.json; run `python3 -m rr build` first")
    baseline = load_snapshot(Path(args.baseline))
    if baseline is None and not args.first_publish:
        # A release branch that was deleted must not pass for a repository that never published:
        # the build would go out with nothing to compare it with.
        raise SyncError(f"{args.baseline} has no catalog.json and manifest.json: there is no baseline to compare "
                        "with. If nothing was ever published, publish once with the build workflow, or pass "
                        "--first-publish")
    # The rules themselves are compared when the baseline came with its standard files.
    baseline_rules = rule_reader(Path(args.baseline), baseline) if baseline is not None else None
    current_rules = rule_reader(out, current)
    if baseline_rules is not None and current_rules is None:
        raise SyncError(f"{out} has no standard files to compare with those of the baseline; "
                        "run `python3 -m rr build` first")
    recipes = load_recipes(Path.cwd() / "rules")
    result = compare(baseline, current, pending=recipes.pending, baseline_rules=baseline_rules, current_rules=current_rules,
                     limits=Limits(max_drop=args.max_drop, max_growth=args.max_growth, min_change=args.min_change))
    extra = review(recipes, current.upstream_folders or {}, today=datetime.now(UTC).date(), empty=current.empty,
                   previous=baseline.upstream_folders if baseline else None,
                   known=frozenset(baseline.totals) | baseline.empty if baseline else None)
    profile = Path(args.routes) if args.routes else DEFAULT_PROFILE
    if args.routes or profile.is_file():
        if current_rules is None:
            raise SyncError(f"{out}: checking domain routes requires the current standard files")
        routes = compare_routes(profile, baseline_rules, current_rules,
                                before_names=baseline.totals if baseline else None, after_names=current.totals)
        extra.extend(["", *routes.lines])
        result = replace(result, problems=(*result.problems, *routes.problems))
    report = render_report(result, extra=extra)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(report, encoding="utf-8")
    else:
        print(report)
    if result.passes:
        print("sync-check: pass")
        return PASS
    print(f"sync-check: {len(result.problems)} problem(s)")
    for problem in result.problems:
        print(f"  {problem}")
    return ABNORMAL


def _cmd_sync_message(args: argparse.Namespace) -> int:
    after = load_lock(Path.cwd() / "sources.lock.json")
    print(commit_message(load_lock(Path(args.before)), after), end="")
    return 0


def _cmd_sync_note(args: argparse.Namespace) -> int:
    logs = {}
    for name, _label in STAGES:
        path = Path(args.logs) / f"{name}.log" if args.logs else None
        if path is not None and path.is_file():
            # Whatever a failing tool printed: bytes that are not text must not stop the note.
            logs[name] = path.read_text(encoding="utf-8", errors="replace")
    report = Path(args.report) if args.report else None
    updates = ()
    if args.before:
        updates = lock_changes(load_lock(Path(args.before)), load_lock(Path.cwd() / "sources.lock.json"))
    print(review_note(outcomes=dict(args.stage or ()), logs=logs, updates=updates, run_url=args.run_url,
                      pr_url=args.pr_url,
                      report=report.read_text(encoding="utf-8") if report and report.is_file() else None), end="")
    return 0


def _cmd_sync_pushed(args: argparse.Namespace) -> int:
    print(push_outcome(base=args.base, commit=args.commit, head=args.head))
    return 0


def _answer(path: str) -> object:
    """What gh answered, saved as JSON by the workflow."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SyncError(f"{path}: cannot be read: {exc}") from None


def _cmd_sync_published(args: argparse.Namespace) -> int:
    state, ended = publish_state(args.head, _answer(args.runs))
    print(state, ended)
    return 0


def _cmd_sync_own(args: argparse.Namespace) -> int:
    numbers = own_requests(_answer(args.listing), title=args.title)
    for number in numbers[:1] if args.first else numbers:
        print(number)
    return 0


def _stage(text: str) -> tuple[str, str]:
    """'build=failure' -> ('build', 'failure'). A step that did not run may come with no outcome at all."""
    name, separator, outcome = text.partition("=")
    outcome = outcome or "skipped"
    if not separator or name not in dict(STAGES) or outcome not in OUTCOMES:
        raise ValueError(text)
    return name, outcome


def _percent(text: str) -> float:
    value = float(text)
    if not 0 <= value < float("inf"):
        raise ValueError(text)
    return value


def _count(text: str) -> int:
    value = int(text)
    if value < 0:
        raise ValueError(text)
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m rr", description="Build the routing rule library.")
    commands = parser.add_subparsers(dest="command", required=True)

    fetch = commands.add_parser("fetch", help="update upstream snapshots to the head of their branches")
    fetch.add_argument("--only", nargs="+", metavar="ID", help="only these sources")
    fetch.set_defaults(run=_cmd_fetch)

    build_cmd = commands.add_parser("build", help="build every product from the snapshots (offline)")
    build_cmd.add_argument("--out", default="dist", metavar="DIR", help="output directory (default: dist)")
    build_cmd.add_argument("--main-commit", metavar="SHA", help="commit of this repository, for manifest.json")
    build_cmd.add_argument("--with-binaries", action="store_true",
                           help="also compile sing-box .srs files with the pinned official sing-box")
    build_cmd.set_defaults(run=_cmd_build)

    draft_cmd = commands.add_parser("draft", help="place upstream lists no recipe mentions yet (appends to rules/)")
    draft_cmd.add_argument("--check", action="store_true",
                           help="leave recipes alone; exit with 1 when there is something to place")
    draft_cmd.add_argument("--review", metavar="FILE", help="write the current classification review as Markdown")
    draft_cmd.add_argument("--routes", metavar="FILE", help="also check this domain profile in the review")
    draft_cmd.set_defaults(run=_cmd_draft)

    verify_cmd = commands.add_parser("verify", help="check the products with the official sing-box and xray")
    verify_cmd.add_argument("--out", default="dist", metavar="DIR", help="directory to check (default: dist)")
    verify_cmd.set_defaults(run=_cmd_verify)

    publish_cmd = commands.add_parser("publish", help="push the products to the release and release-bin branches")
    publish_cmd.add_argument("--remote", required=True, metavar="URL", help="repository to push to")
    publish_cmd.add_argument("--main-commit", required=True, metavar="SHA", help="commit the products were built from")
    publish_cmd.add_argument("--out", default="dist", metavar="DIR", help="directory to publish (default: dist)")
    publish_cmd.set_defaults(run=_cmd_publish)

    package = commands.add_parser(
        "package-state", help="print whether a GitHub release holds its package file: present or missing")
    package.add_argument("--release", required=True, metavar="FILE",
                         help="the release, as the GitHub API describes it (JSON)")
    package.add_argument("--asset", required=True, metavar="NAME", help="the file name of the package")
    package.set_defaults(run=_cmd_package_state)

    defaults = Limits()
    profile = commands.add_parser("check-profile", help="compare the domain checks with a local recommended profile")
    profile.add_argument("reference", metavar="FILE", help="local recommended profile JSON (read only)")
    profile.set_defaults(run=_cmd_check_profile)

    check = commands.add_parser(
        "sync-check", help="compare a build with the published one: may it be published unseen?",
        description="Exit code 0: nothing a person has to look at. 3: a person has to look, the report says at "
                    "what. Anything else: the comparison could not be made.")
    check.add_argument("--baseline", required=True, metavar="DIR",
                       help="directory with catalog.json and manifest.json of the published build, and with its "
                            "standard/ directory when the rules themselves are to be compared")
    check.add_argument("--first-publish", action="store_true",
                       help="let a build pass when the baseline directory has neither file, because nothing "
                            "was ever published; without this option a missing baseline is an error")
    check.add_argument("--out", default="dist", metavar="DIR", help="the build to check (default: dist)")
    check.add_argument("--report", metavar="FILE", help="write the report here as Markdown instead of printing it")
    check.add_argument("--routes", metavar="FILE",
                       help="ordered domain checks (default: checks/recommended.json when present)")
    check.add_argument("--max-drop", type=_percent, default=defaults.max_drop, metavar="PERCENT",
                       help="a source or a bundle may lose this share of its published rules "
                            "(default: %(default)g)")
    check.add_argument("--max-growth", type=_percent, default=defaults.max_growth, metavar="PERCENT",
                       help="a source or a bundle may get new rules up to this share of its published ones "
                            "(default: %(default)g)")
    check.add_argument("--min-change", type=_count, default=defaults.min_change, metavar="RULES",
                       help="fewer rules than this, gone or new, never count (default: %(default)s)")
    check.set_defaults(run=_cmd_sync_check)

    message = commands.add_parser("sync-message", help="print the message of the commit a sync makes")
    message.add_argument("--before", required=True, metavar="FILE",
                         help="sources.lock.json as it was before the fetch")
    message.set_defaults(run=_cmd_sync_message)

    note = commands.add_parser("sync-note", help="print the text that asks a person to look at a sync")
    note.add_argument("--stage", action="append", type=_stage, metavar="NAME=OUTCOME",
                      help=f"outcome of a workflow step; NAME is one of {', '.join(name for name, _ in STAGES)}")
    note.add_argument("--logs", metavar="DIR", help="directory with the output of each stage as <NAME>.log")
    note.add_argument("--report", metavar="FILE", help="the report of sync-check; it may be missing")
    note.add_argument("--before", metavar="FILE", help="sources.lock.json as it was before the fetch")
    note.add_argument("--run-url", metavar="URL", help="the workflow run")
    note.add_argument("--pr-url", metavar="URL",
                      help="where a pull request can be opened from the pending branch; "
                           "for a note that goes into an issue")
    note.set_defaults(run=_cmd_sync_note)

    pushed = commands.add_parser(
        "sync-pushed", help="print what became of the push a sync made: pushed, refused or moved")
    pushed.add_argument("--base", required=True, metavar="SHA", help="the commit of main the sync started from")
    pushed.add_argument("--commit", required=True, metavar="SHA", help="the commit the sync pushed")
    pushed.add_argument("--head", required=True, metavar="SHA", help="the commit main is at now")
    pushed.set_defaults(run=_cmd_sync_pushed)

    published = commands.add_parser(
        "sync-published", help="print whether a commit of main was published: published, underway or missing",
        description="Prints the state and the number of build runs of the commit that ended without success.")
    published.add_argument("--head", required=True, metavar="SHA", help="the commit main is at")
    published.add_argument("--runs", required=True, metavar="FILE",
                           help="the runs of the build workflow, as the GitHub API lists them (JSON)")
    published.set_defaults(run=_cmd_sync_published)

    own = commands.add_parser(
        "sync-own", help="print the numbers of the pull requests or issues the sync opened itself",
        description="Ours is what the bot of the workflow opened: an issue under the given title, a pull request "
                    "from a branch of this repository.")
    own.add_argument("--listing", required=True, metavar="FILE",
                     help="what `gh pr list --json number,author,isCrossRepository` or "
                          "`gh issue list --json number,title,author` answered")
    own.add_argument("--title", metavar="TITLE", help="for issues: the title the sync opens them under")
    own.add_argument("--first", action="store_true", help="print the first one only")
    own.set_defaults(run=_cmd_sync_own)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (ValueError, ParseError, BuildError, ToolError, PublishError, SyncError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
