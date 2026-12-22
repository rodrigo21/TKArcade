# pyright: strict
"""Artwork resolution, providers and gallery choices.

Split from artwork.py; that module re-exports the public surface.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

import html
import json
import logging
import re
import unicodedata
import urllib.parse
from pathlib import Path

from . import config as cfgmod
from . import exeicon as exeiconmod
from . import igdb as igdbmod
from . import steam as steammod
from . import vndb as vndbmod
from .artwork_cache import (
    _KIND_SHAPE,
    _SQUARE_TOLERANCE,
    ART_KINDS,
    EXE_ICON_KEY,
    EXE_ICON_VERSION,
    FETCH_KINDS,
    IGDB_KINDS,
    PROVIDERS,
    VNDB_KINDS,
    _art_key,
    _drop_stale_sgdb_icon,
    _mark_icon_chain,
    _safe_downloads,
    _store,
    _store_manifest,
    _write_manifest,
    cached_path,
    exe_icon_path,
    grid_path,
    is_cleared,
    is_kind_cleared,
    is_kind_evicted,
    manual_path,
    provider_for,
    read_manifest,
    replace_image,
    store_igdb_id,
    store_sgdb_id,
    store_vndb_id,
    stored_igdb_id,
    stored_sgdb_id,
    stored_vndb_id,
    unmark_cleared,
)
from .artwork_net import (
    _get,
    _get_json,
    _is_image,
    _url_exists,
    best_ico_frame,
)

log = logging.getLogger("tkarcade.artwork")

__all__ = [
    "APP_INFO_URL",
    "COMMUNITY_CDN",
    "GALLERY_LIMIT",
    "GAME_URL",
    "GRIDS_URL",
    "HEROES_URL",
    "ICONS_URL",
    "SEARCH_URL",
    "STEAM_CDN",
    "_OFFICIAL_FILES",
    "_STEAM_LABELS",
    "_community_icon",
    "_empty_result",
    "_entry_note",
    "_entry_shape",
    "_exe_icon_source",
    "_fallback_art",
    "_fetch_from",
    "_fetch_named",
    "_fetch_numeric",
    "_gallery_igdb",
    "_gallery_names",
    "_gallery_result",
    "_gallery_sgdb",
    "_gallery_vndb",
    "_igdb_lookup",
    "_igdb_title",
    "_local_art",
    "_local_exe_icon",
    "_missing_kinds",
    "_official_candidates",
    "_provider_numeric_lookup",
    "_resolve_chosen_numeric",
    "_resolve_igdb_game",
    "_resolve_sgdb_game",
    "_resolved_igdb_id",
    "_resolved_vndb_id",
    "_safe_manual",
    "_sgdb_game_id",
    "_sgdb_thumbs",
    "_steam_art",
    "_steam_label",
    "_vndb_lookup",
    "_vndb_title_match",
    "art_gallery",
    "exe_icon",
    "fetch_best",
    "fetch_by_name",
    "fetch_igdb",
    "fetch_missing",
    "fetch_official",
    "fetch_sgdb",
    "fetch_sgdb_game",
    "fetch_vndb",
    "normalize_name",
    "record_exe_icon",
    "resolve",
    "resolve_icon",
    "search_sgdb",
    "sgdb_game_options",
    "steam_app",
    "steam_options",
    "store_choice",
    "store_kind_copy",
]


#: SteamGridDB API (community art; needs a key).
GAME_URL = "https://www.steamgriddb.com/api/v2/games/steam/{appid}"
GRIDS_URL = (
    "https://www.steamgriddb.com/api/v2/grids/game/{game_id}"
    "?dimensions=512x512,460x215,920x430,600x900&types=static"
)
HEROES_URL = "https://www.steamgriddb.com/api/v2/heroes/game/{game_id}?types=static"
ICONS_URL = "https://www.steamgriddb.com/api/v2/icons/game/{game_id}"
#: Name lookup for games without a Steam AppID (local games).
SEARCH_URL = "https://www.steamgriddb.com/api/v2/search/autocomplete/{term}"

#: Public Steam endpoints (official art; no key).
APP_INFO_URL = "https://api.steampowered.com/ICommunityService/GetApps/v1/?appids[0]={appid}"
STEAM_CDN = "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/{name}"
COMMUNITY_CDN = (
    "https://cdn.akamai.steamstatic.com/steamcommunity/public/images/apps/{appid}/{name}"
)

#: Steam answers a plain-urllib request from Cloudflare-protected hosts
#: with `403 error code: 1010`; every call here goes out with this.
GALLERY_LIMIT = 60

#: Human labels for the official Steam files in the chooser.
_STEAM_LABELS = {
    "library_600x900_2x.jpg": "Library Cover (2x)",
    "library_600x900.jpg": "Library Cover",
    "library_hero.jpg": "Library Hero",
    "header.jpg": "Header",
}

#: Official Steam files per kind, best first. The client icon has no
#: square sibling besides the .ico, and a few apps ship only the small
#: 32x32 jpg: `header.jpg` is the last resort (the views crop it).
_OFFICIAL_FILES = {
    "icon": ("header.jpg",),
    "cover": ("library_600x900_2x.jpg", "library_600x900.jpg", "header.jpg"),
    "banner": ("library_hero.jpg", "header.jpg"),
}


#: Sidecar key: the SteamGridDB entry a name lookup resolved and the user
#: chose. Kept across Clear so Fetch restores the same game's art.
def _steam_art(appid: str, kind: str) -> Path | None:
    """Steam's locally cached art for one kind (installed games only)."""
    try:
        if kind in ("banner", "background"):
            return steammod.find_game_icon(appid, landscape=True)
        if kind == "cover":
            return steammod.find_game_icon(appid, portrait=True)
        return steammod.find_game_icon(appid)
    except Exception:
        return None


