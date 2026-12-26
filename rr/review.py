"""Revisit existing placements without rewriting recipes or changing routes."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date

from rr.draft import WHY_EMPTY
from rr.names import match_key
from rr.recipes import Recipes

Claims = Mapping[str, Sequence[str]]
_LIMIT = 25


def _age(since: date | None, today: date) -> str:
    if since is None:
        return "（首次发现日期未知）"
    return f"（{since} 首次发现，已等 {max(0, (today - since).days)} 天）"


def _section(title: str, items: list[str], *, show_all: bool = False) -> list[str]:
    if not items:
        return []
    lines = ["", f"#### {title}（{len(items)} 项）", ""]
    shown = items if show_all else items[:_LIMIT]
    lines.extend(f"- {item}" for item in shown)
    if len(items) > len(shown):
        lines.append(f"- 另有 {len(items) - _LIMIT} 项未展开。")
    return lines


def _labels(folders: Sequence[str]) -> str:
    return "、".join(f"`{folder}`" for folder in folders) or "无上游分类"


def review(recipes: Recipes, claims: Claims, *, today: date, empty: frozenset[str],
           previous: Claims | None = None, known: frozenset[str] | None = None) -> list[str]:
    """Unresolved work persists. Show changes and newly overlapping claims only once.

    An absent previous map (an old build, or a day with no upstream updates)
    is not evidence that every category was added today.
    """
    hints = {key: folder.id for folder in recipes.folders for key in folder.names}
    owners = recipes.service_keys()
    bundles = recipes.bundles()
    waiting = []
    for name, why in recipes.pending:
        suggestion = ""
        try:
            key = match_key(name)
        except ValueError:
            key = None
        if key in owners and "@" not in name:
            suggestion = f"。已有同名服务或别名，核对 `{owners[key].name}`"
        elif why == WHY_EMPTY and name not in empty:
            suggestion = "。清单现在已有规则，请重新归位"
        elif key in hints:
            suggestion = f"。配方提示 `{hints[key]}`"
        elif name in claims:
            suggestion = f"。上游分类有 {_labels(claims[name])}"
        waiting.append(f"`{name}`{_age(recipes.pending_since.get(name), today)} · {why}{suggestion}")

    new, additions, misc, changes, conflicts, suggestions = [], [], [], [], [], []
    overlaps = 0
    for service in recipes.services():
        name, folder = service.name, service.folder
        hint = hints.get(match_key(service.key))
        claimed = {dest for source in service.sources for dest in claims.get(source, ())}
        candidates = [dest for dest in recipes.draft.folder_priority if dest in claimed]
        preferred = hint or next(iter(candidates), None)
        fresh = known is not None and name not in known and not any(old in known for old in service.formerly)
        if fresh and folder != "misc":
            sources = "、".join(f"`{source}`" for source in service.sources) or "自定义清单"
            selected = [bundle.name for bundle in bundles if bundle.selects(service)]
            impact = f"按地区自动收入 {_labels(selected)}" if selected else "未按地区自动收入全集"
            new.append(f"`{name}` ← {sources}。{impact}")
        elif not fresh and known is not None:
            additions.extend(f"`{source}` → `{name}`" for source in service.sources if source not in known)
        changed = False
        if previous is not None and not fresh:
            for source in service.sources:
                before, after = previous.get(source, ()), claims.get(source, ())
                if tuple(before) != tuple(after):
                    changes.append(f"`{name}` 的 `{source}` 由 {_labels(before)} 变为 {_labels(after)}")
                    changed = True
        if len(claimed) > 1:
            overlaps += 1
            if changed or fresh:
                conflicts.append(f"`{name}` 同时属于 {_labels(candidates)}，当前保留在 `{folder}`")
        if folder == "misc" and hint != "misc":
            destination = f"。建议核对 `{preferred}/{service.key}`" if preferred else "。暂无分类依据"
            misc.append(f"`{name}`{_age(service.since, today)}{destination}")
        elif preferred and preferred != folder:
            reason = "配方里的 `names`" if hint else f"上游分类 {_labels(candidates)}"
            suggestions.append(f"`{name}` 与{reason} 不符，建议核对 `{preferred}/{service.key}`")

    lines = ["### 分类复查", "",
             f"待归位 {len(waiting)} 份，杂项待分类 {len(misc)} 个，已有分类建议复核 {len(suggestions)} 个。"
             f"上游同时归入多个大类的服务有 {overlaps} 个。已有服务只给建议，不自动搬动。"]
    if previous is None and known is not None:
        lines.append("已发布版本没有上游分类记录，本次建立比较基线。")
    lines += _section("新归类的服务", new)
    lines += _section("并入已有服务的新清单", additions)
    lines += _section("全部待归位清单", waiting, show_all=True)
    lines += _section("杂项待分类", misc, show_all=True)
    lines += _section("已有服务的上游分类变化", changes)
    lines += _section("新出现或有变化的跨类重叠", conflicts)
    lines += _section("已有分类建议复核", suggestions)
    return lines
