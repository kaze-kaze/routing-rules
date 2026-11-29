"""Command line: python3 -m rr <command>. Run it from the repository root."""

from __future__ import annotations

import argparse
import os
import sys
import urllib.request
from collections.abc import Sequence
from pathlib import Path

from rr.fetch import FetchError, update_source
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
    status = 0
    try:
        for source in sources:
            try:
                changed = update_source(source, root, lock, opener=urllib.request.urlopen, token=token)
            except FetchError as exc:
                print(f"error: {source.id}: {exc}", file=sys.stderr)
                status = 1
                break
            if changed:
                print(f"{source.id}: updated to {lock[source.id]['commit'][:12]}")
            else:
                print(f"{source.id}: up to date")
    finally:
        # Sources updated before a failure keep their new snapshot, so their lock entries must be kept too.
        lock_path.write_text(dump_lock(lock), encoding="utf-8")
    return status


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m rr", description="Build the routing rule library.")
    commands = parser.add_subparsers(dest="command", required=True)

    fetch = commands.add_parser("fetch", help="update upstream snapshots to the head of their branches")
    fetch.add_argument("--only", nargs="+", metavar="ID", help="only these sources")
    fetch.set_defaults(run=_cmd_fetch)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except ValueError as exc:  # invalid sources.toml / lock file
        print(f"error: {exc}", file=sys.stderr)
        return 1