def resolve(
    appid: str, kind: str = "icon", source_appid: str = "", exe: str = ""
) -> tuple[Path | None, str]:
    """Where the art for one kind comes from, without touching the network.

    Order: the game's own manual slot, then the Artwork Source AppID
    (manual slot, downloaded cache, Steam's own cache), then the game's
    downloaded cache, Steam art and — for a local game's icon only — the
    image embedded in its executable, with the cover as the icon's last
    resort. `source_appid` is a Steam AppID typed in the dialog: it wins
    over the game's own art, which is what the field means. Its sources
    come back prefixed `appid-`. `exe` is a local game's executable; it
    is ignored for a Steam game. Returns `(path, source)`, or
    `(None, "")` when nothing answered.

    Downloading is the caller's job (see `fetch_best`): this runs for
    every row on every refresh, so it must stay local and cheap.
    """
    if kind not in ART_KINDS:
        kind = "icon"
    if is_cleared(str(appid)):
        # Clear hides the manual slot too: the user asked for an empty
        # tile, and only Fetch Artwork brings the art back.
        return None, ""
    own_manual = _safe_manual(str(appid), kind)
    if own_manual is not None:
        return own_manual, "manual"
    if is_kind_cleared(str(appid), kind):
        # A cleared kind blocks the Artwork Source AppID too: the tile the
        # user emptied must stay empty, whatever sits under it.
        return None, ""
    source_appid = str(source_appid or "").strip()
    if kind == "icon" and str(appid).startswith("local-"):
        local = _local_exe_icon(str(appid), kind, exe, source_appid)
        if local is not None:
            return local
    return _fallback_art(str(appid), kind, source_appid, exe)


def _fallback_art(appid: str, kind: str, source_appid: str, exe: str) -> tuple[Path | None, str]:
    """The Artwork Source AppID, then the game's own art, no network."""
    if source_appid and source_appid != appid:
        if is_kind_cleared(source_appid, kind):
            return None, ""
        path, source = _local_art(source_appid, kind)
        if path is not None:
            return path, "appid-" + source
    return _local_art(appid, kind, exe)


def _safe_manual(gid: str, kind: str) -> Path | None:
    """A game's manual slot, or None when the cache is unreadable."""
    try:
        return manual_path(gid, kind)
    except Exception:
        return None


def _community_icon(gid: str) -> Path | None:
    """Cached icon not from Steam's official client icon.

    A provider-less file is a download from before the sidecar recorded
    providers: it is treated as downloaded art, not as the official
    32x32 client icon, and keeps winning over the executable's icon.
    """
    path = cached_path(gid, "icon")
    if path is None or provider_for(str(gid), "icon") == "steam":
        return None
    return path


def _local_exe_icon(appid: str, kind: str, exe: str, source_appid: str) -> tuple[Path, str] | None:
    """A local game's icon when it has an executable icon to show.

    Manual and community art still win; Steam's own art (the 32x32
    client icon, or the Artwork Source AppID's cover used as an icon)
    does not: the image the game ships is the better icon. The rest of
    the chain stays as a fallback when the executable has no icon.
    """
    from_exe = exe_icon(appid, exe)
    if from_exe is None:
        return None
    if source_appid and source_appid != appid and not is_kind_cleared(source_appid, kind):
        manual = _safe_manual(source_appid, kind)
        if manual is not None:
            return manual, "appid-manual"
        community = _community_icon(source_appid)
        if community is not None:
            return community, "appid-cache"
    community = _community_icon(appid)
    if community is not None:
        return community, "cache"
    return from_exe, "exe"


def _local_art(gid: str, kind: str, exe: str = "") -> tuple[Path | None, str]:
    """(path, "manual"|"cache"|"steam"|"exe") for one game, no network."""
    manual = _safe_manual(gid, kind)
    if manual is not None:
        return manual, "manual"
    # Before the per-kind cache existed, the downloaded cover was what the
    # list and the cards showed as icon. It now only fills the hole when
    # no square icon was fetched: the icon a fetch just downloaded must
    # not lose to the cover sitting next to it. `background` defaults to
    # the banner art, since no provider serves a separate wide asset.
    if kind == "icon":
        names = (kind, "cover")
    elif kind == "background":
        names = (kind, "banner")
    else:
        names = (kind,)
    for name in names:
        cached = cached_path(gid, name)
        if cached is not None:
            return cached, "cache"
    art = _steam_art(gid, kind)
    if art is not None:
        return art, "steam"
    if kind == "icon" and str(gid).startswith("local-"):
        from_exe = exe_icon(gid, exe)
        if from_exe is not None:
            return from_exe, "exe"
    return None, ""


def _exe_icon_source(path: Path) -> Path | None:
    """The .exe whose icon represents a game's configured executable.

    A `.exe` uses itself. A native launcher (the `.sh` a Ren'Py port
    ships) uses the same-stem `.exe` beside it, or the only `.exe` in
    that directory; several candidates and no match mean no icon, never
    a guess.
    """
    if path.suffix.lower() == ".exe":
        return path
    try:
        siblings = [
            entry
            for entry in path.parent.iterdir()
            if entry.is_file() and entry.suffix.lower() == ".exe"
        ]
    except OSError:
        return None
    if len(siblings) == 1:
        return siblings[0]
    stem = path.stem.lower()
    for entry in siblings:
        if entry.stem.lower() == stem:
            return entry
    return None


def exe_icon(appid: str, exe: str = "") -> Path | None:
    """The icon embedded in a local game's executable, extracted once.

    The cached copy is reused while the executable's path, size and
    mtime stay the same, so a refresh only stats the file. The cache
    keeps the best frame the executable has: a PNG frame extracted as
    `.png`, a BMP-only icon as a `.ico` sorted largest first. A native
    launcher falls back to the `.exe` shipped beside it (see
    `_exe_icon_source`).
    """
    source = str(exe or "").strip()
    if not source:
        return None
    try:
        exe_path = _exe_icon_source(Path(source).expanduser())
        if exe_path is None:
            return None
        stat = exe_path.stat()
    except OSError:
        return None
    known_raw = read_manifest(appid).get(EXE_ICON_KEY)
    known = cast("dict[str, object]", known_raw) if isinstance(known_raw, dict) else None
    if (
        known is not None
        and known.get("icon_version") == EXE_ICON_VERSION
        and known.get("path") == str(exe_path)
        and known.get("mtime_ns") == stat.st_mtime_ns
        and known.get("size") == stat.st_size
    ):
        dest = exe_icon_path(appid, str(known.get("suffix") or ".ico"))
        if dest.is_file():
            return dest
    icon = exeiconmod.icon_bytes(exe_path)
    if icon is None:
        return None
    body, suffix = best_ico_frame(icon)
    dest = replace_image(exe_icon_path(appid), body, suffix)
    if dest is None:
        return None
    try:
        data = read_manifest(appid)
        data[EXE_ICON_KEY] = {
            "path": str(exe_path),
            "mtime_ns": stat.st_mtime_ns,
            "size": stat.st_size,
            "suffix": suffix,
            "icon_version": EXE_ICON_VERSION,
        }
        _store_manifest(appid, data)
    except Exception as e:
        log.debug("artwork exe icon write failed: %s", e)
        return None
    return dest


