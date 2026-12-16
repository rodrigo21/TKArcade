# pyright: strict
# pyright: reportPrivateUsage=false
"""Category and tag stores for the GUI.

Split from model.py: the GameListModel slots delegate here with the
model as host (refresh signals stay on the model).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from .model import GameListModel

import functools
import logging

from .. import config as cfgmod

log = logging.getLogger("tkarcade.kirigami")


def _replace_tag(cfg: cfgmod.GameConfig, key: str, target: str) -> bool:
    tags = list(cfg.metadata.tags)
    if not any(str(tag).strip().lower() == key for tag in tags):
        return False
    cfg.metadata.tags = cfgmod.normalize_tags(
        [target if str(tag).strip().lower() == key else tag for tag in tags]
    )
    return True


def _drop_tag(cfg: cfgmod.GameConfig, key: str) -> bool:
    tags = list(cfg.metadata.tags)
    kept = [tag for tag in tags if str(tag).strip().lower() != key]
    if len(kept) == len(tags):
        return False
    cfg.metadata.tags = cfgmod.normalize_tags(kept)
    return True


def _assign_categories(cfg: cfgmod.GameConfig, add: dict[str, str], drop: set[str]) -> bool:
    current, wanted = _assign_onto(cfg.general.categories, add, drop, cfgmod.normalize_categories)
    if wanted == current:
        return False
    cfg.general.categories = wanted
    return True


def _assign_tags(cfg: cfgmod.GameConfig, add: dict[str, str], drop: set[str]) -> bool:
    current, wanted = _assign_onto(cfg.metadata.tags, add, drop, cfgmod.normalize_tags)
    if wanted == current:
        return False
    cfg.metadata.tags = wanted
    return True


def _set_category_member(cfg: cfgmod.GameConfig, key: str, label: str, wanted: bool) -> bool:
    cats = list(cfg.general.categories)
    has = key in [str(cat).strip().lower() for cat in cats]
    if wanted == has:
        return False
    if wanted:
        cats.append(label)
    else:
        cats = [cat for cat in cats if str(cat).strip().lower() != key]
    cfg.general.categories = cfgmod.normalize_categories(cats)
    return True


def _replace_category(cfg: cfgmod.GameConfig, key: str, target: str) -> bool:
    cats = list(cfg.general.categories)
    if not any(str(cat).strip().lower() == key for cat in cats):
        return False
    cfg.general.categories = cfgmod.normalize_categories(
        [target if str(cat).strip().lower() == key else cat for cat in cats]
    )
    return True


def _drop_category(cfg: cfgmod.GameConfig, key: str) -> bool:
    cats = list(cfg.general.categories)
    kept = [cat for cat in cats if str(cat).strip().lower() != key]
    if len(kept) == len(cats):
        return False
    cfg.general.categories = cfgmod.normalize_categories(kept)
    return True


def has_tags(host: GameListModel) -> bool:
    return bool(host._tags)


def all_categories(host: GameListModel) -> list[str]:
    """Every category on record (store plus game tags), sorted."""
    return list(host._categories)


def category_icons(host: GameListModel) -> dict[str, str]:
    """Sidebar icon for each category on record (theme icon names)."""
    return dict(host._category_icons)


def all_tags(host: GameListModel) -> list[str]:
    """Every tag on record, sorted; never a sidebar entry."""
    return list(host._tags)


def tag_counts(host: GameListModel) -> dict[str, int]:
    """How many games carry each tag in use, by label."""
    return dict(host._tag_counts)


def tag_colors(host: GameListModel) -> dict[str, str]:
    """Color per tag on record, by canonical label (`#rrggbb`)."""
    return cfgmod.load_tag_colors()


def set_tag_color(host: GameListModel, name: str, color: str) -> str:
    """Set or clear one tag's color; colors never narrow a filter.

    No refresh: the tag manager reloads its rows itself, and no other
    window can hold the store open while the modal manager runs.
    """
    names = cfgmod.normalize_tags([name])
    if not names:
        return "Pick a Tag First."
    key = names[0].lower()
    store = cfgmod.load_tags()
    label = next((tag for tag in store if tag.lower() == key), None)
    if label is None:
        return "Tag Not Found."
    value = cfgmod.normalize_color(color)
    colors = cfgmod.load_tag_colors()
    if value:
        colors[label] = value
    else:
        colors.pop(label, None)
    cfgmod.save_tags(store, colors)
    return "Color Set." if value else "Color Cleared."


def rewrite_tag(host: GameListModel, old: str, target: str) -> tuple[int, int]:
    """Replace one tag in every game carrying it; answer (changed, failed)."""
    key = old.lower()
    changed = failed = 0
    mutate = functools.partial(_replace_tag, key=key, target=target)
    for appid in cfgmod.list_appids():
        try:
            if cfgmod.update(appid, mutate):
                changed += 1
        except Exception as e:
            log.warning("renameTag(%s) failed: %s", appid, e)
            failed += 1
    return changed, failed


def rename_tag(host: GameListModel, oldName: str, newName: str) -> str:
    """Rename a tag everywhere; an existing name merges into it.

    The store alone is not enough: `refresh()` registers every tag in
    use, so the old name would come back from the games. Every config
    carrying it is rewritten, and a game carrying both names ends up
    with the target once.
    """
    names = cfgmod.normalize_tags([oldName])
    targets = cfgmod.normalize_tags([newName])
    if not names:
        return "Pick a Tag First."
    if not targets:
        return "Type a New Tag Name."
    old = next((tag for tag in host._tags if tag.lower() == names[0].lower()), None)
    if old is None:
        return "Tag Not Found."
    key = old.lower()
    wanted = targets[0]
    store = cfgmod.load_tags()
    merged = any(tag.lower() == wanted.lower() for tag in store if tag.lower() != key)
    target = next((tag for tag in store if tag.lower() == wanted.lower()), wanted)
    if target.lower() == key:
        return "That Is the Same Tag."
    changed, failed = rewrite_tag(host, old, target)
    if failed:
        host.refresh()
        return f"Renamed {old} to {target} in {changed} Game(s); {failed} Failed, Tag Kept."
    updated = [tag for tag in store if tag.lower() != key]
    if not any(tag.lower() == target.lower() for tag in updated):
        updated.append(target)
    # The target keeps its color when it has one; a plain rename or a
    # merge into an uncolored name inherits the old color.
    colors = cfgmod.load_tag_colors()
    old_color = colors.pop(old, "")
    if old_color and not colors.get(target):
        colors[target] = old_color
    cfgmod.save_tags(updated, colors)
    host.refresh()
    if merged:
        return f"Merged {old} into {target} ({changed} Game(s))."
    return f"Renamed {old} to {target} ({changed} Game(s))."


def delete_tag(host: GameListModel, name: str) -> str:
    """Delete a tag from the store and from every game carrying it.

    Removing the store entry alone is not enough: the next refresh
    registers it again from the game configs.
    """
    names = cfgmod.normalize_tags([name])
    if not names:
        return "Pick a Tag First."
    key = names[0].lower()
    store = cfgmod.load_tags()
    label = next((tag for tag in store if tag.lower() == key), None)
    if label is None:
        return "Tag Not Found."
    changed = 0
    failed = 0
    mutate = functools.partial(_drop_tag, key=key)
    for appid in cfgmod.list_appids():
        try:
            if cfgmod.update(appid, mutate):
                changed += 1
        except Exception as e:
            log.warning("deleteTag(%s) failed: %s", appid, e)
            failed += 1
    if failed:
        host.refresh()
        return f"Removed {label} from {changed} Game(s); {failed} Failed, Tag Kept."
    colors = cfgmod.load_tag_colors()
    colors.pop(label, None)
    cfgmod.save_tags([tag for tag in store if tag.lower() != key], colors)
    host.refresh()
    return f"Deleted {label} ({changed} Game(s))."


def prune_tags(host: GameListModel) -> str:
    """Drop every store name that no game carries."""
    store = cfgmod.load_tags()
    kept = [tag for tag in store if host._tag_counts.get(tag, 0) > 0]
    removed = len(store) - len(kept)
    if not removed:
        return "No Unused Tags."
    cfgmod.save_tags(kept)
    host.refresh()
    return f"Removed {removed} Unused Tag(s)."


def register_categories(host: GameListModel, names: Iterable[str]) -> None:
    """Keep the given names in the store so they outlive their tags."""
    wanted = cfgmod.normalize_categories(names)
    if not wanted:
        return
    entries = cfgmod.load_categories()
    known = {cat.name.lower() for cat in entries}
    added = [cfgmod.Category(name) for name in wanted if name.lower() not in known]
    if added:
        cfgmod.save_categories(entries + added)


def reload_categories(host: GameListModel, per_game: list[list[str]]) -> None:
    """Names, icons and game counts in the pass `refresh()` already made.

    `per_game` holds each game's tags as its row was built, so the
    sidebar costs no extra config read. Tags seen on disk join the store
    so a category outlives the last game that carried it.
    """
    found = [tag for tags in per_game for tag in tags]
    register_categories(host, found)
    entries = cfgmod.load_categories()
    icons = {entry.name.lower(): entry.icon for entry in entries}
    labels = sorted(
        cfgmod.normalize_categories([entry.name for entry in entries] + found),
        key=str.lower,
    )
    canonical = {label.lower(): label for label in labels}
    counts = dict.fromkeys(labels, 0)
    for tags in per_game:
        seen: set[str] = set()
        for tag in tags:
            key = str(tag).strip().lower()
            label = canonical.get(key)
            if label is not None and key not in seen:
                seen.add(key)
                counts[label] += 1
    host._categories = labels
    host._category_counts = counts
    host._category_icons = {label: icons.get(label.lower(), "folder") for label in labels}


def register_tags(host: GameListModel, names: Iterable[str]) -> None:
    """Keep the given names in the store so they outlive their games."""
    wanted = cfgmod.normalize_tags(names)
    if not wanted:
        return
    entries = cfgmod.load_tags()
    known = {tag.lower() for tag in entries}
    added = [tag for tag in wanted if tag.lower() not in known]
    if added:
        cfgmod.save_tags(entries + added)


def reload_tags(host: GameListModel, per_game: list[list[str]]) -> None:
    """Global tags and their counts from the pass `refresh()` made.

    `per_game` holds each game's `[metadata] tags` as its row was built.
    Tags seen on disk join the store, so a tag outlives the last game
    that carried it; the sidebar never reads this.
    """
    found = [tag for tags in per_game for tag in tags]
    register_tags(host, found)
    labels = cfgmod.normalize_tags(cfgmod.load_tags() + found)
    canonical = {label.lower(): label for label in labels}
    counts = dict.fromkeys(labels, 0)
    for tags in per_game:
        seen: set[str] = set()
        for tag in tags:
            key = str(tag).strip().lower()
            label = canonical.get(key)
            if label is not None and key not in seen:
                seen.add(key)
                counts[label] += 1
    host._tags = labels
    host._tag_counts = counts


def apply_categories(
    host: GameListModel, appids: Iterable[str] | None, rows: Iterable[object] | None
) -> str:
    """Patch every given game's category list from the picker rows."""
    ids = [str(a) for a in appids or []]
    if not ids:
        return "Select Games First."
    add, drop = _assignment_rows(rows)
    count = 0
    mutate = functools.partial(_assign_categories, add=add, drop=drop)
    for appid in ids:
        try:
            if cfgmod.update(appid, mutate):
                count += 1
        except Exception as e:
            log.warning("applyCategories(%s) failed: %s", appid, e)
    register_categories(host, list(add.values()))
    host.refresh()
    return f"Updated {count} Game(s)."


