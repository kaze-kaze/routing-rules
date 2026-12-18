"""Surge rule sets split in two: a domain set and a rule set, text format.

  surge-domainset/<name>.list  for DOMAIN-SET  'example.com' for DOMAIN, '.example.com' for DOMAIN-SUFFIX
  surge-ruleset/<name>.list    for RULE-SET    every other rule, written as in surge/<name>.list

A DOMAIN-SET file is a plain list of host names, simpler to read and to
reuse. Current Surge indexes the domains of a RULE-SET too, so the split is
about the format, not speed or memory (manual.nssurge.com/rules/ruleset.html,
Performance).

Every rule set gets both files, those without rules included: a
configuration names them by a fixed pattern and cannot know which of them
would be missing. What Surge cannot express is counted under the rule set
file, so the two files and what is counted add up to the whole rule set.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from rr.adapters import CAPS, AdapterOutput, split_supported, surge, text_header
from rr.model import Kind, Rule, RuleSet

DOMAINSET = "surge-domainset"
RULESET = "surge-ruleset"
NAMES = (DOMAINSET, RULESET)
_DOMAIN_KINDS = (Kind.DOMAIN, Kind.DOMAIN_SUFFIX)


def _domain(rule: Rule) -> str:
    # A leading '.' matches the domain itself and every name under it, as DOMAIN-SUFFIX does.
    return f".{rule.value}" if rule.kind is Kind.DOMAIN_SUFFIX else rule.value


def emit_all(rulesets: Sequence[RuleSet], licenses: Mapping[str, str]) -> dict[str, AdapterOutput]:
    """One output per file kind, keyed by NAMES."""
    outputs = {name: AdapterOutput() for name in NAMES}
    for rs in rulesets:
        kept, omitted = split_supported(rs, CAPS[surge.NAME])
        domains = [_domain(rule) for rule in kept if rule.kind in _DOMAIN_KINDS]
        rest = [str(rule) for rule in kept if rule.kind not in _DOMAIN_KINDS]
        for name, lines in ((DOMAINSET, domains), (RULESET, rest)):
            path = f"{name}/{rs.name}.list"
            body = "".join(f"{item}\n" for item in lines)
            outputs[name].files[path] = (text_header(rs, rs.license_in(licenses), len(lines)) + body).encode()
            outputs[name].refs[rs.name] = {"path": path, "rules": len(lines)}
        if omitted:
            outputs[RULESET].omitted[rs.name] = omitted
    return outputs
