"""Everything a build says about itself: catalog.json, manifest.json,
SOURCES.md, overview.md and taxonomy.md."""

from __future__ import annotations

import fnmatch
from collections.abc import Mapping, Sequence

from rr.adapters import AdapterOutput
from rr.layers import Built, Layers
from rr.model import Kind, RuleSet
from rr.names import match_key
from rr.rawlayer import RawLayer
from rr.recipes import Recipes
from rr.sources import Source

# Fixed order, after "standard". The two surge-* are the Surge files split for DOMAIN-SET and
# RULE-SET (rr/adapters/surge_split.py), the three mihomo-* the mihomo files split by behavior
# (rr/adapters/mihomo_split.py): each group together is one rule set.
SOFTWARE = ("surge", "surge-domainset", "surge-ruleset", "mihomo", "mihomo-domain", "mihomo-ipcidr", "mihomo-classical", "sing-box", "xray")
LAYER_LABELS = (("upstream", "原料"), ("merged", "合成"), ("bundle", "全集"))
REGION_LABELS = (("cn", "国内"), ("global", "国外"), ("none", "未定"))
NOTHING = "（无）"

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
    entry = {
        "name": rs.name, "layer": rs.layer, "folder": built.folder, "region": built.region,
        "aliases": aliases.get(rs.name, []), "members": list(built.members),
        "sources": [{"id": source, "license": license} for source, license in rs.credits],
        "license": rs.license_in(licenses), "total": len(rs.rules), "counts": rs.counts(),
        "excluded": built.excluded, "provenance": provenance_path(rs.name),
        "assert": {"match": list(built.match), "no_match": list(built.no_match)},
        "formats": _formats(rs, outputs)}
    if built.alias_of:
        entry["alias_of"] = built.alias_of
    return entry


def build_catalog(raw: RawLayer, layers: Layers, recipes: Recipes, outputs: Mapping[str, AdapterOutput],
                  licenses: Mapping[str, str]) -> dict:
    """catalog.json, schema 2: the three layers in one list, sorted by name, and the folders."""
    aliases: dict[str, list[str]] = {}  # service name -> the alias keys that lead to it, sorted
    by_key = {service.key: service.name for service in recipes.services()}
    for alias, target in sorted(recipes.aliases.items()):
        if target in by_key:
            aliases.setdefault(by_key[target], []).append(alias)
    rulesets = [_built_entry(built, aliases, outputs, licenses) for built in layers.built]
    opt_out = {service.name for service in recipes.services() if not service.auto_bundle}
    for entry in rulesets:
        if entry["name"] in opt_out:
            entry["auto_bundle"] = False
    rulesets += [{"name": rs.name, "layer": "upstream", "folder": "upstream", "source": rs.source,
                  "origin": rs.origin, "license": rs.license_in(licenses), "total": len(rs.rules),
                  "counts": rs.counts(), "notes": dict(rs.notes), "formats": _formats(rs, outputs)}
                 for rs in raw.rulesets]
    folders = [{"id": folder.id, "title": folder.title, "services": len(folder.services),
                "bundles": sorted(bundle.name for bundle in folder.bundles)} for folder in recipes.folders]
    folders.append({"id": "upstream", "title": "原料层", "services": 0, "bundles": []})
    report = {
        # how many merged and bundle rule sets a marker rule ([markers] drop) was kept out of
        "marker_rules_dropped": sum(1 for built in layers.built if built.markers_dropped and not built.alias_of),
        "unused_excludes": [{"ruleset": name, "line": line} for name, line in layers.unused_excludes],
        "leaks": [{"ruleset": name, "line": line, "bundle": bundle} for name, line, bundle in layers.leaks],
        "unverified": [{"ruleset": name, "reason": reason, "lines": lines, "rules": rules}
                       for name, reason, lines, rules in layers.unverified]}
    return {"schema": 2, "folders": folders, "rulesets": sorted(rulesets, key=lambda entry: entry["name"]),
            "empty": list(raw.empty), "report": report}


