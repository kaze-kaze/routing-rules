"""The raw layer: every upstream list becomes one standard rule set, unmerged."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from rr.model import RuleSet
from rr.names import raw_name
from rr.parsers import DIR_PARSERS, FILE_PARSERS, ParseResult
from rr.sources import ListSpec, Source, has_control_characters, list_files


class BuildError(Exception):
    """The inputs are consistent line by line but cannot be built as a whole."""


@dataclass(frozen=True)
class RawLayer:
    rulesets: tuple[RuleSet, ...]  # sorted by name; none is empty
    empty: tuple[str, ...]  # names not produced because the list has no rules; sorted


def _read(path: Path, where: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise BuildError(f"{where}: not valid UTF-8") from None


def _name(source: Source, rel: str, origin: str) -> str:
    try:
        return raw_name(source.id, rel)
    except ValueError as exc:
        raise BuildError(f"{source.id}:{origin}: {exc}") from None


def _parse_spec(source: Source, source_dir: Path,
                spec: ListSpec) -> Iterator[tuple[str, str, ParseResult | None]]:
    """Yield (name, origin, result) for every list of one spec; result is None for an empty list."""
    prefix = f"{spec.root}/" if spec.root else ""
    files = list_files(source_dir, spec)
    for rel in files:
        if has_control_characters(rel):
            raise BuildError(f"{source.id}:{prefix + rel!r} has a control character in its path")
    if spec.parser in FILE_PARSERS:
        for rel in files:
            origin = prefix + rel
            where = f"{source.id}:{origin}"
            result = FILE_PARSERS[spec.parser](_read(source_dir / origin, where), where)
            stem = rel.removesuffix(spec.strip_suffix) if spec.strip_suffix else rel
            yield _name(source, stem, origin), origin, result if result.rules else None
        return
    texts = {rel: _read(source_dir / (prefix + rel), f"{source.id}:{prefix}{rel}") for rel in files}
    results = DIR_PARSERS[spec.parser](texts, f"{source.id}:{spec.root}")
    produced = set()
    for list_name, result in results.items():
        origin = prefix + list_name
        name = _name(source, list_name, origin)
        produced.add(name)
        yield name, origin, result if result.rules else None
    for rel in files:  # files the directory parser returned nothing for
        origin = prefix + rel
        name = _name(source, rel, origin)
        if name not in produced:
            yield name, origin, None


def build_raw_layer(sources: Sequence[Source], upstream_dir: Path) -> RawLayer:
    rulesets: dict[str, RuleSet] = {}
    origins: dict[str, str] = {}
    empty = []
    for source in sources:
        source_dir = upstream_dir / source.id
        if not source_dir.is_dir():
            raise BuildError(f"snapshot directory upstream/{source.id} is missing; "
                             "run `python3 -m rr fetch` first")
        for spec in source.lists:
            for name, origin, result in _parse_spec(source, source_dir, spec):
                if name in origins:
                    raise BuildError(f"name collision: {name} comes from both "
                                     f"{origins[name]} and {origin}")
                origins[name] = origin
                if result is None:
                    empty.append(name)
                else:
                    rulesets[name] = RuleSet(name=name, source=source.id, origin=origin,
                                             rules=result.rules, notes=result.notes,
                                             license=spec.license)
    return RawLayer(rulesets=tuple(rulesets[name] for name in sorted(rulesets)),
                    empty=tuple(sorted(empty)))
