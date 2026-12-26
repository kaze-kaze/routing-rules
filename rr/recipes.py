"""The recipe files under rules/: which upstream lists make up which service
and which bundle. Read strictly: anything unknown is an error, never skipped."""

from __future__ import annotations

import fnmatch
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from rr.match import parse_probe
from rr.model import Kind, Rule, RuleError
from rr.names import match_key
from rr.standard import parse_rule

# The folders of the merged and bundle layers, in display order.
FOLDERS = ("gfw", "cn", "proxy", "direct", "geoip", "ai", "streaming", "social", "games", "dev",
           "tools", "companies", "finance", "life", "news", "scholar", "network", "adult", "misc")
GEOIP_SUBFOLDERS = ("country", "isp", "cloud")
REGIONS = ("cn", "global", "none")
UPSTREAM_FILE = "upstream.toml"

_KEY = re.compile(r"[a-z0-9][a-z0-9.!-]*")
_MATCH_KEY = re.compile(r"[a-z0-9]+")
_KINDS = {kind.value: kind for kind in Kind}


def is_key(text: str) -> bool:
    """True when text can be the key of a service or bundle (without a geoip subfolder)."""
    return _KEY.fullmatch(text) is not None


@dataclass(frozen=True)
class Service:
    folder: str
    key: str
    region: str
    sources: tuple[str, ...]  # sorted, unique; [[added]] entries already folded in
    match: tuple[str, ...]  # normalized probes, in file order
    no_match: tuple[str, ...]
    formerly: tuple[str, ...] = ()  # full names kept as published copies
    auto_bundle: bool = True  # selection by region only, not explicit bundle members
    since: date | None = None  # when an unclassified service was first drafted

    @property
    def name(self) -> str:
        return f"{self.folder}/{self.key}"


@dataclass(frozen=True)
class Bundle:
    folder: str
    key: str
    services: str | None  # "cn" | "global" | None
    members: tuple[str, ...]  # sorted, unique
    without: tuple[str, ...]  # sorted, unique
    match: tuple[str, ...]
    no_match: tuple[str, ...]

    @property
    def name(self) -> str:
        return f"{self.folder}/{self.key}"

    def selects(self, service: Service) -> bool:
        """Selection by region is independent of explicitly named members."""
        return service.auto_bundle and service.folder == self.folder and service.region == self.services


@dataclass(frozen=True)
class Folder:
    id: str
    title: str
    v2fly: tuple[str, ...]  # the [draft] hints
    names: tuple[str, ...]
    services: tuple[Service, ...]  # sorted by key
    bundles: tuple[Bundle, ...]  # sorted by key


@dataclass(frozen=True)
class DraftRules:
    folder_priority: tuple[str, ...]
    generic: tuple[str, ...]
    groups: tuple[str, ...]
    ads: tuple[str, ...]
    region_cn: str
    region_global: str


@dataclass(frozen=True)
class Recipes:
    folders: tuple[Folder, ...]  # in FOLDERS order; a folder without a file is left out
    draft: DraftRules
    aliases: Mapping[str, str]  # match key -> service key
    keep: tuple[tuple[tuple[str, ...], str], ...]  # (patterns, why), in file order
    pending: tuple[tuple[str, str], ...]  # (list name, why), in file order
    markers: tuple[Rule, ...] = ()  # rules dropped from every merged and bundle rule set, in file order
    pending_since: Mapping[str, date] = field(default_factory=dict)

    def services(self) -> tuple[Service, ...]:
        """The services of every folder, sorted by name."""
        return tuple(sorted((service for folder in self.folders for service in folder.services),
                            key=lambda service: service.name))

    def bundles(self) -> tuple[Bundle, ...]:
        """The bundles of every folder, sorted by name."""
        return tuple(sorted((bundle for folder in self.folders for bundle in folder.bundles),
                            key=lambda bundle: bundle.name))

    def is_kept(self, name: str) -> bool:
        """True when a [[keep]] pattern covers this upstream list."""
        return any(fnmatch.fnmatchcase(name, pattern) for patterns, _why in self.keep for pattern in patterns)

    def service_keys(self) -> dict[str, Service]:
        """Match key, a service's own or an alias -> the service."""
        by_key = {service.key: service for service in self.services()}
        keys = {match_key(service.key): service for service in by_key.values()}
        for alias, target in self.aliases.items():
            if target in by_key:  # a missing target is only possible when read with check_aliases=False
                keys[alias] = by_key[target]
        return keys


