"""Surge text rule lists: 'TYPE,value[,option...]' per line."""

from __future__ import annotations

from rr.model import IP_KINDS, NO_RESOLVE, Kind, ParseError, RuleError, make_rule, sort_rules
from rr.parsers import ParseResult, numbered_lines

_COMMENTS = ("#", "//", ";")
_KINDS = {kind.value: kind for kind in Kind}
# no-resolve on an IP rule decides which requests the rule matches, so it is kept as
# upstream wrote it. It means nothing on any other rule and is dropped there, as is
# extended-matching everywhere: that one is about how one program reads a request.
_OPTIONS = frozenset({NO_RESOLVE, "extended-matching"})
# A regular expression may contain commas, so only known options at the very end are cut off.
_REGEX_KINDS = frozenset({Kind.DOMAIN_REGEX, Kind.URL_REGEX})


def _without_trailing_options(rest: str) -> str:
    while True:
        head, comma, tail = rest.rpartition(",")
        if not comma or tail.strip() not in _OPTIONS:
            return rest
        rest = head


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
        no_resolve = False
        if kind is Kind.AND:
            value = rest  # a logical rule is kept exactly as written
        elif kind in _REGEX_KINDS:
            value = _without_trailing_options(rest)
        else:
            value, *options = (part.strip() for part in rest.split(","))
            for option in options:
                if option not in _OPTIONS:
                    raise ParseError(where, number, f"unknown option {option!r}")
            no_resolve = kind in IP_KINDS and NO_RESOLVE in options
        try:
            rules.append(make_rule(kind, value, no_resolve=no_resolve))
        except RuleError as exc:
            raise ParseError(where, number, str(exc)) from None
    return ParseResult(sort_rules(rules), {})
