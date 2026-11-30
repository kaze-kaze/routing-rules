"""Plain network lists: one IPv4 or IPv6 network per line.

Such a list has no options. Its networks are rules that resolve: the list is
used like a GEOIP rule, to decide by the address a host name leads to."""

from __future__ import annotations

import ipaddress

from rr.model import Kind, ParseError, RuleError, make_rule, sort_rules
from rr.parsers import ParseResult, numbered_lines


def parse(text: str, where: str) -> ParseResult:
    rules = []
    for number, line in numbered_lines(text):
        if line.startswith("#"):
            continue
        try:
            version = ipaddress.ip_network(line, strict=True).version
            rules.append(make_rule(Kind.IP_CIDR if version == 4 else Kind.IP_CIDR6, line))
        except (ValueError, RuleError) as exc:
            raise ParseError(where, number, f"invalid network {line!r}: {exc}") from None
    return ParseResult(sort_rules(rules), {})
