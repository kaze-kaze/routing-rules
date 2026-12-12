"""Exclusion by effect: after an exclusion list is applied, the rule set must
really stop matching what was excluded, and whatever still covers it is named.
Dropping by the letter, for custom/drop/: only the rule written the same goes."""

from __future__ import annotations

import ipaddress
import re
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from rr.match import Matcher, parse_probe
from rr.merge import Network, Origins, covering, network_key
from rr.model import NETWORK_KINDS, Kind, Rule, sort_rules
from rr.wildcard import wildcard_to_regex

_NETWORK_KINDS = NETWORK_KINDS
_DOMAIN_KINDS = (Kind.DOMAIN, Kind.DOMAIN_SUFFIX)
_PROBE_LABEL = "rr-excluded"  # stands for "any subdomain" when a suffix is checked
_MAX_LABEL = 63  # the limits of a host name, as rr.model checks them
_MAX_NAME = 253
# Rules whose reach is not settled by the checks here, and the exclusion lines they may defeat:
# which networks an AS number covers is not known offline; a keyword matches every name
# it occurs in, so also names under an excluded suffix; a regular expression can match
# names under an excluded domain that the samples here do not hit, and one on URLs is not
# looked at at all; a logical rule may nest a domain or a network condition.
_UNVERIFIABLE = ((Kind.IP_ASN, _NETWORK_KINDS), (Kind.DOMAIN_KEYWORD, (Kind.DOMAIN_SUFFIX,)),
                 (Kind.DOMAIN_REGEX, _DOMAIN_KINDS), (Kind.URL_REGEX, _DOMAIN_KINDS),
                 (Kind.AND, _DOMAIN_KINDS + _NETWORK_KINDS))
UNVERIFIABLE_KINDS = tuple(kind for kind, _line_kinds in _UNVERIFIABLE)


@dataclass(frozen=True)
class Excluded:
    rules: dict[Rule, tuple[str, ...]]  # what is left, in sort_rules order
    removed: int  # rules that were dropped or cut
    unused: tuple[Rule, ...]  # exclusion lines that removed nothing, in the given order
    still_matched: tuple[tuple[Rule, Rule], ...]  # (exclusion line, a remaining rule that still covers it)
    # For each pair of still_matched: a host name the line covers and the rule matches.
    witnesses: Mapping[tuple[Rule, Rule], str] = field(default_factory=dict)
    # What could not be checked: (kind of rule that is left, exclusion lines it may defeat, such rules left).
    unverified: tuple[tuple[Kind, int, int], ...] = ()


@dataclass(frozen=True)
class Dropped:
    rules: dict[Rule, tuple[str, ...]]  # what is left, in the given order
    removed: int  # rules that were dropped
    unused: tuple[Rule, ...]  # lines that removed nothing, in the given order


def _span(network: Network) -> tuple[int, int]:
    return int(network.network_address), int(network.broadcast_address)


def _cut_networks(rules: Origins, lines: Sequence[Rule], kind: Kind,
                  used: set[Rule]) -> tuple[dict[Rule, tuple[str, ...]], int]:
    """Take the excluded networks of one family out of the rules of that family.

    Returns (what is left, how many of the given rules were dropped or cut).
    A line is used when it overlaps one of the given rules. An excluded
    network is cut out of resolving and no-resolve rules alike, whichever way
    the line itself is spelled; every piece keeps the spelling of its rule.
    """
    given = [(rule, ipaddress.ip_network(rule.value)) for rule in rules if rule.kind is kind]
    holes = [(line, ipaddress.ip_network(line.value)) for line in lines]
    hole_spans = [(line, *_span(hole)) for line, hole in holes]
    touched = 0
    left: dict[tuple[Network, bool], set[str]] = {}
    for rule, network in given:
        first, last = _span(network)
        hit = [line for line, hole_first, hole_last in hole_spans if hole_first <= last and first <= hole_last]
        if hit:
            touched += 1
            used.update(hit)
        left.setdefault((network, rule.no_resolve), set()).update(rules[rule])
    for _line, hole in holes:
        hole_first, hole_last = _span(hole)
        for network, no_resolve in list(left):
            first, last = _span(network)
            if hole_last < first or last < hole_first:
                continue
            origins = left.pop((network, no_resolve))
            if hole_first <= first and last <= hole_last:
                continue  # inside the excluded network: gone as a whole
            for piece in network.address_exclude(hole):  # it covers the excluded network: cut it out
                left.setdefault((piece, no_resolve), set()).update(origins)
    # As in a merge: a no-resolve network inside a resolving one says nothing more. A cut can
    # leave such a piece behind; it goes, and its origins stay with the network that covers it.
    resolving = {network_key(network): origins for (network, no_resolve), origins in left.items() if not no_resolve}
    for network in [network for network, no_resolve in left if no_resolve]:
        cover = covering(network, resolving)
        if cover is not None:
            cover.update(left.pop((network, True)))
    return {Rule(kind, str(network), no_resolve): tuple(sorted(origins))
            for (network, no_resolve), origins in left.items()}, touched


