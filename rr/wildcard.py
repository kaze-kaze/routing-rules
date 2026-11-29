"""Turn a DOMAIN-WILDCARD pattern into a regular expression, for programs
that have regex matching but no wildcard rule type."""

from __future__ import annotations

_ESCAPED = frozenset("\\.+()[]{}|^$")


def wildcard_to_regex(pattern: str) -> str:
    """'*' matches any run of characters, '?' exactly one; the match is anchored at both ends."""
    parts = []
    for char in pattern:
        if char == "*":
            parts.append(".*")
        elif char == "?":
            parts.append(".")
        elif char in _ESCAPED:
            parts.append("\\" + char)
        else:
            parts.append(char)
    return "^" + "".join(parts) + "$"
