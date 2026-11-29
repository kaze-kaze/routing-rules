"""Upstream parsers and the registry that maps a parser name to its function."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from typing import NamedTuple

from rr.model import Rule


class ParseResult(NamedTuple):
    rules: tuple[Rule, ...]  # already passed through sort_rules
    notes: dict[str, int]  # counts of lines that were not taken in; {} when none


def numbered_lines(text: str) -> Iterator[tuple[int, str]]:
    """Yield (1-based line number, stripped line) for every non-blank line.

    A leading BOM is dropped and CRLF is handled like LF, so every parser sees
    the same lines whatever the upstream file's encoding quirks are.
    """
    for number, line in enumerate(text.removeprefix("﻿").splitlines(), start=1):
        line = line.strip()
        if line:
            yield number, line


# ParseResult and numbered_lines must be defined before the submodules are imported.
from rr.parsers import cidr, dnsmasq, domainset, gfwlist, surge, v2fly  # noqa: E402

FILE_PARSERS: dict[str, Callable[[str, str], ParseResult]] = {
    "surge": surge.parse,
    "domainset": domainset.parse,
    "dnsmasq": dnsmasq.parse,
    "cidr": cidr.parse,
    "gfwlist": gfwlist.parse,
}

# Parsers that need a whole directory at once: name -> parse_dir(files, where).
DIR_PARSERS: dict[str, Callable[[Mapping[str, str], str], dict[str, ParseResult]]] = {
    "v2fly": v2fly.parse_dir,
}
