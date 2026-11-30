"""Read and write the standard format: one 'TYPE,value' rule per line. An IP
rule that must not make a program look a host name up ends in ',no-resolve'."""

from __future__ import annotations

from rr.model import IP_KINDS, NO_RESOLVE, Kind, ParseError, Rule, RuleError, RuleSet, make_rule, sort_rules

_KINDS = {kind.value: kind for kind in Kind}


def dump_standard(rs: RuleSet, *, license: str) -> str:
    lines = [f"# name: {rs.name}", f"# layer: {rs.layer}"]
    if rs.credits:
        lines.append(f"# sources: {rs.sources_line()}")
    else:
        lines += [f"# origin: {rs.source}:{rs.origin}", f"# license: {license}"]
    lines.append(f"# rules: {len(rs.rules)}")
    lines.extend(map(str, rs.rules))
    return "\n".join(lines) + "\n"


def parse_rule(text: str) -> Rule:
    """One line of the standard format. Raises RuleError on anything it does not know."""
    kind_text, comma, value = text.partition(",")
    if kind_text not in _KINDS:
        raise RuleError(f"unknown rule type {kind_text!r}")
    if not comma:
        raise RuleError(f"missing value after {kind_text!r}")
    kind, no_resolve = _KINDS[kind_text], False
    if kind in IP_KINDS:  # no IP value has a comma in it, so what follows one is the option
        head, option, tail = value.rpartition(",")
        if option and tail.strip() == NO_RESOLVE:
            value, no_resolve = head, True
    return make_rule(kind, value, no_resolve=no_resolve)


def load_standard(text: str, where: str) -> tuple[Rule, ...]:
    """Parse standard-format text. Raises ParseError on anything it does not know."""
    rules = []
    for number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            rules.append(parse_rule(line))
        except RuleError as exc:
            raise ParseError(where, number, str(exc)) from None
    return sort_rules(rules)