def apply_tags(
    host: GameListModel, appids: Iterable[str] | None, rows: Iterable[object] | None
) -> str:
    """Patch every given game's tag list from the picker rows."""
    ids = [str(a) for a in appids or []]
    if not ids:
        return "Select Games First."
    add, drop = _assignment_rows(rows)
    count = 0
    mutate = functools.partial(_assign_tags, add=add, drop=drop)
    for appid in ids:
        try:
            if cfgmod.update(appid, mutate):
                count += 1
        except Exception as e:
            log.warning("applyTags(%s) failed: %s", appid, e)
    host.refresh()
    return f"Updated {count} Game(s)."


def tag_presence(host: GameListModel, appids: Iterable[str] | None) -> dict[str, int]:
    """How many of `appids` carry each tag in use, by label."""
    ids = [str(a) for a in appids or []]
    canonical = {
        name.lower(): name
        for name in all_tags(
            host,
        )
    }
    counts: dict[str, int] = {name: 0 for name in canonical.values()}
    for appid in ids:
        try:
            tags = cfgmod.load(appid).metadata.tags
        except Exception:
            continue
        seen: set[str] = set()
        for tag in tags:
            key = tag.lower()
            label = canonical.get(key)
            if label and key not in seen:
                seen.add(key)
                counts[label] += 1
    return counts


