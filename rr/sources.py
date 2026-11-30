"""The upstream list (sources.toml), path matching and the lock file."""

from __future__ import annotations

import fnmatch
import json
import os
import re
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from rr.parsers import DIR_PARSERS, FILE_PARSERS


@dataclass(frozen=True)
class ListSpec:
    root: str  # directory inside the upstream repository; "" is the top level
    include: tuple[str, ...]  # patterns relative to root
    exclude: tuple[str, ...]
    parser: str
    strip_suffix: str
    license: str | None = None  # only when these files are licensed differently from the rest of the source


@dataclass(frozen=True)
class FetchLimits:
    """How much the fetch of one source may take in before it is refused.

    The defaults leave room above what the sources hold: measured on
    2026-11-29, the largest archive is 12.1 MB and unpacks to 35.9 MB, and
    the most files taken from one source are 1559. A source sets its own in
    sources.toml, in a `limits` table with any of these three keys.
    """
    archive_bytes: int = 64 * 1024 * 1024    # the archive of the repository, as downloaded
    files: int = 5000                        # files taken into the snapshot
    # The archive unpacked, all of it: every file in it is read past on the way to the ones taken.
    unpacked_bytes: int = 256 * 1024 * 1024


@dataclass(frozen=True)
class Source:
    id: str
    repo: str
    branch: str
    license: str
    license_files: tuple[str, ...]
    lists: tuple[ListSpec, ...]
    limits: FetchLimits = FetchLimits()


_ID = re.compile(r"[a-z0-9][a-z0-9_-]*")
_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_SOURCE_KEYS = ("repo", "branch", "license", "license_files", "lists")
_SOURCE_OPTIONAL_KEYS = ("limits",)
_LIMIT_KEYS = ("archive_bytes", "files", "unpacked_bytes")
_LIST_KEYS = ("root", "include", "exclude", "parser", "strip_suffix")
_LIST_OPTIONAL_KEYS = ("license",)


def _check_keys(table: object, keys: Sequence[str], what: str, optional: Sequence[str] = ()) -> dict:
    if not isinstance(table, dict):
        raise ValueError(f"{what}: expected a table")
    for key in keys:
        if key not in table:
            raise ValueError(f"{what}: missing key {key!r}")
    for key in table:
        if key not in keys and key not in optional:
            raise ValueError(f"{what}: unknown key {key!r}")
    return table


def _text(value: object, what: str, *, empty_ok: bool = False) -> str:
    if not isinstance(value, str) or not (value or empty_ok):
        raise ValueError(f"{what}: expected a string")
    return value


