"""dnsmasq-china-list: 'server=/domain/dns' per line; the domain is a suffix."""

from __future__ import annotations

import re

from rr.model import Kind, ParseError, RuleError, make_rule, sort_rules
from rr.parsers import ParseResult, numbered_lines

_LINE = re.compile(r"server=/([^/]+)/([^/]+)")


def parse(text: str, where: str) -> ParseResult:
    rules = []
    for number, line in numbered_lines(text):
        if line.startswith("#"):
            continue
        match = _LINE.fullmatch(line)
        if not match:
            raise ParseError(where, number, "not a server=/domain/dns line")
        try:
            rules.append(make_rule(Kind.DOMAIN_SUFFIX, match.group(1)))
        except RuleError as exc:
            raise ParseError(where, number, str(exc)) from None
    return ParseResult(sort_rules(rules), {})
