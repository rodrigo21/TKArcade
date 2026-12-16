# pyright: strict
# pyright: reportPrivateUsage=false
"""Metadata downloads for the GUI: provider fetch, search and batch.

Split from model.py: the GameListModel slots delegate here with the
model as host (signals and batch state stay on the model).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Iterable

    from .model import GameListModel

import functools
import logging
import os
import threading

from .. import config as cfgmod
from .. import metadata as metamod
from .. import steam as steammod

log = logging.getLogger("tkarcade.kirigami")


def apply_metadata_fields(cfg: cfgmod.GameConfig, data: dict[str, object]) -> None:
    """Write the Details metadata fields into a config (helper keeps lint sane)."""
    md = cfg.metadata
    md.version = str(data.get("version", "")).strip()
    md.date = str(data.get("date", "")).strip()
    md.tag = str(data.get("tag", "")).strip()
    md.description = str(data.get("description", "")).strip()
    md.developer = str(data.get("developer", "")).strip()
    md.publisher = str(data.get("publisher", "")).strip()
    md.genre = cfgmod.normalize_genre(data.get("genre", ""))
    md.series = str(data.get("series", "")).strip()
    raw_ratings = data.get("age_ratings", [])
    if isinstance(raw_ratings, str):
        raw_ratings = [part.strip() for part in raw_ratings.split(",")]
    elif not isinstance(raw_ratings, (list, tuple)):
        raw_ratings = []
    ratings: list[str] = []
    for value in cast("list[object]", raw_ratings):
        rating = str(value).strip()
        if rating in cfgmod.AGE_RATINGS and rating not in ratings:
            ratings.append(rating)
    md.age_ratings = ratings
    region = str(data.get("region", "")).strip().lower()
    md.region = region if region in cfgmod.REGIONS else ""
    status = str(data.get("status", "")).strip().lower()
    md.status = status if status in cfgmod.GAME_STATUSES else ""
    md.locked = cfgmod.normalize_locked_fields(data.get("locked", ""))
    md.steam_appid = cfgmod.normalize_steam_appid(data.get("steam_appid", ""))
    md.vndb_id = cfgmod.normalize_vndb_id(data.get("vndb_id", ""))
    md.vndb_release = (
        cfgmod.normalize_vndb_release(data.get("vndb_release", "")) if md.vndb_id else ""
    )
    md.igdb_id = cfgmod.normalize_igdb_id(data.get("igdb_id", ""))
    # Only a caller that carries the field writes it: an older form map
    # without tags must not clear the list on save.
    if "tags" in data:
        raw_tags = data.get("tags", [])
        if isinstance(raw_tags, str):
            raw_tags = raw_tags.split(",")
        md.tags = cfgmod.normalize_tags(raw_tags)
    # Same guard as tags: an older form map without links must not
    # clear the rows on save.
    if "links" in data:
        md.links = cfgmod.clean_links(data.get("links", []))


def split_display_suffixes(data: dict[str, object]) -> None:
    """Move a name's ``[version]``/``(state tag)`` into empty form fields."""
    name, version, tag = cfgmod.split_name_suffixes(str(data.get("name", "")))
    data["name"] = name
    if version and not str(data.get("version", "")).strip():
        data["version"] = version
    if tag and not str(data.get("tag", "")).strip():
        data["tag"] = tag


