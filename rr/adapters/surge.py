"""Surge rule set text."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from rr.adapters import AdapterOutput, emit_text
from rr.model import Kind, Rule, RuleSet

NAME = "surge"
_IP_KINDS = frozenset({Kind.IP_CIDR, Kind.IP_CIDR6, Kind.IP_ASN})


def _line(rule: Rule) -> str:
    # IP rules never trigger a DNS lookup on their own.
    suffix = ",no-resolve" if rule.kind in _IP_KINDS else ""
    return f"{rule.kind.value},{rule.value}{suffix}"


def emit_all(rulesets: Sequence[RuleSet], licenses: Mapping[str, str]) -> AdapterOutput:
    return emit_text(NAME, rulesets, licenses, _line)
