"""Merging rule lists: the union, with every rule remembering where it comes from."""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable, Mapping
from typing import TypeVar

from rr.model import NETWORK_KINDS, Kind, Rule, sort_rules

Origins = Mapping[Rule, tuple[str, ...]]  # rule -> names of the lists it comes from, sorted, unique
Network = ipaddress.IPv4Network | ipaddress.IPv6Network
_T = TypeVar("_T")


def tag(rules: Iterable[Rule], origin: str) -> dict[Rule, tuple[str, ...]]:
    """Every given rule, coming from this one origin."""
    return {rule: (origin,) for rule in rules}


def network_key(network: Network) -> tuple[int, int]:
    """What a network is found by in the mapping covering() looks into."""
    return int(network.network_address), network.prefixlen


def covering(network: Network, wider: Mapping[tuple[int, int], _T]) -> _T | None:
    """What wider holds for the network itself or for the smallest network around it; None when it has neither."""
    address, bits = int(network.network_address), network.max_prefixlen
    for prefix in range(network.prefixlen, -1, -1):
        found = wider.get((address >> (bits - prefix) << (bits - prefix), prefix))
        if found is not None:
            return found
    return None


def _collapsed(networks: Iterable[tuple[Network, set[str]]]) -> dict[tuple[int, int], tuple[Network, set[str]]]:
    """Adjacent and overlapping networks merged; each result carries the origins of all it absorbed."""
    networks = list(networks)
    result = {network_key(network): (network, set())
              for network in ipaddress.collapse_addresses(network for network, _origins in networks)}
    for network, origins in networks:
        covering(network, result)[1].update(origins)
    return result


def merge(parts: Iterable[Origins]) -> dict[Rule, tuple[str, ...]]:
    """The union of the parts, in sort_rules order.

    Identical rules become one rule that keeps every origin. A union keeps
    what matches more requests, and an IP rule that resolves matches every
    request its no-resolve spelling does. So:

    - Networks are collapsed per address family and per spelling: adjacent
      and overlapping ones are merged, and the result carries the origins of
      every network it absorbed. A resolving network and a no-resolve one
      next to it stay two rules.
    - A no-resolve network that lies inside a resolving one says nothing
      more. It is dropped, and its origins go to the network that covers it.
      One that reaches beyond the resolving networks stays whole.
    - Of the two spellings of one AS number the resolving one stays.

    Both before and after, the same addresses are matched for a request whose
    address is known, and the same for one that has to be looked up. Nothing
    else is pruned: a domain under a wider suffix stays.
    """
    union: dict[Rule, set[str]] = {}
    for part in parts:
        for rule, origins in part.items():
            union.setdefault(rule, set()).update(origins)

    merged: dict[Rule, set[str]] = {}
    networks: dict[tuple[Kind, bool], list[tuple[Network, set[str]]]] = {}
    for rule, origins in union.items():
        if rule.kind in NETWORK_KINDS:
            networks.setdefault((rule.kind, rule.no_resolve), []).append((ipaddress.ip_network(rule.value), origins))
            continue
        if rule.kind is Kind.IP_ASN and rule.no_resolve and (resolving := Rule(rule.kind, rule.value)) in union:
            rule = resolving
        merged.setdefault(rule, set()).update(origins)
    for kind in NETWORK_KINDS:
        resolving = _collapsed(networks.get((kind, False), ()))
        for network, origins in _collapsed(networks.get((kind, True), ())).values():
            cover = covering(network, resolving)
            if cover is None:
                merged[Rule(kind, str(network), True)] = origins
            else:
                cover[1].update(origins)
        for network, origins in resolving.values():
            merged[Rule(kind, str(network))] = origins
    return {rule: tuple(sorted(merged[rule])) for rule in sort_rules(merged)}
