"""gfwlist: base64-encoded Adblock-style rules. Only host names are taken in;
whitelist, regex and bare-IP lines are counted and left out."""

from __future__ import annotations

import base64
import binascii
import ipaddress
import re

from rr.model import Kind, ParseError, Rule, RuleError, make_rule, sort_rules
from rr.parsers import ParseResult, numbered_lines

_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")
_HOST_END = re.compile(r"[/^?%:]")
_NOTE_KEYS = ("skipped_whitelist", "skipped_regex", "skipped_ip", "skipped_other")


def _host(line: str) -> str:
    if line.startswith("||"):
        line = line[2:]
    elif line.startswith("|"):
        line = line[1:]
    line = _SCHEME.sub("", line).removeprefix(".")
    return _HOST_END.split(line, maxsplit=1)[0].lower()


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _top_level_domain(host: str) -> Rule | None:
    try:
        return make_rule(Kind.DOMAIN_SUFFIX, host)
    except RuleError:
        return None


def parse(text: str, where: str) -> ParseResult:
    try:
        decoded = base64.b64decode("".join(text.split()), validate=True).decode("utf-8")
    except (binascii.Error, ValueError):
        raise ParseError(where, 1, "not valid base64") from None
    rules = []
    counts = dict.fromkeys(_NOTE_KEYS, 0)
    # Line numbers refer to the decoded text.
    for number, line in numbered_lines(decoded):
        if line.startswith(("!", "[")):
            continue
        if line.startswith("@@"):
            counts["skipped_whitelist"] += 1
            continue
        if line.startswith("/") and line.endswith("/"):
            counts["skipped_regex"] += 1
            continue
        host = _host(line)
        if "*" in host:
            kind = Kind.DOMAIN_WILDCARD
        elif _is_ip(host):
            counts["skipped_ip"] += 1
            continue
        elif "." not in host:
            # "||google" blocks a whole top-level domain and is a domain rule.
            # A bare word such as "falundafa" is a URL keyword, which no domain rule can express.
            rule = _top_level_domain(host) if line.startswith("||") else None
            if rule is None:
                counts["skipped_other"] += 1
            else:
                rules.append(rule)
            continue
        else:
            kind = Kind.DOMAIN_SUFFIX
        try:
            rules.append(make_rule(kind, host))
        except RuleError as exc:
            raise ParseError(where, number, str(exc)) from None
    return ParseResult(sort_rules(rules), {key: count for key, count in counts.items() if count})
