"""Adapters turn standard rule sets into the files of one program.

An adapter reads RuleSet objects only; it never looks at upstream files.
Rules a program cannot express are left out of its file and counted, so the
catalog can show what is missing where.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from rr.model import Kind, Rule, RuleSet


@dataclass
class AdapterOutput:
    files: dict[str, bytes] = field(default_factory=dict)  # path under the output root -> content
    refs: dict[str, dict] = field(default_factory=dict)  # rule set name -> how to reference it
    omitted: dict[str, dict[str, int]] = field(default_factory=dict)  # rule set name -> {kind: count}


K = Kind
# Which rule types each program can express (official documentation, 2026-11-29).
CAPS: dict[str, frozenset[Kind]] = {
    "surge": frozenset(Kind) - {K.DOMAIN_REGEX},
    "mihomo": frozenset({K.DOMAIN, K.DOMAIN_SUFFIX, K.DOMAIN_KEYWORD, K.DOMAIN_WILDCARD, K.DOMAIN_REGEX,
                         K.IP_CIDR, K.IP_CIDR6, K.IP_ASN, K.PROCESS_NAME, K.DEST_PORT}),
    "sing-box": frozenset({K.DOMAIN, K.DOMAIN_SUFFIX, K.DOMAIN_KEYWORD, K.DOMAIN_WILDCARD, K.DOMAIN_REGEX,
                           K.IP_CIDR, K.IP_CIDR6, K.PROCESS_NAME, K.DEST_PORT}),
    "xray": frozenset({K.DOMAIN, K.DOMAIN_SUFFIX, K.DOMAIN_KEYWORD, K.DOMAIN_WILDCARD, K.DOMAIN_REGEX,
                       K.IP_CIDR, K.IP_CIDR6}),
}


def split_supported(rs: RuleSet, caps: frozenset[Kind]) -> tuple[tuple[Rule, ...], dict[str, int]]:
    """Return (rules the program can express, {kind: count} of the ones it cannot)."""
    kept = tuple(rule for rule in rs.rules if rule.kind in caps)
    omitted = {kind: count for kind, count in rs.counts().items() if Kind(kind) not in caps}
    return kept, omitted


def is_pattern(value: str) -> bool:
    """True when a value uses the wildcard characters '*' or '?'."""
    return "*" in value or "?" in value


def count_omitted(omitted: Mapping[str, int], kind: Kind, count: int) -> dict[str, int]:
    """omitted with count more rules of kind, still in kind declaration order."""
    merged = {**omitted, kind.value: omitted.get(kind.value, 0) + count}
    return {item.value: merged[item.value] for item in Kind if merged.get(item.value)}


def text_header(rs: RuleSet, license: str, count: int) -> str:
    """Comment header of a text rule file; count is the number of rules written to this file."""
    if rs.credits:
        return f"# name: {rs.name}\n# sources: {rs.sources_line()}\n# rules: {count}\n"
    return (f"# name: {rs.name}\n# origin: {rs.source}:{rs.origin}\n"
            f"# license: {license}\n# rules: {count}\n")


def emit_text(adapter: str, rulesets: Sequence[RuleSet], licenses: Mapping[str, str],
              line: Callable[[Rule], str]) -> AdapterOutput:
    """Shared by the text adapters: one '<adapter>/<name>.list' per rule set, one rule per line."""
    out = AdapterOutput()
    for rs in rulesets:
        kept, omitted = split_supported(rs, CAPS[adapter])
        if omitted:
            out.omitted[rs.name] = omitted
        if not kept:
            continue
        path = f"{adapter}/{rs.name}.list"
        body = "".join(line(rule) + "\n" for rule in kept)
        out.files[path] = (text_header(rs, rs.license_in(licenses), len(kept)) + body).encode()
        out.refs[rs.name] = {"path": path}
    return out


# The shared pieces above must be defined before the adapter modules are imported.
from rr.adapters import mihomo, singbox, surge, xray  # noqa: E402,F401
