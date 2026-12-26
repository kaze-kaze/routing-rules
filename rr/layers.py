"""The merged layer (one rule set per service: the union of its upstream lists)
and the bundle layer (rule sets put together from lists, services and bundles)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from rr.custom import CUSTOM_LICENSE, Custom
from rr.exclude import apply_drops, apply_excludes
from rr.match import Matcher
from rr.merge import Origins, merge, tag
from rr.model import Rule, RuleSet
from rr.rawlayer import BuildError, RawLayer
from rr.recipes import UPSTREAM_FILE, Bundle, Recipes, Service

_CUSTOM_ADD = "custom/add/"
_SHOWN_UNPLACED = 10


@dataclass(frozen=True)
class Built:
    """One merged or bundle rule set and what the catalog says about it."""

    ruleset: RuleSet  # layer "merged" or "bundle"; source and origin are ""
    folder: str
    region: str | None  # service: its region; bundle: its `services` value or None
    members: tuple[str, ...]  # what it is put together from, full names, sorted
    origins: Mapping[Rule, tuple[str, ...]]  # every rule -> the upstream lists (or custom/add/<name>) it comes from
    match: tuple[str, ...]
    no_match: tuple[str, ...]
    excluded: int  # rules removed by its custom/drop and custom/exclude lists
    markers_dropped: int = 0  # marker rules ([markers] drop) kept out of it, directly or through its members
    alias_of: str | None = None  # for a published copy, the current name of its service


@dataclass(frozen=True)
class Layers:
    built: tuple[Built, ...]  # services, bundles and published copies, sorted by name
    unused_excludes: tuple[tuple[str, str], ...]  # (rule set, "KIND,value") lines that removed nothing
    leaks: tuple[tuple[str, str, str], ...]  # (rule set, "KIND,value", bundle): excluded there, still matched here
    # (rule set, kind of rule left in it, exclusion lines, such rules): exclusions nothing here can check
    unverified: tuple[tuple[str, str, int, int], ...] = ()


def _line(rule: Rule) -> str:
    return str(rule)


def _reconcile(raw_names: frozenset[str], recipes: Recipes, custom: Custom,
               services: Mapping[str, Service], bundles: Mapping[str, Bundle]) -> None:
    """Check that the recipes, custom/ and the raw layer fit together; report everything at once."""
    problems = []
    placed: set[str] = set()

    def lists(file: str, owner: str, names: Iterable[str]) -> None:
        for name in names:
            placed.add(name)
            if name not in raw_names:
                problems.append(f"rules/{file}: {owner}: unknown list {name}")

    for name, service in services.items():
        lists(f"{service.folder}.toml", name, service.sources)
    for name, bundle in bundles.items():
        file = f"{bundle.folder}.toml"
        lists(file, name, (member for member in bundle.members if member.startswith("upstream/")))
        lists(file, name, bundle.without)
        for member in bundle.members:
            if not member.startswith("upstream/") and member not in services and member not in bundles:
                problems.append(f"rules/{file}: {name}: unknown rule set {member}")
    lists(UPSTREAM_FILE, "[[pending]]", (name for name, _why in recipes.pending))

    unplaced = sorted(name for name in raw_names if name not in placed and not recipes.is_kept(name))
    if unplaced:
        shown = ", ".join(unplaced[:_SHOWN_UNPLACED]) + (", ..." if len(unplaced) > _SHOWN_UNPLACED else "")
        problems.append(f"{len(unplaced)} upstream list(s) are not placed: {shown}; run python3 -m rr draft")

    for kind, names in (("add", custom.add), ("exclude", custom.exclude), ("drop", custom.drop)):
        for name in sorted(names):
            if name not in services and name not in bundles:
                problems.append(f"custom/{kind}/{name}.list: no rule set named {name}")
    if problems:
        raise BuildError("\n".join(problems))


def _bundle_order(bundles: Mapping[str, Bundle]) -> list[str]:
    """Bundle names so that every bundle comes after the bundles it contains."""
    order: list[str] = []
    done: set[str] = set()

    def visit(name: str, path: tuple[str, ...]) -> None:
        if name in done:
            return
        if name in path:
            raise BuildError("bundle cycle: " + " -> ".join((*path[path.index(name):], name)))
        for member in bundles[name].members:
            if member in bundles:
                visit(member, (*path, name))
        done.add(name)
        order.append(name)

    for name in bundles:
        visit(name, ())
    return order


def build_layers(raw: RawLayer, recipes: Recipes, custom: Custom, licenses: Mapping[str, str]) -> Layers:
    """Put every service and every bundle together.

    Copy the finished services to their former published names.
    Raises BuildError when the recipes and the raw layer do not fit together,
    when a result is empty, when an assertion fails, or when an exclusion did
    not take effect. The raw layer itself is never changed.
    """
    raw_sets = {rs.name: rs for rs in raw.rulesets}
    services = {service.name: service for service in recipes.services()}
    bundles = {bundle.name: bundle for bundle in recipes.bundles()}
    _reconcile(frozenset(raw_sets) | frozenset(raw.empty), recipes, custom, services, bundles)

    markers = frozenset(recipes.markers)
    problems: list[str] = []
    unused: list[tuple[str, str]] = []
    unverified: list[tuple[str, str, int, int]] = []
    built: dict[str, Built] = {}
    kept_out: dict[str, frozenset[Rule]] = {}  # rule set -> the marker rules that did not get into it

    def raw_rules(name: str) -> tuple[Rule, ...]:
        return raw_sets[name].rules if name in raw_sets else ()  # an empty list contributes nothing

    def credit(origin: str) -> tuple[str, str]:
        if origin.startswith(_CUSTOM_ADD):
            return "custom", CUSTOM_LICENSE
        return raw_sets[origin].source, raw_sets[origin].license_in(licenses)

    def finish(name: str, layer: str, folder: str, region: str | None, members: list[str],
               parts: list[Origins], match: tuple[str, ...], no_match: tuple[str, ...]) -> None:
        inherited = frozenset(rule for member in members for rule in kept_out.get(member, ()))
        if name in custom.add:
            members = [*members, _CUSTOM_ADD + name]
            parts = [*parts, tag(custom.add[name], _CUSTOM_ADD + name)]
        origins = merge(parts)
        dropped = [rule for rule in origins if rule in markers]
        for rule in dropped:
            del origins[rule]
        kept_out[name] = inherited.union(dropped)
        excluded = 0
        # Dropping goes first, so that an exclusion is checked against what the drop list left.
        if name in custom.drop:
            literal = apply_drops(origins, custom.drop[name])
            origins, excluded = literal.rules, literal.removed
            unused.extend((name, _line(line)) for line in literal.unused)
        if name in custom.exclude:
            result = apply_excludes(origins, custom.exclude[name])
            origins = result.rules
            excluded += result.removed
            unused.extend((name, _line(line)) for line in result.unused)
            unverified.extend((name, kind.value, lines, rules) for kind, lines, rules in result.unverified)
            for line, rule in result.still_matched:
                # A host name says more than the rule alone, unless it is just the excluded name again.
                example = result.witnesses.get((line, rule), line.value)
                problems.append(f"{name}: excluded {_line(line)} is still matched by {_line(rule)} "
                                f"(from {', '.join(origins[rule])})"
                                + (f": it matches {example}" if example != line.value else ""))
        if not origins:
            problems.append(f"{name} is empty")
        if match or no_match or name in custom.exclude:  # the only rule sets a matcher is built for
            matcher = Matcher(origins)
            problems.extend(f"{name}: {_line(rule)} cannot be evaluated in Python, so the checks cannot be trusted"
                            for rule in matcher.unevaluated)
            for probe in match:
                if not matcher.hits(probe):
                    problems.append(f"{name}: must match {probe!r} but no rule does")
            for probe in no_match:
                hits = matcher.hits(probe)
                if hits:
                    problems.append(f"{name}: must not match {probe!r} but {_line(hits[0])} does "
                                    f"(from {', '.join(origins[hits[0]])})")
        credits = tuple(sorted({credit(origin) for names in origins.values() for origin in names}))
        built[name] = Built(
            ruleset=RuleSet(name=name, source="", origin="", rules=tuple(origins), layer=layer, credits=credits),
            folder=folder, region=region, members=tuple(sorted(set(members))), origins=origins,
            match=match, no_match=no_match, excluded=excluded, markers_dropped=len(kept_out[name]))

    for name, service in services.items():
        finish(name, "merged", service.folder, service.region, list(service.sources),
               [tag(raw_rules(source), source) for source in service.sources], service.match, service.no_match)

    contains: dict[str, frozenset[str]] = {}  # bundle -> every service and bundle inside it, at any depth
    for name in _bundle_order(bundles):
        bundle = bundles[name]
        selected = [service.name for service in services.values() if bundle.selects(service)]
        without = frozenset(rule for other in bundle.without for rule in raw_rules(other))
        parts: list[Origins] = []
        inside = set(selected)
        for member in bundle.members:
            if member.startswith("upstream/"):
                parts.append(tag((rule for rule in raw_rules(member) if rule not in without), member))
            else:
                parts.append(built[member].origins)
                inside |= {member} | contains.get(member, frozenset())
        parts.extend(built[member].origins for member in selected)
        contains[name] = frozenset(inside)
        finish(name, "bundle", bundle.folder, bundle.services, [*bundle.members, *selected], parts,
               bundle.match, bundle.no_match)

    if problems:
        raise BuildError("\n".join(problems))
    for name, service in services.items():
        current = built[name]
        for former in service.formerly:
            built[former] = replace(current, ruleset=replace(current.ruleset, name=former),
                                    folder=former.split("/", 1)[0], alias_of=name)
    return Layers(built=tuple(built[name] for name in sorted(built)),
                  unused_excludes=tuple(sorted(unused, key=lambda item: item[0])),
                  leaks=_leaks(built, contains, custom),
                  unverified=tuple(sorted(unverified, key=lambda item: item[0])))


def _leaks(built: Mapping[str, Built], contains: Mapping[str, frozenset[str]],
           custom: Custom) -> tuple[tuple[str, str, str], ...]:
    """Exclusions of a rule set that a bundle containing it does not honour.

    A bundle also takes rules straight from upstream lists, so what was
    excluded from one of its services may come back in from there. Judged by
    effect, like the exclusion itself: the line leaks when applying it to the
    bundle would remove something, or something there would still match it.
    """
    leaks = []
    for bundle in sorted(contains):
        excluders = sorted(name for name in contains[bundle] if custom.exclude.get(name))
        if not excluders:
            continue
        lines = tuple(dict.fromkeys(line for name in excluders for line in custom.exclude[name]))
        result = apply_excludes(built[bundle].origins, lines)
        leaking = (set(lines) - set(result.unused)) | {line for line, _rule in result.still_matched}
        leaks.extend((name, index, _line(line), bundle) for name in excluders
                     for index, line in enumerate(custom.exclude[name]) if line in leaking)
    return tuple((name, line, bundle) for name, _index, line, bundle in sorted(leaks))