def record_exe_icon(appid: str, path: Path) -> None:
    """Point the sidecar at the suffix a converted exe icon now uses.

    The extraction itself is stdlib and writes PNG/ICO; the GUI's
    conversion rewrites it and calls this so the next cache hit finds
    the new file instead of re-extracting the executable.
    """
    data = read_manifest(appid)
    raw_entry = data.get(EXE_ICON_KEY)
    if not isinstance(raw_entry, dict):
        return
    entry = cast("dict[str, object]", raw_entry)
    entry["suffix"] = Path(path).suffix.lower()
    # The conversion decoded the best frame, so an icon extracted before
    # the frame rule is good now and must not be re-extracted once more.
    entry["icon_version"] = EXE_ICON_VERSION
    data[EXE_ICON_KEY] = entry
    try:
        _store_manifest(appid, data)
    except Exception as e:
        log.debug("artwork exe icon suffix write failed: %s", e)


def resolve_icon(appid: str, landscape: bool = False) -> Path | None:
    """Manual override first, then our cached grid, then Steam art."""
    return resolve(appid, "banner" if landscape else "icon")[0]


# --------------------------------------------------------------------
# HTTP
def steam_app(appid: str) -> dict[str, object] | None:
    """Official Steam record for an AppID: {"name", "icon"}, or None.

    Doubles as validation: Steam answers a bare `{"appid": N}` (no name)
    for numbers that are not apps, which is the usual mistake of pasting a
    SteamGridDB game id instead of a Steam AppID.
    """
    gid = steammod.steam_appid(appid)
    if not gid:
        return None
    body, _error = _get(APP_INFO_URL.format(appid=gid), timeout=15)
    if body is None:
        return None
    try:
        apps = json.loads(body.decode("utf-8"))["response"]["apps"]
    except Exception:
        return None
    if not apps or not isinstance(apps[0], dict):
        return None
    app_entry = cast("dict[str, object]", apps[0])
    name = str(app_entry.get("name") or "").strip()
    if not name:
        return None
    return {
        "appid": str(app_entry.get("appid", gid)),
        "name": html.unescape(name),
        "icon": str(app_entry.get("icon") or ""),
    }


# --------------------------------------------------------------------
# Fetching
def _official_candidates(appid: str, kind: str, info: Mapping[str, object] | None) -> list[str]:
    """Official Steam URLs to try for one kind, best first.

    The icon is the client icon: a multi-size .ico (up to 256x256) whose
    PNG frame is the real one. A few apps only ship the 32x32 jpg, which
    is still the real icon (Steam itself draws it), so it comes right
    after the .ico and before any community submission.
    """
    hash_ = (info or {}).get("icon", "")
    if kind == "icon":
        urls = [COMMUNITY_CDN.format(appid=appid, name=f"{hash_}.ico")] if hash_ else []
        if hash_:
            urls.append(COMMUNITY_CDN.format(appid=appid, name=f"{hash_}.jpg"))
        return urls + [STEAM_CDN.format(appid=appid, name=name) for name in _OFFICIAL_FILES["icon"]]
    return [STEAM_CDN.format(appid=appid, name=name) for name in _OFFICIAL_FILES.get(kind, ())]


def _missing_kinds(gid: str, kinds: Iterable[str], force: bool) -> list[str]:
    """Kinds to download: the missing ones, minus cleared and budget-evicted.

    A cleared kind stays out until Fetch Artwork forces the download; a
    budget-evicted kind stays out for the automatic background pass too,
    so eviction is not undone on the next window open. The other kinds
    keep filling as usual.
    """
    wanted: list[str] = []
    for kind in kinds:
        if not force and (
            is_kind_cleared(gid, kind)
            or is_kind_evicted(gid, kind)
            or cached_path(gid, kind) is not None
        ):
            continue
        wanted.append(kind)
    return wanted


def fetch_official(
    appid: str,
    kinds: Iterable[str] = FETCH_KINDS,
    info: Mapping[str, object] | None = None,
    force: bool = False,
) -> dict[str, Path]:
    """Download the official Steam art of `appid` (no key needed).

    `info` is an already-resolved `steam_app()` record; it is looked up
    when omitted. With force, cached kinds are refreshed too.
    """
    gid = _art_key(appid)
    if not gid.isdigit():
        return {}
    if not force and is_cleared(gid):
        return {}
    wanted = _missing_kinds(gid, kinds, force)
    if not wanted:
        return {}
    if info is None and "icon" in wanted:
        info = steam_app(gid)
    out: dict[str, Path] = {}
    for kind in wanted:
        for url in _official_candidates(gid, kind, info):
            path = _store(gid, kind, url)
            if path is not None:
                out[kind] = path
                _write_manifest(gid, kind, "steam")
                if kind == "icon":
                    _mark_icon_chain(gid)
                break
    return out


def _sgdb_game_id(appid: str, api_key: str) -> str:
    """SteamGridDB game id of a Steam AppID ("" when the site has none)."""
    game = _get_json(GAME_URL.format(appid=appid), api_key)
    raw: object = game.get("data", []) if isinstance(game, dict) else []
    entries: list[object] = (
        cast("list[object]", raw)
        if isinstance(raw, list)
        else [raw]
        if isinstance(raw, dict)
        else []
    )
    if isinstance(entries, dict):
        # /games/steam/{appid} returns a single object, not a list.
        entries = [entries]
    if not entries or not isinstance(entries[0], dict):
        return ""
    return str(cast("dict[str, object]", entries[0]).get("id") or "")


