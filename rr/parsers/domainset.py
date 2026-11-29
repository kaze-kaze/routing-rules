"""Sukka's domainset: one domain per line; a leading '.' means domain suffix."""

from __future__ import annotations

from rr.model import Kind, ParseError, RuleError, make_rule, sort_rules
from rr.parsers import ParseResult, numbered_lines

_COMMENTS = ("#", "//")


def parse(text: str, where: str) -> ParseResult:
    rules = []
    for number, line in numbered_lines(text):
        if line.startswith(_COMMENTS):
            continue
        try:
            if line.startswith("."):
                rules.append(make_rule(Kind.DOMAIN_SUFFIX, line[1:]))
            else:
                rules.append(make_rule(Kind.DOMAIN, line))
        except RuleError as exc:
            raise ParseError(where, number, str(exc)) from None
    return ParseResult(sort_rules(rules), {})