def category_presence(host: GameListModel, appids: Iterable[str] | None) -> dict[str, int]:
    """How many of `appids` carry each category in use, by label."""
    ids = [str(a) for a in appids or []]
    canonical = {
        name.lower(): name
        for name in all_categories(
            host,
        )
    }
    counts: dict[str, int] = {name: 0 for name in canonical.values()}
    for appid in ids:
        try:
            cats = cfgmod.load(appid).general.categories
        except Exception:
            continue
        seen: set[str] = set()
        for cat in cats:
            key = cat.lower()
            label = canonical.get(key)
            if label and key not in seen:
                seen.add(key)
                counts[label] += 1
    return counts


def category_counts(host: GameListModel) -> dict[str, int]:
    """How many games carry each category in use, by label."""
    return dict(host._category_counts)


def category_game_rows(host: GameListModel, name: str) -> list[dict[str, object]]:
    """Every game and whether it carries `name` (category editor rows)."""
    key = str(name or "").strip().lower()
    ids = cfgmod.list_appids()
    labels = host.gameNames(ids)
    rows: list[dict[str, object]] = []
    for appid, label in zip(ids, labels, strict=False):
        try:
            cats = cfgmod.load(appid).general.categories
        except Exception:
            cats = []
        has = key in [str(cat).strip().lower() for cat in cats]
        rows.append({"appid": appid, "name": label, "state": 2 if has else 0})
    rows.sort(key=lambda row: str(row["name"]).lower())
    return rows