def _fill_metadata(cfg: cfgmod.GameConfig, data: dict[str, object]) -> bool:
    """Fill a config's empty metadata fields from any provider payload.

    Fill-empty only, and a locked field stays out even when it is empty: a
    lock is a decision, not a default. The two list fields are written
    only when the game has none, because a fill nobody previewed must not
    merge (`decisions/metadata-merge.md` §5). Links are the exception:
    they append by url, so manual rows stay put and a known page never
    lands twice. Returns whether anything changed.
    """
    md = cfg.metadata
    locked = set(cfgmod.normalize_locked_fields(md.locked).split(","))
    changed = False
    for name in ("description", "developer", "publisher", "genre", "series"):
        value = str(data.get(name, "") or "").strip()
        if name == "genre":
            value = cfgmod.normalize_genre(value)
        if value and name not in locked and not getattr(md, name):
            setattr(md, name, value)
            changed = True
    date = str(data.get("date", "") or "").strip()
    if date and "date" not in locked and not md.date and cfgmod.metadata_date_valid(date):
        md.date = date
        changed = True
    ratings = data.get("age_ratings")
    known = [
        str(value).strip()
        for value in (cast("list[object]", ratings) if isinstance(ratings, list) else [])
        if str(value).strip() in cfgmod.AGE_RATINGS
    ]
    if known and "age_ratings" not in locked and not md.age_ratings:
        md.age_ratings = list(dict.fromkeys(known))
        changed = True
    raw_tags = data.get("tags")
    tags = cfgmod.normalize_tags(
        cast("list[object]", raw_tags) if isinstance(raw_tags, list) else []
    )
    if tags and "tags" not in locked and not md.tags:
        md.tags = tags
        changed = True
    known_urls = {row["url"] for row in md.links}
    incoming = [
        row for row in cfgmod.clean_links(data.get("links")) if row["url"] not in known_urls
    ]
    if incoming:
        md.links = [*md.links, *incoming]
        changed = True
    return changed


def enrich_steam(host: GameListModel, appid: str) -> None:
    """Write a just-added Steam game's store metadata (background).

    Fill-empty and the locks decide what lands; a failed fetch changes
    nothing, and the metadata cache keeps a re-add from asking twice.
    """
    try:
        data = metamod.download("steam", appid)
    except Exception as e:
        log.debug("steam metadata(%s) failed: %s", appid, e)
        return
    if not data:
        return
    try:
        cfgmod.update(appid, lambda cfg: _fill_metadata(cfg, data))
    except Exception as e:
        log.warning("steam metadata(%s) save failed: %s", appid, e)


def fetch_metadata(
    host: GameListModel, appid: str, provider: str = "steam", target: str = "", release: str = ""
) -> None:
    """Download one provider's metadata off-thread for the dialog to fill."""
    if provider not in metamod.PROVIDERS:
        host.metadataFetched.emit(appid, {})
        return
    if os.environ.get("TKARCADE_NO_BG_FETCH"):
        # Headless runs stay offline; the window shows its empty state.
        host.metadataFetched.emit(appid, {})
        return
    if provider == "steam":
        target = host._steam_target(appid, None, target)
        if not target:
            host.metadataFetched.emit(appid, {})
            return
    threading.Thread(
        target=metadata_worker,
        args=(host, appid, provider, target, release),
        daemon=True,
    ).start()


def metadata_worker(
    host: GameListModel, appid: str, provider: str, target: str, release: str = ""
) -> None:
    """Use the fresh cache first; the provider call only when stale/missing."""
    try:
        data = metamod.download(provider, appid, target, release)
    except Exception:
        data = None
    host.metadataFetched.emit(appid, data or {})


def fetch_releases(
    host: GameListModel, appid: str, provider: str = "vndb", target: str = ""
) -> None:
    """List a provider's releases off-thread for the dialog picker."""
    if provider not in metamod.PROVIDERS or not str(target or "").strip():
        host.metadataReleases.emit(appid, target, [])
        return
    if os.environ.get("TKARCADE_NO_BG_FETCH"):
        host.metadataReleases.emit(appid, target, [])
        return
    threading.Thread(
        target=metadata_releases_worker, args=(host, appid, provider, target), daemon=True
    ).start()


def metadata_releases_worker(host: GameListModel, appid: str, provider: str, target: str) -> None:
    try:
        rows = metamod.releases(provider, target)
    except Exception:
        rows = []
    host.metadataReleases.emit(appid, target, rows)


