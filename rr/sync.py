"""May a build made from new upstream snapshots be published without anyone looking?

The daily workflow takes new snapshots, builds, and asks this module to
compare the result with the build the release branch serves. Everything here
works on what is passed in or already on disk: no network, no git.
"""

from __future__ import annotations

import heapq
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from rr.catalog import LAYER_LABELS, NOTHING
from rr.match import Matcher
from rr.model import Kind, RuleError
from rr.standard import parse_rule

# Exit codes of `python3 -m rr sync-check`. The workflow branches on them, so
# ABNORMAL must be a code nothing else exits with: a crash is 1, wrong usage is 2.
PASS = 0
ABNORMAL = 3

SHOWN_CHANGES = 20  # rows in the table of the largest changes
SHOWN_NAMES = 100   # names in a list of rule sets, new wide rules, and problems in the conclusion
SHOWN_RULES = 10    # rules shown of what came, and of what went, where that was beyond a limit
SHOWN_SETS = 5      # rule sets named for one new wide rule

# A rule is very wide when it is one of these. One such rule can change where a whole address
# family or a whole top-level domain goes without moving any count, so a new one is looked at.
WIDE_IPV4 = 8      # an IPv4 network with a prefix shorter than this
WIDE_IPV6 = 16     # an IPv6 network with a prefix shorter than this
WIDE_KEYWORD = 3   # a keyword of fewer characters than this
WIDE_HITS = 2      # a keyword, a wildcard or a regular expression that matches this many of the probes
# Host names that have nothing in common: no registrable domain twice, and two each of the
# largest top-level domains, so that a pattern for "everything under .com" is seen.
WIDE_PROBES = ("www.google.com", "store.steampowered.com", "cdn.cloudflare.net", "static.akamaized.net",
               "en.wikipedia.org", "mirrors.kernel.org", "news.sina.com.cn", "www.gov.cn", "api.github.io",
               "bbc.co.uk", "shop.rakuten.co.jp", "mail.yandex.ru")
_KIND_NAMES = frozenset(kind.value for kind in Kind)
_WIDE_KINDS = frozenset(kind.value for kind in (Kind.IP_CIDR, Kind.IP_CIDR6, Kind.DOMAIN_SUFFIX, Kind.DOMAIN_KEYWORD,
                                                Kind.DOMAIN_WILDCARD, Kind.DOMAIN_REGEX))
_LAYERS = dict(LAYER_LABELS)

PENDING_BRANCH = "sync/pending"  # where the workflow puts a sync that a person has to look at
# The steps of the workflow that may fail between the fetch and the comparison, in the order they run.
STAGES = (("draft", "给新清单归位（`python3 -m rr draft`）"),
          ("test", "测试"),
          ("build", "构建（`python3 -m rr build --with-binaries`）"),
          ("verify", "核对成品（`python3 -m rr verify`）"))
OUTCOMES = ("success", "failure", "cancelled", "skipped")  # of a workflow step
TAIL_LINES = 40      # of the output of a failed stage that go into the note
TAIL_WIDTH = 300     # characters of one such line
NOTE_LIMIT = 60_000  # characters; GitHub refuses a pull request or issue body of more than 65536
_SUBJECT_WIDTH = 72

# What `python3 -m rr sync-pushed` and `sync-published` print; the workflow branches on these words.
PUSHED, REFUSED, MOVED = "pushed", "refused", "moved"
PUBLISHED, UNDERWAY, MISSING = "published", "underway", "missing"
BUILD_BRANCH = "main"
BOT = "app/github-actions"  # what gh calls the account the token of a workflow acts as
# A build started for a pull request tests and never publishes; these two do.
_PUBLISHING_EVENTS = frozenset({"push", "workflow_dispatch"})
_COMMIT_ID = re.compile(r"[0-9a-f]{40}")

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
# Nothing that looks like a credential leaves in a note, whatever a failing tool printed.
_SECRETS = ((re.compile(r"://[^/@\s]+@"), "://<credentials>@"),
            (re.compile(r"\b(?:gh[opsur]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"), "<token>"))


class SyncError(Exception):
    """A file the comparison needs is missing or is not what it should be."""


@dataclass(frozen=True)
class Limits:
    """How far a number of rules may move away from the published one before a person has to look."""
    max_drop: float = 10.0    # percent
    max_growth: float = 30.0  # percent
    # A change of fewer rules than this never counts. The smallest bundles hold a
    # handful of rules, so one service more or less is already a large share of them.
    min_change: int = 20

    def broken_by(self, old: int, new: int) -> float | None:
        """The limit, in percent, that going from old to new rules is beyond; None when it is within both."""
        delta = new - old
        if abs(delta) < self.min_change:
            return None
        if delta < 0 and -delta * 100 > self.max_drop * old:
            return self.max_drop
        if delta > 0 and delta * 100 > self.max_growth * old:
            return self.max_growth
        return None

    def removed_beyond(self, old: int, removed: int) -> bool:
        """True when this many of the old rules being gone is beyond the limit, whatever came instead."""
        return removed >= self.min_change and removed * 100 > self.max_drop * old

    def added_beyond(self, old: int, added: int) -> bool:
        """True when this many rules the old ones did not have is beyond the limit, whatever went."""
        return added >= self.min_change and added * 100 > self.max_growth * old


@dataclass(frozen=True)
class Snapshot:
    """What one build says about itself, as far as the comparison needs it."""
    schema: int                             # of catalog.json
    main_commit: str | None                 # the commit of this repository it was built from
    totals: Mapping[str, int]               # rule set -> number of rules
    layers: Mapping[str, str]               # rule set -> "upstream", "merged" or "bundle"
    sources: Mapping[str, str]              # rule set of the raw layer -> id of its source
    empty: frozenset[str]                   # lists without rules; no rule set is made for them
    commits: Mapping[str, tuple[str, str]]  # source id -> (repository, commit)
    # rule set -> every address the catalog gives out for it: its files, and its categories in the
    # Xray files as 'xray/<file>:<category>'
    artifacts: Mapping[str, frozenset[str]] = field(default_factory=dict)
    aliases: Mapping[str, str] = field(default_factory=dict)  # former name -> current name
    upstream_folders: Mapping[str, tuple[str, ...]] | None = None  # absent in older catalogs


