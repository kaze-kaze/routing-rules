"""Compare domain routes in the public recommended profile with two builds."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

from rr.adapters import CAPS
from rr.match import Matcher
from rr.model import Kind, Rule, RuleError
from rr.standard import parse_rule

_NETFLIX_RULESET = "streaming/netflix"
_INLINE_KINDS = {"domain": Kind.DOMAIN, "domain-suffix": Kind.DOMAIN_SUFFIX}
_NON_DOMAIN_KINDS = frozenset(kind.value for kind in Kind if not kind.value.startswith("DOMAIN"))
_ID = re.compile(r"[a-z0-9-]{1,32}")
_RULESET_SEGMENT = re.compile(r"[A-Za-z0-9_.!@-]+")
_DOMAIN = re.compile(r"[A-Za-z0-9.-]+")
_SHOWN = 30
DEFAULT_PROFILE = Path("checks/recommended.json")

RuleReader = Callable[[str], frozenset[str]]


@dataclass(frozen=True)
class RouteReport:
    problems: tuple[str, ...]
    lines: tuple[str, ...]


@dataclass(frozen=True)
class _Entry:
    kind: str
    value: str
    group: str


@dataclass(frozen=True)
class _Profile:
    rules: tuple[_Entry, ...]
    netflix_group: str
    netflix_domains: tuple[str, ...]
    critical: dict[str, str]
    watch: tuple[str, ...]


def _object(value: object, where: str, *fields: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{where}: expected an object")
    if fields and value.keys() != set(fields):
        raise ValueError(f"{where}: expected fields {', '.join(fields)}")
    return value


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field {key!r}")
        result[key] = value
    return result


def _group(value: object, where: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"{where}: invalid group ID")
    return value


def _domain(value: object, where: str) -> str:
    # Use the profile's host-name syntax, which is narrower than the standard rule format.
    if (not isinstance(value, str) or not _DOMAIN.fullmatch(value) or "." not in value
            or value.endswith(".") or value.rsplit(".", 1)[1].isdigit()):
        raise ValueError(f"{where}: expected an ASCII domain name")
    try:
        return parse_rule(f"DOMAIN,{value}").value
    except RuleError as exc:
        raise ValueError(f"{where}: {exc}") from None


def _domains(value: object, where: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ValueError(f"{where}: expected a list of domain names")
    domains = tuple(_domain(item, f"{where}[{index}]") for index, item in enumerate(value))
    if len(set(domains)) != len(domains):
        raise ValueError(f"{where}: duplicate domain name")
    return domains


def _entry(value: object, where: str) -> _Entry:
    item = _object(value, where, "type", "value", "to")
    kind, written = item["type"], item["value"]
    group = _group(item["to"], f"{where}.to")
    if kind == "ruleset":
        segments = written.split("/") if isinstance(written, str) else []
        if (not 1 <= len(segments) <= 4 or len(written) > 80
                or any(segment in {".", ".."} or not _RULESET_SEGMENT.fullmatch(segment) for segment in segments)):
            raise ValueError(f"{where}.value: invalid relative rule-set name")
    elif isinstance(kind, str) and kind in _INLINE_KINDS:
        written = _domain(written, f"{where}.value")
    else:
        raise ValueError(f"{where}.type: expected domain, domain-suffix or ruleset")
    return _Entry(kind, written, group)


def _load_profile(path: Path) -> _Profile:
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
        root = _object(value, "profile", "rules", "netflix", "critical", "watch")
        if not isinstance(root["rules"], list) or not root["rules"]:
            raise ValueError("rules: expected a nonempty list")
        rules = tuple(_entry(item, f"rules[{index}]") for index, item in enumerate(root["rules"]))
        if rules[0].kind != "domain":
            raise ValueError("rules[0]: expected the bootstrap domain rule")

        netflix = _object(root["netflix"], "netflix", "group", "domains")
        netflix_group = _group(netflix["group"], "netflix.group")
        netflix_domains = _domains(netflix["domains"], "netflix.domains")
        if not netflix_domains:
            raise ValueError("netflix.domains: expected a nonempty list")

        groups = {rule.group for rule in rules} | {netflix_group, "fallback"}
        critical: dict[str, str] = {}
        for group, items in _object(root["critical"], "critical").items():
            if group not in groups:
                raise ValueError(f"critical: unknown group {group!r}")
            for name in _domains(items, f"critical.{group}"):
                if name in critical:
                    raise ValueError(f"critical: {name!r} has more than one expected group")
                critical[name] = group
        watch = _domains(root["watch"], "watch")
        if set(watch) & critical.keys():
            raise ValueError("watch: contains a domain already listed as critical")
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from None
    return _Profile(rules, netflix_group, netflix_domains, critical, watch)


def check_profile(reference: Path, path: Path = DEFAULT_PROFILE) -> None:
    """Check only the public routing fields; never echo a private profile."""
    profile = _load_profile(path)
    try:
        source = json.loads(reference.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
        rules = [(item["type"], item["value"], item["to"]) for item in source["rules"]]
        netflix = source["general"]["netflix"]
        group = netflix["group"]
        domains = _domains(netflix["domains"], "netflix.domains")
    except (OSError, KeyError, TypeError, ValueError):
        raise ValueError(f"{reference}: cannot read ordered rules or general.netflix") from None
    expected = [(rule.kind, rule.value, rule.group) for rule in profile.rules]
    if rules != expected:
        raise ValueError(f"{path}: routing rules or their order differ from the reference")
    if group != profile.netflix_group or set(domains) != set(profile.netflix_domains):
        raise ValueError(f"{path}: the Netflix group or domain list differs from the reference")


@dataclass(frozen=True)
class _Step:
    group: str
    source: str
    matcher: Matcher


@dataclass(frozen=True)
class _Hit:
    group: str | None
    source: str = ""
    rule: Rule | None = None


_FALLBACK = _Hit("fallback")


def _read_rules(read: RuleReader, name: str, version: str) -> tuple[Rule, ...]:
    try:
        return tuple(parse_rule(line) for line in read(name) if line.partition(",")[0] not in _NON_DOMAIN_KINDS)
    except (KeyError, RuleError) as exc:
        raise ValueError(f"{version} ruleset {name}: {exc}") from None


def _load_steps(profile: _Profile, read: RuleReader, version: str) -> tuple[tuple[_Step, ...], frozenset[str]]:
    matchers: dict[str, Matcher] = {}
    netflix_suffixes: frozenset[str] | None = None
    steps = []
    for entry in profile.rules:
        if entry.kind == "ruleset":
            if entry.value not in matchers:
                rules = _read_rules(read, entry.value, version)
                matchers[entry.value] = Matcher(rules)
                if entry.value == _NETFLIX_RULESET:
                    netflix_suffixes = frozenset(rule.value for rule in rules if rule.kind is Kind.DOMAIN_SUFFIX)
            steps.append(_Step(entry.group, entry.value, matchers[entry.value]))
        else:
            rule = Rule(_INLINE_KINDS[entry.kind], entry.value)
            steps.append(_Step(entry.group, "推荐配置内置规则", Matcher([rule])))

    netflix_rules = [Rule(Kind.DOMAIN_SUFFIX, domain) for domain in profile.netflix_domains]
    steps.insert(1, _Step(profile.netflix_group, "Netflix 内置名单", Matcher(netflix_rules)))
    if netflix_suffixes is None:
        rules = _read_rules(read, _NETFLIX_RULESET, version)
        netflix_suffixes = frozenset(rule.value for rule in rules if rule.kind is Kind.DOMAIN_SUFFIX)
    return tuple(steps), netflix_suffixes


def _first_hits(steps: Sequence[_Step], domain: str) -> tuple[_Hit, _Hit]:
    surge = regex = None
    for step in steps:
        hits = step.matcher.hits(domain)
        if surge is None:
            rule = next((rule for rule in hits if rule.kind in CAPS["surge"]), None)
            if rule is not None:
                surge = _Hit(step.group, step.source, rule)
        if regex is None:
            if hits:
                regex = _Hit(step.group, step.source, hits[0])
            elif step.matcher.unevaluated:
                # This expression could take the host before a later known hit.
                regex = _Hit(None, step.source)
        if surge and regex:
            break
    return surge or _FALLBACK, regex or _FALLBACK


def _code(text: str) -> str:
    safe = "".join(char if char.isprintable() and char != "`" else "�" for char in text[:120])
    return f"`{safe}{'…' if len(text) > 120 else ''}`"


def _describe(hit: _Hit) -> str:
    if hit.group is None:
        return f"无法确定（{_code(hit.source)} 有无法离线判断的正则）"
    if hit.rule is None:
        return "`fallback`（按 IP 或兜底）"
    return f"{_code(hit.group)}（{_code(hit.source)} 中的 {_code(str(hit.rule))}）"


def _details(title: str, items: list[str]) -> list[str]:
    if not items:
        return []
    lines = ["", f"#### {title}（{len(items)} 项）", "", *(f"- {item}" for item in items[:_SHOWN])]
    if len(items) > _SHOWN:
        lines.append(f"- ……另有 {len(items) - _SHOWN} 项")
    return lines


def compare_routes(path: Path, before: RuleReader | None, after: RuleReader, *,
                   before_names: Collection[str] | None = None,
                   after_names: Collection[str] | None = None) -> RouteReport:
    """Check only the named samples and the public profile's rule sets."""
    profile = _load_profile(path)
    required = {step.value for step in profile.rules if step.kind == "ruleset"} | {_NETFLIX_RULESET}
    if after_names is not None and (missing := required.difference(after_names)):
        # A disappeared set must use the abnormal-sync path, like other removed
        # addresses. An unreadable file still present in the catalog is an I/O error.
        problems = tuple(f"推荐配置需要的规则集 {_code(name)} 缺失" for name in sorted(missing))
        return RouteReport(problems, ("### 推荐配置域名分流", "", "缺少规则集，无法按顺序核对分流。", *problems))
    added = required.difference(before_names) if before is not None and before_names is not None else set()
    if added:
        # A newly published rule set could not have matched yesterday. Preserve
        # the evidence from the other sets, and still fail on unreadable files.
        original = before

        def baseline_rules(name: str) -> frozenset[str]:
            return frozenset() if name in added else original(name)

        before = baseline_rules
    current, current_netflix = _load_steps(profile, after, "current")
    baseline, old_netflix = _load_steps(profile, before, "baseline") if before is not None else ((), frozenset())
    problems: list[str] = []
    notices: list[str] = []
    observed: list[str] = []
    for domain in (*profile.critical, *profile.watch):
        expected = profile.critical.get(domain)
        old_surge, old_regex = _first_hits(baseline, domain) if before is not None else (None, None)
        surge, regex = _first_hits(current, domain)
        if old_surge == old_regex and surge == regex:
            modes = (("", True, old_surge, surge),)
        else:
            modes = (("（Surge）", True, old_surge, surge), ("（含正则估算）", False, old_regex, regex))
        for mode, reliable, previous, current_hit in modes:
            label = f"{_code(domain)}{mode}"
            route = _describe(current_hit) if previous is None or previous == current_hit else (
                f"{_describe(previous)} → {_describe(current_hit)}"
            )
            if expected is None:
                if previous != current_hit:
                    observed.append(f"{label} {route}")
            elif current_hit.group != expected:
                detail = f"{label} 应到 {_code(expected)}，{route}"
                if reliable and previous is not None and previous.group == expected:
                    problems.append(detail)
                else:
                    notices.append(detail)
            elif previous is not None and previous.group != expected:
                observed.append(f"{label} {route}")

    subjects = f"检查了 {len(profile.critical)} 个关键域名、{len(profile.watch)} 个观察域名。"
    comparison = "" if before is not None else "没有可比基线，仅检查本版。"
    if added:
        comparison = f"其中 {len(added)} 份规则集尚未发布，在线上版本中按空集比较。"
    lines = ["### 推荐配置域名分流", "", subjects + comparison,
             "按顺序检查域名最先命中的策略组。Surge 不含 `DOMAIN-REGEX`。只有原本分组正确、现在走错组的关键域名会暂停发布。"
             "Python 估算的正则差异只提醒。未模拟 DNS、IP、进程或 User-Agent，结果不能代替客户端实测。",
             f"关键域名回归 {len(problems)} 项，关键域名提醒 {len(notices)} 项。"]
    lines += _details("关键域名回归", problems)
    lines += _details("关键域名提醒", notices)
    lines += _details("首命中变化" if before is not None else "观察域名现状", observed)

    embedded = frozenset(profile.netflix_domains)
    extra, missing = current_netflix - embedded, embedded - current_netflix
    prior = ""
    if before is not None and current_netflix != old_netflix:
        prior = f"（比线上新增 {len(current_netflix - old_netflix)} 项，移除 {len(old_netflix - current_netflix)} 项）"
    lines += ["", f"`{_NETFLIX_RULESET}` 的 `DOMAIN-SUFFIX` 有 {len(current_netflix)} 项{prior}，"
              f"Netflix 内置名单有 {len(embedded)} 项。"]
    lines += _details("仅在 Netflix 规则集", [_code(domain) for domain in sorted(extra)])
    lines += _details("仅在 Netflix 内置名单", [_code(domain) for domain in sorted(missing)])
    return RouteReport(tuple(problems), tuple(lines))
