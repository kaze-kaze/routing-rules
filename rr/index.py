"""The directory of everything a build publishes, as linked Markdown pages:
README.md (the front page of the release branch), one page per folder and
one or more per upstream source. Every rule set is on exactly one of them,
with the address each program is given.

Written from the catalog and the manifest alone, and without anything that
changes from one build to the next (no dates, no commits): the pages change
only when the rule sets do.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from urllib.parse import quote

REPO = "kaze-kaze/routing-rules"  # where the products are published: the addresses are built from it
SPLIT_ABOVE = 400  # an upstream source with more rule sets than this gets a page per first character
FRONT = "README.md"
NOTHING = "（无）"
ICONS = {"gfw": "🧱", "cn": "🐼", "proxy": "🚀", "direct": "🏠", "geoip": "🧭", "ai": "🤖", "streaming": "🎬",
         "social": "💬", "games": "🎮", "dev": "💻", "companies": "🏢", "finance": "💰", "life": "🛒",
         "news": "📰", "scholar": "🎓", "network": "🌐", "adult": "🔞", "tools": "🛠️", "misc": "🧩"}
DEFAULT_ICON = "📁"
UPSTREAM_ICON = "📦"

# What a program is pointed at: (key in the catalog's "formats", key of the file in it, branch, link text).
_FILES = (("surge", "path", "release", ".list"), ("mihomo", "path", "release", ".list"),
          ("sing-box", "binary", "release-bin", ".srs"))
_PROGRAMS = "Surge | Clash | sing-box"
_LINK_COLUMNS = ":-:|:-:|:-:"
# The sections of a folder page, in order: (anchor, heading, nav label, note under the heading).
_SECTIONS = (
    ("bundles", "⭐ 全集", "全集", "可以直接写进配置的大规则集。“内容”一栏是它由什么并起来的。"),
    ("global", "🌍 国外", "国外", None),
    ("cn", "🐼 国内", "国内", None),
    ("undecided", "❔ 还没定国内国外", "还没定", "还没有标成国内或国外，所以不在本大类的国内、国外两个全集里。"),
    ("aliases", "🔗 兼容地址", "旧地址", "已有配置可以继续用表里的旧链接。新配置请用新地址，"
     f"写法见[怎么引用](../{FRONT}#use)。"),
)
_OTHER_BUCKET = "other"
_BUCKET_LABELS = {_OTHER_BUCKET: "其他"}


def _raw(repo: str, branch: str) -> str:
    return f"https://raw.githubusercontent.com/{repo}/{branch}"


def _links(item: Mapping, repo: str) -> str:
    """The three link cells of a rule set: the file of each program, or a dash where it has none."""
    cells = []
    for program, key, branch, label in _FILES:
        path = item["formats"].get(program, {}).get(key)
        # '@' and '!' are part of some names and are fine in an address as they are.
        cells.append(f"[{label}]({_raw(repo, branch)}/{quote(path, safe='/@!')})" if path else "—")
    return " | ".join(cells)


def _made_of(item: Mapping, layers: Mapping[str, str]) -> str:
    """What a bundle is the union of, in a few words."""
    # A member that is not a rule set: an upstream list with nothing in it, or the
    # rules custom/add/ puts into this bundle ('custom/add/<name>').
    kinds = [layers.get(member, "upstream" if member.startswith("upstream/") else "own")
             for member in item.get("members", ())]
    parts = [f"{kinds.count(layer)} {unit}" for layer, unit in
             (("merged", "个服务"), ("bundle", "个全集"), ("upstream", "份上游清单")) if kinds.count(layer)]
    if "own" in kinds:
        parts.append("自己加的规则")
    return " + ".join(parts) or "—"


def _bundle_table(bundles: Sequence[Mapping], layers: Mapping[str, str], repo: str,
                  icons: Mapping[str, str] | None = None) -> list[str]:
    lines = [f"| 规则集 | 内容 | 规则数 | {_PROGRAMS} |", f"|---|---|--:|{_LINK_COLUMNS}|"]
    for item in bundles:
        icon = f"{icons[item['folder']]} " if icons else ""
        lines.append(f"| {icon}`{item['name']}` | {_made_of(item, layers)} | {item['total']:,} | "
                     f"{_links(item, repo)} |")
    return lines


def _service_table(services: Sequence[Mapping], repo: str) -> list[str]:
    lines = [f"| 规则集 | 规则数 | {_PROGRAMS} | 来源 |", f"|---|--:|{_LINK_COLUMNS}|---|"]
    for item in services:
        sources = " · ".join(source["id"] for source in item.get("sources", ())) or "—"
        note = "（未按地区收入全集）" if item.get("auto_bundle") is False else ""
        lines.append(f"| `{item['name']}` | {item['total']:,} | {_links(item, repo)} | {sources}{note} |")
    return lines


def _alias_table(aliases: Sequence[Mapping], repo: str) -> list[str]:
    lines = [f"| 旧地址 | 新地址 | {_PROGRAMS} |", f"|---|---|{_LINK_COLUMNS}|"]
    lines.extend(f"| `{item['name']}` | `{item['alias_of']}` | {_links(item, repo)} |" for item in aliases)
    return lines


def _upstream_table(lists: Sequence[Mapping], repo: str) -> list[str]:
    lines = [f"| 规则集 | 规则数 | {_PROGRAMS} |", f"|---|--:|{_LINK_COLUMNS}|"]
    lines.extend(f"| `{item['name']}` | {item['total']:,} | {_links(item, repo)} |" for item in lists)
    return lines


def _page(lines: Sequence[str]) -> str:
    return "\n".join(lines) + "\n"


def _front(repo: str, rulesets: Sequence[Mapping], folders: Sequence[Mapping],
           by_folder: Mapping[str, Sequence[Mapping]], aliases_by_folder: Mapping[str, Sequence[Mapping]],
           by_source: Mapping[str, Sequence[Mapping]],
           sources: Mapping[str, Mapping], layers: Mapping[str, str], icons: Mapping[str, str]) -> str:
    bundles = [item for folder in folders for item in by_folder[folder["id"]] if item["layer"] == "bundle"]
    raw_lists = sum(len(lists) for lists in by_source.values())
    lines = [
        '<div align="center">',
        "",
        '# <a name="top"></a>📚 规则总目录',
        "",
        f"**{len(rulesets):,}** 份规则集 · **{sum(item['total'] for item in rulesets):,}** 条规则 · "
        f"**{len(by_source)}** 家上游 · 每天自动同步",
        "",
        "[怎么引用](#use) · [全集](#bundles) · [按大类找](#folders) · [上游原样](#upstream) · [其他文件](#more)",
        "",
        "</div>",
        "",
        f"[`{repo}`](https://github.com/{repo}) 发布的每一份规则集都列在这套目录里。这一页是全集和各个入口；"
        "点进一个大类或一家上游，一行就是一份规则集。",
        "",
        "表格里的 `.list` 和 `.srs` 就是可以直接引用的地址：点开是规则内容，右键复制链接就能贴进配置。"
        "写着“—”的，是这份规则集里没有那个软件表达得了的规则，所以没有给它的文件。",
        "",
        "> 这些页面由构建程序生成，和规则文件同一次发布，不要手改。",
        "",
        '## <a name="use"></a>🔗 怎么引用',
        "",
        "规则集的名字就是它的路径，比如 `ai/openai`。把名字填进下面的地址：",
        "",
        "| 软件 | 地址 |",
        "|---|---|",
        f"| Surge | `{_raw(repo, 'release')}/surge/<名字>.list` |",
        f"| Surge 拆分：域名 | `{_raw(repo, 'release')}/surge-domainset/<名字>.list`（`DOMAIN-SET`） |",
        f"| Surge 拆分：剩下的 | `{_raw(repo, 'release')}/surge-ruleset/<名字>.list`（`RULE-SET`） |",
        f"| Clash（mihomo） | `{_raw(repo, 'release')}/mihomo/<名字>.list` |",
        *(f"| Clash 拆分：{label} | `{_raw(repo, 'release')}/mihomo-{behavior}/<名字>.list`"
          f"（`behavior: {behavior}`，`format: text`） |"
          for label, behavior in (("域名", "domain"), ("网段", "ipcidr"), ("剩下的", "classical"))),
        f"| sing-box | `{_raw(repo, 'release-bin')}/sing-box/<名字>.srs` |",
        "| Xray | `ext:rr-site.dat:<名字>`，网段用 `ext:rr-ip.dat:<名字>`；这两个文件在 "
        f"[`release-bin` 分支的 `xray/`](https://github.com/{repo}/tree/release-bin/xray) 下。"
        "名字里的 `@` 要写成 `_at_` |",
        "",
        "Surge 的两个拆分文件每份规则集都有，没有规则的也有；两个都引用上，和整份 `surge/` 文件一样"
        f"（写法见[仓库首页的“Surge 用拆分文件”](https://github.com/{repo}#surge-用拆分文件)）。",
        "",
        "Clash 的三个拆分文件每份规则集都有，没有规则的也有；三个都引用上，和整份 `mihomo/` 文件基本一样"
        f"（几处差别见[仓库首页的“Clash 用拆分文件”](https://github.com/{repo}#clash-用拆分文件)），Stash 也能用。"
        "它们都是文本，`format: text` 一定要写：不写的话 mihomo 按 YAML 读，读不进去。",
        "",
        f"各个软件的配置怎么写，看[仓库首页的“怎么引用”](https://github.com/{repo}#怎么引用)。",
        "",
        "想按名字找某一份：在 GitHub 上打开这个分支，按 `t` 键，输入名字（比如 `netflix`）。",
        "",
        '## <a name="bundles"></a>⭐ 全集',
        "",
        f"可以直接写进配置的大规则集，共 {len(bundles)} 份。“内容”一栏是它由什么并起来的，"
        "细目见 [`taxonomy.md`](taxonomy.md)。",
        "",
        *(_bundle_table(bundles, layers, repo, icons) if bundles else [NOTHING]),
        "",
        '## <a name="folders"></a>🗂 按大类找',
        "",
        "每个大类一页，里面是这个大类的全集和每一个服务。",
        "",
        "| 大类 | 文件夹 | 全集 | 服务 | 目录 |",
        "|---|---|--:|--:|---|",
    ]
    for folder in folders:
        items = by_folder[folder["id"]]
        count = sum(1 for item in items if item["layer"] == "bundle")
        path = f"index/{folder['id']}.md"
        directory = f"[全部 {len(items):,} 份 →]({path})"
        if aliases := aliases_by_folder.get(folder["id"]):
            alias_link = f"[旧地址 {len(aliases):,} 个 →]({path}#aliases)"
            directory = f"{directory} · {alias_link}" if items else alias_link
        lines.append(f"| {icons[folder['id']]} **{folder['title']}** | `{folder['id']}/` | {count} | "
                     f"{len(items) - count} | {directory} |")
    lines += [
        "",
        '## <a name="upstream"></a>📦 上游原样',
        "",
        "每家上游的每一份清单原样转成一份规则集，不做合并，名字是 `upstream/<来源>/<名字>`，"
        f"共 {raw_lists:,} 份。",
        "",
        "| 来源 | 上游仓库 | 许可证 | 规则集 | 规则数 | 目录 |",
        "|---|---|---|--:|--:|---|",
    ]
    for source, lists in by_source.items():
        licenses = " · ".join(_license_name(license)
                              for license, _count in _licenses(sources.get(source), lists)) or "—"
        lines.append(f"| `{source}` | {_repo_link(sources.get(source))} | {licenses} | "
                     f"{len(lists):,} | {sum(item['total'] for item in lists):,} | "
                     f"[全部 {len(lists):,} 份 →](index/upstream/{source}.md) |")
    lines += [
        "",
        '## <a name="more"></a>📎 其他文件',
        "",
        "| 文件 | 里面是什么 |",
        "|---|---|",
        "| [`taxonomy.md`](taxonomy.md) | 每个全集由什么组成、每份上游清单去了哪里 |",
        "| [`overview.md`](overview.md) | 总数、各来源贡献多少、各软件少了哪些类型的规则 |",
        "| [`SOURCES.md`](SOURCES.md) | 每家上游锁定在哪个提交、是什么许可证 |",
        "| [`catalog.json`](catalog.json) | 给程序读的完整清单：每份规则集的条数、组成、各软件的文件 |",
        "| `provenance/<名字>.tsv` | 合成版和全集里每条规则出自哪份上游清单 |",
        "| `standard/<名字>.list` | 标准写法（一行一条 `类型,值`），不针对某个软件 |",
        "| `sing-box/<名字>.json` | sing-box 规则集的源文件；编译好的 `.srs` 在 `release-bin` 分支 |",
        "",
        "---",
        "",
        '<div align="center">',
        "",
        "[↑ 回到顶部](#top)",
        "",
        "</div>",
    ]
    return _page(lines)


def _repo_link(source: Mapping | None) -> str:
    return f"[{source['repo']}](https://github.com/{source['repo']})" if source else "—"


def _license_name(license: str) -> str:
    return "未声明" if license == "NONE" else license


def _licenses(source: Mapping | None, lists: Sequence[Mapping]) -> list[tuple[str, int]]:
    """The licenses of a source's lists, (license, number of lists under it): the source's own first,
    then the ones single lists carry instead, by name."""
    carried = [item["license"] for item in lists if item.get("license")]
    own = source["license"] if source else None
    return [(license, carried.count(license))
            for license in [*([own] if own else []), *sorted(set(carried) - {own})]]


def _origin(source: Mapping | None, lists: Sequence[Mapping], sources_md: str) -> str:
    """Where the lists of a source come from and under which license, as the start of a sentence."""
    text = f"来自 {_repo_link(source)}，" if source else ""
    licenses = _licenses(source, lists)
    if not licenses:
        return text
    text += f"许可证：{_license_name(licenses[0][0])}"
    if len(licenses) > 1:
        others = "、".join(f"{count:,} 份是 {_license_name(license)}" for license, count in licenses[1:])
        text += f"；其中 {others}，见 [`SOURCES.md`]({sources_md})"
    return text + "。"


def _folder_page(folder: Mapping, items: Sequence[Mapping], aliases: Sequence[Mapping],
                 layers: Mapping[str, str], repo: str, icon: str) -> str:
    home = f"[← 总目录](../{FRONT})"
    groups: dict[str, list[Mapping]] = {"bundles": [], "global": [], "cn": [], "undecided": [],
                                       "aliases": list(aliases)}
    for item in items:
        if item["layer"] == "bundle":
            groups["bundles"].append(item)
        else:
            region = item.get("region")
            groups[region if region in ("global", "cn") else "undecided"].append(item)
    lines = [home, "", f'# <a name="top"></a>{icon} {folder["title"]}', ""]
    if not items and not aliases:
        return _page([*lines, f"文件夹 `{folder['id']}/`。", "", NOTHING])
    nav = " · ".join(f"[{label} {len(groups[anchor]):,}](#{anchor})"
                     for anchor, _heading, label, _note in _SECTIONS if groups[anchor])
    summary = f"文件夹 `{folder['id']}/`，共 {len(items):,} 份规则集"
    if aliases:
        summary += f"，保留 {len(aliases):,} 个旧地址"
    lines += [f"{summary}：{nav}。", ""]
    for anchor, heading, _label, note in _SECTIONS:
        group = groups[anchor]
        if not group:
            continue
        lines += [f'## <a name="{anchor}"></a>{heading}（{len(group):,}）', ""]
        if note:
            lines += [note, ""]
        if anchor == "bundles":
            lines += _bundle_table(group, layers, repo)
        elif anchor == "aliases":
            lines += _alias_table(group, repo)
        else:
            lines += _service_table(group, repo)
        lines.append("")
    return _page([*lines, "---", "", f"[↑ 回到顶部](#top) · {home}"])


def _bucket(name: str) -> str:
    """Which page of a split source a rule set is on: by the first character after 'upstream/<source>/'."""
    first = name.split("/", 2)[2][0]
    if first.isascii() and first.isdigit():
        return "0-9"
    return first if first.isascii() and first.islower() else _OTHER_BUCKET


def _bucket_order(bucket: str) -> tuple[int, str]:
    return (0 if bucket == "0-9" else 2 if bucket == _OTHER_BUCKET else 1, bucket)


def _source_pages(source: str, lists: Sequence[Mapping], info: Mapping | None, repo: str) -> dict[str, str]:
    """The page of one upstream source, or its entry page and one page per first character."""
    path = f"index/upstream/{source}.md"
    home = f"[← 总目录](../../{FRONT})"
    title = f"{UPSTREAM_ICON} 上游原样 · {source}"
    origin = _origin(info, lists, "../../SOURCES.md")
    if len(lists) <= SPLIT_ABOVE:
        return {path: _page([
            home, "", f'# <a name="top"></a>{title}', "",
            f"{origin}共 {len(lists):,} 份，都是上游清单原样转换来的，不做合并。", "",
            *(_upstream_table(lists, repo) if lists else [NOTHING]), "",
            "---", "", f"[↑ 回到顶部](#top) · {home}"])}

    buckets: dict[str, list[Mapping]] = {}
    for item in lists:
        buckets.setdefault(_bucket(item["name"]), []).append(item)
    order = sorted(buckets, key=_bucket_order)
    labels = {bucket: _BUCKET_LABELS.get(bucket, bucket) for bucket in order}
    hub = [home, "", f'# <a name="top"></a>{title}', "",
           f"{origin}共 {len(lists):,} 份，都是上游清单原样转换来的，不做合并。按名字的第一个字符分页。", "",
           "| 首字符 | 规则集 | 目录 |", "|---|--:|---|"]
    for bucket in order:
        label = labels[bucket] if bucket in _BUCKET_LABELS else f"`{bucket}`"
        hub.append(f"| {label} | {len(buckets[bucket]):,} | [打开 →]({source}/{bucket}.md) |")
    pages = {path: _page(hub)}
    back = f"[← 总目录](../../../{FRONT}) · [← {source}](../{source}.md)"
    for bucket in order:
        nav = " · ".join(f"**{labels[other]}**" if other == bucket else f"[{labels[other]}]({other}.md)"
                         for other in order)
        pages[f"index/upstream/{source}/{bucket}.md"] = _page([
            back, "", f'# <a name="top"></a>{title} · {labels[bucket]}', "", nav, "",
            *_upstream_table(buckets[bucket], repo), "",
            "---", "", f"[↑ 回到顶部](#top) · {back}"])
    return pages


def render_index(catalog: Mapping, manifest: Mapping, *, repo: str = REPO) -> dict[str, str]:
    """Every page of the directory: path relative to the output root -> text."""
    entries = sorted(catalog["rulesets"], key=lambda item: item["name"])
    rulesets = [item for item in entries if not item.get("alias_of")]
    layers = {item["name"]: item["layer"] for item in rulesets}
    folders = [folder for folder in catalog["folders"] if folder["id"] != "upstream"]
    icons = {folder["id"]: ICONS.get(folder["id"], DEFAULT_ICON) for folder in folders}
    by_folder: dict[str, list[Mapping]] = {folder["id"]: [] for folder in folders}
    aliases_by_folder: dict[str, list[Mapping]] = {}
    sources = manifest.get("sources", {})
    raw_lists = [item for item in rulesets if item["layer"] == "upstream"]
    # The order of sources.toml first; a source only the catalog knows comes after, by name.
    by_source: dict[str, list[Mapping]] = {
        source: [] for source in [*sources, *sorted({item["source"] for item in raw_lists} - set(sources))]}
    for item in entries:
        if item.get("alias_of"):
            aliases_by_folder.setdefault(item["folder"], []).append(item)
        elif item["layer"] == "upstream":
            by_source[item["source"]].append(item)
        elif item["folder"] in by_folder:
            by_folder[item["folder"]].append(item)

    pages = {FRONT: _front(repo, rulesets, folders, by_folder, aliases_by_folder, by_source, sources, layers, icons)}
    for folder in folders:
        folder_id = folder["id"]
        pages[f"index/{folder_id}.md"] = _folder_page(folder, by_folder[folder_id], aliases_by_folder.get(folder_id, ()),
                                                      layers, repo, icons[folder_id])
    for source, lists in by_source.items():
        pages.update(_source_pages(source, lists, sources.get(source), repo))
    return pages
