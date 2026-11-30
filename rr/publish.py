"""Publish a build to two branches of a remote repository.

release      the standard files and every text format; history is kept
release-bin  the binary files; replaced as a whole on every publish, no history

Nothing is published when the products did not change. All git work happens
in a temporary directory; the working tree of this repository is not touched.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from rr.build import BINARY_SUFFIXES, COMPLETE

_GIT = ("git",
        "-c", "user.name=github-actions[bot]",
        "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "-c", "core.autocrlf=false")
_CREDENTIALS = re.compile(r"://[^/@\s]+@")


# What `python3 -m rr package-state` prints; the build workflow branches on these words.
PACKAGE_PRESENT, PACKAGE_MISSING = "present", "missing"


class PublishError(Exception):
    """git failed. The message never contains the remote address, which may carry a token."""


def package_state(release: object, asset: str) -> str:
    """Whether a GitHub release, as the API describes it, holds the package file.

    PACKAGE_PRESENT only for a file of that name that is uploaded completely
    and is not empty. A release, or a tag, can be left behind without it by a
    run that died half way; that it exists says nothing about the file.
    """
    assets = release.get("assets") if isinstance(release, dict) else None
    if not isinstance(assets, list) or not all(isinstance(item, dict) for item in assets):
        raise PublishError("what was read is not a release as the GitHub API describes one")
    for item in assets:
        size = item.get("size")
        if item.get("name") == asset and item.get("state") == "uploaded" and type(size) is int and size > 0:
            return PACKAGE_PRESENT
    return PACKAGE_MISSING


def _git_env() -> dict[str, str]:
    """The environment git runs in: nothing of the machine's own git setup may leak in.

    GIT_DIR, GIT_WORK_TREE, GIT_INDEX_FILE and friends would point the commands
    at some other repository; the user's and the system's configuration could
    sign, rewrite or hook what gets published.
    """
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return env


def _git(cwd: Path, remote: str, *args: str) -> str:
    result = subprocess.run([*_GIT, *args], cwd=cwd, capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, env=_git_env())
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


def _referenced(catalog: dict) -> list[str]:
    """Every file the catalog tells users to fetch, relative to dist."""
    files = set()
    for entry in catalog["rulesets"]:
        if "provenance" in entry:
            files.add(entry["provenance"])
        for fmt in entry["formats"].values():
            files.update(fmt[key] for key in ("path", "binary") if key in fmt)
            files.update(f"xray/{fmt[key]['file']}" for key in ("site", "ip") if key in fmt)
    return sorted(files)


def _check_dist(dist: Path, main_commit: str) -> None:
    """Refuse anything that is not a finished build, with binaries, of exactly this commit.

    Publishing replaces both branches with what is in dist, so a wrong or
    half-built directory would wipe them or leave the catalog pointing at
    files that are not there.
    """
    marker = dist / COMPLETE
    if not marker.is_file():
        raise PublishError(f"{dist} is not a complete build output (no {COMPLETE} file); "
                           "run `python3 -m rr build --with-binaries` first")
    kind = marker.read_text(encoding="utf-8").strip()
    if kind != "binaries":
        raise PublishError(f"{dist} was built without binaries ({COMPLETE} says {kind!r}); "
                           "run `python3 -m rr build --with-binaries` first")
    try:
        referenced = _referenced(json.loads((dist / "catalog.json").read_text(encoding="utf-8")))
        built_from = json.loads((dist / "manifest.json").read_text(encoding="utf-8"))["main_commit"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise PublishError(f"{dist}: catalog.json or manifest.json cannot be used: {exc!r}") from None
    missing = [rel for rel in referenced if not (dist / rel).is_file()]
    if missing:
        raise PublishError(f"{dist}: catalog.json names {len(missing)} file(s) that do not exist, "
                           f"first: {missing[0]}")
    if built_from != main_commit:
        raise PublishError(f"{dist} was built from {built_from}, not {main_commit}")


def _add_all(work: Path, remote: str, files: list[str]) -> None:
    """Stage the whole working tree and make sure the index holds exactly the given files."""
    # -f: an ignore rule (the user's default ignore file still applies) must not drop a product.
    _git(work, remote, "add", "-A", "-f")
    staged = set(filter(None, _git(work, remote, "ls-files", "-z").split("\0")))
    if staged != set(files):
        missing, extra = sorted(set(files) - staged), sorted(staged - set(files))
        raise PublishError(f"git staged something else than the build output: {len(missing)} missing, "
                           f"{len(extra)} unexpected, e.g. {(missing + extra)[0]}")


def publish(dist: Path, remote: str, *, main_commit: str) -> bool:
    """Publish dist. True: a new release commit was pushed and release-bin replaced.
    False: nothing but manifest.json changed, so nothing was pushed."""
    _check_dist(dist, main_commit)
    text, binary = _split(dist)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "release"
        _stage(work, remote, dist, text, "release")
        if _git(work, remote, "ls-remote", "--heads", remote, "refs/heads/release").strip():
            # Commit on top of the published branch without checking its files out.
            _git(work, remote, "fetch", "-q", "--depth", "1", remote, "refs/heads/release")
            _git(work, remote, "update-ref", "refs/heads/release", "FETCH_HEAD")
            _add_all(work, remote, text)
            changed = _git(work, remote, "diff", "--cached", "--name-only", "-z", "HEAD")
        else:
            _add_all(work, remote, text)
            changed = "\0".join(text)
        if set(filter(None, changed.split("\0"))) <= {"manifest.json"}:
            return False  # manifest.json alone only says which commit was built
        _git(work, remote, "commit", "-q", "-m", f"release: {main_commit}")

        bin_work = Path(tmp) / "release-bin"
        _stage(bin_work, remote, dist, binary, "release-bin")
        _add_all(bin_work, remote, binary)
        _git(bin_work, remote, "commit", "-q", "--allow-empty", "-m", f"release-bin: {main_commit}")

        # "Did anything change" is decided by the release branch alone, so the two
        # branches must never get out of step: both go out in one atomic push,
        # and either both move or neither does.
        _git(work, remote, "fetch", "-q", str(bin_work), "refs/heads/release-bin:refs/heads/release-bin")
        _git(work, remote, "push", "-q", "--atomic", remote,
             "HEAD:refs/heads/release", "+refs/heads/release-bin:refs/heads/release-bin")
    return True
