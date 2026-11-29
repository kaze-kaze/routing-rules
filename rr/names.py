"""Turn upstream list names into the names used in this repository."""

from __future__ import annotations

import re

_ALLOWED = frozenset("abcdefghijklmnopqrstuvwxyz0123456789._!@_-")


def normalize_segment(raw: str) -> str:
    """Normalize one path segment of a name. Raises ValueError if nothing is left."""
    value = raw.lower().replace("+", "-plus")
    value = re.sub(r"\s+", "-", value)
    value = "".join(char for char in value if char in _ALLOWED)
    value = re.sub(r"-{2,}", "-", value)
    value = value.strip("-.")
    if not value:
        raise ValueError(f"name {raw!r} is empty after normalization")
    return value


def raw_name(source_id: str, rel_path: str) -> str:
    """Name of a raw-layer rule set. rel_path uses '/' and has no file extension."""
    segments = (normalize_segment(segment) for segment in rel_path.split("/"))
    return "upstream/" + source_id + "/" + "/".join(segments)


def match_key(name: str) -> str:
    """What two lists of the same service have in common: the last segment of
    the name with only [a-z0-9] kept. Raises ValueError if nothing is left."""
    key = re.sub(r"[^a-z0-9]", "", name.rsplit("/", 1)[-1])
    if not key:
        raise ValueError(f"name {name!r} has no letters or digits in its last segment")
    return key