def _sgdb_thumbs(
    game_id: str, kind: str, api_key: str, safe: bool = False
) -> list[dict[str, object]]:
    """SteamGridDB entries for one kind, official ones first."""
    if kind == "icon":
        data = _get_json(ICONS_URL.format(game_id=game_id), api_key)
    elif kind == "banner":
        data = _get_json(HEROES_URL.format(game_id=game_id), api_key)
    else:
        data = _get_json(GRIDS_URL.format(game_id=game_id), api_key)
    raw_rows: object = data.get("data", []) if isinstance(data, dict) else []
    rows: list[dict[str, object]] = (
        [
            cast("dict[str, object]", row)
            for row in cast("list[object]", raw_rows)
            if isinstance(row, dict) and _is_image(cast("dict[str, object]", row))
        ]
        if isinstance(raw_rows, list)
        else []
    )
    if safe:
        rows = [row for row in rows if not row.get("nsfw")]
    shape = _KIND_SHAPE.get(kind, "")
    # Valve's own assets are tagged `official` by the site: they win. The
    # requested shape comes first, but an entry without dimensions is
    # still usable (it is the old SteamGridDB answer) and stays last.
    return sorted(
        rows,
        key=lambda row: (
            _entry_shape(row) != shape,
            row.get("style") != "official",
            -int(cast("int | float | str", row.get("score") or 0)),
        ),
    )


def fetch_sgdb(
    appid: str,
    api_key: str,
    kinds: Iterable[str] = FETCH_KINDS,
    force: bool = False,
) -> tuple[dict[str, Path], str]:
    """Download community art from SteamGridDB. (paths, error token)."""
    gid = _art_key(appid)
    if not (api_key or "").strip() or not gid.isdigit():
        return {}, "no-key"
    game_id = _sgdb_game_id(gid, api_key)
    if not game_id:
        return {}, "not-found"
    return fetch_sgdb_game(gid, game_id, api_key, kinds, force), ""


def fetch_sgdb_game(
    appid: str,
    game_id: str,
    api_key: str,
    kinds: Iterable[str] = FETCH_KINDS,
    force: bool = False,
) -> dict[str, Path]:
    """Download the SteamGridDB art of one game id into a game's cache.

    `appid` only names the cache slot: the game id may come from a Steam
    AppID lookup or from a name search.
    """
    gid = _art_key(appid)
    if not force and is_cleared(gid):
        return {}
    if force:
        unmark_cleared(gid)
    wanted = _missing_kinds(gid, kinds, force)
    out: dict[str, Path] = {}
    safe = _safe_downloads()
    for kind in wanted:
        for entry in _sgdb_thumbs(game_id, kind, api_key, safe):
            path = _store(gid, kind, str(entry["thumb"]))
            if path is not None:
                out[kind] = path
                _write_manifest(gid, kind, "sgdb")
                if kind == "icon":
                    _mark_icon_chain(gid)
                break
    return out


def _resolved_igdb_id(gid: str, igdb_id: str = "") -> str:
    """Stored/drafted IGDB id first, then the id a previous pick cached."""
    resolved = igdbmod.resolve(gid, igdb_id)
    if resolved:
        return resolved
    cached = stored_igdb_id(gid)
    return cached if cached.isdigit() else ""


def fetch_igdb(
    appid: str,
    kinds: Iterable[str] = FETCH_KINDS,
    force: bool = False,
    igdb_id: str = "",
) -> tuple[dict[str, Path], str]:
    """Download IGDB's cover and banner. (paths, error token).

    IGDB needs a game id: ``igdb_id`` is the dialog draft or a title
    lookup, the stored ``[metadata] igdb_id`` wins, then the cache
    remembers the resolved one. It has no square icon, so `icon` is
    always left to the other providers. Error tokens: "no-igdb-key",
    "no-id", "not-found", "no-art".
    """
    gid = _art_key(appid)
    if not force and is_cleared(gid):
        return {}, ""
    wanted = _missing_kinds(gid, [kind for kind in kinds if kind in IGDB_KINDS], force)
    if not wanted:
        return {}, ""
    resolved = _resolved_igdb_id(gid, igdb_id)
    if not resolved:
        return {}, "no-id"
    urls, error = igdbmod.art(gid, resolved)
    if error:
        return {}, error
    out: dict[str, Path] = {}
    for kind in wanted:
        url = urls.get(kind, "")
        if not url:
            continue
        path = _store(gid, kind, url)
        if path is not None:
            out[kind] = path
            _write_manifest(gid, kind, "igdb")
    if out:
        store_igdb_id(gid, resolved)
    return out, "" if out else "no-art"


def _resolved_vndb_id(gid: str, vndb_id: str = "") -> str:
    """Stored/drafted VNDB id first, then the id a previous pick cached."""
    resolved = vndbmod.resolve(gid, vndb_id)
    if resolved:
        return resolved
    return cfgmod.normalize_vndb_id(stored_vndb_id(gid))


def fetch_vndb(
    appid: str,
    kinds: Iterable[str] = FETCH_KINDS,
    force: bool = False,
    vndb_id: str = "",
) -> tuple[dict[str, Path], str]:
    """Download VNDB's cover and screenshot banner. (paths, error token).

    VNDB needs a visual novel id: ``vndb_id`` is the dialog draft or a
    title lookup, the stored ``[metadata] vndb_id`` wins, then the cache
    remembers the resolved one. It has no square icon, so `icon` is
    always left to the other providers. Error tokens: "no-vndb-id",
    "not-found", "no-art".
    """
    gid = _art_key(appid)
    if not force and is_cleared(gid):
        return {}, ""
    wanted = _missing_kinds(gid, [kind for kind in kinds if kind in VNDB_KINDS], force)
    if not wanted:
        return {}, ""
    resolved = _resolved_vndb_id(gid, vndb_id)
    if not resolved:
        return {}, "no-vndb-id"
    urls, error = vndbmod.art(resolved, safe=_safe_downloads())
    if error:
        return {}, error
    out: dict[str, Path] = {}
    for kind in wanted:
        url = urls.get(kind, "")
        if not url:
            continue
        path = _store(gid, kind, url)
        if path is not None:
            out[kind] = path
            _write_manifest(gid, kind, "vndb")
    if out:
        store_vndb_id(gid, resolved)
    return out, "" if out else "no-art"


# --------------------------------------------------------------------
# Chooser candidates (no download)
def _entry_note(entry: Mapping[str, object]) -> str:
    """Small label under a SteamGridDB thumb: size and style."""
    parts: list[str] = []
    try:
        width = int(cast("int | float | str", entry.get("width") or 0))
        height = int(cast("int | float | str", entry.get("height") or 0))
    except (TypeError, ValueError):
        width = height = 0
    if width and height:
        parts.append(f"{width}x{height}")
    style = str(entry.get("style") or "").strip()
    if style:
        parts.append(style)
    return " / ".join(parts)


