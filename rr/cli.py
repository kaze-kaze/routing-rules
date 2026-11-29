"""Command line: python3 -m rr <command>. Run it from the repository root."""

from __future__ import annotations

import argparse
import functools
import os
import sys
import urllib.request
from collections.abc import Sequence
from pathlib import Path

from rr.build import build
from rr.draft import draft, load_graphs, write_draft
from rr.fetch import FetchError, update_source
from rr.model import ParseError
from rr.publish import PublishError, publish
from rr.rawlayer import BuildError, build_raw_layer
from rr.recipes import load_recipes
from rr.sources import dump_lock, load_lock, load_sources
from rr.sync import ABNORMAL, PASS, Limits, SyncError, compare, load_snapshot, render_report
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
    print(f"built {len(catalog['rulesets'])} rulesets ({len(catalog['empty'])} empty) -> {args.out}")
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
    root = Path.cwd()
    sources = load_sources(root / "sources.toml")
    raw = build_raw_layer(sources, root / "upstream")
    # An alias may name a service this very run is about to create.
    recipes = load_recipes(root / "rules", check_aliases=False)
    result = draft(recipes, raw, load_graphs(sources, root / "upstream"))
    for action in result.actions:
        print(action)
    print(f"draft: {len(result.actions)} change(s)")
    if args.check:
        return 1 if result.actions else 0
    write_draft(root / "rules", result)
    return 0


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


def _cmd_sync_check(args: argparse.Namespace) -> int:
    out = Path(args.out)
    current = load_snapshot(out)
    if current is None:
        raise SyncError(f"{out} has no catalog.json and manifest.json; run `python3 -m rr build` first")
    baseline = load_snapshot(Path(args.baseline))  # None: nothing is published yet
    pending = load_recipes(Path.cwd() / "rules").pending
    result = compare(baseline, current, pending=pending, limits=Limits(
        max_drop=args.max_drop, max_growth=args.max_growth, min_change=args.min_change))
    report = render_report(result)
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
                           help="write nothing; exit with 1 when there is something to place")
    draft_cmd.set_defaults(run=_cmd_draft)

    verify_cmd = commands.add_parser("verify", help="check the products with the official sing-box and xray")
    verify_cmd.add_argument("--out", default="dist", metavar="DIR", help="directory to check (default: dist)")
    verify_cmd.set_defaults(run=_cmd_verify)

    publish_cmd = commands.add_parser("publish", help="push the products to the release and release-bin branches")
    publish_cmd.add_argument("--remote", required=True, metavar="URL", help="repository to push to")
    publish_cmd.add_argument("--main-commit", required=True, metavar="SHA", help="commit the products were built from")
    publish_cmd.add_argument("--out", default="dist", metavar="DIR", help="directory to publish (default: dist)")
    publish_cmd.set_defaults(run=_cmd_publish)

    defaults = Limits()
    check = commands.add_parser(
        "sync-check", help="compare a build with the published one: may it be published unseen?",
        description="Exit code 0: nothing a person has to look at. 3: a person has to look, the report says at "
                    "what. Anything else: the comparison could not be made.")
    check.add_argument("--baseline", required=True, metavar="DIR",
                       help="directory with catalog.json and manifest.json of the published build; "
                            "when neither is there, nothing is published yet and the build passes")
    check.add_argument("--out", default="dist", metavar="DIR", help="the build to check (default: dist)")
    check.add_argument("--report", metavar="FILE", help="write the report here as Markdown instead of printing it")
    check.add_argument("--max-drop", type=_percent, default=defaults.max_drop, metavar="PERCENT",
                       help="a source or a bundle may lose this share of its rules (default: %(default)g)")
    check.add_argument("--max-growth", type=_percent, default=defaults.max_growth, metavar="PERCENT",
                       help="a source or a bundle may grow by this share (default: %(default)g)")
    check.add_argument("--min-change", type=_count, default=defaults.min_change, metavar="RULES",
                       help="a change of fewer rules than this never counts (default: %(default)s)")
    check.set_defaults(run=_cmd_sync_check)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (ValueError, ParseError, BuildError, ToolError, PublishError, SyncError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
