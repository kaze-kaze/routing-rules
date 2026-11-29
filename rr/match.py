"""Which rules match a host. The one yardstick for recipe assertions and for
checking that an exclusion took effect: the semantics follow the programs."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable

from rr.model import Kind, Rule, RuleError, make_rule, sort_rules
from rr.wildcard import wildcard_to_regex


def parse_probe(text: str) -> str:
    """Normalize a domain or an IP address to test rules with. Raises ValueError otherwise."""
    try:
        return str(ipaddress.ip_address(text.strip()))
    except ValueError:
        pass
    try:
        return make_rule(Kind.DOMAIN, text).value
    except RuleError as exc:
        raise ValueError(f"not a domain or an IP address: {exc}") from None


class Matcher:
    """An index over rules. Kinds that need more than a host name never match."""

    def __init__(self, rules: Iterable[Rule]) -> None:
        ordered = sort_rules(rules)
        self._rank = {rule: index for index, rule in enumerate(ordered)}
        self._exact: dict[str, Rule] = {}
        self._suffix: dict[str, Rule] = {}
        self._keywords: list[Rule] = []
        self._wildcards: list[tuple[re.Pattern[str], Rule]] = []
        self._regexes: list[tuple[re.Pattern[str], Rule]] = []
        self._networks: dict[int, list[tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, Rule]]] = {4: [], 6: []}
        unevaluated = []
        for rule in ordered:
            if rule.kind is Kind.DOMAIN:
                self._exact[rule.value] = rule
            elif rule.kind is Kind.DOMAIN_SUFFIX:
                self._suffix[rule.value] = rule
            elif rule.kind is Kind.DOMAIN_KEYWORD:
                self._keywords.append(rule)
            elif rule.kind is Kind.DOMAIN_WILDCARD:
                self._wildcards.append((re.compile(wildcard_to_regex(rule.value)), rule))
            elif rule.kind is Kind.DOMAIN_REGEX:
                try:
                    self._regexes.append((re.compile(rule.value), rule))
                except (re.error, RecursionError, OverflowError):
                    unevaluated.append(rule)  # written for Go's regexp; never guess what it matches
            elif rule.kind in (Kind.IP_CIDR, Kind.IP_CIDR6):
                network = ipaddress.ip_network(rule.value)
                self._networks[network.version].append((network, rule))
        self.unevaluated: tuple[Rule, ...] = tuple(unevaluated)

    def hits(self, probe: str) -> tuple[Rule, ...]:
        """Every rule that matches the probe, in sort_rules order. probe comes from parse_probe."""
        try:
            address = ipaddress.ip_address(probe)
        except ValueError:
            found = self._domain_hits(probe)
        else:
            found = [rule for network, rule in self._networks[address.version] if address in network]
        return tuple(sorted(found, key=self._rank.__getitem__))

    def _domain_hits(self, probe: str) -> list[Rule]:
        found = []
        if probe in self._exact:
            found.append(self._exact[probe])
        labels = probe.split(".")
        for start in range(len(labels)):  # the whole name first, then every parent, on label boundaries
            suffix = ".".join(labels[start:])
            if suffix in self._suffix:
                found.append(self._suffix[suffix])
        found.extend(rule for rule in self._keywords if rule.value in probe)
        found.extend(rule for pattern, rule in self._wildcards if pattern.fullmatch(probe))
        found.extend(rule for pattern, rule in self._regexes if pattern.search(probe))
        return found