@dataclass(frozen=True)
class SourceChange:
    id: str
    repo: str
    old_commit: str | None  # None: the published build does not have this source
    new_commit: str | None  # None: this build does not have it
    old_total: int | None   # rules in its raw rule sets; None like the commit
    new_total: int | None
    added: int | None = None    # rules of its raw rule sets that are new; None when rules were not compared
    removed: int | None = None  # and those that are gone


@dataclass(frozen=True)
class Change:
    """A rule set both builds have, with other rules or a different number of them."""
    name: str
    old: int
    new: int
    added: int | None = None    # rules only this build has; None when rules were not compared
    removed: int | None = None  # rules only the published build has


@dataclass(frozen=True)
class Wide:
    """A very wide rule that is new in this build."""
    line: str                  # the rule, as its line in the standard format
    why: str                   # what makes it very wide
    names: tuple[str, ...]     # the rule sets it is new in, sorted
    new_sets: frozenset[str]   # those of them the published build does not have at all


@dataclass(frozen=True)
class Churn:
    """A source or a bundle whose rules came or went beyond a limit."""
    subject: str                                   # '来源 a' or '全集 ai/ai'
    added: int
    removed: int
    added_sample: tuple[tuple[str, str], ...]      # (rule set, rule), the first SHOWN_RULES
    removed_sample: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Comparison:
    baseline: Snapshot | None                # None: nothing is published yet
    current: Snapshot
    limits: Limits
    sources: tuple[SourceChange, ...]        # in the order of this build; those that are gone come last
    added: tuple[str, ...]                   # rule sets only this build has, sorted
    removed: tuple[str, ...]                 # rule sets only the published build has, sorted
    changed: tuple[Change, ...]              # the largest change first
    pending: tuple[tuple[str, str], ...]     # (list, why) of the lists that are waiting for a place since this build
    problems: tuple[str, ...]                # what a person has to look at, one sentence each
    # (rule set both builds have, its addresses only the published build has), sorted
    lost: tuple[tuple[str, tuple[str, ...]], ...] = ()
    contents: bool = False                   # the rules themselves were compared, not only their number
    wide: tuple[Wide, ...] = ()              # sorted by rule
    churned: tuple[Churn, ...] = ()          # in the order of the problems they are named in

    @property
    def passes(self) -> bool:
        return not self.problems


def _artifacts(name: str, formats: object) -> frozenset[str]:
    """Every address the catalog gives out for one rule set.

    A program that cannot express any rule of a rule set is given no file for
    it, so a rule set can keep its name and still lose an address.
    """
    if formats is None:
        return frozenset()
    if not isinstance(formats, dict) or not all(isinstance(entry, dict) for entry in formats.values()):
        raise SyncError(f"catalog.json: {name} does not say properly which files it has")
    found = set()
    for entry in formats.values():
        for key in ("path", "binary"):
            if key in entry:
                if not isinstance(entry[key], str):
                    raise SyncError(f"catalog.json: {name} names a file that is not a path")
                found.add(entry[key])
        for key in ("site", "ip"):  # a category inside one of the two Xray files
            if key in entry:
                part = entry[key]
                if not isinstance(part, dict) or not isinstance(part.get("file"), str) \
                        or not isinstance(part.get("tag"), str):
                    raise SyncError(f"catalog.json: {name} names an Xray category without file or tag")
                found.add(f"xray/{part['file']}:{part['tag']}")
    return frozenset(found)


def read_snapshot(catalog: object, manifest: object) -> Snapshot:
    """Reduce the catalog.json and manifest.json of one build. Catalogs of schema 1 and 2 are read.

    Schema 1 is from before the merged and bundle layers: every rule set in it
    belongs to the raw layer, whether it says so or not.
    """
    if not isinstance(catalog, dict) or catalog.get("schema") not in (1, 2):
        raise SyncError("catalog.json is not a catalog of schema 1 or 2")
    schema, entries, empty = catalog["schema"], catalog.get("rulesets"), catalog.get("empty")
    if not isinstance(entries, list) or not isinstance(empty, list) \
            or not all(isinstance(name, str) for name in empty):
        raise SyncError("catalog.json: 'rulesets' and 'empty' must be lists")
    totals: dict[str, int] = {}
    layers: dict[str, str] = {}
    sources: dict[str, str] = {}
    artifacts: dict[str, frozenset[str]] = {}
    aliases: dict[str, str] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise SyncError("catalog.json: a rule set has no name")
        name, total = entry["name"], entry.get("total")
        layer = entry.get("layer", "upstream" if schema == 1 else None)
        if type(total) is not int or total < 0:
            raise SyncError(f"catalog.json: {name} does not say how many rules it has")
        if layer not in _LAYERS:
            raise SyncError(f"catalog.json: {name} is in no known layer")
        if name in totals:
            raise SyncError(f"catalog.json: {name} is listed twice")
        totals[name], layers[name] = total, layer
        if "alias_of" in entry:
            target = entry["alias_of"]
            if layer != "merged" or not isinstance(target, str):
                raise SyncError(f"catalog.json: {name} has an invalid alias_of")
            aliases[name] = target
        artifacts[name] = _artifacts(name, entry.get("formats"))
        if layer == "upstream":
            parts = name.split("/")
            source = entry.get("source", parts[1] if len(parts) > 2 else None)
            if not isinstance(source, str):
                raise SyncError(f"catalog.json: {name} does not say which source it is from")
            sources[name] = source
    for name, target in aliases.items():
        if layers.get(target) != "merged" or target in aliases or totals[name] != totals[target]:
            raise SyncError(f"catalog.json: {name} does not describe the same service as {target}")
    report = catalog.get("report", {})
    if not isinstance(report, dict):
        raise SyncError("catalog.json: expected a report object")
    claims = report.get("upstream_folders")
    if claims is not None:
        if not isinstance(claims, dict) or not all(
                isinstance(name, str) and isinstance(folders, list)
                and all(isinstance(folder, str) for folder in folders) for name, folders in claims.items()):
            raise SyncError("catalog.json: invalid report.upstream_folders")
        claims = {name: tuple(folders) for name, folders in claims.items()}
    if not isinstance(manifest, dict) or not isinstance(manifest.get("sources"), dict):
        raise SyncError("manifest.json is not a manifest")
    commits = {}
    for source, entry in manifest["sources"].items():
        if not isinstance(entry, dict) or not isinstance(entry.get("repo"), str) \
                or not isinstance(entry.get("commit"), str):
            raise SyncError(f"manifest.json: source {source} has no repository or no commit")
        commits[source] = (entry["repo"], entry["commit"])
    main_commit = manifest.get("main_commit")
    return Snapshot(schema=schema, main_commit=main_commit if isinstance(main_commit, str) else None,
                    totals=totals, layers=layers, sources=sources, empty=frozenset(empty), commits=commits,
                    artifacts=artifacts, aliases=aliases, upstream_folders=claims)


