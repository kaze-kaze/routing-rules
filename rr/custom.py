"""The user's own additions and exclusions under custom/."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from rr.model import Rule
from rr.standard import load_standard

CUSTOM_LICENSE = "AGPL-3.0"  # the user's own rules carry this repository's license
_SUFFIX = ".list"


@dataclass(frozen=True)
class Custom:
    add: Mapping[str, tuple[Rule, ...]]  # rule set name -> rules from custom/add/<name>.list
    exclude: Mapping[str, tuple[Rule, ...]]  # rule set name -> lines from custom/exclude/<name>.list
    # rule set name -> lines from custom/drop/<name>.list
    drop: Mapping[str, tuple[Rule, ...]] = field(default_factory=dict)


def load_custom(custom_dir: Path) -> Custom:
    """Read custom/add/**/<name>.list, custom/exclude/**/<name>.list and custom/drop/**/<name>.list
    (standard format).

    A missing directory is an empty Custom. Any other file than those and
    custom/README.md is a ValueError('custom/<path>: ...'); a bad line is a
    ParseError located at 'custom/<path>'. Files whose name starts with a dot
    are ignored.
    """
    found: dict[str, dict[str, tuple[Rule, ...]]] = {"add": {}, "exclude": {}, "drop": {}}
    if not custom_dir.is_dir():
        return Custom(add={}, exclude={}, drop={})
    files = sorted((Path(dirpath) / filename).relative_to(custom_dir).as_posix()
                   for dirpath, _dirnames, filenames in os.walk(custom_dir) for filename in filenames)
    for rel in files:
        if rel == "README.md" or rel.rsplit("/", 1)[-1].startswith("."):
            continue  # hidden files (.DS_Store, .gitkeep, an editor's swap file) are nobody's rules
        kind, slash, rest = rel.partition("/")
        if kind not in found or not slash or not rest.endswith(_SUFFIX) or rest == _SUFFIX:
            raise ValueError(f"custom/{rel}: does not belong here; only README.md, "
                             f"add/<rule set>{_SUFFIX}, exclude/<rule set>{_SUFFIX} "
                             f"and drop/<rule set>{_SUFFIX} do")
        try:
            text = (custom_dir / rel).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise ValueError(f"custom/{rel}: not valid UTF-8") from None
        found[kind][rest.removesuffix(_SUFFIX)] = load_standard(text, f"custom/{rel}")
    return Custom(add=found["add"], exclude=found["exclude"], drop=found["drop"])
