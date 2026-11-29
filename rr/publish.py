"""Publish a build to two branches of a remote repository.

release      the standard files and every text format; history is kept
release-bin  the binary files; replaced as a whole on every publish, no history

Nothing is published when the products did not change. All git work happens
in a temporary directory; the working tree of this repository is not touched.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from rr.build import MARKER

BINARY_SUFFIXES = (".srs", ".dat")

_GIT = ("git",
        "-c", "user.name=github-actions[bot]",
        "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        # Do not let the machine's own git configuration change what gets published.
        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "-c", "core.autocrlf=false")
_CREDENTIALS = re.compile(r"://[^/@\s]+@")


class PublishError(Exception):
    """git failed. The message never contains the remote address, which may carry a token."""


def _git(cwd: Path, remote: str, *args: str) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    result = subprocess.run([*_GIT, *args], cwd=cwd, capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, env=env)
    if result.returncode != 0:
        detail = _CREDENTIALS.sub("://<credentials>@", result.stderr.strip().replace(remote, "<remote>"))
        raise PublishError(f"git {args[0]} failed: {detail}")
    return result.stdout


def _split(dist: Path) -> tuple[list[str], list[str]]:
    """Paths under dist, relative, sorted: (text files, binary files). Dotfiles belong to neither."""
    text, binary = [], []
    for dirpath, _dirnames, filenames in os.walk(dist):
        for filename in filenames:
            if filename.startswith("."):
                continue
            rel = (Path(dirpath) / filename).relative_to(dist).as_posix()
            (binary if rel.endswith(BINARY_SUFFIXES) else text).append(rel)
    return sorted(text), sorted(binary)


def _stage(work: Path, remote: str, dist: Path, files: list[str], branch: str) -> None:
    """Make work a repository whose index holds exactly the given files, on an unborn branch."""
    work.mkdir()
    _git(work, remote, "init", "-q", "-b", branch)
    for rel in files:
        target = work / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dist / rel, target)


def publish(dist: Path, remote: str, *, main_commit: str) -> bool:
    """Publish dist. True: a new release commit was pushed and release-bin replaced.
    False: nothing but manifest.json changed, so nothing was pushed."""
    if not (dist / MARKER).is_file():
        # Publishing replaces both branches with what is in dist; anything else would wipe them.
        raise PublishError(f"{dist} is not a build output (no {MARKER} file); run `python3 -m rr build` first")
    text, binary = _split(dist)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "release"
        _stage(work, remote, dist, text, "release")
        if _git(work, remote, "ls-remote", "--heads", remote, "refs/heads/release").strip():
            # Commit on top of the published branch without checking its files out.
            _git(work, remote, "fetch", "-q", "--depth", "1", remote, "refs/heads/release")
            _git(work, remote, "update-ref", "refs/heads/release", "FETCH_HEAD")
            _git(work, remote, "add", "-A")
            changed = _git(work, remote, "diff", "--cached", "--name-only", "-z", "HEAD")
        else:
            _git(work, remote, "add", "-A")
            changed = _git(work, remote, "ls-files", "-z")
        if set(filter(None, changed.split("\0"))) <= {"manifest.json"}:
            return False  # manifest.json alone only says which commit was built
        _git(work, remote, "commit", "-q", "-m", f"release: {main_commit}")

        # Binaries go first. "Did anything change" is decided by the release
        # branch alone, so release must only move once the binaries are out:
        # if either push fails, the next run still sees a change and redoes both.
        bin_work = Path(tmp) / "release-bin"
        _stage(bin_work, remote, dist, binary, "release-bin")
        _git(bin_work, remote, "add", "-A")
        _git(bin_work, remote, "commit", "-q", "--allow-empty", "-m", f"release-bin: {main_commit}")
        _git(bin_work, remote, "push", "-q", "--force", remote, "HEAD:refs/heads/release-bin")

        _git(work, remote, "push", "-q", remote, "HEAD:refs/heads/release")
    return True