def load_snapshot(directory: Path) -> Snapshot | None:
    """The build whose catalog.json and manifest.json are in a directory.

    None when neither file is there: there is no such build. Whether that
    may mean "nothing was published yet" is for the caller to say. One of the
    two alone is an error, and so is a file that cannot be used: a baseline
    that was only half fetched must not look like a first publish.
    """
    paths = (directory / "catalog.json", directory / "manifest.json")
    missing = [path for path in paths if not path.is_file()]
    if len(missing) == len(paths):
        return None
    if missing:
        raise SyncError(f"{directory}: {missing[0].name} is missing")
    loaded = []
    for path in paths:
        try:
            loaded.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            raise SyncError(f"{path}: cannot be read: {exc}") from None
    try:
        return read_snapshot(*loaded)
    except SyncError as exc:
        raise SyncError(f"{directory}: {exc}") from None


RuleReader = Callable[[str], frozenset[str]]  # rule set -> its rules, as lines of the standard format


def rule_reader(directory: Path, snapshot: Snapshot) -> RuleReader | None:
    """How to read the rules of a rule set of the build in a directory; None when it has no standard files.

    What is read must be what the catalog of that build describes: a file
    that is missing, or holds another number of rules, is an error. A
    baseline that was only half fetched must not look like rules removed.
    """
    root = directory / "standard"
    if not root.is_dir():
        return None

    def read(name: str) -> frozenset[str]:
        path = root / f"{name}.list"
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise SyncError(f"{path}: the catalog lists {name}, but its standard file cannot be read: {exc}") from None
        rules = frozenset(line for line in text.splitlines() if line and not line.startswith("#"))
        if len(rules) != snapshot.totals[name]:
            raise SyncError(f"{path}: holds {len(rules)} rules, but the catalog says {name} "
                            f"has {snapshot.totals[name]}")
        return rules

    return read


def wide_reason(line: str) -> str | None:
    """Why a rule, given as its line in the standard format, is very wide; None when it is not.

    Judged on the rule alone: networks by their prefix, suffixes and keywords
    by their length, and keywords, wildcards and regular expressions by
    matching them against host names that have nothing in common: a keyword
    like "com" is long enough and still found in several of them. A regular
    expression that cannot be evaluated here is wide: nobody can say what it
    reaches. Kinds whose reach cannot be told offline at all (an AS number, a
    logical rule) are never called wide.
    """
    kind, comma, value = line.partition(",")
    if kind not in _KIND_NAMES or not comma:
        raise SyncError(f"{line!r} is not a rule in the standard format")
    if kind not in _WIDE_KINDS or (kind == Kind.DOMAIN_SUFFIX.value and "." in value):
        return None  # most rules end here, unparsed
    try:
        rule = parse_rule(line)
    except RuleError as exc:
        raise SyncError(f"{line!r} is not a rule in the standard format: {exc}") from None
    if rule.kind is Kind.IP_CIDR:
        return f"IPv4 前缀短于 /{WIDE_IPV4}" if int(rule.value.rpartition("/")[2]) < WIDE_IPV4 else None
    if rule.kind is Kind.IP_CIDR6:
        return f"IPv6 前缀短于 /{WIDE_IPV6}" if int(rule.value.rpartition("/")[2]) < WIDE_IPV6 else None
    if rule.kind is Kind.DOMAIN_SUFFIX:
        return "只有一段的域名后缀，整个顶级域都算"
    if rule.kind is Kind.DOMAIN_KEYWORD and len(rule.value) < WIDE_KEYWORD:
        return f"关键字不到 {WIDE_KEYWORD} 个字符"
    matcher = Matcher([rule])
    if matcher.unevaluated:
        return "这条正则在这里求不了值，判断不了它能命中什么"
    hit = [probe for probe in WIDE_PROBES if matcher.hits(probe)]
    return f"能命中互不相干的域名，比如 {hit[0]} 和 {hit[1]}" if len(hit) >= WIDE_HITS else None


def _source_totals(snapshot: Snapshot) -> dict[str, int]:
    """Rules in the raw rule sets of every source, in the order of the manifest."""
    totals = dict.fromkeys(snapshot.commits, 0)
    for name, source in snapshot.sources.items():
        totals[source] = totals.get(source, 0) + snapshot.totals[name]
    return totals


