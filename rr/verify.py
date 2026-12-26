"""Check the products with the real programs: every .srs exists, sing-box
loads and matches them (every rule set that carries a regular expression, and
one in ten of the rest), sing-box agrees with every assertion of the recipes,
and Xray loads every category of the .dat files without a single error or
warning.

Regular expressions are not checked in Python: Go's syntax differs, so the
programs that will run the rules are the only reliable judges.
"""

from __future__ import annotations

import ipaddress
import json
import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

from rr.adapters.xray import xray_tag
from rr.model import Kind, ParseError, Rule
from rr.standard import load_standard
from rr.tools import ToolPaths

_PROBE_KINDS = (Kind.DOMAIN, Kind.DOMAIN_SUFFIX, Kind.IP_CIDR, Kind.IP_CIDR6)
_IP_KINDS = frozenset({Kind.IP_CIDR, Kind.IP_CIDR6})
_TAGS_PER_RULE = 200
_SAMPLE_EVERY = 10
_XRAY_TIMEOUT = 300
_MATCH_TIMEOUT = 60
# Kinds that end up as regular expressions in sing-box: a bad one only shows when the file is loaded.
_REGEX_KINDS = frozenset({Kind.DOMAIN_REGEX.value, Kind.DOMAIN_WILDCARD.value})
_LOAD_PROBE = "rr-load-check.invalid"  # matches nothing; used when a rule set offers no probe
_XRAY_COMPLAINTS = ("[Error]", "[Warning]")


def probe_for(rules: Sequence[Rule]) -> str | None:
    """A domain or address that the rule set must match, or None when it has no such rule."""
    for kind in _PROBE_KINDS:
        for rule in rules:
            if rule.kind is kind:
                if kind in _IP_KINDS:
                    return str(ipaddress.ip_network(rule.value).network_address)
                return rule.value
    return None


def wildcard_probe(pattern: str) -> str:
    """A domain that a DOMAIN-WILDCARD pattern must match."""
    return pattern.replace("*", "x").replace("?", "y")


def xray_test_config(site_tags: Sequence[str], ip_tags: Sequence[str]) -> dict:
    """A minimal Xray configuration that references every given category."""
    def rules(key: str, file: str, tags: Sequence[str]) -> list[dict]:
        return [{"type": "field", key: [f"ext:{file}:{tag}" for tag in tags[start:start + _TAGS_PER_RULE]],
                 "outboundTag": "block"}
                for start in range(0, len(tags), _TAGS_PER_RULE)]

    return {
        "log": {"loglevel": "warning"},
        "inbounds": [{"listen": "127.0.0.1", "port": 10808, "protocol": "socks"}],
        "outbounds": [{"protocol": "freedom", "tag": "direct"}, {"protocol": "blackhole", "tag": "block"}],
        "routing": {"rules": rules("domain", "rr-site.dat", site_tags) + rules("ip", "rr-ip.dat", ip_tags)},
    }


def _run(command: list[str], *, timeout: int, env: dict[str, str] | None = None) -> tuple[int | None, str]:
    """Return (exit code, stdout + stderr); the exit code is None when the program could not finish."""
    try:
        result = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, str(exc)
    return result.returncode, result.stdout + result.stderr


def _check_matches(out_dir: Path, tools: ToolPaths, entries: Sequence[dict], problems: list[str]) -> None:
    by_name = sorted(entries, key=lambda entry: entry["name"])
    sample = {entry["name"]: entry for entry in by_name[::_SAMPLE_EVERY]}
    sample.update((entry["name"], entry) for entry in by_name
                  if _REGEX_KINDS & entry["counts"].keys())
    for name in sorted(sample):
        formats = sample[name]["formats"]
        srs = out_dir / formats["sing-box"]["binary"]
        standard = out_dir / formats["standard"]["path"]
        if not srs.is_file():
            continue  # already reported as missing
        try:
            rules = load_standard(standard.read_text(encoding="utf-8"), formats["standard"]["path"])
        except (OSError, ParseError) as exc:
            problems.append(f"{name}: cannot read the standard file: {exc}")
            continue
        probes = [wildcard_probe(rule.value) for rule in rules if rule.kind is Kind.DOMAIN_WILDCARD]
        first = probe_for(rules)
        if first is not None:
            probes.insert(0, first)
        binary = formats["sing-box"]["binary"]
        command = [str(tools.sing_box), "rule-set", "match", "--format", "binary", str(srs)]
        if not probes:
            # Nothing to match against, but the file must at least load.
            code, output = _run([*command, _LOAD_PROBE], timeout=_MATCH_TIMEOUT)
            if code != 0:
                last = (output.strip().splitlines() or ["no output"])[-1]
                problems.append(f"{name}: sing-box cannot load {binary} (exit {code}): {last}")
        for probe in probes:
            _code, output = _run([*command, probe], timeout=_MATCH_TIMEOUT)
            if "match rules" not in output:
                problems.append(f"{name}: sing-box does not match {probe!r} in {binary}")


