"""Exclusion by effect: after an exclusion list is applied, the rule set must
really stop matching what was excluded, and whatever still covers it is named."""

from __future__ import annotations

import ipaddress
import re
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from rr.match import Matcher
from rr.merge import Origins
from rr.model import Kind, Rule, sort_rules
from rr.wildcard import wildcard_to_regex

_NETWORK_KINDS = (Kind.IP_CIDR, Kind.IP_CIDR6)
_DOMAIN_KINDS = (Kind.DOMAIN, Kind.DOMAIN_SUFFIX)
_NAME_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789-")
_PROBE_LABEL = "rr-excluded"  # stands for "any subdomain" when a suffix is checked
_MAX_LABEL = 63  # the limits of a host name, as rr.model checks them
_MAX_NAME = 253
# Rules whose reach cannot be worked out here, and the exclusion lines they may defeat:
# which networks an AS number covers is not known offline; a keyword matches every name
# it occurs in, so also names under an excluded suffix; a regular expression can match
# names under an excluded domain without spelling it, and one on URLs is not looked at
# at all; a logical rule may nest a domain or a network condition.
_UNVERIFIABLE = ((Kind.IP_ASN, _NETWORK_KINDS), (Kind.DOMAIN_KEYWORD, (Kind.DOMAIN_SUFFIX,)),
                 (Kind.DOMAIN_REGEX, _DOMAIN_KINDS), (Kind.URL_REGEX, _DOMAIN_KINDS),
                 (Kind.AND, _DOMAIN_KINDS + _NETWORK_KINDS))
UNVERIFIABLE_KINDS = tuple(kind for kind, _line_kinds in _UNVERIFIABLE)


@dataclass(frozen=True)
class Excluded:
    rules: dict[Rule, tuple[str, ...]]  # what is left, in sort_rules order
    removed: int  # rules that were dropped or cut
    unused: tuple[Rule, ...]  # exclusion lines that removed nothing, in the given order
    still_matched: tuple[tuple[Rule, Rule], ...]  # (exclusion line, a remaining rule that still covers it)
    # For a pair of still_matched: a host name the line covers and the rule matches, when one is known.
    witnesses: Mapping[tuple[Rule, Rule], str] = field(default_factory=dict)
    # What could not be checked: (kind of rule that is left, exclusion lines it may defeat, such rules left).
    unverified: tuple[tuple[Kind, int, int], ...] = ()


def _span(network: ipaddress.IPv4Network | ipaddress.IPv6Network) -> tuple[int, int]:
    return int(network.network_address), int(network.broadcast_address)


def _cut_networks(rules: Origins, lines: Sequence[Rule], kind: Kind,
                  used: set[Rule]) -> tuple[dict[Rule, tuple[str, ...]], int]:
    """Take the excluded networks of one family out of the rules of that family.

    Returns (what is left, how many of the given rules were dropped or cut).
    A line is used when it overlaps one of the given rules.
    """
    given = [(rule, ipaddress.ip_network(rule.value)) for rule in rules if rule.kind is kind]
    holes = [(line, ipaddress.ip_network(line.value)) for line in lines]
    hole_spans = [(line, *_span(hole)) for line, hole in holes]
    touched = 0
    left: dict[ipaddress.IPv4Network | ipaddress.IPv6Network, set[str]] = {}
    for rule, network in given:
        first, last = _span(network)
        hit = [line for line, hole_first, hole_last in hole_spans if hole_first <= last and first <= hole_last]
        if hit:
            touched += 1
            used.update(hit)
        left.setdefault(network, set()).update(rules[rule])
    for _line, hole in holes:
        hole_first, hole_last = _span(hole)
        for network in list(left):
            first, last = _span(network)
            if hole_last < first or last < hole_first:
                continue
            origins = left.pop(network)
            if hole_first <= first and last <= hole_last:
                continue  # inside the excluded network: gone as a whole
            for piece in network.address_exclude(hole):  # it covers the excluded network: cut it out
                left.setdefault(piece, set()).update(origins)
    return {Rule(kind, str(network)): tuple(sorted(origins)) for network, origins in left.items()}, touched


def _label_prefixes(pattern: str) -> dict[int, str]:
    """Where a wildcard can stand after it has matched a run of whole labels.

    Returns {position in the pattern: the shortest text of the form
    'label.label. ... label.' that takes the pattern there}; position 0 comes
    with ''. Labels are those of a real host name: letters, digits, '_' and
    inner '-', at most 63 characters. '*' matches any run of characters and
    '?' exactly one, dots included, as in rr.match.
    """
    # A state is (position in the pattern, where in a label, length of that label):
    # 0 = at the start of a label, 1 = after a letter, digit or '_', 2 = after a '-'.
    # A shortest-path search: a step that consumes a character costs one, a star that stops costs nothing.
    start = (0, 0, 0)
    texts = {start: ""}
    queue = deque([start])

    def reach(state: tuple[int, int, int], text: str, *, free: bool) -> None:
        if state not in texts or len(text) < len(texts[state]):
            texts[state] = text
            if free:
                queue.appendleft(state)
            else:
                queue.append(state)

    while queue:
        position, place, length = state = queue.popleft()
        text = texts[state]
        if position == len(pattern):
            continue
        symbol = pattern[position]
        if symbol == "*":  # the star matches nothing more
            reach((position + 1, place, length), text, free=True)
        if len(text) >= _MAX_NAME:
            continue
        for char in ("a", "-", ".") if symbol in "*?" else (symbol,):
            if char == ".":
                after = (0, 0) if place == 1 else None  # a label ends after a letter or digit only
            elif char == "-":
                after = (2, length + 1) if place else None  # and does not begin with '-'
            else:
                after = (1, length + 1)
            if after is not None and after[1] <= _MAX_LABEL:
                reach((position if symbol == "*" else position + 1, *after), text + char, free=False)
    return {position: texts[position, 0, 0] for position in range(len(pattern) + 1) if (position, 0, 0) in texts}


