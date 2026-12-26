"""The drafting tool: finds a place for every upstream list no recipe mentions
yet. It only ever appends to the files under rules/; what a person wrote
there is never changed."""

from __future__ import annotations

import fnmatch
import os
import re
import shutil
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from rr.names import match_key
from rr.parsers.v2fly import Include, include_graph
from rr.rawlayer import BuildError, RawLayer
from rr.recipes import FOLDERS, UPSTREAM_FILE, Recipes, is_key, load_recipes
from rr.sources import Source, list_files

WHY_GROUP = "v2fly group list; add it to a bundle or to [[keep]]"
WHY_GENERIC = "generic name; place it by hand"
WHY_VARIANT = "attribute variant"
WHY_ADS = "ads or telemetry only"
WHY_EMPTY = "empty list; place it when it has rules"
WHY_KEY = "its name cannot be used as a key; place it by hand"
WHY_TAKEN = "its key is taken in the folder it belongs to; place it by hand"

_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")
_LOAD_ERROR = re.compile(r"(rules/[^:]+): (.*)", re.DOTALL)

Graph = Mapping[str, Sequence[Include]]


@dataclass(frozen=True)
class DraftResult:
    appends: Mapping[str, str]  # file name under rules/ -> text to append; only files that change
    actions: tuple[str, ...]  # one line per decision, sorted


@dataclass
class _NewService:
    folder: str
    key: str
    region: str
    sources: list[str] = field(default_factory=list)


def _quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _table_key(key: str) -> str:
    return key if _BARE_KEY.fullmatch(key) else _quote(key)


def _reach(graph: Graph, starts: Sequence[str], *, filtered: bool) -> frozenset[str]:
    """The start lists and everything they include, directly or not."""
    seen: set[str] = set()
    todo = [name for name in starts if name in graph]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        for include in graph.get(name, ()):
            if include.filtered and not filtered:
                continue
            # A category that borrowed only an app's ads is not a home for
            # that app. Keep regional filters and negative filters like @-ads.
            if include.required.intersection(("ads", "telemetry")):
                continue
            todo.append(include.target)
    return frozenset(seen)


def upstream_folders(recipes: Recipes, graphs: Mapping[str, Graph]) -> dict[str, tuple[str, ...]]:
    """All folder claims on each list, in the same order used for new services.

    Record the upstream evidence separately from manual choices. This way a
    change upstream remains visible even when the service stays put.
    """
    roots = {folder.id: folder.v2fly for folder in recipes.folders}
    claims: dict[str, list[str]] = {}
    for source, graph in graphs.items():
        for folder in recipes.draft.folder_priority:
            for leaf in _reach(graph, roots.get(folder, ()), filtered=True):
                claims.setdefault(f"upstream/{source}/{leaf}", []).append(folder)
    return {name: tuple(claims[name]) for name in sorted(claims)}