def _steam_label(kind: str, url: str) -> str:
    """Readable name of one official Steam asset."""
    name = url.rsplit("/", 1)[-1]
    if kind == "icon":
        if name.endswith(".ico"):
            return "Client Icon"
        if name != "header.jpg":
            return "Client Icon (32 px)"
    return _STEAM_LABELS.get(name, name)


def steam_options(
    appid: str, kinds: Iterable[str] = FETCH_KINDS, info: Mapping[str, object] | None = None
) -> dict[str, list[dict[str, object]]]:
    """Official Steam candidates per kind, missing assets hidden.

    The first row of each kind is the automatic pick, the same file
    order `fetch_official` tries.
    """
    gid = _art_key(appid)
    if not gid.isdigit():
        return {}
    if info is None:
        info = steam_app(gid)
    icon_hash = str((info or {}).get("icon", "") or "")
    out: dict[str, list[dict[str, object]]] = {}
    for kind in kinds:
        if kind not in FETCH_KINDS:
            continue
        rows: list[dict[str, object]] = []
        for url in _official_candidates(gid, kind, info):
            if not _url_exists(url):
                continue
            thumb = url
            if kind == "icon" and url.endswith(".ico") and icon_hash:
                # Qt reads only the first ICO frame; the 32 px jpg of the
                # same hash previews the multi-size icon correctly.
                thumb = COMMUNITY_CDN.format(appid=gid, name=f"{icon_hash}.jpg")
            rows.append(
                {
                    "url": url,
                    "thumb": thumb,
                    "auto": not rows,
                    "label": _steam_label(kind, url),
                    "note": "",
                }
            )
        if rows:
            out[kind] = rows
    return out


def sgdb_game_options(
    game_id: str, api_key: str, kinds: Iterable[str] = FETCH_KINDS, safe: bool | None = None
) -> dict[str, list[dict[str, object]]]:
    """SteamGridDB candidates per kind, sorted like the automatic pick."""
    safe = _safe_downloads() if safe is None else safe
    out: dict[str, list[dict[str, object]]] = {}
    for kind in kinds:
        if kind not in FETCH_KINDS:
            continue
        entries = _sgdb_thumbs(game_id, kind, api_key, safe)[:GALLERY_LIMIT]
        rows: list[dict[str, object]] = []
        for entry in entries:
            thumb = str(entry.get("thumb") or "")
            if not thumb:
                continue
            rows.append(
                {
                    "url": thumb,
                    "thumb": thumb,
                    "auto": not rows,
                    "label": "",
                    "note": _entry_note(entry),
                }
            )
        if rows:
            out[kind] = rows
    return out


def store_choice(appid: str, kind: str, url: str, provider: str) -> Path | None:
    """Download one chosen candidate into the kind's cache slot.

    The URL comes from our own provider payload, so only https is
    accepted; `_store` still sniffs the body before writing. `background`
    reaches this only from the chooser: the automatic chain does not
    download it.
    """
    if kind not in ART_KINDS or provider not in PROVIDERS:
        return None
    if not str(url).startswith("https://"):
        return None
    gid = _art_key(appid)
    path = _store(gid, kind, url)
    if path is None:
        return None
    _write_manifest(gid, kind, provider)
    if kind == "icon" and provider == "sgdb":
        _mark_icon_chain(gid)
    return path


def store_kind_copy(appid: str, kind: str, source: Path, provider: str) -> Path | None:
    """Copy an already stored image into another kind's cache slot.

    The chooser offers the banner pictures as background candidates: the
    confirm must not download the same URL twice. The provider is
    recorded under the new kind, so the status line names it honestly.
    """
    if kind not in ART_KINDS or provider not in PROVIDERS:
        return None
    try:
        body = Path(source).read_bytes()
    except OSError:
        return None
    gid = _art_key(appid)
    path = replace_image(grid_path(gid, kind), body, Path(source).suffix)
    if path is None:
        return None
    _write_manifest(gid, kind, provider)
    if kind == "icon" and provider == "sgdb":
        _mark_icon_chain(gid)
    return path


def _gallery_result(
    result: dict[str, object], provider: str, groups: Mapping[str, list[dict[str, object]]]
) -> dict[str, object]:
    """Fill a gallery result with one provider's groups, capped per kind.

    The background has no provider list of its own: it mirrors the banner
    candidates, unmarked, so the chooser can offer the same pictures for a
    slot only an explicit pick writes.
    """
    capped: dict[str, list[dict[str, object]]] = {
        kind: rows[:GALLERY_LIMIT] for kind, rows in groups.items() if rows
    }
    groups = capped
    banner = groups.get("banner")
    if banner and "background" not in groups:
        groups["background"] = [dict(row, auto=False) for row in banner]
    result["provider"] = provider
    result["groups"] = groups
    if not groups:
        result["error"] = result.get("error") or "no-art"
    return result


def _gallery_sgdb(
    result: dict[str, object],
    gid: str,
    api_key: str,
    kinds: Iterable[str],
    names: Iterable[str],
    game_id: str,
) -> dict[str, object]:
    """SteamGridDB candidates after resolving the game id (no download)."""
    if not (api_key or "").strip():
        result["error"] = "no-key"
        return result
    game = str(game_id or "").strip() or stored_sgdb_id(gid)
    if not game and gid.isdigit():
        game = _sgdb_game_id(gid, api_key)
    if not game and names:
        game, _label, candidates = _resolve_sgdb_game(api_key, names)
        if not game:
            result["candidates"] = candidates
            result["error"] = "no-match" if candidates else "not-found"
            return result
    if not game:
        result["error"] = "not-found"
        return result
    result["game_id"] = game
    return _gallery_result(result, "sgdb", sgdb_game_options(game, api_key, kinds))


def _gallery_names(gid: str, names: Iterable[str]) -> tuple[str, ...]:
    """Title queries; a Steam AppID contributes its official name."""
    wanted = tuple(str(name).strip() for name in names if str(name or "").strip())
    if wanted:
        return wanted
    if gid.isdigit():
        info = steam_app(gid)
        label = str((info or {}).get("name", "") or "").strip()
        return (label,) if label else ()
    return ()