def wildcard_witness(pattern: str, suffix: str, *, prefixes: Mapping[int, str] | None = None) -> str | None:
    """A host name that DOMAIN-WILDCARD,pattern matches and DOMAIN-SUFFIX,suffix covers, or None.

    The answer is exact, not a guess from how the pattern is spelled: None
    means that no host name equal to the suffix or ending in '.' + suffix is
    matched by the pattern, with the matching rules of rr.match. prefixes
    takes the result of _label_prefixes when one pattern is asked about many suffixes.
    """
    best: str | None = None
    for position, text in (_label_prefixes(pattern) if prefixes is None else prefixes).items():
        # The pattern has matched whole labels up to here; the rest of it must match the suffix itself.
        if (len(text) + len(suffix) <= _MAX_NAME and (best is None or len(text) < len(best) - len(suffix))
                and re.fullmatch(wildcard_to_regex(pattern[position:]), suffix)):
            best = text + suffix
    return best


def _written_in(pattern: str, domain: str) -> bool:
    """True when a regex names the domain so that it may match names under it.

    The domain counts when it appears as it is or escaped for a regex, and the
    character before it cannot belong to a longer name ('notfoo.com' is not 'foo.com').
    """
    for spelling in {domain, re.escape(domain), domain.replace(".", "\\.")}:
        start = pattern.find(spelling)
        while start != -1:
            if start == 0 or pattern[start - 1] not in _NAME_CHARS:
                return True
            start = pattern.find(spelling, start + 1)
    return False


def apply_excludes(rules: Origins, excludes: Sequence[Rule]) -> Excluded:
    """Remove what the exclusion lines name, then check that they took effect."""
    suffixes = {line.value for line in excludes if line.kind is Kind.DOMAIN_SUFFIX}
    exact = {line.value for line in excludes if line.kind is Kind.DOMAIN}
    verbatim = {line for line in excludes if line.kind not in _DOMAIN_KINDS + _NETWORK_KINDS}
    used: set[Rule] = set()
    removed = 0
    left: dict[Rule, tuple[str, ...]] = {}

    # One pass over the rules, whatever the number of exclusion lines.
    for rule, origins in rules.items():
        if rule.kind in _NETWORK_KINDS:
            continue
        gone = False
        if rule.kind in _DOMAIN_KINDS:
            if rule.kind is Kind.DOMAIN and rule.value in exact:
                used.add(rule)
                gone = True
            if suffixes:
                labels = rule.value.split(".")
                for start in range(len(labels)):
                    parent = ".".join(labels[start:])
                    if parent in suffixes:
                        used.add(Rule(Kind.DOMAIN_SUFFIX, parent))
                        gone = True
        elif rule in verbatim:
            used.add(rule)
            gone = True
        if gone:
            removed += 1
        else:
            left[rule] = origins

    for kind in _NETWORK_KINDS:
        lines = [line for line in excludes if line.kind is kind]
        if lines:
            pieces, touched = _cut_networks(rules, lines, kind, used)
            left.update(pieces)
            removed += touched
        else:
            left.update((rule, origins) for rule, origins in rules.items() if rule.kind is kind)
    left = {rule: left[rule] for rule in sort_rules(left)}

    still_matched: list[tuple[Rule, Rule]] = []
    witnesses: dict[tuple[Rule, Rule], str] = {}
    checked = [line for line in dict.fromkeys(excludes) if line.kind in _DOMAIN_KINDS]
    if checked:
        matcher = Matcher(left)
        regexes = [rule for rule in left if rule.kind is Kind.DOMAIN_REGEX]
        wildcards = [(rule, _label_prefixes(rule.value)) for rule in left if rule.kind is Kind.DOMAIN_WILDCARD]
        for line in checked:
            # rule -> a host name it matches although the line covers it (None: known only from its spelling)
            covering: dict[Rule, str | None] = dict.fromkeys(matcher.hits(line.value), line.value)
            if line.kind is Kind.DOMAIN_SUFFIX:
                # Wildcards are decided exactly. Regular expressions cannot be: a probe that
                # stands for any subdomain, and a look at how the expression is spelled.
                for rule, prefixes in wildcards:
                    witness = wildcard_witness(rule.value, line.value, prefixes=prefixes)
                    if witness is not None:
                        covering.setdefault(rule, witness)
                below = f"{_PROBE_LABEL}.{line.value}"
                for rule in matcher.hits(below):
                    covering.setdefault(rule, below)
                for rule in regexes:
                    if _written_in(rule.value, line.value):
                        covering.setdefault(rule, None)
            for rule in sort_rules(covering):
                still_matched.append((line, rule))
                if covering[rule] is not None:
                    witnesses[line, rule] = covering[rule]

    unverified = []
    for kind, line_kinds in _UNVERIFIABLE:
        lines = sum(1 for line in dict.fromkeys(excludes) if line.kind in line_kinds)
        remaining = sum(1 for rule in left if rule.kind is kind)
        if lines and remaining:
            unverified.append((kind, lines, remaining))

    unused = tuple(line for line in dict.fromkeys(excludes) if line not in used)
    return Excluded(rules=left, removed=removed, unused=unused, still_matched=tuple(still_matched),
                    witnesses=witnesses, unverified=tuple(unverified))
