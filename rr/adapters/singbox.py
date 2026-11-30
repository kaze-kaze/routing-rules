"""sing-box rule set source files (JSON, version 2). The binary .srs files are
compiled from these by the official sing-box, not here."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence

from rr.adapters import CAPS, AdapterOutput, count_omitted, is_pattern, split_supported, without_no_resolve
from rr.model import Kind, Rule, RuleSet
from rr.wildcard import wildcard_to_regex

NAME = "sing-box"


def _document(rules: Sequence[Rule]) -> dict:
    values: dict[Kind, list[str]] = {kind: [] for kind in Kind}
    for rule in rules:
        values[rule.kind].append(rule.value)
    ports = values[Kind.DEST_PORT]
    # Inside one rule object the domain and IP keys are alternatives, but
    # process_name and port would have to match as well. So each of the three
    # groups gets its own object; the objects themselves are alternatives.
    groups = [
        {"domain": values[Kind.DOMAIN],
         "domain_suffix": values[Kind.DOMAIN_SUFFIX],
         "domain_keyword": values[Kind.DOMAIN_KEYWORD],
         "domain_regex": [wildcard_to_regex(value) for value in values[Kind.DOMAIN_WILDCARD]]
                         + values[Kind.DOMAIN_REGEX],
         "ip_cidr": values[Kind.IP_CIDR] + values[Kind.IP_CIDR6]},
        {"process_name": values[Kind.PROCESS_NAME]},
        {"port": [int(port) for port in ports if "-" not in port],
         "port_range": [port.replace("-", ":") for port in ports if "-" in port]},
    ]
    groups = [{key: value for key, value in group.items() if value} for group in groups]
    return {"version": 2, "rules": [group for group in groups if group]}


def emit_all(rulesets: Sequence[RuleSet], licenses: Mapping[str, str]) -> AdapterOutput:
    out = AdapterOutput()
    for rs in rulesets:
        kept, omitted = split_supported(rs, CAPS[NAME])
        # process_name is an exact match in sing-box: a name with wildcards would be a rule that never fires.
        patterns = {rule for rule in kept if rule.kind is Kind.PROCESS_NAME and is_pattern(rule.value)}
        if patterns:
            kept = tuple(rule for rule in kept if rule not in patterns)
            omitted = count_omitted(omitted, Kind.PROCESS_NAME, len(patterns))
        if omitted:
            out.omitted[rs.name] = omitted
        if not kept:
            continue
        path = f"{NAME}/{rs.name}.json"
        text = json.dumps(_document(without_no_resolve(rs, kept)), ensure_ascii=False, indent=2) + "\n"
        out.files[path] = text.encode()
        out.refs[rs.name] = {"path": path, "binary": f"{NAME}/{rs.name}.srs"}
    return out