class _Reader:
    """Typed access to one recipe file; every complaint starts with 'rules/<file>: '."""

    def __init__(self, file: str):
        self.file = file

    def fail(self, message: str) -> None:
        raise ValueError(f"rules/{self.file}: {message}")

    def keys(self, table: object, what: str, *, required: tuple[str, ...] = (),
             optional: tuple[str, ...] = (), noun: str = "key") -> dict:
        if not isinstance(table, dict):
            self.fail(f"{what} must be a table")
        for key in table:
            if key not in required and key not in optional:
                self.fail(f"{what}: unknown {noun} {key!r}")
        for key in required:
            if key not in table:
                self.fail(f"{what}: the {noun} {key!r} is missing")
        return table

    def table(self, value: object, what: str) -> dict:
        """A table whose keys are names chosen by the writer."""
        if not isinstance(value, dict):
            self.fail(f"{what} must be a table")
        return value

    def string(self, value: object, what: str) -> str:
        if not isinstance(value, str) or not value.strip():
            self.fail(f"{what} must be a string that is not empty")
        return value

    def since(self, table: Mapping, what: str) -> date | None:
        value = table.get("since")
        if value is not None and type(value) is not date:
            self.fail(f"{what}: since must be a TOML date (YYYY-MM-DD)")
        return value

    def strings(self, value: object, what: str) -> tuple[str, ...]:
        if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
            self.fail(f"{what} must be a list of strings, none of them empty")
        for item in value:
            if value.count(item) > 1:
                self.fail(f"{what} lists {item!r} twice")
        return tuple(value)

    def tables(self, value: object, what: str) -> list:
        if not isinstance(value, list):
            self.fail(f"[[{what}]] must be an array of tables")
        return value

    def upstream_names(self, value: object, what: str) -> tuple[str, ...]:
        names = self.strings(value, what)
        for name in names:
            if not name.startswith("upstream/"):
                self.fail(f"{what}: {name!r} does not start with upstream/")
        return names

    def probes(self, value: object, what: str) -> tuple[str, ...]:
        probes = []
        for text in self.strings(value, what):
            try:
                probes.append(parse_probe(text))
            except ValueError as exc:
                self.fail(f"{what}: {text!r}: {exc}")
        return tuple(probes)


def _read(rules_dir: Path, file: str) -> dict:
    try:
        return tomllib.loads((rules_dir / file).read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        raise ValueError(f"rules/{file}: not valid UTF-8") from None
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"rules/{file}: {exc}") from None


def _check_key(reader: _Reader, folder: str, what: str, key: str) -> None:
    head, slash, leaf = key.partition("/")
    if slash:
        if folder != "geoip":
            reader.fail(f"{what}: only rules/geoip.toml may use '/' in a key")
        if head not in GEOIP_SUBFOLDERS:
            reader.fail(f"{what}: {head!r} is not one of {', '.join(GEOIP_SUBFOLDERS)}")
    else:
        leaf = key
    if not _KEY.fullmatch(leaf):
        reader.fail(f"{what}: a key must look like [a-z0-9][a-z0-9.!-]*")


def _former_names(reader: _Reader, value: object, what: str) -> tuple[str, ...]:
    names = reader.strings(value, what)
    for name in names:
        folder, slash, key = name.partition("/")
        if not slash or folder not in FOLDERS:
            reader.fail(f"{what}: {name!r} must be a full name in a service folder")
        _check_key(reader, folder, f"{what}: {name!r}", key)
    return names