def set_category_games(host: GameListModel, name: str, appids: Iterable[str] | None) -> str:
    """Apply `name` to the checked games and strip it from the rest."""
    names = cfgmod.normalize_categories([name])
    if not names:
        return "Pick a Category First."
    label, key = names[0], names[0].lower()
    checked = {str(appid) for appid in appids or []}
    changed = 0
    for appid in cfgmod.list_appids():
        try:
            mutate = functools.partial(
                _set_category_member, key=key, label=label, wanted=appid in checked
            )
            if cfgmod.update(appid, mutate):
                changed += 1
        except Exception as e:
            log.warning("setCategoryGames(%s) failed: %s", appid, e)
    register_categories(host, [label])
    host.refresh()
    return f"Updated {changed} Game(s)."


def set_category_icon(host: GameListModel, name: str, icon: str) -> None:
    """Set the sidebar icon of a category (creates it when missing)."""
    names = cfgmod.normalize_categories([name])
    if not names:
        return
    label, key = names[0], names[0].lower()
    value = str(icon or "").strip() or "folder"
    entries = cfgmod.load_categories()
    for entry in entries:
        if entry.name.lower() == key:
            entry.icon = value
            break
    else:
        entries.append(cfgmod.Category(label, value))
    cfgmod.save_categories(entries)
    host.refresh()


def rewrite_category(host: GameListModel, old: str, target: str) -> tuple[int, int]:
    """Replace one category in every game carrying it; answer (changed, failed)."""
    key = old.lower()
    changed = failed = 0
    mutate = functools.partial(_replace_category, key=key, target=target)
    for appid in cfgmod.list_appids():
        try:
            if cfgmod.update(appid, mutate):
                changed += 1
        except Exception as e:
            log.warning("renameCategory(%s) failed: %s", appid, e)
            failed += 1
    return changed, failed