def _gallery_igdb(
    result: dict[str, object],
    gid: str,
    kinds: Iterable[str],
    names: Iterable[str],
    igdb_id: str,
    game_id: str,
) -> dict[str, object]:
    """IGDB candidates after resolving its game id (no download)."""
    draft = str(game_id or "").strip() or igdb_id
    if not _resolved_igdb_id(gid, draft):
        names = _gallery_names(gid, names)
    resolved, candidates, error = _igdb_lookup(gid, draft, names)
    if candidates:
        result["candidates"] = candidates
        result["error"] = error
        return result
    if not resolved:
        result["error"] = error or "no-id"
        return result
    groups, error = igdbmod.art_options(gid, resolved)
    result["igdb_id"] = resolved
    if error:
        result["error"] = error
        return result
    return _gallery_result(result, "igdb", groups)


def _gallery_vndb(
    result: dict[str, object],
    gid: str,
    kinds: Iterable[str],
    names: Iterable[str],
    vndb_id: str,
    game_id: str,
) -> dict[str, object]:
    """VNDB candidates after resolving its visual novel id (no download)."""
    draft = str(game_id or "").strip() or vndb_id
    if not _resolved_vndb_id(gid, draft):
        names = _gallery_names(gid, names)
    resolved, candidates, error = _vndb_lookup(gid, draft, names)
    if candidates:
        result["candidates"] = candidates
        result["error"] = error
        return result
    if not resolved:
        result["error"] = error or "no-vndb-id"
        return result
    try:
        release = cfgmod.load(steammod.canonical_id(gid)).metadata.vndb_release
    except Exception:
        release = ""
    groups, error = vndbmod.art_options(resolved, safe=_safe_downloads(), release=release)
    result["vndb_id"] = resolved
    if error:
        result["error"] = error
        return result
    return _gallery_result(result, "vndb", groups)


def art_gallery(
    appid: str,
    provider: str = "steam",
    api_key: str = "",
    kinds: Iterable[str] = FETCH_KINDS,
    names: Iterable[str] = (),
    igdb_id: str = "",
    vndb_id: str = "",
    game_id: str = "",
) -> dict[str, object]:
    """Candidate images for the chooser, with no download and no cache write.

    Returns {"provider": effective source, "groups": {kind: [item]},
    "igdb_id", "vndb_id", "game_id" (SteamGridDB), "candidates" (game
    identity search) and "error"}. Each item is {"url", "thumb", "auto",
    "label", "note"}; the first row of a kind is the automatic pick. The
    background group mirrors the banner, unmarked: only the chooser
    writes that kind.

    A local game without an AppID, or a Steam AppID without official
    assets, falls to SteamGridDB like the fetch chain does. A chosen
    IGDB or VNDB source that cannot resolve reports its own error.
    """
    result: dict[str, object] = {
        "provider": "",
        "groups": {},
        "igdb_id": "",
        "vndb_id": "",
        "game_id": "",
        "candidates": [],
        "error": "",
    }
    gid = _art_key(appid)
    provider = provider if provider in PROVIDERS else "steam"
    wanted = tuple(kind for kind in kinds if kind in FETCH_KINDS)
    if not wanted:
        return result
    if provider == "steam":
        groups = steam_options(gid, wanted) if gid.isdigit() else {}
        if groups:
            return _gallery_result(result, "steam", groups)
        provider = "sgdb"
    if provider == "sgdb":
        return _gallery_sgdb(result, gid, api_key, wanted, tuple(names), game_id)
    if provider == "igdb":
        return _gallery_igdb(result, gid, wanted, tuple(names), igdb_id, game_id)
    return _gallery_vndb(result, gid, wanted, tuple(names), vndb_id, game_id)


# --------------------------------------------------------------------
# Name lookup (local games)
def normalize_name(text: str) -> str:
    """Name folded for comparison: case, accents and punctuation ignored."""
    folded = unicodedata.normalize("NFKD", str(text or ""))
    folded = "".join(char for char in folded if not unicodedata.combining(char))
    return " ".join("".join(char if char.isalnum() else " " for char in folded.casefold()).split())


def search_sgdb(name: str, api_key: str) -> list[dict[str, object]]:
    """SteamGridDB games matching a name: [{"id", "name"}], best first."""
    term = urllib.parse.quote(str(name or "").strip())
    if not term or not (api_key or "").strip():
        return []
    data = _get_json(SEARCH_URL.format(term=term), api_key)
    rows_obj: object = data.get("data", []) if isinstance(data, dict) else []
    out: list[dict[str, object]] = []
    for raw_row in cast("list[object]", rows_obj) if isinstance(rows_obj, list) else []:
        if not isinstance(raw_row, dict):
            continue
        row = cast("dict[str, object]", raw_row)
        game_id = row.get("id")
        label = str(row.get("name") or "").strip()
        if game_id is None or not label:
            continue
        out.append({"id": str(game_id), "name": html.unescape(label)})
    return out


def fetch_by_name(
    appid: str,
    names: Iterable[str],
    api_key: str,
    kinds: Iterable[str] = FETCH_KINDS,
    force: bool = False,
) -> dict[str, object]:
    """Download a local game's art by name, trying each name in order.

    An exact (normalized) name wins automatically. Otherwise the first
    name's candidates come back in `candidates` so the dialog can ask,
    and `game_id` stays empty. Returns {"art", "game_id", "name", "error",
    "candidates"}; error tokens: "no-key", "no-match", "not-found",
    "no-art".
    """
    gid = _art_key(appid)
    result: dict[str, object] = {
        "art": {},
        "game_id": "",
        "name": "",
        "error": "",
        "candidates": [],
    }
    names = [str(name).strip() for name in names if str(name or "").strip()]
    if not (api_key or "").strip():
        result["error"] = "no-key"
        return result
    if not force and is_cleared(gid):
        return result
    wanted = _missing_kinds(gid, kinds, force)
    if not wanted:
        result["game_id"] = stored_sgdb_id(gid)
        return result
    game_id = stored_sgdb_id(gid)
    label = ""
    if not game_id:
        if not names:
            result["error"] = "no-match"
            return result
        game_id, label, candidates = _resolve_sgdb_game(api_key, names)
        if not game_id:
            result["candidates"] = candidates
            result["error"] = "no-match" if candidates else "not-found"
            return result
    art = fetch_sgdb_game(gid, game_id, api_key, wanted, force)
    if not art:
        result["error"] = "no-art"
        return result
    result["art"] = art
    result["game_id"] = game_id
    result["name"] = label
    store_sgdb_id(gid, game_id, label)
    return result


