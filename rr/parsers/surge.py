"""Surge text rule lists: 'TYPE,value[,option...]' per line."""

from __future__ import annotations

from rr.model import Kind, ParseError, RuleError, make_rule, sort_rules
from rr.parsers import ParseResult, numbered_lines

_COMMENTS = ("#", "//", ";")
_KINDS = {kind.value: kind for kind in Kind}
# Options are specific to one program; the standard format does not keep them.
_OPTIONS = frozenset({"no-resolve", "extended-matching"})
# Kinds whose value is everything after the type, commas included.
_WHOLE_LINE = frozenset({Kind.DOMAIN_REGEX, Kind.URL_REGEX, Kind.USER_AGENT,
                         Kind.PROCESS_NAME, Kind.AND})


def parse(text: str, where: str) -> ParseResult:
    rules = []
    for number, line in numbered_lines(text):
        if line.startswith(_COMMENTS):
            continue
        kind_text, comma, rest = line.partition(",")
        kind = _KINDS.get(kind_text)
        if kind is None:
            raise ParseError(where, number, f"unknown rule type {kind_text!r}")
        if not comma:
            raise ParseError(where, number, f"missing value after {kind_text!r}")
        if kind in _WHOLE_LINE:
            value = rest
        else:
            value, *options = rest.split(",")
            for option in options:
                if option.strip() not in _OPTIONS:
                    raise ParseError(where, number, f"unknown option {option.strip()!r}")
        try:
            rules.append(make_rule(kind, value))
        except RuleError as exc:
            raise ParseError(where, number, str(exc)) from None
    return ParseResult(sort_rules(rules), {})