def _repo(source: str, *snapshots: Snapshot) -> str:
    """The repository of a source, from the first build that names it; '' when none does."""
    return next((snapshot.commits[source][0] for snapshot in snapshots if source in snapshot.commits), "")


def _commit(source: str, snapshot: Snapshot) -> str | None:
    return snapshot.commits[source][1] if source in snapshot.commits else None


def _percent(value: float) -> str:
    return f"{value:g}%"


def _moved(old: int, new: int) -> str:
    """'少了 10.58%（1040 → 930，少 110 条）'"""
    delta = new - old
    word = "少" if delta < 0 else "多"
    share = f" {abs(delta) * 100 / old:.2f}%" if old else ""
    return f"{word}了{share}（{old} → {new}，{word} {abs(delta)} 条）"


def _gone(name: str, baseline: Snapshot, current: Snapshot) -> str:
    """'原料，线上 40 条', and why when the list is still upstream."""
    text = f"{_LAYERS[baseline.layers[name]]}，线上 {baseline.totals[name]} 条"
    if name in current.empty:
        text += "；上游的清单还在，但里面已经没有规则"
    return text


class _Tally:
    """Rules that came and went, counted; the first few of each are kept to be shown."""

    def __init__(self) -> None:
        self.added = self.removed = 0
        self.added_sample: list[tuple[str, str]] = []
        self.removed_sample: list[tuple[str, str]] = []

    def count(self, name: str, came: frozenset[str], went: frozenset[str]) -> None:
        self.added += len(came)
        self.removed += len(went)
        for sample, rules in ((self.added_sample, came), (self.removed_sample, went)):
            room = SHOWN_RULES - len(sample)
            if room > 0 and rules:
                sample.extend((name, line) for line in heapq.nsmallest(room, rules))

    def churn(self, subject: str) -> Churn:
        return Churn(subject, self.added, self.removed, tuple(self.added_sample), tuple(self.removed_sample))


def _beyond(subject: str, what: str, old: int, new: int, tally: _Tally, limits: Limits) -> list[str]:
    """The problems of one source or bundle, judged by the rules that really came and went."""
    def share(part: int) -> str:
        # A source whose lists were all empty is published with no rules: there is no share of nothing.
        return f"是线上 {old} 条的 {part * 100 / old:.2f}%" if old else "线上原来一条也没有"

    problems = []
    if limits.removed_beyond(old, tally.removed):
        problems.append(f"{subject} 的{what}被删掉了 {tally.removed} 条，{share(tally.removed)}，"
                        f"超过 {_percent(limits.max_drop)} 的上限（同时新增 {tally.added} 条，总数 {old} → {new}）")
    if limits.added_beyond(old, tally.added):
        problems.append(f"{subject} 的{what}新增了 {tally.added} 条，{share(tally.added)}，"
                        f"超过 {_percent(limits.max_growth)} 的上限（同时删掉 {tally.removed} 条，总数 {old} → {new}）")
    return problems


def _wide_problem(found: Wide) -> str:
    names = "、".join(name + ("（新的规则集）" if name in found.new_sets else "") for name in found.names[:SHOWN_SETS])
    more = f" 等 {len(found.names)} 份规则集" if len(found.names) > SHOWN_SETS else ""
    return f"新出现了范围极大的规则 {_code(found.line)}（{found.why}）：在 {names}{more}"


