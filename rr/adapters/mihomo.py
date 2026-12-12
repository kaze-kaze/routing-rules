"""mihomo (Clash.Meta) classical rule provider, text format."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from rr.adapters import AdapterOutput, emit_text, is_pattern
from rr.model import NO_RESOLVE, Kind, Rule, RuleSet

NAME = "mihomo"
_TYPE_NAMES = {Kind.DEST_PORT: "DST-PORT"}  # where mihomo spells a type differently


def line(rule: Rule) -> str:
    """One rule as a line of a classical text file."""
    if rule.kind is Kind.PROCESS_NAME and is_pattern(rule.value):
        # PROCESS-NAME is an exact match in mihomo; patterns have a rule type of their own.
        return f"PROCESS-NAME-WILDCARD,{rule.value}"
    # mihomo spells the option as Surge does; an IP rule carries it when upstream said so, and only then.
    suffix = f",{NO_RESOLVE}" if rule.no_resolve else ""
    return f"{_TYPE_NAMES.get(rule.kind, rule.kind.value)},{rule.value}{suffix}"


def emit_all(rulesets: Sequence[RuleSet], licenses: Mapping[str, str]) -> AdapterOutput:
    return emit_text(NAME, rulesets, licenses, line)