def _load_folder(folder: str, data: dict) -> Folder:
    reader = _Reader(f"{folder}.toml")
    reader.keys(data, "top level", required=("folder",),
                optional=("draft", "bundle", "service", "added"), noun="table")
    title = reader.string(reader.keys(data["folder"], "[folder]", required=("title",))["title"], "[folder] title")
    draft = reader.keys(data.get("draft", {}), "[draft]", optional=("v2fly", "names"))
    v2fly = reader.strings(draft.get("v2fly", []), "[draft] v2fly")
    names = reader.strings(draft.get("names", []), "[draft] names")
    for key in names:
        if not _MATCH_KEY.fullmatch(key):
            reader.fail(f"[draft] names: {key!r} is not a match key ([a-z0-9]+)")

    sources: dict[str, list[str]] = {}
    services: dict[str, Service] = {}
    for key, table in reader.table(data.get("service", {}), "[service]").items():
        what = f"service {key!r}"
        _check_key(reader, folder, what, key)
        reader.keys(table, what, required=("region", "sources"),
                    optional=("match", "no_match", "formerly", "auto_bundle", "since"))
        if table["region"] not in REGIONS:
            reader.fail(f"{what}: region must be one of {', '.join(REGIONS)}, not {table['region']!r}")
        auto_bundle = table.get("auto_bundle", True)
        if not isinstance(auto_bundle, bool):
            reader.fail(f"{what}: auto_bundle must be true or false")
        sources[key] = list(reader.upstream_names(table["sources"], f"{what}: sources"))
        services[key] = Service(
            folder=folder, key=key, region=table["region"], sources=(),
            match=reader.probes(table.get("match", []), f"{what}: match"),
            no_match=reader.probes(table.get("no_match", []), f"{what}: no_match"),
            formerly=_former_names(reader, table.get("formerly", []), f"{what}: formerly"),
            auto_bundle=auto_bundle, since=reader.since(table, what))

    bundles = []
    for key, table in reader.table(data.get("bundle", {}), "[bundle]").items():
        what = f"bundle {key!r}"
        _check_key(reader, folder, what, key)
        if key in services:
            reader.fail(f"{what}: a service of this file has the same key")
        reader.keys(table, what, optional=("services", "members", "without", "match", "no_match"))
        selected = table.get("services")
        if selected is not None and selected not in ("cn", "global"):
            reader.fail(f'{what}: services must be "cn" or "global", not {selected!r}')
        members = reader.strings(table.get("members", []), f"{what}: members")
        for member in members:
            if member.split("/", 1)[0] not in ("upstream", *FOLDERS) or "/" not in member:
                reader.fail(f"{what}: members: {member!r} starts with neither upstream/ nor a folder")
        if selected is None and not members:
            reader.fail(f"{what}: needs services or members")
        bundles.append(Bundle(
            folder=folder, key=key, services=selected, members=tuple(sorted(members)),
            without=tuple(sorted(reader.upstream_names(table.get("without", []), f"{what}: without"))),
            match=reader.probes(table.get("match", []), f"{what}: match"),
            no_match=reader.probes(table.get("no_match", []), f"{what}: no_match")))

    for index, table in enumerate(reader.tables(data.get("added", []), "added"), start=1):
        what = f"[[added]] #{index}"
        reader.keys(table, what, required=("service", "source"))
        service = reader.string(table["service"], f"{what}: service")
        (source,) = reader.upstream_names([table["source"]], f"{what}: source")
        if service not in sources:
            reader.fail(f"{what}: there is no service {service!r} in this file")
        if source in sources[service]:
            reader.fail(f"{what}: service {service!r} already has the source {source!r}")
        sources[service].append(source)

    return Folder(
        id=folder, title=title, v2fly=v2fly, names=names,
        services=tuple(replace(service, sources=tuple(sorted(sources[key])))
                       for key, service in sorted(services.items())),
        bundles=tuple(sorted(bundles, key=lambda bundle: bundle.key)))


def _marker(reader: _Reader, text: object) -> Rule:
    if not isinstance(text, str):
        reader.fail(f"[markers] drop: {text!r} is not a string")
    kind, comma, _value = text.partition(",")
    if kind not in _KINDS or not comma:
        reader.fail(f"[markers] drop: {text!r} is not a rule in the standard format (TYPE,value)")
    try:
        return parse_rule(text)
    except RuleError as exc:
        reader.fail(f"[markers] drop: {text!r}: {exc}")


def _load_upstream(data: dict) -> tuple[DraftRules, dict[str, str], tuple, tuple, dict[str, date], tuple[Rule, ...]]:
    reader = _Reader(UPSTREAM_FILE)
    reader.keys(data, "top level", required=("draft",), optional=("aliases", "keep", "pending", "markers"),
                noun="table")
    lists = ("folder_priority", "generic", "groups", "ads")
    regions = ("region_cn", "region_global")
    table = reader.keys(data["draft"], "[draft]", required=lists + regions)
    values = {key: reader.strings(table[key], f"[draft] {key}") for key in lists}
    for key in regions:
        if len(reader.string(table[key], f"[draft] {key}").split("/")) < 3 or not table[key].startswith("upstream/"):
            reader.fail(f"[draft] {key}: {table[key]!r} is not the name of an upstream list")
    for key in values["generic"]:
        if not _MATCH_KEY.fullmatch(key):
            reader.fail(f"[draft] generic: {key!r} is not a match key ([a-z0-9]+)")
    for folder in values["folder_priority"]:
        if folder not in FOLDERS or folder == "misc":
            reader.fail(f"[draft] folder_priority: {folder!r} is not a folder that services are sorted into")
    draft = DraftRules(**values, region_cn=table["region_cn"], region_global=table["region_global"])

    aliases = {}
    for key, target in sorted(reader.table(data.get("aliases", {}), "[aliases]").items()):
        if not _MATCH_KEY.fullmatch(key):
            reader.fail(f"[aliases]: {key!r} is not a match key ([a-z0-9]+)")
        aliases[key] = reader.string(target, f"[aliases] {key}")

    keep = []
    for index, item in enumerate(reader.tables(data.get("keep", []), "keep"), start=1):
        reader.keys(item, f"[[keep]] #{index}", required=("match", "why"))
        patterns = reader.upstream_names(item["match"], f"[[keep]] #{index}: match")
        if not patterns:
            reader.fail(f"[[keep]] #{index}: match must not be empty")
        keep.append((patterns, reader.string(item["why"], f"[[keep]] #{index}: why")))

    pending = []
    pending_since = {}
    waiting = set()
    for index, item in enumerate(reader.tables(data.get("pending", []), "pending"), start=1):
        reader.keys(item, f"[[pending]] #{index}", required=("list", "why"), optional=("since",))
        (name,) = reader.upstream_names([item["list"]], f"[[pending]] #{index}: list")
        if name in waiting:
            reader.fail(f"[[pending]] #{index}: {name!r} is already pending")
        waiting.add(name)
        if since := reader.since(item, f"[[pending]] #{index}"):
            pending_since[name] = since
        pending.append((name, reader.string(item["why"], f"[[pending]] #{index}: why")))

    markers = reader.keys(data.get("markers", {"drop": []}), "[markers]", required=("drop",))["drop"]
    if not isinstance(markers, list):
        reader.fail("[markers] drop must be a list of rules in the standard format")
    return draft, aliases, tuple(keep), tuple(pending), pending_since, tuple(_marker(reader, text) for text in markers)