def compare(baseline: Snapshot | None, current: Snapshot, *, pending: Sequence[tuple[str, str]] = (),
            limits: Limits = Limits(), baseline_rules: RuleReader | None = None,
            current_rules: RuleReader | None = None) -> Comparison:
    """Compare this build with the published one and name what a person has to look at.

    A person has to look when the raw rules of one source, or the rules of one
    bundle, moved beyond the limits, and when a published rule set of any
    layer, or one of the files of a rule set that stays, is not there any
    more: its address would stop working for whoever uses it. pending is what
    the recipes list as waiting for a place.

    With the rules of both builds (see rule_reader) the limits are applied to
    the rules that really went and came, so a source or a bundle whose content
    was swapped is seen although its count hardly moved. And every rule that
    is new in a rule set of any layer is asked whether it is very wide (see
    wide_reason): one that is has to be looked at, also in a rule set that is
    new as a whole. Without the rules of the published build only the counts
    are compared.
    """
    new_totals = _source_totals(current)
    if baseline is None:
        sources = tuple(SourceChange(source, _repo(source, current), None, _commit(source, current), None, total)
                        for source, total in new_totals.items())
        return Comparison(baseline=None, current=current, limits=limits, sources=sources, added=(), removed=(),
                          changed=(), pending=tuple(pending), problems=())

    old_totals = _source_totals(baseline)
    both = sorted(set(baseline.totals) & set(current.totals))
    removed = tuple(sorted(set(baseline.totals) - set(current.totals)))
    contents = baseline_rules is not None and current_rules is not None
    per_set: dict[str, _Tally] = {}       # rule set both builds have -> what came and went
    per_source: dict[str, _Tally] = {}    # source -> the same over its raw rule sets
    wide: dict[str, tuple[str, list[str]]] = {}  # very wide rule -> (why, the rule sets it is new in)
    if contents:
        nothing: frozenset[str] = frozenset()
        for name in sorted(current.totals):
            rules = current_rules(name)
            published = baseline_rules(name) if name in baseline.totals else nothing
            if target := current.aliases.get(name):
                if rules != current_rules(target):
                    raise SyncError(f"standard: former address {name} differs from {target}")
                # Still check the old address on the first move or a retarget.
                # Afterwards the two names have identical changes and wide rules.
                if baseline.aliases.get(name) == target and published == baseline_rules(target):
                    continue
            came, went = rules - published, published - rules
            for line in came:
                why = wide_reason(line)
                if why is not None:
                    wide.setdefault(line, (why, []))[1].append(name)
            if name in baseline.totals:
                per_set[name] = _Tally()
                per_set[name].count(name, came, went)
            if current.layers[name] == "upstream":
                per_source.setdefault(current.sources[name], _Tally()).count(name, came, went)
        for name in removed:
            if baseline.layers[name] == "upstream":
                per_source.setdefault(baseline.sources[name], _Tally()).count(name, nothing, baseline_rules(name))

    problems: list[str] = []
    churned: list[Churn] = []

    def judge(subject: str, what: str, old: int, new: int, tally: _Tally | None) -> None:
        # The rules that really came and went are the stricter measure: a count cannot fall by more
        # rules than were removed. The count alone is what is left when the rules were not compared.
        found = _beyond(subject, what, old, new, tally, limits) if tally is not None else []
        if found:
            churned.append(tally.churn(subject))
        elif (limit := limits.broken_by(old, new)) is not None:
            found = [f"{subject} 的{what}{'总数' if what == '原料规则' else '数'}{_moved(old, new)}，"
                     f"超过 {_percent(limit)} 的上限"]
        problems.extend(found)

    sources = []
    for source in [*new_totals, *(source for source in old_totals if source not in new_totals)]:
        old, new = old_totals.get(source), new_totals.get(source)
        tally = per_source.get(source, _Tally()) if contents else None
        known = tally is not None and old is not None and new is not None
        sources.append(SourceChange(source, _repo(source, current, baseline), _commit(source, baseline),
                                    _commit(source, current), old, new,
                                    tally.added if known else None, tally.removed if known else None))
        if old is not None and new is not None:
            judge(f"来源 {source}", "原料规则", old, new, tally)

    for name in both:
        if baseline.layers[name] == current.layers[name] == "bundle":
            judge(f"全集 {name}", "规则", baseline.totals[name], current.totals[name], per_set.get(name))
    found_wide = tuple(Wide(line, why, tuple(names), frozenset(names) - set(baseline.totals))
                       for line, (why, names) in sorted(wide.items()))
    problems.extend(map(_wide_problem, found_wide))
    problems.extend(f"规则集 {name} 不见了（{_gone(name, baseline, current)}）" for name in removed)
    nothing_lost: frozenset[str] = frozenset()
    lost = tuple((name, tuple(sorted(gone))) for name in both
                 if (gone := baseline.artifacts.get(name, nothing_lost) - current.artifacts.get(name, nothing_lost)))
    problems.extend(f"规则集 {name} 还在，但不再生成这些文件：{'、'.join(addresses)}" for name, addresses in lost)

    if contents:
        changed = [Change(name, baseline.totals[name], current.totals[name], tally.added, tally.removed)
                   for name, tally in per_set.items() if tally.added or tally.removed]
        changed.sort(key=lambda change: (-(change.added + change.removed), change.name))
    else:
        changed = [Change(name, baseline.totals[name], current.totals[name]) for name in both
                   if baseline.totals[name] != current.totals[name]
                   and not (name in current.aliases and baseline.aliases.get(name) == current.aliases[name])]
        changed.sort(key=lambda change: (-abs(change.new - change.old), change.name))
    known = set(baseline.totals) | baseline.empty
    return Comparison(baseline=baseline, current=current, limits=limits, sources=tuple(sources),
                      added=tuple(sorted(set(current.totals) - set(baseline.totals))), removed=removed,
                      changed=tuple(changed), pending=tuple(item for item in pending if item[0] not in known),
                      problems=tuple(problems), lost=lost, contents=contents, wide=found_wide,
                      churned=tuple(churned))


def _code(text: str) -> str:
    """A name as inline code that is safe inside a table cell."""
    return "`" + text.replace("|", "\\|") + "`"


def _short(commit: str | None) -> str:
    return _code(commit[:12]) if commit else "没有记录"


def _built_from(snapshot: Snapshot) -> str:
    return f"构建自 {_short(snapshot.main_commit)}" if snapshot.main_commit else "没有记下构建自哪个提交"


def _delta(old: int, new: int) -> str:
    """'-10（-0.96%）'; '0' when nothing changed."""
    delta = new - old
    if not delta:
        return "0"
    return f"{delta:+d}（{delta * 100 / old:+.2f}%）" if old else f"{delta:+d}"


def _commits(source: SourceChange) -> str:
    if source.old_commit is None:
        return f"新来源，{_short(source.new_commit)}"
    if source.new_commit is None:
        return f"{_short(source.old_commit)} → 没有了"
    if source.old_commit == source.new_commit:
        return f"{_short(source.new_commit)}（没变）"
    text = f"{_short(source.old_commit)} → {_short(source.new_commit)}"
    if not source.repo:
        return text
    return f"[{text}](https://github.com/{source.repo}/compare/{source.old_commit}...{source.new_commit})"


def _names(names: Sequence[str], describe) -> list[str]:
    """A list of rule sets, cut after SHOWN_NAMES; describe(name) is what goes in the brackets."""
    if not names:
        return [NOTHING]
    lines = [f"- {_code(name)}（{describe(name)}）" for name in names[:SHOWN_NAMES]]
    if len(names) > SHOWN_NAMES:
        lines.append(f"- ……另有 {len(names) - SHOWN_NAMES} 份没有列出")
    return lines


def _per_layer(names: Sequence[str], layers: Mapping[str, str]) -> str:
    """'共 3 份（原料 2、合成 1、全集 0）。'"""
    counts = "、".join(f"{label} {sum(1 for name in names if layers[name] == layer)}"
                      for layer, label in LAYER_LABELS)
    return f"共 {len(names)} 份（{counts}）。"