def draft(recipes: Recipes, raw: RawLayer, graphs: Mapping[str, Graph], *, today: date | None = None) -> DraftResult:
    """Decide where every upstream list that is not placed yet goes.

    graphs: source id -> include graph, one entry per source that uses the
    v2fly parser. Lists of those sources are handled first, so that a service
    exists before the lists other sources have for it arrive. Reads and
    writes no file.
    """
    rules = {rs.name: frozenset(rs.rules) for rs in raw.rulesets}
    placed = {name for name, _why in recipes.pending}
    for service in recipes.services():
        placed.update(service.sources)
    for bundle in recipes.bundles():
        placed.update(bundle.members)
        placed.update(bundle.without)
    new = [name for name in sorted([*rules, *raw.empty]) if name not in placed and not recipes.is_kept(name)]

    folders = {folder.id: folder for folder in recipes.folders}
    by_key = {service.key: service for service in recipes.services()}
    own = {match_key(key): service for key, service in by_key.items()}
    bundle_keys = {match_key(bundle.key) for bundle in recipes.bundles()}
    hinted = {key: folder.id for folder in recipes.folders for key in folder.names}
    taken = {folder.id: {service.key for service in folder.services} | {bundle.key for bundle in folder.bundles}
             for folder in recipes.folders}
    for service in recipes.services():
        for former in service.formerly:
            folder, key = former.split("/", 1)
            if folder in taken:
                taken[folder].add(key)
    region_cn = rules.get(recipes.draft.region_cn, frozenset())
    region_global = rules.get(recipes.draft.region_global, frozenset())

    created: dict[str, _NewService] = {}  # match key -> service made in this run
    created_by_key: dict[str, _NewService] = {}
    added: list[tuple[str, str, str]] = []  # (folder, service key, source)
    keep: list[tuple[str, str]] = []
    pending: list[tuple[str, str]] = []
    actions: list[str] = []
    claims = upstream_folders(recipes, graphs)
    ads = {source: _reach(graph, recipes.draft.ads, filtered=False) for source, graph in graphs.items()}

    def pend(name: str, why: str) -> None:
        pending.append((name, why))
        actions.append(f"pending {name} ({why})")

    def region_of(name: str) -> str:
        """By the rules of the list: how many are in the cn list, how many in the global one."""
        inside_cn, inside_global = len(rules[name] & region_cn), len(rules[name] & region_global)
        if inside_cn > inside_global:
            return "cn"
        if inside_global > inside_cn:
            return "global"
        return "cn" if inside_cn else "none"

    def place(name: str) -> None:
        source, leaf = name.split("/")[1], name.rsplit("/", 1)[-1]
        from_graph = source in graphs
        if from_graph and "@" in leaf:
            return pend(name, WHY_VARIANT)
        try:
            key = match_key(name)
        except ValueError:
            return pend(name, WHY_KEY)

        # 1. A service of this name, or one the alias table names: the list joins it.
        if key in recipes.aliases:
            target = recipes.aliases[key]
            if target not in by_key and target not in created_by_key:
                raise ValueError(f"alias {key} points to {target!r}, which is not a service")
            service = by_key.get(target) or created_by_key[target]
        else:
            service = own.get(key) or created.get(key)
        if isinstance(service, _NewService):
            service.sources.append(name)
            actions.append(f"source {name} -> {service.folder}/{service.key}")
            return None
        if service is not None:
            added.append((service.folder, service.key, name))
            actions.append(f"source {name} -> {service.name}")
            return None

        # 2. and 3. Lists that are not one service: a person decides.
        if from_graph and any(fnmatch.fnmatchcase(leaf, pattern) for pattern in recipes.draft.groups):
            return pend(name, WHY_GROUP)
        if key in recipes.draft.generic or key in bundle_keys:
            return pend(name, WHY_GENERIC)
        if name not in rules:
            return pend(name, WHY_EMPTY)

        # 4. A new service. Where it lives: the folder that asked for the name, else the
        # first folder in priority order whose v2fly lists lead to it, else misc.
        folder = hinted.get(key)
        if folder is None and from_graph:
            folder = next(iter(claims.get(name, ())), None)
            if folder is None and leaf in ads[source]:
                keep.append((name, WHY_ADS))
                actions.append(f"keep {name} ({WHY_ADS})")
                return None
        folder = folder or "misc"
        if folder not in folders:
            raise ValueError(f"rules/{folder}.toml does not exist; create it with a [folder] table first")
        service_key = leaf.replace("_", "-")
        if not is_key(service_key):
            return pend(name, WHY_KEY)
        if service_key in taken[folder]:
            return pend(name, WHY_TAKEN)
        taken[folder].add(service_key)
        created[key] = created_by_key[service_key] = _NewService(
            folder, service_key, region_of(name) if from_graph else "none", [name])
        actions.append(f"new service {folder}/{service_key} <- {name}")
        return None

    def is_alias(name: str) -> bool:
        try:
            return match_key(name) in recipes.aliases
        except ValueError:
            return False

    # Lists of the sources with an include graph first; in each group, the lists
    # that only join another service through the alias table come last.
    for name in sorted(new, key=lambda name: (name.split("/")[1] not in graphs, is_alias(name), name)):
        place(name)

    blocks: dict[str, list[str]] = {}
    since = f"since = {today.isoformat()}\n" if today else ""
    for service in sorted(created.values(), key=lambda service: (service.folder, service.key)):
        sources = ", ".join(_quote(source) for source in sorted(service.sources))
        date_line = since if service.folder == "misc" else ""
        blocks.setdefault(f"{service.folder}.toml", []).append(
            f"\n[service.{_table_key(service.key)}]\nregion = {_quote(service.region)}\nsources = [{sources}]\n{date_line}")
    for folder, service_key, source in sorted(added):
        blocks.setdefault(f"{folder}.toml", []).append(
            f"\n[[added]]\nservice = {_quote(service_key)}\nsource = {_quote(source)}\n")
    for name, why in sorted(keep):
        blocks.setdefault(UPSTREAM_FILE, []).append(f"\n[[keep]]\nmatch = [{_quote(name)}]\nwhy = {_quote(why)}\n")
    for name, why in sorted(pending):
        blocks.setdefault(UPSTREAM_FILE, []).append(f"\n[[pending]]\nlist = {_quote(name)}\nwhy = {_quote(why)}\n{since}")
    return DraftResult(appends={file: "".join(parts) for file, parts in blocks.items()},
                       actions=tuple(sorted(actions)))


