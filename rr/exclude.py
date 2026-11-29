"""Exclusion by effect: after an exclusion list is applied, the rule set must
really stop matching what was excluded, and whatever still covers it is named."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Sequence
from dataclasses import dataclass

from rr.match import Matcher
from rr.merge import Origins
from rr.model import Kind, Rule, sort_rules

_NETWORK_KINDS = (Kind.IP_CIDR, Kind.IP_CIDR6)
_DOMAIN_KINDS = (Kind.DOMAIN, Kind.DOMAIN_SUFFIX)
_PATTERN_KINDS = (Kind.DOMAIN_WILDCARD, Kind.DOMAIN_REGEX)
_NAME_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789-")
_PROBE_LABEL = "rr-excluded"  # stands for "any subdomain" when a suffix is checked


@dataclass(frozen=True)
class Excluded:
    rules: dict[Rule, tuple[str, ...]]  # what is left, in sort_rules order
    removed: int  # rules that were dropped or cut
    unused: tuple[Rule, ...]  # exclusion lines that removed nothing, in the given order
    still_matched: tuple[tuple[Rule, Rule], ...]  # (exclusion line, a remaining rule that still covers it)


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


def _written_in(pattern: str, domain: str) -> bool:
    """True when a wildcard or regex names the domain so that it may match names under it.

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
    checked = [line for line in dict.fromkeys(excludes) if line.kind in _DOMAIN_KINDS]
    if checked:
        matcher = Matcher(left)
        patterns = [rule for rule in left if rule.kind in _PATTERN_KINDS]
        for line in checked:
            covering = set(matcher.hits(line.value))
            if line.kind is Kind.DOMAIN_SUFFIX:
                covering.update(matcher.hits(f"{_PROBE_LABEL}.{line.value}"))
                covering.update(rule for rule in patterns if _written_in(rule.value, line.value))
            still_matched.extend((line, rule) for rule in sort_rules(covering))

    unused = tuple(line for line in dict.fromkeys(excludes) if line not in used)
    return Excluded(rules=left, removed=removed, unused=unused, still_matched=tuple(still_matched))