def render_report(result: Comparison, *, extra: Sequence[str] = ()) -> str:
    """The comparison as Markdown, for the person who decides. The conclusion comes last."""
    baseline, current, limits = result.baseline, result.current, result.limits
    lines = ["## 上游同步检查", ""]
    if baseline is None:
        lines += ["线上还没有发布过，没有可以比较的版本。", "", "### 各来源", "",
                  "| 来源 | 上游提交 | 原料规则数 |", "|---|---|---|"]
        lines.extend(f"| {source.id} | {_short(source.new_commit)} | {source.new_total} |"
                     for source in result.sources)
    else:
        lines += [f"比较的两边：线上正在发布的版本（{_built_from(baseline)}）和这一版（{_built_from(current)}）。"
                  "下面的“线上”都指前者。"]
        if baseline.schema < 2:
            lines += ["", f"线上的目录是第 {baseline.schema} 版，只有原料层，没有全集可以比较："
                          "这次只检查了各来源的规则总数和消失的规则集。"]
        if not result.contents:
            lines += ["", "线上的版本没有带标准文件（`standard/`），这次没有逐条比较规则的增删，只比较了条数；"
                          "也没有检查新出现的范围极大的规则。"]
        # Two more columns when the rules themselves were compared.
        came_and_went, two_more = (" 新增 | 删掉 |", "---|---|") if result.contents else ("", "")
        lines += ["", "### 各来源", "", "只统计原料层。", "",
                  f"| 来源 | 上游提交 | 原料规则数 | 变化 |{came_and_went}", "|---|---|---|---|" + two_more]
        for source in result.sources:
            old, new = source.old_total, source.new_total
            if old is None or new is None:
                count, delta = str(new if old is None else old), "新来源" if old is None else "没有了"
            else:
                count, delta = (str(new) if old == new else f"{old} → {new}"), _delta(old, new)
            row = f"| {source.id} | {_commits(source)} | {count} | {delta} |"
            if result.contents:
                came, went = ("—" if count is None else count for count in (source.added, source.removed))
                row += f" {came} | {went} |"
            lines.append(row)

        lines += ["", "### 新增的规则集", ""]
        if result.added:
            lines += [_per_layer(result.added, current.layers), ""]
        lines += _names(result.added, lambda name: f"{_LAYERS[current.layers[name]]}，{current.totals[name]} 条")

        lines += ["", "### 消失的规则集", ""]
        if result.removed:
            lines += [_per_layer(result.removed, baseline.layers)
                      + "线上有、这一版没有；引用了这些地址的配置会取不到文件。", ""]
        lines += _names(result.removed, lambda name: _gone(name, baseline, current))

        lines += ["", "### 规则集还在、但不再生成的文件", ""]
        if result.lost:
            lines += ["某个软件表达不了一份规则集里剩下的任何一条规则时，就不给它生成文件。下面这些地址线上有、这一版没有，"
                      "引用了它们的配置会取不到；`xray/<文件>:<分类>` 指 Xray 那个文件里的一个分类。", ""]
            lines.extend(f"- {_code(name)}：{'、'.join(_code(address) for address in addresses)}"
                         for name, addresses in result.lost[:SHOWN_NAMES])
            if len(result.lost) > SHOWN_NAMES:
                lines.append(f"- ……另有 {len(result.lost) - SHOWN_NAMES} 份没有列出")
        else:
            lines.append(NOTHING)

        lines += ["", "### 变化最大的规则集", ""]
        if result.changed:
            shown = result.changed[:SHOWN_CHANGES]
            what = "规则有增删" if result.contents else "规则数有变化"
            cut = f"，下面是{'增删最多' if result.contents else '变化最大'}的 {len(shown)} 份" \
                if len(result.changed) > len(shown) else ""
            lines += [f"两边都有的规则集里，{len(result.changed)} 份的{what}{cut}。", "",
                      f"| 规则集 | 层 | 线上 | 这一版 | 变化 |{came_and_went}", "|---|---|---|---|---|" + two_more]
            for change in shown:
                row = (f"| {_code(change.name)} | {_LAYERS[current.layers[change.name]]} | {change.old} | "
                       f"{change.new} | {_delta(change.old, change.new)} |")
                lines.append(row + (f" {change.added} | {change.removed} |" if result.contents else ""))
        else:
            lines.append(NOTHING)

        lines += ["", "### 新出现的范围极大的规则", ""]
        if not result.contents:
            lines.append("没有检查：线上的版本没有带标准文件，分不出哪些规则是新出现的。")
        elif result.wide:
            lines += ["一条这样的规则不改变条数，却能改变一整个地址族或一整个顶级域的去向。"
                      "下面这些是这一版新出现的；线上同名规则集里已经有的不在其中。", ""]
            for found in result.wide[:SHOWN_NAMES]:
                names = "、".join(_code(name) for name in found.names[:SHOWN_SETS])
                more = f" 等，共 {len(found.names)} 份" if len(found.names) > SHOWN_SETS else ""
                lines.append(f"- {_code(found.line)}（{found.why}）：{names}{more}")
            if len(result.wide) > SHOWN_NAMES:
                lines.append(f"- ……另有 {len(result.wide) - SHOWN_NAMES} 条没有列出")
        else:
            lines.append(NOTHING)

        if result.contents:
            lines += ["", "### 增删超过上限的", ""]
            if not result.churned:
                lines.append(NOTHING)
            for churn in result.churned:
                lines.append(f"- {churn.subject}：新增 {churn.added} 条，删掉 {churn.removed} 条。")
                own = churn.subject.partition(" ")[2]  # a bundle is its own rule set; a source has many
                for label, sample, total in (("新增的", churn.added_sample, churn.added),
                                             ("删掉的", churn.removed_sample, churn.removed)):
                    if sample:
                        shown_rules = "、".join(_code(line) + ("" if name == own else f"（{_code(name)}）")
                                               for name, line in sample)
                        more = f"……另有 {total - len(sample)} 条" if total > len(sample) else ""
                        lines.append(f"  - {label}：{shown_rules}{'，' + more if more else ''}")

    lines += ["", "### 新进“待归位”的清单", ""]
    if result.pending:
        lines += ["这些清单是这次新出现的，起草工具拿不准该放哪，记在了 `rules/upstream.toml` 的 `[[pending]]` 里等人归位。"
                  "它们已经照常进了原料层。", ""]
        lines.extend(f"- {_code(name)}：{why}" for name, why in result.pending)
    else:
        lines.append(NOTHING)

    if extra:
        lines += ["", *extra]
    lines += ["", "### 结论", ""]
    if result.passes:
        lines.append("**放行。** 没有触发暂停自动发布的条件。")
    else:
        lines += [f"**需要过目，不自动发布。** 共 {len(result.problems)} 处：", ""]
        lines.extend(f"{number}. {problem}" for number, problem in enumerate(result.problems[:SHOWN_NAMES], start=1))
        if len(result.problems) > SHOWN_NAMES:
            lines += ["", f"……另有 {len(result.problems) - SHOWN_NAMES} 处未展开，详见同步检查日志。"]
    small = f"并且不少于 {limits.min_change} 条（小的清单加减几条就会超过比例，所以条数太少的变化不算）"
    gone = "或者线上有的规则集、或者其中给某个软件的文件，在这一版里不见了，不论哪一层。"
    if result.contents:
        lines += ["", f"判断标准：某个来源的原料规则、或者某个全集的规则，被删掉的超过线上条数的 {_percent(limits.max_drop)}，"
                      f"或者新增的超过线上条数的 {_percent(limits.max_growth)}，{small}；"
                      f"或者某份规则集（不论哪一层）新出现了范围极大的规则：IPv4 前缀短于 /{WIDE_IPV4}、"
                      f"IPv6 前缀短于 /{WIDE_IPV6}、只有一段的域名后缀、不到 {WIDE_KEYWORD} 个字符的关键字、"
                      "能命中多个互不相干域名的关键字、通配符或正则，线上同名规则集里已经有的不算；" + gone]
    else:
        lines += ["", f"判断标准：某个来源的原料规则总数、或者某个全集的规则数，比线上少了 {_percent(limits.max_drop)} 以上"
                      f"或多了 {_percent(limits.max_growth)} 以上，{small}；" + gone]
    return "\n".join(lines) + "\n"


