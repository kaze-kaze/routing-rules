"""mihomo rule providers split by behavior, text format: three files per rule set.

  mihomo-domain/<name>.list     behavior: domain     'example.com' for DOMAIN, '+.example.com' for DOMAIN-SUFFIX
  mihomo-ipcidr/<name>.list     behavior: ipcidr     one network per line
  mihomo-classical/<name>.list  behavior: classical  every other rule, written as in mihomo/<name>.list

mihomo builds a domain or ipcidr provider into a set that is searched at
once; a classical one is a list of rule objects tried one by one. A large
rule set split this way takes far less memory and time.

Every rule set gets all three files, those without rules included: a
configuration names them by a fixed pattern and cannot know which of them
would be missing.

Stash reads these files too, so they hold nothing Stash does not know: a
process name with wildcards, which mihomo spells PROCESS-NAME-WILDCARD, is
left out. Whatever none of the three files holds is counted under the
classical one. A network written both ways upstream, with and without
no-resolve, is one line in the ipcidr file; the line merged away is counted
under the ipcidr one, so the three files and what is counted add up to the
whole rule set.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from rr.adapters import CAPS, AdapterOutput, count_omitted, is_pattern, mihomo, split_supported, text_header
from rr.model import NETWORK_KINDS, Kind, Rule, RuleSet

DOMAIN = "mihomo-domain"
IPCIDR = "mihomo-ipcidr"
CLASSICAL = "mihomo-classical"
NAMES = (DOMAIN, IPCIDR, CLASSICAL)
_DOMAIN_KINDS = (Kind.DOMAIN, Kind.DOMAIN_SUFFIX)


def _domain(rule: Rule) -> str:
    # '+.' matches the domain itself and every name under it, as DOMAIN-SUFFIX does.
    return f"+.{rule.value}" if rule.kind is Kind.DOMAIN_SUFFIX else rule.value


def emit_all(rulesets: Sequence[RuleSet], licenses: Mapping[str, str]) -> dict[str, AdapterOutput]:
    """One output per behavior, keyed by NAMES."""
    outputs = {name: AdapterOutput() for name in NAMES}
    for rs in rulesets:
        kept, omitted = split_supported(rs, CAPS[mihomo.NAME])
        domains: list[str] = []
        networks: dict[str, None] = {}  # an ordered set: the two spellings of one network are one line here
        merged: dict[str, int] = {}  # {kind: count} of the lines that went into another one that way
        rest: list[str] = []
        wildcards = 0
        for rule in kept:
            if rule.kind in _DOMAIN_KINDS:
                domains.append(_domain(rule))
            elif rule.kind in NETWORK_KINDS:
                # An ipcidr file cannot say no-resolve; the line that references it says it for the whole set.
                if rule.value in networks:
                    merged = count_omitted(merged, rule.kind, 1)
                networks[rule.value] = None
            elif rule.kind is Kind.PROCESS_NAME and is_pattern(rule.value):
                wildcards += 1
            else:
                rest.append(mihomo.line(rule))
        if wildcards:
            omitted = count_omitted(omitted, Kind.PROCESS_NAME, wildcards)
        for name, lines in ((DOMAIN, domains), (IPCIDR, list(networks)), (CLASSICAL, rest)):
            path = f"{name}/{rs.name}.list"
            body = "".join(f"{item}\n" for item in lines)
            outputs[name].files[path] = (text_header(rs, rs.license_in(licenses), len(lines)) + body).encode()
            outputs[name].refs[rs.name] = {"path": path, "rules": len(lines)}
        if merged:
            outputs[IPCIDR].omitted[rs.name] = merged
        if omitted:
            outputs[CLASSICAL].omitted[rs.name] = omitted
    return outputs