def _scratch(target: Path) -> Path:
    """Where the new text of a recipe file is written before it replaces the file.
    The name starts with a dot, so load_recipes does not take it for a recipe."""
    return target.with_name(f".{target.name}.tmp")


def write_draft(rules_dir: Path, result: DraftResult) -> None:
    """Append the drafted text to the recipe files; nothing already there is rewritten.

    The result is first read back from a copy. When a file would no longer
    load, ValueError is raised and no recipe file is touched.
    """
    for file in (UPSTREAM_FILE, *(f"{folder}.toml" for folder in FOLDERS)):
        _scratch(rules_dir / file).unlink(missing_ok=True)  # left by a run that was killed half-way
    texts = {file: (rules_dir / file).read_bytes() + text.encode() for file, text in result.appends.items()}
    with tempfile.TemporaryDirectory() as tmp:
        trial = Path(tmp) / "rules"
        shutil.copytree(rules_dir, trial)
        for file, data in texts.items():
            (trial / file).write_bytes(data)
        try:
            load_recipes(trial, check_aliases=False)
        except ValueError as exc:
            found = _LOAD_ERROR.fullmatch(str(exc))
            where, reason = found.groups() if found else ("rules/", str(exc))
            raise ValueError(f"{where} cannot be appended to as it is written: {reason}") from None
    for file, data in texts.items():
        target = rules_dir / file
        scratch = _scratch(target)
        scratch.write_bytes(data)
        shutil.copymode(target, scratch)
        os.replace(scratch, target)


def load_graphs(sources: Sequence[Source], upstream_dir: Path) -> dict[str, dict[str, tuple[Include, ...]]]:
    """The include graph of every source that uses the v2fly parser."""
    graphs = {}
    for source in sources:
        for spec in source.lists:
            if spec.parser != "v2fly":
                continue
            if source.id in graphs:
                raise BuildError(f"source {source.id} has more than one list group with the v2fly parser")
            prefix = f"{spec.root}/" if spec.root else ""
            try:
                files = {rel: (upstream_dir / source.id / (prefix + rel)).read_text(encoding="utf-8")
                         for rel in list_files(upstream_dir / source.id, spec)}
            except UnicodeDecodeError:
                raise BuildError(f"{source.id}:{spec.root}: a file is not valid UTF-8") from None
            graphs[source.id] = include_graph(files, f"{source.id}:{spec.root}")
    return graphs
