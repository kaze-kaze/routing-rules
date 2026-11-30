"""Surge rule set text."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from rr.adapters import AdapterOutput, emit_text
from rr.model import RuleSet

NAME = "surge"


def emit_all(rulesets: Sequence[RuleSet], licenses: Mapping[str, str]) -> AdapterOutput:
    # The standard format is Surge's own: an IP rule says no-resolve when upstream said so, and only then.
    return emit_text(NAME, rulesets, licenses, str)
