# pyright: strict
"""Steam store metadata payload (stdlib urllib).

The same ``appdetails`` payload backs the release date: a Steam game
derives its AppID, a local game passes its ``[metadata] steam_appid``
store link. Only fields the user can also type by hand are extracted;
the cache and the rate gate live in ``metadata.py``.
"""

from __future__ import annotations

import html
import json
import logging
import urllib.parse
import urllib.request
from typing import cast

from . import releasedate as rdmod
from . import steam as steammod
from .artwork_net import read_capped

log = logging.getLogger("tkarcade.storemeta")

ENDPOINT = "https://store.steampowered.com/api/appdetails?appids={appid}&l=english&cc=us"
STORE_URL = "https://store.steampowered.com/app/{appid}/"
SEARCH_ENDPOINT = "https://store.steampowered.com/api/storesearch/?term={term}&l=english&cc=us"

#: Store entries a title search lists; the window shows buttons for them.
SEARCH_RESULTS = 10

#: Steam board key -> payload value -> ``config.AGE_RATINGS`` entry.
#: Boards whose codes do not map cleanly (igrs, cero, ...) are ignored.
RATINGS: dict[str, dict[str, str]] = {
    "esrb": {
        "e": "ESRB E",
        "e10": "ESRB E10+",
        "t": "ESRB T",
        "m": "ESRB M",
        "ao": "ESRB AO",
        "rp": "ESRB RP",
    },
    "pegi": {"3": "PEGI 3", "7": "PEGI 7", "12": "PEGI 12", "16": "PEGI 16", "18": "PEGI 18"},
    "usk": {"0": "USK 0", "6": "USK 6", "12": "USK 12", "16": "USK 16", "18": "USK 18"},
}


def resolve(appid: str, target: str = "") -> str:
    """Numeric Steam AppID to query: the explicit target wins."""
    return str(target or "").strip() or steammod.steam_appid(appid)


def _joined(value: object) -> str:
    if not isinstance(value, list):
        return ""
    items = cast("list[object]", value)
    return "; ".join(str(part).strip() for part in items if str(part).strip())


def _descriptions(value: object) -> list[str]:
    """Description strings of a Steam genres/categories list, deduped."""
    if not isinstance(value, list):
        return []
    out: list[str] = []
    items = cast("list[object]", value)
    for part in items:
        name = (
            str(cast("dict[str, object]", part).get("description", "")).strip()
            if isinstance(part, dict)
            else ""
        )
        if name and name not in out:
            out.append(name)
    return out


def _tags(data: dict[str, object]) -> list[str]:
    """Genres, store features and the franchise, as one tag list."""
    out: list[str] = []
    seen: set[str] = set()
    for part in _descriptions(data.get("genres")) + _descriptions(data.get("categories")):
        if part.casefold() not in seen:
            seen.add(part.casefold())
            out.append(part)
    franchise = str(data.get("franchise", "") or "").strip()
    if franchise and franchise.casefold() not in seen:
        out.append(franchise)
    return out


def _age_ratings(ratings: object) -> list[str]:
    if not isinstance(ratings, dict):
        return []
    ratings = cast("dict[str, object]", ratings)
    out: list[str] = []
    for board, values in RATINGS.items():
        entry_obj = ratings.get(board)
        if not isinstance(entry_obj, dict):
            continue
        entry = cast("dict[str, object]", entry_obj)
        rating = str(entry.get("rating", "") or "").strip().lower()
        label = values.get(rating)
        if label and label not in out:
            out.append(label)
    return out


def normalize(data: dict[str, object]) -> dict[str, object]:
    """Metadata fields from an appdetails payload ("" when missing)."""
    genres_obj = data.get("genres")
    genre = ""
    if isinstance(genres_obj, list):
        genres = cast("list[object]", genres_obj)
        names = [
            str(cast("dict[str, object]", part).get("description", "")).strip()
            for part in genres
            if isinstance(part, dict)
        ]
        genre = "; ".join(name for name in names if name)
    franchise = data.get("franchise")
    release = data.get("release_date")
    date = (
        rdmod.parse_date(str(cast("dict[str, object]", release).get("date", "")))
        if isinstance(release, dict)
        else ""
    )
    return {
        "description": html.unescape(str(data.get("short_description") or "")).strip(),
        "developer": _joined(data.get("developers")),
        "publisher": _joined(data.get("publishers")),
        "genre": genre,
        "series": franchise.strip() if isinstance(franchise, str) else "",
        "age_ratings": _age_ratings(data.get("ratings")),
        "date": date,
        "tags": _tags(data),
    }


def fetch(
    appid: str, target: str = "", timeout: int = 15, release: str = ""
) -> dict[str, object] | None:
    """Fetch the store metadata. None on any failure or no entry.

    ``release`` is the registry's shared qualifier; Steam has none.
    """
    numeric = resolve(appid, target)
    if not numeric:
        return None
    try:
        with urllib.request.urlopen(ENDPOINT.format(appid=numeric), timeout=timeout) as response:
            payload = json.loads(read_capped(response).decode("utf-8"))
    except Exception as e:
        log.debug("metadata fetch failed for %s: %s", appid, e)
        return None
    if not isinstance(payload, dict):
        return None
    payload = cast("dict[str, object]", payload)
    entry_obj = payload.get(numeric)
    if not isinstance(entry_obj, dict):
        return None
    data = cast("dict[str, object]", entry_obj).get("data")
    if not isinstance(data, dict):
        return None
    result = normalize(cast("dict[str, object]", data))
    result["links"] = [{"name": "Steam", "url": STORE_URL.format(appid=numeric)}]
    return result


def search(query: str, timeout: int = 15) -> list[dict[str, object]]:
    """Steam store entries matching a title: [{"id", "name"}], best first.

    The store answers apps, bundles and packages alike; only an app has an
    AppID this module can fetch, so the rest is dropped.
    """
    term = urllib.parse.quote(str(query or "").strip())
    if not term:
        return []
    try:
        with urllib.request.urlopen(SEARCH_ENDPOINT.format(term=term), timeout=timeout) as response:
            payload = json.loads(read_capped(response).decode("utf-8"))
    except Exception as e:
        log.debug("metadata search failed for %r: %s", query, e)
        return []
    payload = cast("dict[str, object]", payload) if isinstance(payload, dict) else {}
    items_obj = payload.get("items")
    items = cast("list[object]", items_obj) if isinstance(items_obj, list) else []
    found: list[dict[str, object]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        entry = cast("dict[str, object]", item)
        if entry.get("type") not in (None, "app"):
            continue
        appid = str(entry.get("id", "") or "").strip()
        name = html.unescape(str(entry.get("name") or "")).strip()
        if appid.isdigit() and name:
            found.append({"id": appid, "name": name})
        if len(found) >= SEARCH_RESULTS:
            break
    return found
