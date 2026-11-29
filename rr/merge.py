"""Merging rule lists: the union, with every rule remembering where it comes from."""

from __future__ import annotations

import bisect
import ipaddress
from collections.abc import Iterable, Mapping

from rr.model import Kind, Rule, sort_rules

Origins = Mapping[Rule, tuple[str, ...]]  # rule -> names of the lists it comes from, sorted, unique

_NETWORK_KINDS = (Kind.IP_CIDR, Kind.IP_CIDR6)


def tag(rules: Iterable[Rule], origin: str) -> dict[Rule, tuple[str, ...]]:
    """Every given rule, coming from this one origin."""
    return {rule: (origin,) for rule in rules}


def merge(parts: Iterable[Origins]) -> dict[Rule, tuple[str, ...]]:
    """The union of the parts, in sort_rules order.

    Identical rules become one rule that keeps every origin. Networks are
    collapsed per address family: adjacent and overlapping ones are merged,
    and the result carries the origins of every network it absorbed. Nothing
    else is pruned: a domain under a wider suffix stays.
    """
    union: dict[Rule, set[str]] = {}
    for part in parts:
        for rule, origins in part.items():
            union.setdefault(rule, set()).update(origins)

    merged = {rule: origins for rule, origins in union.items() if rule.kind not in _NETWORK_KINDS}
    for kind in _NETWORK_KINDS:
        networks = [(ipaddress.ip_network(rule.value), union[rule]) for rule in union if rule.kind is kind]
        if not networks:
            continue
        # collapse_addresses yields disjoint networks in address order, so the one
        # that covers a given network is found by bisection on the first address.
        collapsed = list(ipaddress.collapse_addresses(network for network, _origins in networks))
        firsts = [int(network.network_address) for network in collapsed]
        absorbed: list[set[str]] = [set() for _network in collapsed]
        for network, origins in networks:
            absorbed[bisect.bisect_right(firsts, int(network.network_address)) - 1].update(origins)
        for network, origins in zip(collapsed, absorbed):
            merged[Rule(kind, str(network))] = origins
    return {rule: tuple(sorted(merged[rule])) for rule in sort_rules(merged)}