def _label_prefixes(pattern: str) -> dict[int, str]:
    """Where a wildcard can stand after it has matched a run of whole labels.

    Returns {position in the pattern: the shortest text of the form
    'label.label. ... label.' that takes the pattern there}; position 0 comes
    with ''. Labels are those of a real host name: letters, digits, '_' and
    inner '-', at most 63 characters. '*' matches any run of characters and
    '?' exactly one, dots included, as in rr.match.
    """
    # A state is (position in the pattern, where in a label, length of that label):
    # 0 = at the start of a label, 1 = after a letter, digit or '_', 2 = after a '-'.
    # A shortest-path search: a step that consumes a character costs one, a star that stops costs nothing.
    start = (0, 0, 0)
    texts = {start: ""}
    queue = deque([start])

    def reach(state: tuple[int, int, int], text: str, *, free: bool) -> None:
        if state not in texts or len(text) < len(texts[state]):
            texts[state] = text
            if free:
                queue.appendleft(state)
            else:
                queue.append(state)

    while queue:
        position, place, length = state = queue.popleft()
        text = texts[state]
        if position == len(pattern):
            continue
        symbol = pattern[position]
        if symbol == "*":  # the star matches nothing more
            reach((position + 1, place, length), text, free=True)
        if len(text) >= _MAX_NAME:
            continue
        for char in ("a", "-", ".") if symbol in "*?" else (symbol,):
            if char == ".":
                after = (0, 0) if place == 1 else None  # a label ends after a letter or digit only
            elif char == "-":
                after = (2, length + 1) if place else None  # and does not begin with '-'
            else:
                after = (1, length + 1)
            if after is not None and after[1] <= _MAX_LABEL:
                reach((position if symbol == "*" else position + 1, *after), text + char, free=False)
    return {position: texts[position, 0, 0] for position in range(len(pattern) + 1) if (position, 0, 0) in texts}


def wildcard_witness(pattern: str, suffix: str, *, prefixes: Mapping[int, str] | None = None) -> str | None:
    """A host name that DOMAIN-WILDCARD,pattern matches and DOMAIN-SUFFIX,suffix covers, or None.

    The answer is exact, not a guess from how the pattern is spelled: None
    means that no host name equal to the suffix or ending in '.' + suffix is
    matched by the pattern, with the matching rules of rr.match. prefixes
    takes the result of _label_prefixes when one pattern is asked about many suffixes.
    """
    best: str | None = None
    for position, text in (_label_prefixes(pattern) if prefixes is None else prefixes).items():
        # The pattern has matched whole labels up to here; the rest of it must match the suffix itself.
        if (len(text) + len(suffix) <= _MAX_NAME and (best is None or len(text) < len(best) - len(suffix))
                and re.fullmatch(wildcard_to_regex(pattern[position:]), suffix)):
            best = text + suffix
    return best


_SAMPLES = 32  # texts kept while a regular expression is read
_SAMPLE_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789-_."  # what a class is answered with, letters first
_SAMPLE_ESCAPES = {"d": "0", "w": "a"}
_GROUP_START = re.compile(r"\?(?::|P<\w+>|[aiLmsux]+[:)])")  # (?:  (?P<name>  (?i:  (?i)
_COUNT = re.compile(r"\{(\d+)(?:,\d*)?\}")


class _Unreadable(Exception):
    """The expression uses something the sampler does not read."""


def _some(*groups: Sequence[str]) -> list[str]:
    """The first few different texts of the groups; one longer than a host name can be is of no use."""
    return list(dict.fromkeys(text for group in groups for text in group if len(text) <= _MAX_NAME))[:_SAMPLES]


