# pyright: strict
"""Metadata provider registry: one download path, one cache per provider.

A provider declares how a game resolves to a target and how a payload
becomes the shared field map; ``download()`` adds the 30-day disk cache
and the per-provider rate gate. Steam, VNDB and IGDB are the adapters so
far.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from . import config as cfgmod
from . import igdb, storemeta, vndb, xdg

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

log = logging.getLogger("tkarcade.metadata")

#: Metadata fields a provider may fill, in the order the preview lists them.
FIELDS = (
    "description",
    "developer",
    "publisher",
    "genre",
    "series",
    "age_ratings",
    "date",
    "tags",
)

CACHE_TTL = 30 * 24 * 3600

#: Cache payload version: a payload written by an older build reads as
#: cold, so a new field (the online tags, the provider page links) or a
#: fixed one (a release date the month-first store form used to drop) is
#: fetched instead of showing a fresh cache that cannot answer for it.
CACHE_VERSION = 4


def normalize_fields(data: dict[str, object]) -> dict[str, object]:
    """Canonical tags and genre on a provider payload (in place)."""
    if "tags" in data:
        data["tags"] = cfgmod.normalize_tags(data.get("tags", []))
    if "genre" in data:
        data["genre"] = cfgmod.normalize_genre(data.get("genre", ""))
    if "links" in data:
        data["links"] = cfgmod.clean_links(data.get("links", []))
    return data


@dataclass(frozen=True)
class Provider:
    """One metadata source: how to reach it and how to cache it."""

    label: str
    cache_dir: str
    fields: tuple[str, ...]
    resolve: Callable[[str, str], str]
    fetch: Callable[..., dict[str, object] | None]
    search: Callable[[str], list[dict[str, object]]] | None = None
    releases: Callable[[str], list[dict[str, object]]] | None = None
    resolve_release: Callable[[str, str, str], str] | None = None
    needs_key: bool = False
    min_interval: float = 0.0


PROVIDERS: dict[str, Provider] = {
    "steam": Provider(
        label="Steam",
        cache_dir="steam-meta",
        fields=FIELDS,
        resolve=storemeta.resolve,
        fetch=storemeta.fetch,
        search=storemeta.search,
    ),
    "vndb": Provider(
        label="VNDB",
        cache_dir="vndb-meta",
        fields=("description", "developer", "publisher", "date", "tags"),
        resolve=vndb.resolve,
        fetch=vndb.fetch,
        search=vndb.search,
        releases=vndb.releases,
        resolve_release=vndb.resolve_release,
        # VNDB allows 200 requests per 5 minutes; one release fetch issues
        # two, so a 3.1 s slot keeps the pair under the limit.
        min_interval=3.1,
    ),
    "igdb": Provider(
        label="IGDB",
        cache_dir="igdb-meta",
        fields=FIELDS,
        resolve=igdb.resolve,
        fetch=igdb.fetch,
        search=igdb.search,
        needs_key=True,
        min_interval=0.25,
    ),
}

_gate_lock = threading.Lock()
_next_call: dict[str, float] = {}


def cache_path(provider: str, game_id: str) -> Path:
    entry = PROVIDERS[provider]
    return xdg.app_cache_dir() / entry.cache_dir / f"{xdg.safe_stem(game_id)}.json"


def cache_dirs() -> tuple[str, ...]:
    """Cache namespaces a removed game's cleanup must delete."""
    return tuple(entry.cache_dir for entry in PROVIDERS.values())


def _resolved_release(entry: Provider, game_id: str, target: str, release: str) -> str:
    """Release qualifier: the explicit pick, else the provider's stored one."""
    if entry.resolve_release is None:
        return ""
    return entry.resolve_release(game_id, str(target or ""), str(release or ""))


