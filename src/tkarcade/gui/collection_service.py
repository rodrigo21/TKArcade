# pyright: strict
"""Selective collection import: Steam/itch source IDs shown as Views filters."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from .. import config as cfgmod
from .. import itch as itchmod
from .. import steam as steammod

if TYPE_CHECKING:
    from collections.abc import Iterable

    from .model import GameListModel

log = logging.getLogger("tkarcade.kirigami")


def _configured_targets() -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """Steam AppID / itch game-ID to configured TKArcade games."""
    steam_targets: dict[str, set[str]] = {}
    itch_targets: dict[str, set[str]] = {}
    for appid in cfgmod.list_appids():
        try:
            cfg = cfgmod.load(appid)
        except Exception:
            continue
        if steammod.is_steam_id(appid):
            numeric = steammod.steam_appid(appid)
            if numeric:
                steam_targets.setdefault(numeric, set()).add(appid)
            continue
        kind = str(cfg.store.kind or "").strip().lower()
        store_id = str(cfg.store.id or "").strip()
        if kind == "steam" and store_id.isdigit():
            steam_targets.setdefault(store_id, set()).add(appid)
        if (kind == "itch" or steammod.is_itch_id(appid)) and store_id:
            itch_targets.setdefault(store_id, set()).add(appid)
    return steam_targets, itch_targets


def _matched_games(keys: Iterable[str], targets: dict[str, set[str]]) -> set[str]:
    matched: set[str] = set()
    for item in keys:
        matched |= targets.get(item, set())
    return matched


def _source_label(source: str) -> str:
    return "Steam" if source == "steam" else "itch.io"


def _raw_collection_map() -> dict[str, tuple[str, str, str, set[str]]]:
    """Key -> (source code, source label, collection name, source IDs)."""
    out: dict[str, tuple[str, str, str, set[str]]] = {}
    try:
        steam_collections, _hint = steammod.list_collections()
    except Exception as e:
        log.warning("Steam collections read failed: %s", e)
        steam_collections = []
    for collection in steam_collections:
        key = "steam:" + collection.name.casefold()
        if key in out:
            out[key][3].update(collection.appids)
        else:
            out[key] = ("steam", "Steam", collection.name, set(collection.appids))
    try:
        itch_collections, _hint = itchmod.list_collections()
    except Exception as e:
        log.warning("itch collections read failed: %s", e)
        itch_collections = []
    for collection in itch_collections:
        out[f"itch:{collection.key}"] = (
            "itch",
            "itch.io",
            collection.name,
            set(collection.game_ids),
        )
    return out


def resolved_membership() -> dict[str, set[str]]:
    """Imported collection key -> current configured game IDs."""
    steam_targets, itch_targets = _configured_targets()
    out: dict[str, set[str]] = {}
    for item in cfgmod.load_imported_collections():
        targets = steam_targets if item.source == "steam" else itch_targets
        out[item.key] = _matched_games(item.source_ids, targets)
    return out


def collection_rows() -> list[dict[str, object]]:
    """Dialog rows: source collections with configured games not imported yet."""
    raw = _raw_collection_map()
    imported = {item.key for item in cfgmod.load_imported_collections()}
    steam_targets, itch_targets = _configured_targets()
    rows: list[dict[str, object]] = []
    for key, (source, label, name, source_ids) in raw.items():
        if key in imported:
            continue
        targets = steam_targets if source == "steam" else itch_targets
        count = len(_matched_games(source_ids, targets))
        if count <= 0:
            continue
        rows.append(
            {
                "key": key,
                "source": source,
                "sourceLabel": label,
                "name": name,
                "count": count,
            }
        )
    rows.sort(
        key=lambda row: (
            0 if row["source"] == "steam" else 1,
            str(row["name"]).casefold(),
        )
    )
    return rows


def imported_collections() -> list[dict[str, object]]:
    """Collections currently shown as Views filters (counts resolved now)."""
    membership = resolved_membership()
    return [
        {
            "key": item.key,
            "source": item.source,
            "sourceLabel": _source_label(item.source),
            "name": item.name,
            "count": len(membership.get(item.key, set())),
        }
        for item in cfgmod.load_imported_collections()
    ]


def import_collections(host: GameListModel, keys: Iterable[str] | None) -> str:
    """Add or update the checked source collections as Views filters."""
    selected = {str(key).strip() for key in (keys or []) if str(key).strip()}
    if not selected:
        return "Pick at Least One Collection."
    raw = _raw_collection_map()
    merged = {item.key: item for item in cfgmod.load_imported_collections()}
    imported_now = 0
    for key in sorted(selected):
        if key not in raw:
            continue
        source, _label, name, source_ids = raw[key]
        merged[key] = cfgmod.ImportedCollection(
            key=key, name=name, source=source, source_ids=sorted(source_ids)
        )
        imported_now += 1
    if not imported_now:
        return "No Matching Collections."
    cfgmod.save_imported_collections(list(merged.values()))
    host.refresh()
    return f"Imported {imported_now} Collection(s)."


def _updated_item(
    item: cfgmod.ImportedCollection, raw: dict[str, tuple[str, str, str, set[str]]]
) -> cfgmod.ImportedCollection | None:
    entry = raw.get(item.key)
    if entry is None:
        return None
    source, _label, name, source_ids = entry
    return cfgmod.ImportedCollection(
        key=item.key, name=name, source=source, source_ids=sorted(source_ids)
    )


def refresh_collection(host: GameListModel, key: str) -> str:
    """Re-read one imported collection from its source; keep snapshot on failure."""
    wanted = str(key or "").strip()
    old = cfgmod.load_imported_collections()
    index = next((i for i, item in enumerate(old) if item.key == wanted), -1)
    if index < 0:
        return "Collection Not Found."
    updated = _updated_item(old[index], _raw_collection_map())
    if updated is None:
        return "Collection Not Found in Source."
    old[index] = updated
    cfgmod.save_imported_collections(old)
    host.refresh()
    return f"Refreshed Collection '{updated.name}'."


def sync_imported_collections() -> bool:
    """Update imported snapshots from the sources; keep old entries on failure."""
    old = cfgmod.load_imported_collections()
    if not old:
        return False
    raw = _raw_collection_map()
    if not raw:
        return False
    updated: list[cfgmod.ImportedCollection] = []
    changed = False
    for item in old:
        fresh = _updated_item(item, raw)
        if fresh is None:
            updated.append(item)
            continue
        if (
            fresh.name != item.name
            or fresh.source != item.source
            or fresh.source_ids != item.source_ids
        ):
            changed = True
        updated.append(fresh)
    if changed:
        cfgmod.save_imported_collections(updated)
    return changed


def remove_collection(host: GameListModel, key: str) -> str:
    """Remove one imported collection from Views."""
    wanted = str(key or "").strip()
    old = cfgmod.load_imported_collections()
    kept = [item for item in old if item.key != wanted]
    if len(kept) == len(old):
        return "Collection Not Found."
    removed = next(item for item in old if item.key == wanted)
    cfgmod.save_imported_collections(kept)
    host.refresh()
    return f"Removed Collection '{removed.name}'."