def _regex_samples(pattern: str) -> tuple[str, ...]:
    """A few texts a regular expression probably matches, read off the way it is written.

    Only the plain part of the syntax is read: literals, classes, groups,
    alternatives and repetitions. Anything else gives no samples at all.
    The samples are guesses: whoever uses one tries it on the real expression.
    """
    position = 0

    def alternatives() -> list[str]:
        nonlocal position
        found = sequence()
        while pattern.startswith("|", position):
            position += 1
            found = _some(found, sequence())
        return found

    def sequence() -> list[str]:
        texts = [""]
        while position < len(pattern) and pattern[position] not in "|)":
            options = repeated(atom())
            texts = _some([text + option for text in texts for option in options])
        return texts

    def atom() -> list[str]:
        nonlocal position
        char = pattern[position]
        position += 1
        if char == "(":
            if pattern.startswith("?", position):  # lookarounds, backreferences, comments: not read
                start = _GROUP_START.match(pattern, position)
                if start is None:
                    raise _Unreadable
                position = start.end()
                if start.group().endswith(")"):
                    return [""]  # (?i) only sets a flag
            found = alternatives()
            if not pattern.startswith(")", position):
                raise _Unreadable
            position += 1
            return found
        if char == "[":
            return [one_of_class()]
        if char == "\\":
            char = pattern[position]
            position += 1
            if char in _SAMPLE_ESCAPES:
                return [_SAMPLE_ESCAPES[char]]
            if char.isalnum():
                raise _Unreadable  # \b, \s, \1 and the like
            return [char]
        if char in "^$":
            return [""]
        if char == ".":
            return ["a"]
        if char in "*+?{":
            raise _Unreadable  # a repetition with nothing to repeat
        return [char]

    def one_of_class() -> str:
        nonlocal position
        negated = pattern.startswith("^", position)
        position += negated
        members: set[str] = set()
        first = True
        while True:
            char = pattern[position]
            position += 1
            if char == "]" and not first:
                break
            first = False
            if char == "[":
                raise _Unreadable  # [[:alpha:]] and sets within sets
            if char == "\\":
                char = pattern[position]
                position += 1
                if char == "d":
                    members.update("0123456789")
                    continue
                if char == "w":
                    members.update(_SAMPLE_CHARS[:36], "_")
                    continue
                if char.isalnum():
                    raise _Unreadable
            elif pattern.startswith("-", position) and not pattern.startswith("-]", position):
                low, high = char.lower(), pattern[position + 1].lower()
                position += 2
                if high == "\\" or high < low:
                    raise _Unreadable
                members.update(member for member in _SAMPLE_CHARS if low <= member <= high)
                continue
            members.add(char.lower())
        for candidate in _SAMPLE_CHARS:
            if (candidate in members) != negated:
                return candidate
        raise _Unreadable

    def repeated(options: list[str]) -> list[str]:
        nonlocal position
        if pattern.startswith(("?", "*"), position):
            position += 1
            options = _some(options, [""])  # once, or not at all
        elif pattern.startswith("+", position):
            position += 1
        elif pattern.startswith("{", position):
            count = _COUNT.match(pattern, position)
            if count is None or int(count.group(1)) > _MAX_LABEL:
                raise _Unreadable
            position = count.end()
            least = int(count.group(1))
            options = _some([option * least for option in options] if least else [*options, ""])
        else:
            return options
        if pattern.startswith(("?", "+"), position):
            position += 1  # lazy or possessive: the same texts
        return options

    try:
        found = alternatives()
        if position != len(pattern):
            raise _Unreadable  # a ')' that closes nothing
    except (_Unreadable, IndexError):
        return ()
    return tuple(dict.fromkeys(text.lower() for text in found))


def _is_host_name(text: str) -> bool:
    try:
        return parse_probe(text) == text
    except ValueError:
        return False


def regex_names(rule: Rule) -> tuple[str, ...]:
    """Host names a DOMAIN-REGEX rule matches, as far as they can be read off the expression.

    Every name returned is a real host name that the rule matches with the
    matching of rr.match; none is returned for an expression that cannot be read.
    """
    only = Matcher([rule])
    names = []
    for sample in _regex_samples(rule.value):
        text = sample.strip(".")
        # A sample that is no host name as it is may begin in the middle of a label ('-cdn.foo.com'
        # from an expression that is open at the front): start that label. Each sample is tried in
        # one form only, so that an expression is never run against texts made up to miss it.
        for name in (text, "a" + text):
            if _is_host_name(name):
                if only.hits(name):
                    names.append(name)
                break
    return tuple(dict.fromkeys(names))


