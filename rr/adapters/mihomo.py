"""mihomo (Clash.Meta) classical rule provider, text format."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from rr.adapters import AdapterOutput, emit_text
from rr.model import Kind, Rule, RuleSet

NAME = "mihomo"
_IP_KINDS = frozenset({Kind.IP_CIDR, Kind.IP_CIDR6, Kind.IP_ASN})
_TYPE_NAMES = {Kind.DEST_PORT: "DST-PORT"}  # where mihomo spells a type differently


def _line(rule: Rule) -> str:
    suffix = ",no-resolve" if rule.kind in _IP_KINDS else ""
    return f"{_TYPE_NAMES.get(rule.kind, rule.kind.value)},{rule.value}{suffix}"


def emit_all(rulesets: Sequence[RuleSet], licenses: Mapping[str, str]) -> AdapterOutput:
    return emit_text(NAME, rulesets, licenses, _line)
