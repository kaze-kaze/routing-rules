"""Command line: python3 -m rr <command>. Run it from the repository root."""

from __future__ import annotations

import argparse
import os
import sys
import urllib.request
from collections.abc import Sequence
from pathlib import Path

from rr.build import build
from rr.fetch import FetchError, update_source
from rr.model import ParseError
from rr.rawlayer import BuildError
from rr.sources import dump_lock, load_lock, load_sources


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
    catalog = build(Path.cwd(), Path(args.out), main_commit=args.main_commit)
    print(f"built {len(catalog['rulesets'])} rulesets ({len(catalog['empty'])} empty) -> {args.out}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m rr", description="Build the routing rule library.")
    commands = parser.add_subparsers(dest="command", required=True)

    fetch = commands.add_parser("fetch", help="update upstream snapshots to the head of their branches")
    fetch.add_argument("--only", nargs="+", metavar="ID", help="only these sources")
    fetch.set_defaults(run=_cmd_fetch)

    build_cmd = commands.add_parser("build", help="build every product from the snapshots (offline)")
    build_cmd.add_argument("--out", default="dist", metavar="DIR", help="output directory (default: dist)")
    build_cmd.add_argument("--main-commit", metavar="SHA", help="commit of this repository, for manifest.json")
    build_cmd.set_defaults(run=_cmd_build)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (ValueError, ParseError, BuildError) as exc:  # bad configuration, bad upstream line, bad build
        print(f"error: {exc}", file=sys.stderr)
        return 1
