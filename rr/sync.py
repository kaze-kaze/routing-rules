"""May a build made from new upstream snapshots be published without anyone looking?

The daily workflow takes new snapshots, builds, and asks this module to
compare the result with the build the release branch serves. Everything here
works on what is passed in or already on disk: no network, no git.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from rr.catalog import LAYER_LABELS, NOTHING

# Exit codes of `python3 -m rr sync-check`. The workflow branches on them, so
# ABNORMAL must be a code nothing else exits with: a crash is 1, wrong usage is 2.
PASS = 0
ABNORMAL = 3

SHOWN_CHANGES = 20  # rows in the table of the largest changes
SHOWN_NAMES = 100   # names in a list of rule sets, and problems in the conclusion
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


@dataclass(frozen=True)
class SourceChange:
    id: str
    repo: str
    old_commit: str | None  # None: the published build does not have this source
    new_commit: str | None  # None: this build does not have it
    old_total: int | None   # rules in its raw rule sets; None like the commit
    new_total: int | None


@dataclass(frozen=True)
class Change:
    """A rule set both builds have, with a different number of rules."""
    name: str
    old: int
    new: int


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
        artifacts[name] = _artifacts(name, entry.get("formats"))
        if layer == "upstream":
            parts = name.split("/")
            source = entry.get("source", parts[1] if len(parts) > 2 else None)
            if not isinstance(source, str):
                raise SyncError(f"catalog.json: {name} does not say which source it is from")
            sources[name] = source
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
                    artifacts=artifacts)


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


def compare(baseline: Snapshot | None, current: Snapshot, *, pending: Sequence[tuple[str, str]] = (),
            limits: Limits = Limits()) -> Comparison:
    """Compare this build with the published one and name what a person has to look at.

    A person has to look when the raw rules of one source, or the rules of one
    bundle, moved beyond the limits, and when a published rule set of any
    layer, or one of the files of a rule set that stays, is not there any
    more: its address would stop working for whoever uses it. pending is what
    the recipes list as waiting for a place.
    """
    new_totals = _source_totals(current)
    if baseline is None:
        sources = tuple(SourceChange(source, _repo(source, current), None, _commit(source, current), None, total)
                        for source, total in new_totals.items())
        return Comparison(baseline=None, current=current, limits=limits, sources=sources, added=(), removed=(),
                          changed=(), pending=tuple(pending), problems=())

    old_totals = _source_totals(baseline)
    problems = []
    sources = []
    for source in [*new_totals, *(source for source in old_totals if source not in new_totals)]:
        old, new = old_totals.get(source), new_totals.get(source)
        sources.append(SourceChange(source, _repo(source, current, baseline), _commit(source, baseline),
                                    _commit(source, current), old, new))
        if old is not None and new is not None and (limit := limits.broken_by(old, new)) is not None:
            problems.append(f"来源 {source} 的原料规则总数{_moved(old, new)}，超过 {_percent(limit)} 的上限")

    both = sorted(set(baseline.totals) & set(current.totals))
    for name in both:
        if baseline.layers[name] == current.layers[name] == "bundle":
            old, new = baseline.totals[name], current.totals[name]
            if (limit := limits.broken_by(old, new)) is not None:
                problems.append(f"全集 {name} 的规则数{_moved(old, new)}，超过 {_percent(limit)} 的上限")
    removed = tuple(sorted(set(baseline.totals) - set(current.totals)))
    problems.extend(f"规则集 {name} 不见了（{_gone(name, baseline, current)}）" for name in removed)
    nothing: frozenset[str] = frozenset()
    lost = tuple((name, tuple(sorted(gone))) for name in both
                 if (gone := baseline.artifacts.get(name, nothing) - current.artifacts.get(name, nothing)))
    problems.extend(f"规则集 {name} 还在，但不再生成这些文件：{'、'.join(addresses)}" for name, addresses in lost)

    changed = [Change(name, baseline.totals[name], current.totals[name]) for name in both
               if baseline.totals[name] != current.totals[name]]
    changed.sort(key=lambda change: (-abs(change.new - change.old), change.name))
    known = set(baseline.totals) | baseline.empty
    return Comparison(baseline=baseline, current=current, limits=limits, sources=tuple(sources),
                      added=tuple(sorted(set(current.totals) - set(baseline.totals))), removed=removed,
                      changed=tuple(changed), pending=tuple(item for item in pending if item[0] not in known),
                      problems=tuple(problems), lost=lost)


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


def render_report(result: Comparison) -> str:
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
        lines += ["", "### 各来源", "", "只统计原料层。", "",
                  "| 来源 | 上游提交 | 原料规则数 | 变化 |", "|---|---|---|---|"]
        for source in result.sources:
            old, new = source.old_total, source.new_total
            if old is None or new is None:
                count, delta = str(new if old is None else old), "新来源" if old is None else "没有了"
            else:
                count, delta = (str(new) if old == new else f"{old} → {new}"), _delta(old, new)
            lines.append(f"| {source.id} | {_commits(source)} | {count} | {delta} |")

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

        lines += ["", "### 规则数变化最大的", ""]
        if result.changed:
            shown = result.changed[:SHOWN_CHANGES]
            cut = f"，下面是变化最大的 {len(shown)} 份" if len(result.changed) > len(shown) else ""
            lines += [f"两边都有的规则集里，{len(result.changed)} 份的规则数有变化{cut}。", "",
                      "| 规则集 | 层 | 线上 | 这一版 | 变化 |", "|---|---|---|---|---|"]
            lines.extend(f"| {_code(change.name)} | {_LAYERS[current.layers[change.name]]} | {change.old} | "
                         f"{change.new} | {_delta(change.old, change.new)} |" for change in shown)
        else:
            lines.append(NOTHING)

    lines += ["", "### 新进“待归位”的清单", ""]
    if result.pending:
        lines += ["这些清单是这次新出现的，起草工具拿不准该放哪，记在了 `rules/upstream.toml` 的 `[[pending]]` 里等人归位。"
                  "它们已经照常进了原料层。", ""]
        lines.extend(f"- {_code(name)}：{why}" for name, why in result.pending)
    else:
        lines.append(NOTHING)

    lines += ["", "### 结论", ""]
    if result.passes:
        lines.append("**放行。** 没有发现要人看的变化。")
    else:
        lines += [f"**需要过目，不自动发布。** 共 {len(result.problems)} 处：", ""]
        lines.extend(f"{number}. {problem}" for number, problem in enumerate(result.problems[:SHOWN_NAMES], start=1))
        if len(result.problems) > SHOWN_NAMES:
            lines += ["", f"……另有 {len(result.problems) - SHOWN_NAMES} 处没有列出，见上面“消失的规则集”一节。"]
    lines += ["", f"判断标准：某个来源的原料规则总数、或者某个全集的规则数，比线上少了 {_percent(limits.max_drop)} 以上"
                  f"或多了 {_percent(limits.max_growth)} 以上，并且变化不少于 {limits.min_change} 条"
                  "（小的清单加减几条就会超过比例，所以条数太少的变化不算）；"
                  "或者线上有的规则集、或者其中给某个软件的文件，在这一版里不见了，不论哪一层。"]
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