def _empty_result() -> dict[str, object]:
    """The shape `fetch_best` returns for every game kind."""
    return {
        "art": {},
        "provider": "",
        "error": "",
        "name": "",
        "valid": False,
        "game_id": "",
        "igdb_id": "",
        "vndb_id": "",
        "candidates": [],
    }


def _resolve_sgdb_game(
    api_key: str, names: Iterable[str]
) -> tuple[str, str, list[dict[str, object]]]:
    """(game_id, name, candidates) for the first exact name match.

    The candidates of the first name that found anything come back when
    no name matched exactly, so the dialog can ask.
    """
    candidates: list[dict[str, object]] = []
    for name in names:
        rows = search_sgdb(name, api_key)
        exact = [row for row in rows if normalize_name(str(row["name"])) == normalize_name(name)]
        if exact:
            return str(exact[0]["id"]), str(exact[0]["name"]), []
        if rows and not candidates:
            candidates = [dict(row, provider="sgdb") for row in rows[:10]]
    return "", "", candidates


#: IGDB search labels end with the release year; it is not part of the title.
_IGDB_YEAR = re.compile(r"\s*\(\d{4}\)$")


def _igdb_title(label: str) -> str:
    """Search label without its trailing ``(YYYY)``."""
    return _IGDB_YEAR.sub("", str(label or ""))


def _resolve_igdb_game(names: Iterable[str]) -> tuple[str, str, list[dict[str, object]]]:
    """(game_id, label, candidates) for the first exact IGDB title match."""
    candidates: list[dict[str, object]] = []
    for name in names:
        rows = igdbmod.search(name)
        exact = [
            row
            for row in rows
            if normalize_name(_igdb_title(str(row["name"]))) == normalize_name(name)
        ]
        if exact:
            return str(exact[0]["id"]), str(exact[0]["name"]), []
        if rows and not candidates:
            candidates = [dict(row, provider="igdb") for row in rows[:10]]
    return "", "", candidates


def _igdb_lookup(
    gid: str, igdb_id: str, names: Iterable[str]
) -> tuple[str, list[dict[str, object]], str]:
    """(game_id, candidates, error) for an IGDB art fetch.

    The stored ``[metadata] igdb_id`` and the dialog draft win, then the
    id a previous search remembered; without one, the title is searched
    and an exact match wins automatically. Error tokens: "no-id",
    "no-igdb-key", "no-match", "not-found".
    """
    resolved = _resolved_igdb_id(gid, igdb_id)
    if resolved:
        return resolved, [], ""
    names = [str(name).strip() for name in names if str(name or "").strip()]
    if not names:
        return "", [], "no-id"
    client_id, secret = igdbmod.credentials()
    if not (client_id and secret):
        return "", [], "no-igdb-key"
    game_id, _label, candidates = _resolve_igdb_game(names)
    if game_id:
        return game_id, [], ""
    return "", candidates, ("no-match" if candidates else "not-found")


def _vndb_title_match(row: Mapping[str, object], name: str) -> bool:
    """True when the title or the alternative title equals `name`."""
    wanted = normalize_name(name)
    titles = (row.get("title"), row.get("alt"))
    return any(normalize_name(str(title)) == wanted for title in titles if title)


def _vndb_lookup(
    gid: str, vndb_id: str, names: Iterable[str]
) -> tuple[str, list[dict[str, object]], str]:
    """(visual novel id, candidates, error) for a VNDB art fetch.

    The stored ``[metadata] vndb_id`` and the dialog draft win, then the
    id a previous search remembered; without one, the title is searched
    and an exact match wins automatically. Error tokens: "no-vndb-id",
    "no-match", "not-found".
    """
    resolved = _resolved_vndb_id(gid, vndb_id)
    if resolved:
        return resolved, [], ""
    names = [str(name).strip() for name in names if str(name or "").strip()]
    if not names:
        return "", [], "no-vndb-id"
    candidates: list[dict[str, object]] = []
    for name in names:
        rows = vndbmod.search(name)
        exact = [row for row in rows if _vndb_title_match(row, name)]
        if exact:
            return str(exact[0]["id"]), [], ""
        if rows and not candidates:
            candidates = [dict(row, provider="vndb") for row in rows[:10]]
    return "", candidates, ("no-match" if candidates else "not-found")


#: Chosen title providers: (id lookup, art fetch, result key).
_PROVIDER_CHOICE = {
    "igdb": (_igdb_lookup, fetch_igdb, "igdb_id"),
    "vndb": (_vndb_lookup, fetch_vndb, "vndb_id"),
}


def fetch_best(
    appid: str,
    provider: str = "steam",
    api_key: str = "",
    kinds: Iterable[str] = FETCH_KINDS,
    force: bool = False,
    names: Iterable[str] = (),
    igdb_id: str = "",
    vndb_id: str = "",
) -> dict[str, object]:
    """Download a game's art with the chosen provider first.

    Returns {"art": {kind: Path}, "provider": "steam"|"sgdb"|"igdb"|"vndb",
    "error": token, "name": Steam name or "", "valid": whether the AppID
    is a real Steam app, "game_id": resolved SteamGridDB id, "igdb_id":
    resolved IGDB id, "vndb_id": resolved VNDB id, "candidates": name
    matches when the user has to choose}. The first provider fills
    what it can; the others only cover the kinds still missing. Official
    Steam art never needs a key.

    A game without a Steam AppID is looked up by `names` on SteamGridDB;
    IGDB or VNDB join only when chosen (they resolve an id from the
    config, the dialog draft or a title search).
    """
    gid = _art_key(appid)
    if force:
        # Fetch Artwork is explicit: the user wants the art back, so every
        # marker that keeps the background fetch away goes, including the
        # kinds no provider downloads (`background` falls back to the
        # banner).
        unmark_cleared(gid)
    if not gid.isdigit():
        return _fetch_named(gid, names, api_key, kinds, force, provider, igdb_id, vndb_id)
    return _fetch_numeric(gid, provider, api_key, kinds, force, igdb_id, vndb_id)