def search_metadata(host: GameListModel, appid: str, provider: str, title: str = "") -> None:
    """Search a provider by title off-thread; the dialog picks a candidate."""
    query = str(title or "").strip()
    if not query or provider not in metamod.PROVIDERS:
        host.metadataChoices.emit(appid, [])
        return
    if os.environ.get("TKARCADE_NO_BG_FETCH"):
        host.metadataChoices.emit(appid, [])
        return
    threading.Thread(
        target=metadata_search_worker, args=(host, appid, provider, query), daemon=True
    ).start()


def metadata_search_worker(host: GameListModel, appid: str, provider: str, query: str) -> None:
    try:
        rows = metamod.search(provider, query)
    except Exception:
        rows = []
    host.metadataChoices.emit(appid, rows)


def resolve_metadata_batch(
    host: GameListModel, appids: Iterable[str] | None, source: str = "vndb"
) -> None:
    """Resolve a library selection for the batch list off-thread.

    The worker reads configs and providers only: Apply writes.
    """
    ids = [str(a) for a in appids or []]
    provider = str(source or "").strip()
    if provider not in metamod.PROVIDERS:
        provider = "vndb"
    if not ids or os.environ.get("TKARCADE_NO_BG_FETCH"):
        host.metadataBatchFinished.emit(len(ids))
        return
    host._batch_cancel = False
    host._batch_gen += 1
    generation = host._batch_gen
    host._batch_rows = {}
    threading.Thread(
        target=metadata_batch_worker,
        args=(host, ids, provider, generation),
        daemon=True,
    ).start()


def metadata_batch_worker(
    host: GameListModel, ids: list[str], source: str, generation: int
) -> None:
    for index, appid in enumerate(ids):
        if host._batch_cancel or generation != host._batch_gen:
            break
        row = metadata_batch_row(host, appid, source)
        if generation != host._batch_gen:
            break
        host._batch_rows[index] = row
        host.metadataBatchRow.emit(index)
    if generation == host._batch_gen:
        host.metadataBatchFinished.emit(len(ids))


def batch_metadata_row(host: GameListModel, index: int) -> dict[str, object]:
    """The resolved row the worker just emitted for `index`."""
    return host._batch_rows.get(int(index), {})


def metadata_batch_row(host: GameListModel, appid: str, source: str) -> dict[str, object]:
    """Resolve one selected game: stored identity first, else a search.

    Read-only: the proposal is filled on a second load of the config, so
    the list can show what Apply would write without touching disk. The
    search uses the config's own name, so no Steam library scan runs on
    this path.
    """
    row: dict[str, object] = {
        "id": appid,
        "provider": "",
        "target": "",
        "match": "",
        "searched": False,
        "exact": False,
        "fields": "",
        "state": "failed",
    }
    try:
        cfg = cfgmod.load(appid)
    except Exception as e:
        log.warning("metadata batch(%s) load failed: %s", appid, e)
        return row
    name = cfg.general.name.strip() or appid
    provider, target = stored_metadata_target(appid, cfg)
    if target:
        row["provider"] = provider
        row["target"] = target
    else:
        provider = source
        row["provider"] = provider
        try:
            candidates = metamod.search(provider, name)
        except Exception as e:
            log.debug("metadata batch(%s) search failed: %s", appid, e)
            candidates = []
        if not candidates:
            row["state"] = "no-match"
            return row
        row["searched"] = True
        row["target"] = str(candidates[0].get("id", ""))
        row["match"] = str(candidates[0].get("name", ""))
        row["exact"] = host._same_title(name, row["match"], host._known_year(cfg))
    release = cfg.metadata.vndb_release if provider == "vndb" and not row["searched"] else ""
    try:
        data = metamod.download(provider, appid, row["target"], release=release)
    except Exception as e:
        log.debug("metadata batch(%s) download failed: %s", appid, e)
        data = None
    if not data:
        row["state"] = "no-data"
        return row
    try:
        proposal = cfgmod.load(appid)
    except Exception:
        row["state"] = "failed"
        return row
    _fill_metadata(proposal, data)
    changed = [
        key
        for key in metamod.FIELDS
        if getattr(proposal.metadata, key) != getattr(cfg.metadata, key)
    ]
    row["fields"] = ", ".join(host.BATCH_FIELD_LABELS[key] for key in changed)
    row["state"] = "ok" if changed or row["searched"] else "empty"
    return row