def _commit_id(text: object, what: str) -> str:
    if not isinstance(text, str) or not _COMMIT_ID.fullmatch(text):
        raise SyncError(f"{what} is not a commit id: {text!r}")
    return text


def push_outcome(*, base: str, commit: str, head: str) -> str:
    """What became of pushing commit on top of base, judged by where the branch is now.

    A push can arrive although the client is told that it failed, so the
    answer of the push itself settles nothing. PUSHED: the branch is at the
    commit. REFUSED: it is where it was. MOVED: somebody else moved it.
    """
    base, commit, head = _commit_id(base, "base"), _commit_id(commit, "commit"), _commit_id(head, "head")
    if base == commit:
        raise SyncError("the commit to push is the commit it was made on")
    if head == commit:
        return PUSHED
    return REFUSED if head == base else MOVED


def publish_state(head: str, listing: object) -> tuple[str, int]:
    """Whether the newest commit of main has been published, from the runs of the build workflow.

    listing is what the API answers for the runs of that workflow. Returns
    (state, runs of this commit that ended without success). PUBLISHED: one
    of them succeeded. UNDERWAY: none did, but one is waiting or running.
    MISSING: neither, so nothing is going to publish this commit unless a
    build is started.

    Only runs that publish count: of exactly this commit, on main, and not
    started for a pull request. The release branch cannot answer the
    question: a build that changes no product pushes nothing there.
    """
    _commit_id(head, "head")
    runs = listing.get("workflow_runs") if isinstance(listing, dict) else None
    if not isinstance(runs, list):
        raise SyncError("the list of build runs is not what the API answers")
    succeeded = underway = False
    ended = 0
    for run in runs:
        if not isinstance(run, dict) or not all(isinstance(run.get(key), str)
                                                for key in ("head_sha", "head_branch", "event", "status")):
            raise SyncError("the list of build runs holds something that is not a run")
        if run["head_sha"] != head or run["head_branch"] != BUILD_BRANCH or run["event"] not in _PUBLISHING_EVENTS:
            continue
        if run["status"] != "completed":
            underway = True
        elif run.get("conclusion") == "success":
            succeeded = True
        else:
            ended += 1
    return (PUBLISHED if succeeded else UNDERWAY if underway else MISSING), ended


def own_requests(listing: object, *, title: str | None = None) -> tuple[int, ...]:
    """The numbers of the pull requests or issues this workflow opened itself, in the order listed.

    listing is what `gh pr list` or `gh issue list` answers with --json
    number,author and, for pull requests, isCrossRepository, for issues,
    title. Ours is what the bot of the workflow opened: an issue under the
    given title, a pull request from a branch of this repository. A title or
    a branch name alone proves nothing: anybody can open an issue under any
    title, and a pull request from a fork whose branch has the same name.
    """
    if not isinstance(listing, list):
        raise SyncError("the list of pull requests or issues is not what gh answers")
    own = []
    for entry in listing:
        author = entry.get("author") if isinstance(entry, dict) else None
        if not isinstance(author, dict) or type(entry.get("number")) is not int:
            raise SyncError("the list of pull requests or issues holds something that is neither")
        if title is not None and not isinstance(entry.get("title"), str):
            raise SyncError("the list of issues does not say what their titles are")
        if (author.get("is_bot") is True and author.get("login") == BOT and not entry.get("isCrossRepository")
                and (title is None or entry["title"] == title)):
            own.append(entry["number"])
    return tuple(own)


