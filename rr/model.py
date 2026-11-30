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
NETWORK_KINDS = (Kind.IP_CIDR, Kind.IP_CIDR6)
# The kinds that match on the address a request goes to. Only these can be no-resolve.
IP_KINDS = frozenset({*NETWORK_KINDS, Kind.IP_ASN})
NO_RESOLVE = "no-resolve"  # how the option is spelled, in upstream lists and in the standard format
# What a line of a Surge list may end in after its value. Only no-resolve on an IP rule is kept.
RULE_OPTIONS = frozenset({NO_RESOLVE, "extended-matching"})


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
    """One rule. str(rule) is its line in the standard format."""

    kind: Kind
    value: str
    # IP kinds only. False: a request that names a host is looked up so that the rule can
    # be tried on its address. True: the rule is only tried on a request whose address is
    # already known. So the resolving rule matches every request the other one matches.
    no_resolve: bool = False

    def __post_init__(self) -> None:
        if self.no_resolve and self.kind not in IP_KINDS:
            raise RuleError(f"{self.kind.value} rules cannot be {NO_RESOLVE}")

    def __str__(self) -> str:
        return f"{self.kind.value},{self.value}{',' + NO_RESOLVE if self.no_resolve else ''}"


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
    # A pattern without '*' or '?' is accepted as it is: upstream lists do contain such lines.
    value = raw.strip().lower()
    if not _WILDCARD.fullmatch(value):
        raise RuleError(f"invalid wildcard {raw!r}")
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


# A logical rule is ((item),(item),...). An item is TYPE,value or an operator
# followed by another ((...)) group. The value is stored exactly as written.
# The structure and the sub-rule types are checked, and so is the value of
# every sub-rule whose type is a rule type here: Surge skips a line it cannot
# read and no other program is given logical rules, so nothing downstream
# would notice a sub-rule that says nothing.
_LOGICAL_OPERATORS = frozenset({"AND", "OR", "NOT"})
_LOGICAL_LEAVES = frozenset({"DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD", "DOMAIN-WILDCARD",
                             "IP-CIDR", "IP-CIDR6", "IP-ASN", "PROCESS-NAME", "USER-AGENT",
                             "DEST-PORT", "SRC-IP"})
_LOGICAL_TYPE = re.compile(r"[A-Z0-9-]*")


def _expect(text: str, pos: int, char: str) -> int:
    if pos >= len(text) or text[pos] != char:
        raise RuleError(f"invalid logical rule {text!r}: expected {char!r} at position {pos + 1}")
    return pos + 1


def _check_sub_rule(text: str, kind: str, written: str) -> None:
    """A sub-rule of a rule type known here must be a valid rule of that type, options and all."""
    if kind not in _KINDS:
        return  # SRC-IP and the like: allowed by name, and not for this library to read
    value, *options = written.split(",")
    try:
        for option in options:
            if option.strip() not in RULE_OPTIONS:
                raise RuleError(f"unknown option {option.strip()!r}")
        _NORMALIZERS[_KINDS[kind]](value)
    except RuleError as exc:
        raise RuleError(f"invalid logical rule {text!r}: sub-rule {kind},{written}: {exc}") from None


def _logical_item(text: str, pos: int) -> int:
    pos = _expect(text, pos, "(")
    match = _LOGICAL_TYPE.match(text, pos)
    kind, pos = match.group(), match.end()
    if kind in _LOGICAL_OPERATORS:
        pos = _logical_group(text, _expect(text, pos, ","))
    elif kind in _LOGICAL_LEAVES:
        start = pos = _expect(text, pos, ",")
        depth = 0  # the value may contain balanced parentheses of its own
        while pos < len(text) and (depth or text[pos] != ")"):
            depth += (text[pos] == "(") - (text[pos] == ")")
            pos += 1
        if pos == start:
            raise RuleError(f"invalid logical rule {text!r}: sub-rule {kind} has no value")
        _check_sub_rule(text, kind, text[start:pos])
    else:
        raise RuleError(f"invalid logical rule {text!r}: sub-rule type {kind!r} is not allowed")
    return _expect(text, pos, ")")


def _logical_group(text: str, pos: int) -> int:
    pos = _expect(text, pos, "(")
    while True:
        pos = _logical_item(text, pos)
        if pos < len(text) and text[pos] == ",":
            pos += 1
            continue
        return _expect(text, pos, ")")


def _logical(raw: str) -> str:
    value = _verbatim(raw)
    end = _logical_group(value, 0)
    if end != len(value):
        raise RuleError(f"invalid logical rule {value!r}: unexpected text at position {end + 1}")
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


_KINDS = {kind.value: kind for kind in Kind}


def make_rule(kind: Kind, raw: str, *, no_resolve: bool = False) -> Rule:
    """Normalize and validate one value. Raises RuleError when it is not valid."""
    return Rule(kind, _NORMALIZERS[kind](raw), no_resolve)


def sort_rules(rules: Iterable[Rule]) -> tuple[Rule, ...]:
    """Drop duplicates and order by (kind declaration order, value); of the two
    spellings of one IP rule, the resolving one comes first."""
    return tuple(sorted(set(rules), key=lambda rule: (KIND_ORDER[rule.kind], rule.value, rule.no_resolve)))


@dataclass(frozen=True)
class RuleSet:
    name: str
    source: str
    origin: str
    rules: tuple[Rule, ...]
    notes: Mapping[str, int] = field(default_factory=dict)
    license: str | None = None  # set when this rule set's license differs from its source's
    layer: str = "upstream"  # "upstream" | "merged" | "bundle"
    # Merged and bundle rule sets only: (source id, license) of everything in them, sorted, unique.
    # Their source and origin are "".
    credits: tuple[tuple[str, str], ...] = ()

    def license_in(self, licenses: Mapping[str, str]) -> str:
        """The license of this rule set (licenses: source id -> license).

        With credits: the distinct licenses of its sources, joined by " + ".
        Otherwise its own if it has one, else its source's.
        """
        if self.credits:
            return " + ".join(sorted({license for _source, license in self.credits}))
        return self.license if self.license is not None else licenses[self.source]

    def sources_line(self) -> str:
        """'<id> (<license>), ...' for the header of a file with several sources."""
        return ", ".join(f"{source} ({license})" for source, license in self.credits)

    def counts(self) -> dict[str, int]:
        """Kind value -> number of rules; non-zero only, in kind declaration order."""
        totals = dict.fromkeys(Kind, 0)
        for rule in self.rules:
            totals[rule.kind] += 1
        return {kind.value: count for kind, count in totals.items() if count}