def stored_metadata_target(appid: str, cfg: cfgmod.GameConfig) -> tuple[str, str]:
    """Identity the batch downloads from: (provider, target), "" if none.

    The order is the one Search Data starts with: a visual novel, then
    IGDB, then Steam (a library id or a store link).
    """
    md = cfg.metadata
    vndb_id = cfgmod.normalize_vndb_id(md.vndb_id)
    if vndb_id:
        return "vndb", vndb_id
    igdb_id = cfgmod.normalize_igdb_id(md.igdb_id)
    if igdb_id:
        return "igdb", igdb_id
    if steammod.is_steam_id(appid):
        return "steam", steammod.steam_appid(appid)
    steam_appid = cfgmod.normalize_steam_appid(md.steam_appid)
    if steam_appid:
        return "steam", steam_appid
    return "", ""


def write_metadata_target(cfg: cfgmod.GameConfig, provider: str, target: str) -> bool:
    """Store the identity a checked search matched. False when unchanged."""
    md = cfg.metadata
    if provider == "steam":
        value = cfgmod.normalize_steam_appid(target)
        if not value or value == md.steam_appid:
            return False
        md.steam_appid = value
        return True
    if provider == "vndb":
        value = cfgmod.normalize_vndb_id(target)
        if not value or value == md.vndb_id:
            return False
        md.vndb_id = value
        md.vndb_release = ""
        return True
    if provider == "igdb":
        value = cfgmod.normalize_igdb_id(target)
        if not value or value == md.igdb_id:
            return False
        md.igdb_id = value
        return True
    return False


def _apply_batch_row(
    cfg: cfgmod.GameConfig,
    data: dict[str, object] | None,
    entry: dict[str, object],
    provider: str,
    target: str,
) -> bool:
    """Write one batch row's fill and identity; True when the config changed."""
    changed = _fill_metadata(cfg, data) if data else False
    if entry.get("searched") and write_metadata_target(cfg, provider, target):
        changed = True
    return changed


def apply_metadata_batch(host: GameListModel, rows: Iterable[object] | None) -> str:
    """Write the checked batch rows: fill-empty fields and searched ids.

    A lock still wins, the lists fill only when empty, and a save that
    fails leaves that game's config alone and counts as failed.
    """
    host._batch_cancel = True
    filled = skipped = failed = expired = 0
    for raw_entry in rows or []:
        if not isinstance(raw_entry, dict):
            skipped += 1
            continue
        entry = cast("dict[str, object]", raw_entry)
        appid = str(entry.get("id", ""))
        provider = str(entry.get("provider", ""))
        target = str(entry.get("target", ""))
        if not appid or not target or provider not in metamod.PROVIDERS:
            skipped += 1
            continue
        try:
            cfg = cfgmod.load(appid)
            release = (
                cfg.metadata.vndb_release
                if provider == "vndb" and not entry.get("searched")
                else ""
            )
            # The preview already fetched and cached this payload; read it
            # instead of hitting the provider on the GUI thread. A missing
            # cache entry counts as skipped, never as a fresh download.
            data, _fresh = metamod.cached(provider, appid, target, release)
            if data is None:
                skipped += 1
                expired += 1
                continue
            apply = functools.partial(
                _apply_batch_row, data=data, entry=entry, provider=provider, target=target
            )
            if not cfgmod.update(appid, apply):
                skipped += 1
                continue
            filled += 1
        except Exception as e:
            log.warning("metadata batch(%s) apply failed: %s", appid, e)
            failed += 1
    host.refresh()
    if filled == 0 and failed == 0:
        if expired:
            return "Preview Expired; Resolve the Rows Again."
        return "Nothing to Fill."
    return f"Filled {filled} Game(s); {skipped} Skipped, {failed} Failed."
