"""v2fly/domain-list-community: the whole data/ directory at once, because
lists include each other, carry attributes and push rules into other lists.

Syntax follows the upstream README and main.go:
  [type:]value [@attr ...] [&list ...]      type: domain (default), full, keyword, regexp
  include:list [@attr ...] [@-attr ...]
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import NamedTuple

from rr.model import Kind, ParseError, Rule, RuleError, make_rule, sort_rules
from rr.parsers import ParseResult, numbered_lines

_RULE_KINDS = {"domain": Kind.DOMAIN_SUFFIX, "full": Kind.DOMAIN,
               "keyword": Kind.DOMAIN_KEYWORD, "regexp": Kind.DOMAIN_REGEX}
_ATTR = re.compile(r"[a-z0-9!]+")
_LIST_NAME = re.compile(r"[a-z0-9!-]+")


class _Entry(NamedTuple):
    rule: Rule
    attrs: frozenset[str]


class _Include(NamedTuple):
    target: str
    must: frozenset[str]  # the entry must carry every one of these
    ban: frozenset[str]  # the entry must carry none of these
    line: int


@dataclass
class _List:
    entries: list[_Entry] = field(default_factory=list)
    includes: list[_Include] = field(default_factory=list)


def _attr(token: str, loc: str, number: int) -> str:
    attr = token.lower()
    if not _ATTR.fullmatch(attr):
        raise ParseError(loc, number, f"invalid attribute {token!r}")
    return attr


def _list_name(token: str, loc: str, number: int) -> str:
    name = token.lower()
    if not _LIST_NAME.fullmatch(name):
        raise ParseError(loc, number, f"invalid list name {token!r}")
    return name


def _parse_include(value: str, extras: list[str], loc: str, number: int) -> _Include:
    target = _list_name(value, loc, number)
    must, ban = set(), set()
    for token in extras:
        if token.startswith("&"):
            raise ParseError(loc, number, "affiliation is not allowed on include")
        if not token.startswith("@"):
            raise ParseError(loc, number, f"unexpected token {token!r}")
        if token.startswith("@-"):
            ban.add(_attr(token[2:], loc, number))
        else:
            must.add(_attr(token[1:], loc, number))
    return _Include(target, frozenset(must), frozenset(ban), number)


def _parse_rule(kind: Kind, value: str, extras: list[str], loc: str,
                number: int) -> tuple[_Entry, list[str]]:
    attrs, affiliations = set(), []
    for token in extras:
        if token.startswith("@"):
            attrs.add(_attr(token[1:], loc, number))
        elif token.startswith("&"):
            affiliations.append(_list_name(token[1:], loc, number))
        else:
            raise ParseError(loc, number, f"unexpected token {token!r}")
    try:
        rule = make_rule(kind, value)
    except RuleError as exc:
        raise ParseError(loc, number, str(exc)) from None
    return _Entry(rule, frozenset(attrs)), affiliations


def _parse_files(files: Mapping[str, str], where: str) -> dict[str, _List]:
    lists: dict[str, _List] = {}
    seen: dict[str, str] = {}
    for filename in sorted(files):
        name = filename.lower()
        loc = f"{where}/{name}"
        if name in seen:
            raise ParseError(loc, 1, f"files {seen[name]!r} and {filename!r} are the same list")
        seen[name] = filename
        own = lists.setdefault(name, _List())
        for number, line in numbered_lines(files[filename]):
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            head, *extras = line.split()
            prefix, colon, rest = head.partition(":")
            prefix = prefix.lower()
            if colon and prefix == "include":
                own.includes.append(_parse_include(rest, extras, loc, number))
                continue
            if colon and prefix in _RULE_KINDS:
                kind, value = _RULE_KINDS[prefix], rest
            else:
                kind, value = Kind.DOMAIN_SUFFIX, head
            entry, affiliations = _parse_rule(kind, value, extras, loc, number)
            own.entries.append(entry)
            for target in affiliations:  # the target needs no file of its own
                lists.setdefault(target, _List()).entries.append(entry)
    return lists


def parse_dir(files: Mapping[str, str], where: str) -> dict[str, ParseResult]:
    """files: list name -> file content, for every file under data/.

    Returns list name -> result, including one 'name@attr' variant for every
    attribute seen in the expanded list. Lists without rules are left out.
    """
    lists = _parse_files(files, where)
    expanded: dict[str, frozenset[_Entry]] = {}

    def expand(name: str, path: tuple[str, ...]) -> frozenset[_Entry]:
        if name in expanded:
            return expanded[name]
        entries = set(lists[name].entries)
        for include in lists[name].includes:
            loc = f"{where}/{name}"
            if include.target not in lists:
                raise ParseError(loc, include.line, f"include of unknown list {include.target!r}")
            if include.target == name or include.target in path:
                chain = " -> ".join((*path, name, include.target))
                raise ParseError(loc, include.line, f"include cycle: {chain}")
            for entry in expand(include.target, (*path, name)):
                if include.must <= entry.attrs and not include.ban & entry.attrs:
                    entries.add(entry)
        expanded[name] = frozenset(entries)
        return expanded[name]

    out: dict[str, ParseResult] = {}

    def emit(name: str, rules) -> None:
        if name in out:
            raise ParseError(f"{where}/{name}", 1, "list name is produced twice")
        out[name] = ParseResult(sort_rules(rules), {})

    for name in sorted(lists):
        entries = expand(name, ())
        if not entries:
            continue
        emit(name, (entry.rule for entry in entries))
        for attr in sorted({attr for entry in entries for attr in entry.attrs}):
            emit(f"{name}@{attr}", (entry.rule for entry in entries if attr in entry.attrs))
    return out


class Include(NamedTuple):
    target: str
    filtered: bool  # the include line carries @attr or @-attr
    required: frozenset[str] = frozenset()  # only positive filters, e.g. @ads


def include_graph(files: Mapping[str, str], where: str) -> dict[str, tuple[Include, ...]]:
    """List name -> its include lines, in file order.

    Takes the same input as parse_dir and fails with the same errors.
    """
    parse_dir(files, where)  # the checks of the whole directory: unknown targets, cycles
    lists = _parse_files(files, where)
    return {name: tuple(Include(include.target, bool(include.must or include.ban), include.must)
                        for include in lists[name].includes)
            for name in sorted(lists)}