def lock_changes(before: Mapping[str, Mapping], after: Mapping[str, Mapping]) -> tuple[SourceChange, ...]:
    """The sources whose snapshot is at another commit in the second sources.lock.json, sorted by id."""
    changes = []
    for source in sorted(after):
        old, new = before.get(source, {}).get("commit"), after[source]["commit"]
        if old != new:
            changes.append(SourceChange(source, after[source]["repo"], old, new, None, None))
    return tuple(changes)


def commit_message(before: Mapping[str, Mapping], after: Mapping[str, Mapping]) -> str:
    """The message of the commit a sync makes, from sources.lock.json before and after the fetch."""
    changes = lock_changes(before, after)
    if not changes:
        return ("sync: upstream snapshots taken again\n\n"
                "No upstream commit changed; the files of a snapshot did.\n")
    subject = f"sync: upstream snapshots of {', '.join(change.id for change in changes)}"
    if len(subject) > _SUBJECT_WIDTH:
        subject = f"sync: upstream snapshots of {len(changes)} sources"
    body = [f"{change.id}: {change.old_commit[:12] if change.old_commit else 'new'} -> "
            f"{change.new_commit[:12]} ({change.repo})" for change in changes]
    return "\n".join([subject, "", *body]) + "\n"


def _tail(output: str) -> str:
    """The end of what a failed stage printed, as a fenced block; '' when it printed nothing."""
    lines = []
    for line in output.splitlines()[-TAIL_LINES:]:
        line = _ANSI.sub("", line)
        for pattern, replacement in _SECRETS:
            line = pattern.sub(replacement, line)
        lines.append(line[:TAIL_WIDTH].rstrip())
    while lines and not lines[0]:
        lines.pop(0)
    if not lines:
        return ""
    longest = max((len(run) for line in lines for run in re.findall(r"`+", line)), default=0)
    fence = "`" * max(3, longest + 1)  # longer than any run of backticks inside, so the block cannot end early
    return "\n".join([f"{fence}text", *lines, fence])


def review_note(*, outcomes: Mapping[str, str], logs: Mapping[str, str], report: str | None = None,
                updates: Sequence[SourceChange] = (), run_url: str | None = None,
                pr_url: str | None = None) -> str:
    """The body of the pull request, or of the issue, that asks a person to look at a sync.

    outcomes: stage -> outcome of its workflow step. logs: stage -> what it
    printed. report: the report of sync-check, when the run got that far.
    updates: what lock_changes says; shown when there is no report to show it.
    pr_url: where a pull request can be opened from the pending branch; given
    when the note goes into an issue because no pull request could be opened.
    """
    failed = next(((name, label) for name, label in STAGES if outcomes.get(name) == "failure"), None)
    if failed:
        reason = f"“{failed[1]}”这一步失败了"
    elif report is not None:
        reason = "和线上的版本比较时，发现了要人看的变化，见下面的报告"
    else:
        reason = "没能确定是哪一步出的问题，请看这次运行的日志"
    head = [f"今天的上游同步没有自动发布：{reason}。", "",
            f"新的快照提交在 `{PENDING_BRANCH}` 分支上，`main` 没有动，线上也还是原来的版本。"]
    if pr_url:
        head += ["", "这个仓库没有允许 Actions 创建 PR，所以开的是 issue。"]
    if run_url:
        head += ["", f"这次运行：{run_url}"]
    if report is None and updates:
        head += ["", "### 上游更新", ""]
        head.extend(f"- {source.id}：{_commits(source)}" for source in updates)
    if failed:
        head += ["", "### 失败输出的末尾", "",
                 _tail(logs.get(failed[0], "")) or "这一步没有留下输出，请看这次运行的日志。"]

    open_pr = f"[从 `{PENDING_BRANCH}` 开一个 PR]({pr_url})" if pr_url else None
    foot = ["### 接下来", ""]
    if report is not None and not failed:
        # Only numbers moved: merging is all it takes to publish.
        foot += [f"- 看过觉得没问题：{f'{open_pr}并合并' if open_pr else '合并这个 PR'}，`main` 上的构建会照常发布。",
                 "- 觉得有问题：先放着。每天的同步都会重新比较一遍，上游恢复正常后会自动发布，并把这里关掉。"]
    else:
        # Something is broken, and it would break the build on main just the same.
        foot += ["- 光合并是发布不出去的：同一步在 `main` 的构建里也会失败，要先修。",
                 f"- 怎么修：只和代码、测试有关的，直接改在 `main` 上；要配合新快照改配方的，在本地检出 `{PENDING_BRANCH}`，"
                 "把修正提交在它上面，推到另一个分支再开 PR 合并。",
                 "- 上游自己改回来的话，什么都不用做：每天的同步都会重做一遍，通过后会自动发布，并把这里关掉。"]
        if open_pr:
            foot.append(f"- 想在网页上看这次的改动：{open_pr}，先不要合并。")
    foot.append(f"- 不要把提交推回 `{PENDING_BRANCH}`：下一次同步会把这个分支整个覆盖。")
    parts = ["\n".join(head), "\n".join(foot)]
    if report is not None:
        text = report.strip()
        room = NOTE_LIMIT - sum(len(part) + 2 for part in parts)
        if len(text) > room:
            room -= 100  # for the sentence that says so
            line_end = text.rfind("\n", 0, room)
            text = (text[:line_end if line_end > 0 else room].rstrip()
                    + "\n\n（报告太长，这里截断了；完整的在这次运行的摘要里。）")
        parts.insert(1, text)
    return "\n\n".join(parts) + "\n"
