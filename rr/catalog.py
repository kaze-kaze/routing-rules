"""Everything a build says about itself: catalog.json, manifest.json,
SOURCES.md and overview.md."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from rr.adapters import AdapterOutput
from rr.layers import Built, Layers
from rr.model import Kind, RuleSet
from rr.rawlayer import RawLayer
from rr.recipes import Recipes
from rr.sources import Source

SOFTWARE = ("surge", "mihomo", "sing-box", "xray")  # fixed order, after "standard"

# Friendlier wording for the counters parsers keep about lines they did not take in.
_NOTE_LABELS = {
    "skipped_whitelist": "白名单行",
    "skipped_regex": "正则行",
    "skipped_ip": "纯 IP 行",
    "skipped_other": "其他认不出域名的行",
}


def provenance_path(name: str) -> str:
    """Where the provenance file of a merged or bundle rule set is written, relative to the output root."""
    return f"provenance/{name}.tsv"


def _formats(rs: RuleSet, outputs: Mapping[str, AdapterOutput]) -> dict:
    formats = {"standard": {"path": f"standard/{rs.name}.list"}}
    for software in SOFTWARE:
        if software not in outputs:
            continue
        entry = dict(outputs[software].refs.get(rs.name, {}))
        if rs.name in outputs[software].omitted:
            entry["omitted"] = dict(outputs[software].omitted[rs.name])
        formats[software] = entry
    return formats


def _built_entry(built: Built, aliases: Mapping[str, list[str]], outputs: Mapping[str, AdapterOutput],
                 licenses: Mapping[str, str]) -> dict:
    rs = built.ruleset
    return {
        "name": rs.name, "layer": rs.layer, "folder": built.folder, "region": built.region,
        "aliases": aliases.get(rs.name, []), "members": list(built.members),
        "sources": [{"id": source, "license": license} for source, license in rs.credits],
        "license": rs.license_in(licenses), "total": len(rs.rules), "counts": rs.counts(),
        "excluded": built.excluded, "provenance": provenance_path(rs.name),
        "assert": {"match": list(built.match), "no_match": list(built.no_match)},
        "formats": _formats(rs, outputs)}


def build_catalog(raw: RawLayer, layers: Layers, recipes: Recipes, outputs: Mapping[str, AdapterOutput],
                  licenses: Mapping[str, str]) -> dict:
    """catalog.json, schema 2: the three layers in one list, sorted by name, and the folders."""
    aliases: dict[str, list[str]] = {}  # service name -> the alias keys that lead to it, sorted
    by_key = {service.key: service.name for service in recipes.services()}
    for alias, target in sorted(recipes.aliases.items()):
        if target in by_key:
            aliases.setdefault(by_key[target], []).append(alias)
    rulesets = [_built_entry(built, aliases, outputs, licenses) for built in layers.built]
    rulesets += [{"name": rs.name, "layer": "upstream", "folder": "upstream", "source": rs.source,
                  "origin": rs.origin, "license": rs.license_in(licenses), "total": len(rs.rules),
                  "counts": rs.counts(), "notes": dict(rs.notes), "formats": _formats(rs, outputs)}
                 for rs in raw.rulesets]
    folders = [{"id": folder.id, "title": folder.title, "services": len(folder.services),
                "bundles": sorted(bundle.name for bundle in folder.bundles)} for folder in recipes.folders]
    folders.append({"id": "upstream", "title": "原料层", "services": 0, "bundles": []})
    report = {
        # how many merged and bundle rule sets a marker rule ([markers] drop) was kept out of
        "marker_rules_dropped": sum(1 for built in layers.built if built.markers_dropped),
        "unused_excludes": [{"ruleset": name, "line": line} for name, line in layers.unused_excludes],
        "leaks": [{"ruleset": name, "line": line, "bundle": bundle} for name, line, bundle in layers.leaks]}
    return {"schema": 2, "folders": folders, "rulesets": sorted(rulesets, key=lambda entry: entry["name"]),
            "empty": list(raw.empty), "report": report}


def build_manifest(sources: Sequence[Source], lock: Mapping[str, dict], catalog: dict, *,
                   main_commit: str | None, tool_versions: Mapping[str, str]) -> dict:
    return {
        "schema": 1,
        "main_commit": main_commit,
        "sources": {source.id: {"repo": lock[source.id]["repo"], "branch": lock[source.id]["branch"],
                                "commit": lock[source.id]["commit"],
                                "committed_at": lock[source.id]["committed_at"],
                                "license": source.license}
                    for source in sources},
        "tools": dict(tool_versions),
        "totals": {"rulesets": len(catalog["rulesets"]),
                   "rules": sum(entry["total"] for entry in catalog["rulesets"]),
                   "empty": len(catalog["empty"]),
                   "layers": {layer: sum(1 for entry in catalog["rulesets"] if entry["layer"] == layer)
                              for layer in ("upstream", "merged", "bundle")}},
    }


def render_sources_md(sources: Sequence[Source], lock: Mapping[str, dict]) -> str:
    lines = [
        "# 上游来源",
        "",
        "每个上游锁定在下表的提交上。许可证一栏写 `NONE` 表示上游没有声明许可证。",
        "",
        "| 代号 | 仓库 | 分支 | 提交 | 提交时间 | 许可证 | 文件数 |",
        "|---|---|---|---|---|---|---|",
    ]
    for source in sources:
        entry = lock[source.id]
        lines.append(f"| {source.id} | https://github.com/{entry['repo']} | {entry['branch']} | "
                     f"{entry['commit']} | {entry['committed_at']} | {source.license} | {entry['files']} |")
    own = [(source, spec) for source in sources for spec in source.lists if spec.license is not None]
    if own:
        lines += ["", "下面这些文件的许可证和所属上游的其余部分不同：", "",
                  "| 代号 | 文件 | 许可证 |", "|---|---|---|"]
        for source, spec in own:
            prefix = f"{spec.root}/" if spec.root else ""
            files = "、".join(f"`{prefix}{pattern}`" for pattern in spec.include)
            lines.append(f"| {source.id} | {files} | {spec.license} |")
    return "\n".join(lines) + "\n"


def _has_file(entry: dict) -> bool:
    """True when a per-software catalog entry points at something (not just 'omitted')."""
    return any(key != "omitted" for key in entry)


def render_overview(catalog: dict, sources: Sequence[Source]) -> str:
    rulesets = catalog["rulesets"]
    software = [name for name in SOFTWARE if any(name in entry["formats"] for entry in rulesets)] \
        or list(SOFTWARE)
    lines = [
        "# 规则库概览",
        "",
        f"- 规则集：{len(rulesets)} 份",
        f"- 规则：{sum(entry['total'] for entry in rulesets)} 条",
        f"- 空清单：{len(catalog['empty'])} 份",
        "",
        "## 各来源",
        "",
        "| 来源 | 规则集 | 规则 |",
        "|---|---|---|",
    ]
    for source in sources:
        own = [entry for entry in rulesets if entry.get("source") == source.id]  # the raw layer only
        lines.append(f"| {source.id} | {len(own)} | {sum(entry['total'] for entry in own)} |")

    lines += ["", "## 各软件少了的规则", "",
              "某个软件表达不了的规则类型，不会写进它的文件。下面是所有规则集加起来少了多少条。", "",
              "| 软件 | 类型 | 条数 |", "|---|---|---|"]
    for name in software:
        totals = dict.fromkeys((kind.value for kind in Kind), 0)
        for entry in rulesets:
            for kind, count in entry["formats"].get(name, {}).get("omitted", {}).items():
                totals[kind] += count
        missing = [(kind, count) for kind, count in totals.items() if count]
        if not missing:
            lines.append(f"| {name} | — | 0 |")
        lines.extend(f"| {name} | {kind} | {count} |" for kind, count in missing)

    lines += ["", "## 各软件没有对应文件的规则集数", "",
              "一条规则都表达不了的规则集，不给这个软件生成文件。", "",
              "| 软件 | 规则集数 |", "|---|---|"]
    for name in software:
        without = sum(1 for entry in rulesets if not _has_file(entry["formats"].get(name, {})))
        lines.append(f"| {name} | {without} |")

    lines += ["", "## 解析时没并入的行", ""]
    notes: dict[str, int] = {}
    for entry in rulesets:
        for key, count in entry.get("notes", {}).items():
            notes[key] = notes.get(key, 0) + count
    for key in sorted(notes):
        label = f"（{_NOTE_LABELS[key]}）" if key in _NOTE_LABELS else ""
        lines.append(f"- {key}{label}：{notes[key]} 行")
    if not notes:
        lines.append("（无）")

    lines += ["", "## 规则最多的 10 份", "", "| 规则集 | 规则 |", "|---|---|"]
    largest = sorted(rulesets, key=lambda entry: (-entry["total"], entry["name"]))[:10]
    lines.extend(f"| {entry['name']} | {entry['total']} |" for entry in largest)

    lines += ["", "## 空清单", "", "上游文件里没有任何规则，所以没有生成规则集。", ""]
    lines.extend(f"- {name}" for name in catalog["empty"])
    if not catalog["empty"]:
        lines.append("（无）")
    return "\n".join(lines) + "\n"


def render_taxonomy(recipes: Recipes, layers: Layers, raw: RawLayer) -> str:
    return "# 分类总表\n"