def build_manifest(sources: Sequence[Source], lock: Mapping[str, dict], catalog: dict, *,
                   main_commit: str | None, tool_versions: Mapping[str, str]) -> dict:
    # A manifest counts physical outputs, including every published address.
    # The human-readable index and overview count independent services.
    rulesets = catalog["rulesets"]
    former = sum(1 for entry in rulesets if entry.get("alias_of"))
    return {
        "schema": 1,
        "main_commit": main_commit,
        "sources": {source.id: {"repo": lock[source.id]["repo"], "branch": lock[source.id]["branch"],
                                "commit": lock[source.id]["commit"],
                                "committed_at": lock[source.id]["committed_at"],
                                "license": source.license}
                    for source in sources},
        "tools": dict(tool_versions),
        "totals": {"rulesets": len(rulesets),
                   "rules": sum(entry["total"] for entry in rulesets),
                   **({"former_addresses": former} if former else {}),
                   "empty": len(catalog["empty"]),
                   "layers": {layer: sum(1 for entry in rulesets if entry["layer"] == layer)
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


def _code(text: str) -> str:
    """A rule line as inline code that is safe inside a table cell."""
    return "`" + text.replace("|", "\\|") + "`"


def _leaks_section(leaks: Sequence[tuple[str, str, str]]) -> list[str]:
    """The table of exclusions that did not carry over to a bundle; shown in overview.md and taxonomy.md."""
    lines = ["", "## 排除了但全集里还命中的", ""]
    if not leaks:
        return [*lines, NOTHING]
    lines += ["每份排除清单只管它自己那份规则集。下面这些行在服务上排除了，但包含这个服务的全集还会命中它，",
              "因为全集还直接放了上游的总表。想让它从全集里也消失，就在那个全集的排除清单里再写一行。", "",
              "| 规则集 | 排除的行 | 还命中它的全集 |", "|---|---|---|"]
    lines.extend(f"| {name} | {_code(line)} | {bundle} |" for name, line, bundle in leaks)
    return lines


# Why an exclusion could not be checked, by the kind of rule that is left in the rule set.
_UNVERIFIED_REASONS = {
    Kind.IP_ASN.value: "排除了网段，但规则集里还有按 AS 号匹配的规则（`IP-ASN`）",
    Kind.DOMAIN_KEYWORD.value: "排除了域名后缀，但规则集里还有关键字规则，名字里带着关键字的子域名仍会命中（`DOMAIN-KEYWORD`）",
    Kind.DOMAIN_REGEX.value: "排除了域名，但规则集里还有正则规则（`DOMAIN-REGEX`）",
    Kind.URL_REGEX.value: "排除了域名，但规则集里还有按网址匹配的正则规则（`URL-REGEX`）",
    Kind.AND.value: "排除了域名或网段，但规则集里还有逻辑规则（`AND`）",
}


def _unverified_section(unverified: Sequence[tuple[str, str, int, int]]) -> list[str]:
    """The table of exclusions that could not be checked; shown in overview.md and taxonomy.md."""
    lines = ["", "## 排除后核对不了的", ""]
    if not unverified:
        return [*lines, NOTHING]
    lines += ["排除之后，构建会检查被排除的域名和网段是不是真的不再命中。下面这几类规则它查不全：一个 AS 号包含哪些网段，",
              "离线查不出来；关键字规则会命中任何带着这个关键字的名字，包括被排除域名下面的子域名；正则可以不写出域名本身",
              "就命中它的子域名；逻辑规则里可以套着域名或网段条件。所以这些排除不保证完全生效。",
              "要保证生效，把“原因”一栏写的那类规则里相关的那一条，也写进同一份排除清单。", "",
              "| 规则集 | 原因 | 排除行 | 这类规则还剩 |", "|---|---|---|---|"]
    lines.extend(f"| {name} | {_UNVERIFIED_REASONS[reason]} | {count} | {rules} |"
                 for name, reason, count, rules in unverified)
    return lines


def render_overview(catalog: dict, sources: Sequence[Source]) -> str:
    rulesets = [entry for entry in catalog["rulesets"] if not entry.get("alias_of")]
    former = len(catalog["rulesets"]) - len(rulesets)
    report = catalog.get("report", {})
    software = [name for name in SOFTWARE if any(name in entry["formats"] for entry in rulesets)] \
        or list(SOFTWARE)
    layers = "、".join(f"{label} {sum(1 for entry in rulesets if entry.get('layer') == layer)}"
                      for layer, label in LAYER_LABELS)
    lines = [
        "# 规则库概览",
        "",
        f"- 规则集：{len(rulesets)} 份（{layers}）",
        f"- 规则：{sum(entry['total'] for entry in rulesets)} 条",
        *([f"- 另有 {former} 个旧地址跟随新地址更新，不重复计数。对应关系见 [分类总表](taxonomy.md#旧地址)。"]
          if former else []),
        f"- 空清单：{len(catalog['empty'])} 份",
        f"- 去掉了标记规则的合成版和全集：{report.get('marker_rules_dropped', 0)} 份"
        "（上游作者写在每个文件里的记号，只留在原料层；清单见 `rules/upstream.toml` 的 `[markers]`）",
        "",
        "## 各来源",
        "",
        "只统计原料层。",
        "",
        "| 来源 | 规则集 | 规则 |",
        "|---|---|---|",
    ]
    for source in sources:
        own = [entry for entry in rulesets if entry.get("source") == source.id]  # the raw layer only
        lines.append(f"| {source.id} | {len(own)} | {sum(entry['total'] for entry in own)} |")

    lines += ["", "## 各软件少了的规则", "",
              "某个软件表达不了的规则类型，不会写进它的文件。下面是所有规则集加起来少了多少条。", "",
              "`surge-domainset`、`surge-ruleset` 是 Surge 的拆分文件，两个合起来是一份规则集；"
              "Surge 表达不了的规则记在 `surge-ruleset` 下。"
              "`mihomo-domain`、`mihomo-ipcidr`、`mihomo-classical` 是 Clash 的拆分文件，三个合起来是一份规则集；"
              "三个文件都放不下的规则记在 `mihomo-classical` 下；上游把同一个网段带和不带 `no-resolve` 各写了一行的，"
              "纯网段文件里只有一行，少掉的那行记在 `mihomo-ipcidr` 下。", "",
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
              "一条规则都表达不了的规则集，不给这个软件生成文件。Surge 和 Clash 的拆分文件例外：每份规则集都有，"
              "没有规则的也生成，文件里只有开头的注释，比如只有 `USER-AGENT` 规则的规则集，Clash 的三个拆分文件都是 0 条。", "",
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
        lines.append(NOTHING)

    lines += ["", "## 规则最多的 10 份", "", "| 规则集 | 规则 |", "|---|---|"]
    largest = sorted(rulesets, key=lambda entry: (-entry["total"], entry["name"]))[:10]
    lines.extend(f"| {entry['name']} | {entry['total']} |" for entry in largest)

    lines += ["", "## 空清单", "", "上游文件里没有任何规则，所以没有生成规则集。", ""]
    lines.extend(f"- {name}" for name in catalog["empty"])
    if not catalog["empty"]:
        lines.append(NOTHING)
    lines += _leaks_section([(leak["ruleset"], leak["line"], leak["bundle"]) for leak in report.get("leaks", [])])
    lines += _unverified_section([(item["ruleset"], item["reason"], item["lines"], item["rules"])
                                  for item in report.get("unverified", [])])
    return "\n".join(lines) + "\n"


def _placements(recipes: Recipes, raw_names: Sequence[str]) -> list[tuple[str, str, str]]:
    """(upstream list, where it went, how) for every list of the sources that are not the v2fly one."""
    v2fly = recipes.draft.region_cn.split("/")[1]
    rows = []
    for name in raw_names:
        if name.split("/")[1] == v2fly:
            continue
        key = match_key(name)
        found = []
        for service in recipes.services():
            if name in service.sources:
                if key == match_key(service.key):
                    how = "同名"
                else:
                    how = "别名" if recipes.aliases.get(key) == service.key else "指定"
                found.append((service.name, how))
        found.extend((bundle.name, "全集") for bundle in recipes.bundles() if name in bundle.members)
        found.extend(("—", f"只留在原料层：{why}") for patterns, why in recipes.keep
                     if any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns))
        found.extend(("—", f"待归位：{why}") for pending, why in recipes.pending if pending == name)
        rows.extend((name, where, how) for where, how in found)
    return rows


def render_taxonomy(recipes: Recipes, layers: Layers, raw: RawLayer) -> str:
    """taxonomy.md: what every folder holds, what every bundle is made of, and where every list went."""
    built = {item.ruleset.name: item for item in layers.built}
    raw_names = sorted([*(rs.name for rs in raw.rulesets), *raw.empty])

    lines = ["# 分类总表", "", "## 各大类", "",
             "| 大类 | 含义 | 服务 | 国内 | 国外 | 未定 | 全集 |", "|---|---|---|---|---|---|---|"]
    for folder in recipes.folders:
        regions = " | ".join(str(sum(1 for service in folder.services if service.region == region))
                             for region, _label in REGION_LABELS)
        bundles = "、".join(bundle.name for bundle in folder.bundles) or "—"
        lines.append(f"| {folder.id} | {folder.title} | {len(folder.services)} | {regions} | {bundles} |")

    lines += ["", "## 每个全集由什么组成", "", "全集可以直接写进配置。它是下面列出的清单、服务和全集的并集。"]
    for bundle in recipes.bundles():
        rs = built[bundle.name].ruleset
        credits = "、".join(f"{source}（{license}）" for source, license in rs.credits)
        lines += ["", f"### {bundle.name}", "", f"规则 {len(rs.rules)} 条；来源：{credits}", ""]
        lines.extend(f"- {member}" for member in bundle.members)
        if bundle.services:
            region = dict(REGION_LABELS)[bundle.services]
            local = [service for service in recipes.services()
                     if service.folder == bundle.folder and service.region == bundle.services]
            excluded = [service.key for service in local if not bundle.selects(service)]
            if excluded:
                lines.append(f"- 按地区收录本大类的{region}服务，共 {len(local) - len(excluded)} 个")
                lines.append(f"- 未按地区自动收录：{'、'.join(excluded)}")
            else:
                lines.append(f"- 本大类全部{region}服务，共 {len(local)} 个")
        if bundle.without:
            lines.append(f"- 去掉和这些清单相同的规则：{'、'.join(bundle.without)}")

    v2fly = recipes.draft.region_cn.split("/")[1]
    lines += ["", "## 每份原料去了哪里", "",
              f"只列 `{v2fly}` 以外的来源：`{v2fly}` 的清单绝大多数是自己成为一个同名的服务。", "",
              "| 原料 | 去向 | 方式 |", "|---|---|---|"]
    lines.extend(f"| {name} | {where} | {how} |" for name, where, how in _placements(recipes, raw_names))

    lines += ["", "## 只留在原料层的", "", "| 原因 | 原料份数 |", "|---|---|"]
    for patterns, why in recipes.keep:
        covered = sum(1 for name in raw_names if any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns))
        lines.append(f"| {why} | {covered} |")

    lines += ["", "## 待归位的", ""]
    lines.extend(f"- {name}：{why}" for name, why in recipes.pending)
    if not recipes.pending:
        lines.append(NOTHING)

    misc = [service for service in recipes.services() if service.folder == "misc"]
    counts = "、".join(f"{label} {sum(1 for service in misc if service.region == region)}"
                      for region, label in REGION_LABELS)
    lines += ["", "## 还在 misc 里的", "", f"共 {len(misc)} 个：{counts}", "",
              " ".join(service.key for service in misc) or NOTHING]

    former = [item for item in layers.built if item.alias_of]
    if former:
        lines += ["", "## 旧地址", "", "原来的订阅地址和 Xray 分类名可以继续用。修改配方或增减规则时请用新地址。",
                  "", "| 旧地址 | 新地址 |", "|---|---|"]
        lines.extend(f"| `{item.ruleset.name}` | `{item.alias_of}` |" for item in former)

    lines += ["", "## 标记还没定的服务", ""]
    undecided = [(folder.id, [service.key for service in folder.services if service.region == "none"])
                 for folder in recipes.folders]
    if any(keys for _folder, keys in undecided):
        lines += ["这些服务照常生成，但不进本大类的国内、国外两个全集。", ""]
    lines.extend(f"- {folder}（{len(keys)} 个）：{' '.join(keys)}" for folder, keys in undecided if keys)
    if not any(keys for _folder, keys in undecided):
        lines.append(NOTHING)

    lines += ["", "## 没起作用的排除", ""]
    lines.extend(f"- {name}：{_code(line)}" for name, line in layers.unused_excludes)
    if not layers.unused_excludes:
        lines.append(NOTHING)

    lines += _leaks_section(layers.leaks)
    lines += _unverified_section(layers.unverified)
    return "\n".join(lines) + "\n"