def _fetch_named(
    gid: str,
    names: Iterable[str],
    api_key: str,
    kinds: Iterable[str],
    force: bool,
    provider: str = "",
    igdb_id: str = "",
    vndb_id: str = "",
) -> dict[str, object]:
    """`fetch_best` for a game without a Steam AppID.

    IGDB and VNDB run only when chosen: each resolves a stored, drafted
    or searched id, and SteamGridDB keeps the name search for the kinds
    they cannot fill.
    """
    result = _empty_result()
    remaining = list(kinds)
    entry = _PROVIDER_CHOICE.get(provider)
    if entry is not None:
        lookup, fetch, id_key = entry
        draft = igdb_id if id_key == "igdb_id" else vndb_id
        resolved, candidates, error = lookup(gid, draft, names)
        if candidates:
            # The chosen provider needs a pick before its art exists; do
            # not mix in SteamGridDB until the pick comes back.
            result["candidates"] = candidates
            result["error"] = error
            return result
        if resolved:
            result[id_key] = resolved
            art, error = fetch(gid, remaining, force, resolved)
            cast("dict[str, Path]", result["art"]).update(art)
            remaining = [kind for kind in remaining if kind not in art]
            if art:
                result["provider"] = provider
            if error and not art:
                result["error"] = error
        else:
            result["error"] = error
    if remaining:
        looked = fetch_by_name(gid, names, api_key, remaining, force)
    else:
        looked = _empty_result()
        looked["game_id"] = stored_sgdb_id(gid)
    result.update(
        art={**cast("dict[str, Path]", result["art"]), **cast("dict[str, Path]", looked["art"])},
        game_id=looked["game_id"],
        name=looked["name"],
        candidates=result["candidates"] or looked["candidates"],
        error=result["error"] or looked["error"],
    )
    if looked["art"] and not result["provider"]:
        result["provider"] = "sgdb"
    return result


def _provider_numeric_lookup(
    result: dict[str, object], gid: str, provider: str, igdb_id: str, vndb_id: str
) -> tuple[str, bool]:
    """Resolve the chosen title provider for a Steam AppID.

    True means the dialog must ask: a title search found candidates.
    """
    lookup, _fetch, id_key = _PROVIDER_CHOICE[provider]
    draft = igdb_id if id_key == "igdb_id" else vndb_id
    # A Steam game has no stored provider id by default: its official
    # name is the one title the search can safely use.
    name = str(result.get("name", "") or "")
    resolved, candidates, error = lookup(gid, draft, (name,) if name else ())
    if candidates:
        result["candidates"] = candidates
        result["error"] = error
        return "", True
    if resolved:
        result[id_key] = resolved
    elif error:
        result["error"] = error
    return resolved, False


def _resolve_chosen_numeric(
    result: dict[str, object], gid: str, provider: str, igdb_id: str, vndb_id: str
) -> tuple[str, str, bool]:
    """(igdb_id, vndb_id, pending) for a chosen title provider."""
    if provider not in _PROVIDER_CHOICE:
        return igdb_id, vndb_id, False
    resolved, pending = _provider_numeric_lookup(result, gid, provider, igdb_id, vndb_id)
    if provider == "igdb":
        return (resolved or igdb_id), vndb_id, pending
    return igdb_id, (resolved or vndb_id), pending


def _fetch_numeric(
    gid: str,
    provider: str,
    api_key: str,
    kinds: Iterable[str],
    force: bool,
    igdb_id: str = "",
    vndb_id: str = "",
) -> dict[str, object]:
    """`fetch_best` for a real Steam AppID."""
    result = _empty_result()
    if "icon" in kinds:
        _drop_stale_sgdb_icon(gid)
    info = steam_app(gid)
    result["valid"] = info is not None
    result["name"] = (info or {}).get("name", "")
    provider = provider if provider in PROVIDERS else "steam"
    igdb_id, vndb_id, pending = _resolve_chosen_numeric(result, gid, provider, igdb_id, vndb_id)
    if pending:
        return result
    order = (provider,) + tuple(source for source in PROVIDERS if source != provider)
    missing = [kind for kind in kinds if kind in ART_KINDS]
    first = True
    for source in order:
        if not missing:
            break
        art, error = _fetch_from(
            source, gid, missing, info, api_key, force and first, igdb_id, vndb_id
        )
        first = False
        cast("dict[str, Path]", result["art"]).update(art)
        missing = [item for item in missing if item not in art]
        if art and not result["provider"]:
            result["provider"] = source
        if error and not result["error"]:
            result["error"] = error
    if not result["art"] and not result["error"]:
        result["error"] = "no-art" if result["valid"] else "not-a-steam-app"
    return result


def _fetch_from(
    source: str,
    gid: str,
    kinds: Iterable[str],
    info: Mapping[str, object] | None,
    api_key: str,
    force: bool,
    igdb_id: str = "",
    vndb_id: str = "",
) -> tuple[dict[str, Path], str]:
    """One provider pass: (paths, error token)."""
    if source == "steam":
        return fetch_official(gid, kinds, info, force), ""
    if source == "igdb":
        return fetch_igdb(gid, kinds, force, igdb_id)
    if source == "vndb":
        return fetch_vndb(gid, kinds, force, vndb_id)
    return fetch_sgdb(gid, api_key, kinds, force)


def fetch_missing(appid: str, api_key: str) -> Path | None:
    """Download the portrait grid of a game without local art.

    Kept for the cover-only callers: the per-provider entry point is
    `fetch_best`.
    """
    cached = cached_path(str(appid), "cover")
    if cached is not None:
        return cached
    art = cast("dict[str, Path]", fetch_best(str(appid), "sgdb", api_key, ("cover",))["art"])
    return art.get("cover")


def _entry_shape(entry: Mapping[str, object]) -> str:
    """square / portrait / landscape for a SteamGridDB asset entry."""
    try:
        width = int(cast("int | float | str", entry.get("width") or 0))
        height = int(cast("int | float | str", entry.get("height") or 0))
    except (TypeError, ValueError):
        return ""
    if not width or not height:
        return ""
    if abs(width - height) <= max(width, height) * _SQUARE_TOLERANCE:
        return "square"
    return "portrait" if height > width else "landscape"