def cached(
    provider: str, game_id: str, target: str = "", release: str = ""
) -> tuple[dict[str, object] | None, bool]:
    """Return (fields, is_fresh). Stale fields are returned for display.

    The cache stays keyed by the game ID and records the target it was
    fetched for: a changed match reads as not cached instead of filling
    the previous game's metadata. A release qualifier re-keys it the same
    way, so another release never reuses this one's date and publisher.
    """
    entry = PROVIDERS.get(provider)
    if entry is None:
        return None, False
    wanted = entry.resolve(game_id, target)
    if not wanted:
        return None, False
    wanted_release = _resolved_release(entry, game_id, target, release)
    try:
        payload = json.loads(cache_path(provider, game_id).read_text(encoding="utf-8"))
    except Exception:
        return None, False
    if not isinstance(payload, dict):
        return None, False
    payload = cast("dict[str, object]", payload)
    if payload.get("version") != CACHE_VERSION:
        return None, False
    stored = str(payload.get("target", "") or "")
    if stored and stored != wanted:
        return None, False
    if str(payload.get("release", "") or "") != wanted_release:
        return None, False
    data = payload.get("data")
    try:
        age = time.time() - float(cast("float | str", payload.get("saved", 0)))
    except (TypeError, ValueError):
        return None, False
    fresh = isinstance(data, dict) and age < CACHE_TTL
    return (
        normalize_fields(cast("dict[str, object]", data)) if isinstance(data, dict) else None
    ), fresh


def _gate(provider: str) -> None:
    """Space provider calls out; Steam declares no interval and never waits."""
    interval = PROVIDERS[provider].min_interval
    if interval <= 0:
        return
    with _gate_lock:
        now = time.monotonic()
        start = max(now, _next_call.get(provider, 0.0))
        _next_call[provider] = start + interval
    if start > now:
        time.sleep(start - now)


def _filled(data: dict[str, object]) -> bool:
    """Whether a payload answered at least one field: an empty one is not cached."""
    for name, value in data.items():
        if name == "links":
            continue  # derived from the id, not an answer worth caching
        if isinstance(value, str):
            if value.strip():
                return True
        elif value:
            return True
    return False


def download(
    provider: str, game_id: str, target: str = "", release: str = ""
) -> dict[str, object] | None:
    """Fresh cache first, then one provider call.

    A failed or empty answer falls back to the stale cache, so an expired
    entry still fills the preview offline; None only when nothing was ever
    cached.
    """
    entry = PROVIDERS.get(provider)
    if entry is None:
        return None
    wanted = entry.resolve(game_id, target)
    if not wanted:
        return None
    wanted_release = _resolved_release(entry, game_id, target, release)
    data, fresh = cached(provider, game_id, target, release)
    if fresh:
        return data
    _gate(provider)
    fetched = entry.fetch(game_id, wanted, release=wanted_release)
    if fetched is None or not _filled(fetched):
        return data or None
    fetched = normalize_fields(fetched)
    path = cache_path(provider, game_id)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "version": CACHE_VERSION,
                    "saved": int(time.time()),
                    "target": wanted,
                    "release": wanted_release,
                    "data": fetched,
                }
            ),
            encoding="utf-8",
        )
    except Exception as e:
        log.debug("metadata cache write failed: %s", e)
    return fetched


def releases(provider: str, target: str = "") -> list[dict[str, object]]:
    """Release list for a provider target: gated and failure-tolerant."""
    entry = PROVIDERS.get(provider)
    wanted = str(target or "").strip()
    if entry is None or entry.releases is None or not wanted:
        return []
    _gate(provider)
    try:
        return list(entry.releases(wanted))
    except Exception as e:
        log.debug("metadata releases failed for %s: %s", provider, e)
        return []


def search(provider: str, query: str) -> list[dict[str, object]]:
    """Name search: gated and failure-tolerant, like ``download()``."""
    entry = PROVIDERS.get(provider)
    if entry is None or entry.search is None:
        return []
    _gate(provider)
    try:
        return list(entry.search(query))
    except Exception as e:
        log.debug("metadata search failed for %s: %s", provider, e)
        return []