def _check_assertions(out_dir: Path, tools: ToolPaths, entries: Sequence[dict], problems: list[str]) -> None:
    """The build checked the assertions with its own matcher; the program that will run the rules has the last word."""
    for entry in sorted(entries, key=lambda entry: entry["name"]):
        checks = entry.get("assert") or {}
        binary = entry["formats"]["sing-box"]["binary"]
        if not (out_dir / binary).is_file():
            continue  # already reported as missing
        name = entry["name"]
        command = [str(tools.sing_box), "rule-set", "match", "--format", "binary", str(out_dir / binary)]
        for probe in checks.get("match", []):
            _code, output = _run([*command, probe], timeout=_MATCH_TIMEOUT)
            if "match rules" not in output:
                problems.append(f"{name}: sing-box does not match {probe!r} although the recipe says it must")
        for probe in checks.get("no_match", []):
            code, output = _run([*command, probe], timeout=_MATCH_TIMEOUT)
            if "match rules" in output:
                problems.append(f"{name}: sing-box matches {probe!r} although the recipe says it must not")
            elif code != 0:  # no match was printed, but only because the program did not get that far
                last = (output.strip().splitlines() or ["no output"])[-1]
                problems.append(f"{name}: sing-box could not check {probe!r} against {binary} (exit {code}): {last}")


def _check_xray(out_dir: Path, tools: ToolPaths, entries: Sequence[dict], work_dir: Path,
                problems: list[str]) -> None:
    site_tags = [entry["formats"]["xray"]["site"]["tag"] for entry in entries
                 if "site" in entry["formats"].get("xray", {})]
    ip_tags = [entry["formats"]["xray"]["ip"]["tag"] for entry in entries
               if "ip" in entry["formats"].get("xray", {})]
    if not site_tags and not ip_tags:
        return
    work_dir.mkdir(parents=True, exist_ok=True)
    config = work_dir / "xray-test.json"
    config.write_text(json.dumps(xray_test_config(site_tags, ip_tags), indent=2) + "\n", encoding="utf-8")
    env = {**os.environ, "XRAY_LOCATION_ASSET": str((out_dir / "xray").resolve())}
    code, output = _run([str(tools.xray), "run", "-test", "-c", str(config)],
                        timeout=_XRAY_TIMEOUT, env=env)
    # Xray drops an entry it cannot use (a bad regular expression, say), logs a
    # line about it and still reports "Configuration OK". Any complaint is a failure.
    complaints = [line for line in output.splitlines() if any(mark in line for mark in _XRAY_COMPLAINTS)]
    if code != 0 or "Configuration OK" not in output or complaints:
        shown = complaints[:5] or output.strip().splitlines()[-5:]
        problems.append(f"xray: run -test failed (exit {code}, {len(complaints)} error/warning lines) for "
                        f"{len(site_tags)} site and {len(ip_tags)} ip categories: " + " | ".join(shown))


def verify(out_dir: Path, tools: ToolPaths, *, work_dir: Path | None = None) -> list[str]:
    """Return the list of problems found; an empty list means everything passed.

    work_dir is where the temporary Xray configuration is written
    (default: .cache/verify under the current directory).
    """
    try:
        catalog = json.loads((out_dir / "catalog.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"cannot read {out_dir / 'catalog.json'}: {exc}"]
    entries = catalog["rulesets"]
    problems: list[str] = []
    by_name = {entry["name"]: entry for entry in entries}
    for entry in entries:
        if not (current := entry.get("alias_of")):
            continue
        if current not in by_name:
            problems.append(f"{entry['name']}: unknown alias target {current}")
            continue
        # Loading every tag below would not catch a copy that points at the
        # current tag instead of publishing its own former tag.
        original = by_name[current]["formats"].get("xray", {})
        copy = entry["formats"].get("xray", {})
        for kind in ("site", "ip"):
            expected = dict(original[kind], tag=xray_tag(entry["name"])) if kind in original else None
            if copy.get(kind) != expected:
                problems.append(f"{entry['name']}: inconsistent former Xray {kind} address for {current}")
    with_binary = [entry for entry in entries if "binary" in entry["formats"].get("sing-box", {})]
    for entry in with_binary:
        binary = entry["formats"]["sing-box"]["binary"]
        srs = out_dir / binary
        if not srs.is_file() or srs.stat().st_size == 0:
            problems.append(f"{entry['name']}: {binary} is missing or empty")
    _check_matches(out_dir, tools, with_binary, problems)
    _check_assertions(out_dir, tools, with_binary, problems)
    _check_xray(out_dir, tools, entries, work_dir or Path(".cache") / "verify", problems)
    return problems