def _check_former_names(folders: tuple[Folder, ...]) -> None:
    claimed = {service.name: "a service" for folder in folders for service in folder.services}
    claimed.update({bundle.name: "a bundle" for folder in folders for bundle in folder.bundles})
    for folder in folders:
        reader = _Reader(f"{folder.id}.toml")
        for service in folder.services:
            for name in service.formerly:
                if name in claimed:
                    reader.fail(f"service {service.key!r}: formerly: {name!r} is already used by {claimed[name]}")
                claimed[name] = f"service {service.name!r} as a former name"


def load_recipes(rules_dir: Path, *, check_aliases: bool = True) -> Recipes:
    """Read rules/upstream.toml and rules/<folder>.toml.

    Raises ValueError('rules/<file>: <reason>') on anything that is not valid.
    Files whose name starts with a dot are ignored.
    Whether the lists the recipes name exist is not checked here: that needs
    the raw layer. check_aliases=False lets an alias point at a service that
    is not there yet, for the drafting tool.
    """
    if not (rules_dir / UPSTREAM_FILE).is_file():
        raise ValueError(f"rules/{UPSTREAM_FILE}: the file is missing")
    allowed = {UPSTREAM_FILE, *(f"{folder}.toml" for folder in FOLDERS)}
    for path in sorted(rules_dir.iterdir()):
        if path.name.startswith(".") and path.is_file():
            continue  # not a recipe: .DS_Store, an editor's swap file, what a killed write_draft left behind
        if path.name not in allowed or not path.is_file():
            raise ValueError(f"rules/{path.name}: does not belong here; "
                             f"only {UPSTREAM_FILE} and one <folder>.toml per folder do")

    # Each file on its own first, then what only shows across files.
    draft, aliases, keep, pending, pending_since, markers = _load_upstream(_read(rules_dir, UPSTREAM_FILE))
    folders = tuple(_load_folder(folder, _read(rules_dir, f"{folder}.toml"))
                    for folder in FOLDERS if (rules_dir / f"{folder}.toml").is_file())

    owners: dict[str, Service] = {}
    by_key: dict[str, Service] = {}
    hinted: dict[str, str] = {}
    for folder in folders:
        for service in folder.services:
            key = match_key(service.key)
            if key in owners:
                raise ValueError(f"rules/{folder.id}.toml: service {service.key!r} has the match key {key!r}, "
                                 f"the same as {owners[key].name}")
            owners[key] = by_key[service.key] = service
        for key in folder.names:
            if key in hinted:
                raise ValueError(f"rules/{folder.id}.toml: [draft] names: {key!r} is also in rules/{hinted[key]}.toml")
            hinted[key] = folder.id
        if folder.v2fly and folder.id not in draft.folder_priority:
            raise ValueError(f"rules/{folder.id}.toml: [draft] v2fly is set, but {folder.id!r} is not in "
                             f"folder_priority of rules/{UPSTREAM_FILE}")
    for alias, target in aliases.items():
        if alias in owners:
            raise ValueError(f"rules/{UPSTREAM_FILE}: [aliases]: {alias!r} is already the match key of "
                             f"{owners[alias].name}")
        if check_aliases and target not in by_key:
            raise ValueError(f"rules/{UPSTREAM_FILE}: [aliases]: {alias!r} points to {target!r}, "
                             "which is not a service")
    _check_former_names(folders)
    return Recipes(folders=folders, draft=draft, aliases=aliases, keep=keep, pending=pending,
                   pending_since=pending_since, markers=markers)