def rename_category(host: GameListModel, oldName: str, newName: str) -> str:
    """Rename a category everywhere; an existing name merges into it.

    The store alone is not enough: `refresh()` registers every
    category found on a config, so the old name would come back from
    the games. Every config carrying it is rewritten, and a game
    carrying both names ends up with the target once. A merge keeps
    the target's icon; a plain rename keeps the old one.
    """
    names = cfgmod.normalize_categories([oldName])
    targets = cfgmod.normalize_categories([newName])
    if not names:
        return "Pick a Category First."
    if not targets:
        return "Type a New Category Name."
    entries = cfgmod.load_categories()
    old = next(
        (cat for cat in entries if cat.name.lower() == names[0].lower()),
        None,
    )
    if old is None:
        return "Category Not Found."
    key = old.name.lower()
    wanted = targets[0]
    target_entry = next(
        (cat for cat in entries if cat.name.lower() == wanted.lower()),
        None,
    )
    merged = target_entry is not None and target_entry.name.lower() != key
    target = target_entry.name if target_entry is not None else wanted
    if target.lower() == key:
        return "That Is the Same Category."
    changed, failed = rewrite_category(host, old.name, target)
    if failed:
        host.refresh()
        return (
            f"Renamed {old.name} to {target} in {changed} Game(s); {failed} Failed, Category Kept."
        )
    updated = [cat for cat in entries if cat.name.lower() != key]
    if target_entry is None:
        updated.append(cfgmod.Category(target, old.icon))
    cfgmod.save_categories(updated)
    register_categories(host, [target])
    host.refresh()
    if merged:
        return f"Merged {old.name} into {target} ({changed} Game(s))."
    return f"Renamed {old.name} to {target} ({changed} Game(s))."


def delete_category(host: GameListModel, name: str) -> str:
    """Delete a category: drop it from the store and every game."""
    names = cfgmod.normalize_categories([name])
    if not names:
        return "Pick a Category First."
    label, key = names[0], names[0].lower()
    entries = cfgmod.load_categories()
    stored = next((cat.name for cat in entries if cat.name.lower() == key), label)
    changed = 0
    failed = 0
    mutate = functools.partial(_drop_category, key=key)
    for appid in cfgmod.list_appids():
        try:
            if cfgmod.update(appid, mutate):
                changed += 1
        except Exception as e:
            log.warning("deleteCategory(%s) failed: %s", appid, e)
            failed += 1
    if failed:
        host.refresh()
        return f"Removed {stored} from {changed} Game(s); {failed} Failed, Category Kept."
    cfgmod.save_categories([cat for cat in entries if cat.name.lower() != key])
    host.refresh()
    return f"Deleted {stored} ({changed} Game(s))."


def _assignment_rows(rows: Iterable[object] | None) -> tuple[dict[str, str], set[str]]:
    """Split picker rows into labels to add and keys to drop.

    A checked row (state 2) reaches every selected game, an unchecked row
    (state 0) leaves every one, and a partial row (state 1) leaves each
    game as it is, as Lutris does with its inconsistent boxes.
    """
    add: dict[str, str] = {}
    drop: set[str] = set()
    for raw_row in rows or []:
        if not isinstance(raw_row, dict):
            continue
        row = cast("dict[str, object]", raw_row)
        label = str(row.get("name", "")).strip()
        if not label:
            continue
        try:
            state = int(cast("int | float | str", row.get("state", 0)))
        except (TypeError, ValueError):
            continue
        if state >= 2:
            add.setdefault(label.lower(), label)
        elif state == 0:
            drop.add(label.lower())
    drop -= add.keys()
    return add, drop


def _assign_onto(
    values: Iterable[str],
    add: dict[str, str],
    drop: set[str],
    normalize: Callable[[Iterable[str]], list[str]],
) -> tuple[list[str], list[str]]:
    """(current, wanted) after the drop and add passes, both normalized."""
    current = normalize(values)
    wanted = [value for value in current if value.lower() not in drop]
    seen = {value.lower() for value in wanted}
    for key, label in add.items():
        if key not in seen:
            wanted.append(label)
            seen.add(key)
    return current, normalize(wanted)
