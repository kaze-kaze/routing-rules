"""Rule model shared by every stage: kinds, single rules and rule sets."""

from __future__ import annotations

import enum
import ipaddress
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field


class Kind(enum.StrEnum):
    """Rule types. The value is the spelling used in the standard format;
    the declaration order is the sort order."""

    DOMAIN = "DOMAIN"
    DOMAIN_SUFFIX = "DOMAIN-SUFFIX"
    DOMAIN_KEYWORD = "DOMAIN-KEYWORD"
    DOMAIN_WILDCARD = "DOMAIN-WILDCARD"
    DOMAIN_REGEX = "DOMAIN-REGEX"
    IP_CIDR = "IP-CIDR"
    IP_CIDR6 = "IP-CIDR6"
    IP_ASN = "IP-ASN"
    PROCESS_NAME = "PROCESS-NAME"
    USER_AGENT = "USER-AGENT"
    URL_REGEX = "URL-REGEX"
    DEST_PORT = "DEST-PORT"
    AND = "AND"


KIND_ORDER: dict[Kind, int] = {kind: index for index, kind in enumerate(Kind)}


class RuleError(ValueError):
    """A rule value that is not valid for its kind."""


class ParseError(Exception):
    """A line that cannot be parsed. str(e) is '<where>:<line>: <msg>'."""

    def __init__(self, where: str, line: int, msg: str):
        super().__init__(f"{where}:{line}: {msg}")
        self.where = where
        self.line = line
        self.msg = msg


@dataclass(frozen=True, slots=True)
class Rule:
    kind: Kind
    value: str


_LABEL = re.compile(r"[a-z0-9_]([a-z0-9_-]*[a-z0-9_])?")
_KEYWORD = re.compile(r"[a-z0-9._-]+")
_WILDCARD = re.compile(r"[a-z0-9._*?-]+")
_ASN = re.compile(r"(?:AS)?([0-9]+)", re.IGNORECASE)
_PORT = re.compile(r"([0-9]+)(?:-([0-9]+))?")


def _domain(raw: str) -> str:
    value = raw.strip().lower()
    if value.endswith("."):
        value = value[:-1]
    if not value.isascii():
        try:
            value = value.encode("idna").decode()
        except UnicodeError as exc:
            raise RuleError(f"invalid domain {raw!r}: {exc}") from None
    if not 1 <= len(value) <= 253:
        raise RuleError(f"invalid domain {raw!r}: length must be 1-253")
    for label in value.split("."):
        if not 1 <= len(label) <= 63 or not _LABEL.fullmatch(label):
            raise RuleError(f"invalid domain {raw!r}: bad label {label!r}")
    return value


def _keyword(raw: str) -> str:
    value = raw.strip().lower()
    if not _KEYWORD.fullmatch(value):
        raise RuleError(f"invalid keyword {raw!r}")
    return value


def _wildcard(raw: str) -> str:
    value = raw.strip().lower()
    if not _WILDCARD.fullmatch(value):
        raise RuleError(f"invalid wildcard {raw!r}")
    if "*" not in value and "?" not in value:
        raise RuleError(f"invalid wildcard {raw!r}: no '*' or '?'")
    return value


def _verbatim(raw: str) -> str:
    value = raw.strip()
    if not value:
        raise RuleError("empty value")
    if "\n" in value or "\r" in value:
        raise RuleError(f"value contains a line break: {raw!r}")
    return value


def _cidr(raw: str, version: int) -> str:
    try:
        network = ipaddress.ip_network(raw.strip(), strict=True)
    except ValueError as exc:
        raise RuleError(f"invalid network {raw!r}: {exc}") from None
    if network.version != version:
        raise RuleError(f"invalid network {raw!r}: not IPv{version}")
    return str(network)


def _asn(raw: str) -> str:
    match = _ASN.fullmatch(raw.strip())
    if not match:
        raise RuleError(f"invalid ASN {raw!r}")
    number = int(match.group(1))
    if not 1 <= number <= 4294967295:
        raise RuleError(f"invalid ASN {raw!r}: out of range")
    return str(number)


def _port(raw: str) -> str:
    value = raw.strip()
    match = _PORT.fullmatch(value)
    if not match:
        raise RuleError(f"invalid port {raw!r}")
    numbers = [int(group) for group in match.groups() if group is not None]
    if any(not 1 <= number <= 65535 for number in numbers):
        raise RuleError(f"invalid port {raw!r}: out of range")
    if len(numbers) == 2 and not numbers[0] < numbers[1]:
        raise RuleError(f"invalid port range {raw!r}")
    return value


def _logical(raw: str) -> str:
    value = _verbatim(raw)
    if not (value.startswith("((") and value.endswith("))")):
        raise RuleError(f"invalid logical rule {raw!r}: must look like ((...),(...))")
    if value.count("(") != value.count(")"):
        raise RuleError(f"invalid logical rule {raw!r}: unbalanced parentheses")
    return value


_NORMALIZERS = {
    Kind.DOMAIN: _domain,
    Kind.DOMAIN_SUFFIX: _domain,
    Kind.DOMAIN_KEYWORD: _keyword,
    Kind.DOMAIN_WILDCARD: _wildcard,
    Kind.DOMAIN_REGEX: _verbatim,
    Kind.IP_CIDR: lambda raw: _cidr(raw, 4),
    Kind.IP_CIDR6: lambda raw: _cidr(raw, 6),
    Kind.IP_ASN: _asn,
    Kind.PROCESS_NAME: _verbatim,
    Kind.USER_AGENT: _verbatim,
    Kind.URL_REGEX: _verbatim,
    Kind.DEST_PORT: _port,
    Kind.AND: _logical,
}


def make_rule(kind: Kind, raw: str) -> Rule:
    """Normalize and validate one value. Raises RuleError when it is not valid."""
    return Rule(kind, _NORMALIZERS[kind](raw))


def sort_rules(rules: Iterable[Rule]) -> tuple[Rule, ...]:
    """Drop duplicates and order by (kind declaration order, value)."""
    return tuple(sorted(set(rules), key=lambda rule: (KIND_ORDER[rule.kind], rule.value)))


@dataclass(frozen=True)
class RuleSet:
    name: str
    source: str
    origin: str
    rules: tuple[Rule, ...]
    notes: Mapping[str, int] = field(default_factory=dict)

    def counts(self) -> dict[str, int]:
        """Kind value -> number of rules; non-zero only, in kind declaration order."""
        totals = dict.fromkeys(Kind, 0)
        for rule in self.rules:
            totals[rule.kind] += 1
        return {kind.value: count for kind, count in totals.items() if count}