def _texts(value: object, what: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ValueError(f"{what}: expected a list of strings")
    return tuple(_text(item, what) for item in value)


def _inside(path: str, what: str) -> str:
    """A relative path that stays inside its base directory."""
    if path and (path.startswith("/") or any(part in ("", ".", "..") for part in path.split("/"))):
        raise ValueError(f"{what}: not a clean relative path: {path!r}")
    return path


def _list_spec(table: object, what: str) -> ListSpec:
    table = _check_keys(table, _LIST_KEYS, what, _LIST_OPTIONAL_KEYS)
    parser = _text(table["parser"], f"{what}.parser")
    if parser not in FILE_PARSERS and parser not in DIR_PARSERS:
        raise ValueError(f"{what}: unknown parser {parser!r}")
    return ListSpec(
        root=_inside(_text(table["root"], f"{what}.root", empty_ok=True), f"{what}.root"),
        include=_texts(table["include"], f"{what}.include"),
        exclude=_texts(table["exclude"], f"{what}.exclude"),
        parser=parser,
        strip_suffix=_text(table["strip_suffix"], f"{what}.strip_suffix", empty_ok=True),
        license=_text(table["license"], f"{what}.license") if "license" in table else None,
    )


def _limits(table: object, what: str) -> FetchLimits:
    """The limits a source sets for itself; what it does not set stays at the default."""
    table = _check_keys(table, (), what, _LIMIT_KEYS)
    for key, value in table.items():
        if type(value) is not int or value < 1:
            raise ValueError(f"{what}.{key}: expected a whole number above zero")
    return FetchLimits(**table)


def load_sources(path: Path) -> tuple[Source, ...]:
    """Read sources.toml, in file order. Raises ValueError when it is not valid."""
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    tables = _check_keys(data, ("sources",), "sources.toml")["sources"]
    if not isinstance(tables, dict) or not tables:
        raise ValueError("sources.toml: [sources] must list at least one source")
    sources = []
    for source_id, table in tables.items():
        what = f"source {source_id!r}"
        if not _ID.fullmatch(source_id):
            raise ValueError(f"{what}: id must match {_ID.pattern}")
        table = _check_keys(table, _SOURCE_KEYS, what, _SOURCE_OPTIONAL_KEYS)
        repo = _text(table["repo"], f"{what}.repo")
        if not _REPO.fullmatch(repo):
            raise ValueError(f"{what}.repo: expected 'owner/name', got {repo!r}")
        if not isinstance(table["lists"], list) or not table["lists"]:
            raise ValueError(f"{what}: needs at least one [[lists]] entry")
        sources.append(Source(
            id=source_id,
            repo=repo,
            branch=_text(table["branch"], f"{what}.branch"),
            license=_text(table["license"], f"{what}.license"),
            license_files=tuple(_inside(item, f"{what}.license_files")
                                for item in _texts(table["license_files"], f"{what}.license_files")),
            lists=tuple(_list_spec(item, f"{what} lists[{index}]")
                        for index, item in enumerate(table["lists"])),
            limits=_limits(table.get("limits", {}), f"{what}.limits"),
        ))
    return tuple(sources)


def has_control_characters(path: str) -> bool:
    """True when a path contains a character below 0x20 or the character 0x7F.

    Such a path would garble every line-based file it is written into
    (catalog, checksums, logs), so it is refused where paths enter.
    """
    return any(ord(char) < 0x20 or ord(char) == 0x7F for char in path)


def _match_segments(path: Sequence[str], pattern: Sequence[str]) -> bool:
    if not pattern:
        return not path
    head, rest = pattern[0], pattern[1:]
    if head == "**":  # zero or more whole segments
        return any(_match_segments(path[skip:], rest) for skip in range(len(path) + 1))
    return bool(path) and fnmatch.fnmatchcase(path[0], head) and _match_segments(path[1:], rest)


def match_path(rel: str, include: Sequence[str], exclude: Sequence[str]) -> bool:
    """True when rel matches some include pattern and no exclude pattern.

    Matching is per '/'-separated segment: '*' never crosses a '/', and a
    segment that is exactly '**' matches any number of segments, including none.
    """
    parts = rel.split("/")

    def hit(patterns: Sequence[str]) -> bool:
        return any(_match_segments(parts, pattern.split("/")) for pattern in patterns)

    return hit(include) and not hit(exclude)


def list_files(source_dir: Path, spec: ListSpec) -> list[str]:
    """Regular files under source_dir/spec.root selected by spec, relative to the root, sorted."""
    root = source_dir / spec.root if spec.root else source_dir
    found = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for filename in filenames:
            path = Path(dirpath) / filename
            if path.is_symlink() or not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if match_path(rel, spec.include, spec.exclude):
                found.append(rel)
    return sorted(found)


def load_lock(path: Path) -> dict[str, dict]:
    """Read sources.lock.json; a missing file is an empty lock."""
    if not path.exists():
        return {}
    lock = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(lock, dict):
        raise ValueError(f"{path.name}: expected a JSON object")
    return lock


def dump_lock(lock: Mapping[str, dict]) -> str:
    return json.dumps(lock, indent=2, sort_keys=True) + "\n"
