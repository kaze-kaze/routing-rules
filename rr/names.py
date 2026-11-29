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
