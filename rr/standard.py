"""Read and write the standard format: one 'TYPE,value' rule per line."""

from __future__ import annotations

from rr.model import Kind, ParseError, Rule, RuleError, RuleSet, make_rule, sort_rules

_KINDS = {kind.value: kind for kind in Kind}


def dump_standard(rs: RuleSet, *, license: str) -> str:
    lines = [f"# name: {rs.name}", f"# layer: {rs.layer}"]
    if rs.credits:
        lines.append(f"# sources: {rs.sources_line()}")
    else:
        lines += [f"# origin: {rs.source}:{rs.origin}", f"# license: {license}"]
    lines.append(f"# rules: {len(rs.rules)}")
    lines.extend(f"{rule.kind.value},{rule.value}" for rule in rs.rules)
    return "\n".join(lines) + "\n"


def load_standard(text: str, where: str) -> tuple[Rule, ...]:
    """Parse standard-format text. Raises ParseError on anything it does not know."""
    rules = []
    for number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        kind_text, comma, value = line.partition(",")
        if kind_text not in _KINDS:
            raise ParseError(where, number, f"unknown rule type {kind_text!r}")
        if not comma:
            raise ParseError(where, number, f"missing value after {kind_text!r}")
        try:
            rules.append(make_rule(_KINDS[kind_text], value))
        except RuleError as exc:
            raise ParseError(where, number, str(exc)) from None
    return sort_rules(rules)
