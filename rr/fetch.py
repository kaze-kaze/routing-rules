"""Take a snapshot of every upstream at the head of its branch.

This is the only stage that touches the network for upstream content. A
snapshot is replaced only after the new one has been downloaded and unpacked
completely, so a failure never leaves a half-written snapshot or lock entry.

What an upstream hands out is not trusted to be of a sensible size: the
archive, what it unpacks to and the number of files taken from it each have a
limit (rr.sources.FetchLimits), and a source beyond one is refused by name.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import posixpath
import re
import shutil
import tarfile
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from rr.sources import Source, has_control_characters, match_path


class FetchError(Exception):
    """A snapshot could not be taken; nothing on disk was changed."""


# Called like urllib.request.urlopen(request, timeout=...).
Opener = Callable[..., BinaryIO]

_USER_AGENT = "routing-rules"
_TIMEOUT = 120
_CHUNK = 64 * 1024
# Beyond a limit nothing more is kept, but reading goes on up to this many times the limit, so
# that the error can say how large the thing really is. Past that it only says "more than".
MEASURED = 4
_HOW_TO_RAISE = "set limits.{key} for this source in sources.toml if that is right"
_SHA = re.compile(r"[0-9a-f]{40}")
_NETWORK_ERRORS = (OSError, http.client.HTTPException)


def spec_hash(source: Source) -> str:
    """Fingerprint of everything in sources.toml that decides which files a snapshot holds.

    It is stored in the lock file, so that changing what is taken (not only
    upstream moving on) makes the next fetch rebuild the snapshot.
    """
    spec = {"repo": source.repo, "branch": source.branch, "license_files": list(source.license_files),
            "lists": [{"root": item.root, "include": list(item.include), "exclude": list(item.exclude)}
                      for item in source.lists]}
    canonical = json.dumps(spec, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def resolve_head(repo: str, branch: str, *, opener: Opener, token: str | None) -> tuple[str, str]:
    """Return (40-character commit id, commit time) of the branch head."""
    url = f"https://api.github.com/repos/{repo}/commits/{urllib.parse.quote(branch, safe='')}"
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": _USER_AGENT})
    if token:
        # Unredirected: if the API ever answers with a redirect, the token stays behind.
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    try:
        with opener(request, timeout=_TIMEOUT) as response:
            body = json.loads(response.read())
        sha, committed_at = body["sha"], body["commit"]["committer"]["date"]
    except _NETWORK_ERRORS as exc:
        raise FetchError(f"{url}: {exc}") from None
    except (ValueError, KeyError, TypeError):
        raise FetchError(f"{url}: unexpected response") from None
    if not (isinstance(sha, str) and _SHA.fullmatch(sha) and isinstance(committed_at, str)):
        raise FetchError(f"{url}: unexpected response")
    return sha, committed_at


def _wanted(path: str, source: Source) -> bool:
    if path in source.license_files:
        return True
    for spec in source.lists:
        if not spec.root:
            rel = path
        elif path.startswith(spec.root + "/"):
            rel = path[len(spec.root) + 1:]
        else:
            continue
        if match_path(rel, spec.include, spec.exclude):
            return True
    return False


def _beyond(source: Source, key: str, what: str, size: int, unit: str) -> FetchError:
    """The error for a source that is beyond one of its limits; size is as far as it was measured."""
    limit = getattr(source.limits, key)
    hint = _HOW_TO_RAISE.format(key=key)
    if size > MEASURED * limit:
        return FetchError(f"{source.id}: {what} more than {MEASURED * limit} {unit}, and {limit} are allowed; {hint}")
    return FetchError(f"{source.id}: {what} {size} {unit}, more than the {limit} allowed; {hint}")


def _download(response: BinaryIO, out: BinaryIO, source: Source) -> None:
    """Copy the archive to a file, as far as the source may be large."""
    limit = source.limits.archive_bytes
    size = 0
    while chunk := response.read(_CHUNK):
        size += len(chunk)
        if size <= limit:
            out.write(chunk)
        elif size > MEASURED * limit:
            break
    if size > limit:
        raise _beyond(source, "archive_bytes", "the archive is", size, "bytes")


def extract_snapshot(tar_path: Path, source: Source, dest: Path) -> list[str]:
    """Unpack the declared files of a GitHub tarball into dest.

    Returns the repository-relative paths written, sorted. Raises FetchError
    when the archive unpacks to more, or selects more files, than the source
    may: every file in an archive is read past, taken or not.
    """
    limits = source.limits
    written = []
    unpacked = selected = 0
    try:
        with tarfile.open(tar_path, "r:gz") as tar:
            for member in tar:
                unpacked += member.size
                if unpacked > MEASURED * limits.unpacked_bytes:
                    break
                _top, _, path = member.name.partition("/")  # drop the '<repo>-<sha>/' directory
                if not path or member.isdir() or not _wanted(path, source):
                    continue
                selected += 1
                if unpacked > limits.unpacked_bytes or selected > limits.files:
                    continue  # refused already: the rest is only measured
                if has_control_characters(path):
                    raise FetchError(f"{source.id}: {path!r} has a control character in its path")
                if not member.isreg():
                    raise FetchError(f"{source.id}: {path!r} is not a regular file")
                clean = posixpath.normpath(path)
                if clean.startswith("/") or clean == ".." or clean.startswith("../"):
                    raise FetchError(f"{source.id}: {path!r} points outside the snapshot")
                target = dest / clean
                target.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as data, target.open("wb") as out:
                    shutil.copyfileobj(data, out)
                written.append(clean)
    except (tarfile.TarError, EOFError, OSError) as exc:
        raise FetchError(f"{source.id}: cannot unpack the snapshot: {exc}") from None
    if unpacked > limits.unpacked_bytes:
        raise _beyond(source, "unpacked_bytes", "the archive unpacks to", unpacked, "bytes")
    if selected > limits.files:
        raise _beyond(source, "files", "the archive selects", selected, "files")
    return sorted(written)


def update_source(source: Source, repo_root: Path, lock: dict[str, dict], *,
                  opener: Opener, token: str | None) -> bool:
    """Bring upstream/<id>/ to the branch head.

    True: the snapshot was replaced and lock[id] updated. False: already
    current (same commit, same selection, snapshot present), nothing touched.
    On any failure FetchError is raised and both the old snapshot and the
    lock stay as they were.
    """
    sha, committed_at = resolve_head(source.repo, source.branch, opener=opener, token=token)
    spec = spec_hash(source)
    target = repo_root / "upstream" / source.id
    locked = lock.get(source.id, {})
    if locked.get("commit") == sha and locked.get("spec") == spec and target.is_dir():
        return False
    work = repo_root / ".cache" / "fetch"
    tar_path = work / f"{source.id}.tar.gz"
    staging = work / f"{source.id}.new"
    retired = work / f"{source.id}.old"
    # The token is for the API only; the tarball host never sees it.
    url = f"https://codeload.github.com/{source.repo}/tar.gz/{sha}"
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        work.mkdir(parents=True, exist_ok=True)
        for leftover in (staging, retired):
            if leftover.exists():
                shutil.rmtree(leftover)
        try:
            with opener(request, timeout=_TIMEOUT) as response, tar_path.open("wb") as out:
                _download(response, out, source)
        except _NETWORK_ERRORS as exc:
            raise FetchError(f"{url}: {exc}") from None
        staging.mkdir()
        written = extract_snapshot(tar_path, source, staging)
        if all(path in source.license_files for path in written):
            # Upstream moved or renamed what we take; do not replace a good snapshot with nothing.
            raise FetchError(f"{source.id}: no list files selected at {sha[:12]}")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target.rename(retired)
        try:
            staging.rename(target)
        except OSError:
            if retired.exists():
                retired.rename(target)
            raise
        shutil.rmtree(retired, ignore_errors=True)
    except OSError as exc:
        raise FetchError(f"{source.id}: cannot replace the snapshot: {exc}") from None
    finally:
        tar_path.unlink(missing_ok=True)
        shutil.rmtree(staging, ignore_errors=True)
    lock[source.id] = {"repo": source.repo, "branch": source.branch, "commit": sha,
                       "committed_at": committed_at, "files": len(written), "spec": spec}
    return True