def apply_excludes(rules: Origins, excludes: Sequence[Rule]) -> Excluded:
    """Remove what the exclusion lines name, then check that they took effect."""
    suffixes = {line.value for line in excludes if line.kind is Kind.DOMAIN_SUFFIX}
    exact = {line.value for line in excludes if line.kind is Kind.DOMAIN}
    # Written the same: the kind and the value. Whether a line says no-resolve never matters,
    # so an AS number is removed in both spellings, like a network.
    verbatim: dict[tuple[Kind, str], list[Rule]] = {}
    for line in excludes:
        if line.kind not in _DOMAIN_KINDS + _NETWORK_KINDS:
            verbatim.setdefault((line.kind, line.value), []).append(line)
    used: set[Rule] = set()
    removed = 0
    left: dict[Rule, tuple[str, ...]] = {}

    # One pass over the rules, whatever the number of exclusion lines.
    for rule, origins in rules.items():
        if rule.kind in _NETWORK_KINDS:
            continue
        gone = False
        if rule.kind in _DOMAIN_KINDS:
            if rule.kind is Kind.DOMAIN and rule.value in exact:
                used.add(rule)
                gone = True
            if suffixes:
                labels = rule.value.split(".")
                for start in range(len(labels)):
                    parent = ".".join(labels[start:])
                    if parent in suffixes:
                        used.add(Rule(Kind.DOMAIN_SUFFIX, parent))
                        gone = True
        elif (rule.kind, rule.value) in verbatim:
            used.update(verbatim[rule.kind, rule.value])
            gone = True
        if gone:
            removed += 1
        else:
            left[rule] = origins

    for kind in _NETWORK_KINDS:
        lines = [line for line in excludes if line.kind is kind]
        if lines:
            pieces, touched = _cut_networks(rules, lines, kind, used)
            left.update(pieces)
            removed += touched
        else:
            left.update((rule, origins) for rule, origins in rules.items() if rule.kind is kind)
    left = {rule: left[rule] for rule in sort_rules(left)}

    still_matched: list[tuple[Rule, Rule]] = []
    witnesses: dict[tuple[Rule, Rule], str] = {}
    checked = [line for line in dict.fromkeys(excludes) if line.kind in _DOMAIN_KINDS]
    if checked:
        matcher = Matcher(left)
        regexes = [(rule, regex_names(rule)) for rule in left if rule.kind is Kind.DOMAIN_REGEX]
        wildcards = [(rule, _label_prefixes(rule.value)) for rule in left if rule.kind is Kind.DOMAIN_WILDCARD]
        for line in checked:
            # rule -> a host name it matches although the line covers it
            covering: dict[Rule, str] = dict.fromkeys(matcher.hits(line.value), line.value)
            if line.kind is Kind.DOMAIN_SUFFIX:
                # Wildcards are decided exactly. Regular expressions cannot be: a probe that stands
                # for any subdomain, then the names read off each expression. A rule is blamed only
                # with a name to show; what these miss is left to the report of what could not be checked.
                for rule, prefixes in wildcards:
                    witness = wildcard_witness(rule.value, line.value, prefixes=prefixes)
                    if witness is not None:
                        covering.setdefault(rule, witness)
                below = f"{_PROBE_LABEL}.{line.value}"
                for rule in matcher.hits(below):
                    covering.setdefault(rule, below)
                under = "." + line.value
                for rule, names in regexes:
                    if rule not in covering:
                        name = next((name for name in names if name.endswith(under)), None)
                        if name is not None:
                            covering[rule] = name
            for rule in sort_rules(covering):
                still_matched.append((line, rule))
                witnesses[line, rule] = covering[rule]

    unverified = []
    for kind, line_kinds in _UNVERIFIABLE:
        lines = sum(1 for line in dict.fromkeys(excludes) if line.kind in line_kinds)
        remaining = sum(1 for rule in left if rule.kind is kind)
        if lines and remaining:
            unverified.append((kind, lines, remaining))

    unused = tuple(line for line in dict.fromkeys(excludes) if line not in used)
    return Excluded(rules=left, removed=removed, unused=unused, still_matched=tuple(still_matched),
                    witnesses=witnesses, unverified=tuple(unverified))


def apply_drops(rules: Origins, drops: Sequence[Rule]) -> Dropped:
    """Remove the rules written the same as a line: the kind and the value, nothing else.

    Unlike an exclusion, a line never reaches the subdomains under a suffix or the
    networks inside a network, and nothing is checked afterwards: it takes out one
    wide rule and keeps the narrower ones. Whether an IP rule says no-resolve never
    matters, as in an exclusion.
    """
    written = {(line.kind, line.value) for line in drops}
    left = {rule: origins for rule, origins in rules.items() if (rule.kind, rule.value) not in written}
    hit = {(rule.kind, rule.value) for rule in rules if rule not in left}
    unused = tuple(line for line in dict.fromkeys(drops) if (line.kind, line.value) not in hit)
    return Dropped(rules=left, removed=len(rules) - len(left), unused=unused)
