# pyright: strict
"""Artwork cache keys, manifests and manual storage.

Split from artwork.py; that module re-exports the public surface.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Iterable

import json
import logging
from pathlib import Path

from . import cache_budget, xdg
from . import config as cfgmod
from . import steam as steammod
from .artwork_net import (
    _CACHE_SUFFIXES,
    _MANUAL_SUFFIXES,
    IMAGE_MAX_PIXELS,
    IMAGE_MAX_SIDE,
    IMAGE_SOFT_SIDE,
    URL_IMAGE_LIMIT,
    _get,
    _stored_suffix,
    ico_png_frame,
    image_suffix,
)

log = logging.getLogger("tkarcade.artwork")

__all__ = [
    "ART_KINDS",
    "CLEARED_KEY",
    "CLEARED_KINDS_KEY",
    "EVICTED_KEY",
    "EXE_ICON_KEY",
    "EXE_ICON_VERSION",
    "FETCH_KINDS",
    "ICON_CHAIN",
    "ICON_CHAIN_KEY",
    "ICON_MAX_SIDE",
    "IGDB_KEY",
    "IGDB_KINDS",
    "MANUAL_KINDS",
    "PROVIDERS",
    "SGDB_KEY",
    "VNDB_KEY",
    "VNDB_KINDS",
    "_KIND_SHAPE",
    "_SQUARE_TOLERANCE",
    "_art_key",
    "_cache_key",
    "_drop_other_suffixes",
    "_drop_stale_sgdb_icon",
    "_manual_dest",
    "_mark_cleared",
    "_mark_icon_chain",
    "_safe_downloads",
    "_store",
    "_store_manifest",
    "_write_manifest",
    "cache_files",
    "cache_keys",
    "cache_variants",
    "cached_path",
    "clear_cache",
    "clear_fetched",
    "clear_kind",
    "clear_manual",
    "exe_icon_path",
    "fetch_image",
    "grid_path",
    "image_size_token",
    "is_cleared",
    "is_kind_cleared",
    "is_kind_evicted",
    "live_cache_keys",
    "manifest_path",
    "manual_dir",
    "manual_path",
    "mark_evicted_key",
    "provider_for",
    "read_manifest",
    "replace_image",
    "store_igdb_id",
    "store_manual_bytes",
    "store_sgdb_id",
    "store_vndb_id",
    "stored_igdb_id",
    "stored_sgdb_id",
    "stored_vndb_id",
    "unmark_cleared",
]


ART_KINDS = ("icon", "cover", "banner", "background")

#: Kinds the providers download. `background` has no asset of its own:
#: both providers only serve the hero the banner already takes, so its
#: resolution falls back to the banner instead of a second download.
FETCH_KINDS = ("icon", "cover", "banner")

#: Manual artwork slots per game (user-picked files, copied in).
MANUAL_KINDS = ART_KINDS

#: Where a game's art comes from, in the order the fetch tries it.
PROVIDERS = ("steam", "sgdb", "igdb", "vndb")

#: Kinds IGDB can fill: it has no square icon, so `icon` stays with the
#: other providers.
IGDB_KINDS = ("cover", "banner")

#: Kinds VNDB can fill: the visual novel cover and a screenshot as the
#: wide art. It has no square icon either.
VNDB_KINDS = ("cover", "banner")

#: Shape of the SteamGridDB entry each kind wants.
_KIND_SHAPE = {"icon": "square", "cover": "portrait", "banner": "landscape"}

#: Most candidates the chooser offers per kind: the list is already sorted
#: best first, so the automatic pick never falls outside the cap.
SGDB_KEY = "sgdb"

#: Sidecar key: the IGDB game id resolved by a title search or a pick.
#: Kept across Clear; a stored ``[metadata] igdb_id`` still wins.
IGDB_KEY = "igdb"

#: Sidecar key: the VNDB visual novel id resolved by a title search or a
#: pick. Kept across Clear; a stored ``[metadata] vndb_id`` still wins.
VNDB_KEY = "vndb"

#: Version of the icon precedence. A numeric AppID's cached icon whose
#: provider is "sgdb" and lacks this marker came from the old
#: SteamGridDB-first chain; it is dropped once so the Steam client icon can
#: replace it. Manual slots and the other kinds are never touched.
ICON_CHAIN_KEY = "icon_chain"
ICON_CHAIN = 2

#: An entry within 15% of square counts as square (512x512, but also the
#: odd 500x500 submission).
_SQUARE_TOLERANCE = 0.15

#: Suffixes a cached file may carry; the first present one wins.
CLEARED_KEY = "cleared"

#: Sidecar key: kinds the user cleared one tile at a time. A cleared kind
#: shows nothing — Steam's own art, the exe icon and the cover/banner
#: fallbacks included — until Fetch Artwork is pressed.
CLEARED_KINDS_KEY = "cleared_kinds"

#: Sidecar key: kinds the cache budget evicted. The background fetch
#: skips them like cleared ones, so an eviction is not undone on the
#: next window open; fallbacks still resolve, and Fetch Artwork (force)
#: brings the art back.
EVICTED_KEY = "evicted"

#: Sidecar key: the local executable an icon was extracted from, with its
#: stat, so a changed executable is re-extracted and an unchanged one is not.
EXE_ICON_KEY = "exe_icon"

#: Version of the extracted icon. 2 stores the best frame (a PNG frame
#: extracted, a BMP-only icon reordered largest first); an entry from an
#: older version is re-extracted once.
EXE_ICON_VERSION = 2

#: Largest side a stored `icon` keeps; a bigger source is downscaled.
#: 1024 covers the dialog tooltip (~378 logical px at 2x) and the card
#: fallback (~648), and keeps a square icon cheap.
ICON_MAX_SIDE = 1024


#: Largest image a pasted URL may deliver; anything bigger is refused
#: before it reaches the disk.
def image_size_token(width: int, height: int) -> str:
    """Pixel-size token: "huge" (refuse), "large" (warn) or ""."""
    if width <= 0 or height <= 0:
        return ""
    if width > IMAGE_MAX_SIDE or height > IMAGE_MAX_SIDE or width * height > IMAGE_MAX_PIXELS:
        return "huge"
    if max(width, height) > IMAGE_SOFT_SIDE:
        return "large"
    return ""


# --------------------------------------------------------------------
# Cache paths
def _art_key(appid: str) -> str:
    """Steam art is keyed by AppID; local art by the game ID."""
    return steammod.steam_appid(appid) or str(appid)


def _cache_key(appid: str) -> str:
    """Cache name: `steam-<appid>` for Steam, the local ID otherwise."""
    numeric = steammod.steam_appid(appid)
    return f"steam-{numeric}" if numeric else str(appid)


def live_cache_keys() -> set[str]:
    """Cache keys of the games that still exist in the library.

    A kind-suffixed file whose whole stem is a live key belongs to that
    game's cover, not to the game whose ID prefixes it.
    """
    try:
        return {xdg.safe_stem(_cache_key(appid)) for appid in cfgmod.list_appids()}
    except Exception:
        return set()


def grid_path(appid: str, kind: str = "cover") -> Path:
    """Canonical cache path for one kind (always the .png name).

    `cover` keeps the flat `grids/<appid>.png` name it has always had, so
    existing caches and the rename migration still apply to it.
    """
    base = xdg.app_cache_dir() / "grids"
    key = xdg.safe_stem(_cache_key(appid))
    if kind not in ("icon", "banner", "background"):
        return base / f"{key}.png"
    return base / f"{key}-{kind}.png"


def cache_variants(appid: str, kind: str = "cover") -> list[Path]:
    """Every stored suffix of one kind, canonical `.png` first."""
    canonical = grid_path(appid, kind)
    base = canonical.name[: -len(canonical.suffix)]
    return [canonical.with_name(base + ext) for ext in _CACHE_SUFFIXES]


def exe_icon_path(appid: str, suffix: str = ".ico") -> Path:
    """Cache path of the icon extracted from a local game's executable.

    Deliberately not `<key>-icon.*`: that name belongs to downloaded
    client icons, and Clear must not delete a file the game ships. The
    suffix is `.png` when the executable's icon had a PNG frame and
    `.ico` otherwise.
    """
    base = xdg.app_cache_dir() / "grids"
    return base / f"{xdg.safe_stem(_cache_key(appid))}-exe{suffix}"


def cached_path(appid: str, kind: str) -> Path | None:
    """The cached file for one kind, whatever its real suffix is."""
    path = grid_path(appid, kind)
    stem = path.stem  # removes only ".png": an AppID may contain dots
    for suffix in _CACHE_SUFFIXES:
        cand = path.with_name(stem + suffix)
        try:
            if cand.is_file():
                return cand
        except Exception:
            continue
    return None


def manifest_path(appid: str) -> Path:
    """Sidecar recording which provider produced each cached kind."""
    return xdg.app_cache_dir() / "grids" / f"{xdg.safe_stem(_cache_key(appid))}.json"


def read_manifest(appid: str) -> dict[str, object]:
    """{kind: {"provider": ...}} for one game (may be empty).

    One file per kind cannot say where it came from; the sidecar does,
    and the status row needs it to name the provider honestly.
    """
    try:
        data = json.loads(manifest_path(appid).read_text(encoding="utf-8"))
    except Exception:
        return {}
    return cast("dict[str, object]", data) if isinstance(data, dict) else {}


def _store_manifest(appid: str, data: dict[str, object]) -> None:
    """Persist the sidecar atomically: a crash or a second writer must not
    truncate it, since an empty read loses every provider and cached id."""
    path = manifest_path(appid)
    if not data:
        path.unlink(missing_ok=True)
        return
    cfgmod.write_atomic(path, json.dumps(data, indent=2, sort_keys=True))


def _write_manifest(appid: str, kind: str, provider: str) -> None:
    data = read_manifest(appid)
    data[kind] = {"provider": provider}
    data.pop(CLEARED_KEY, None)
    for list_key in (CLEARED_KINDS_KEY, EVICTED_KEY):
        marked = data.get(list_key)
        if isinstance(marked, list):
            left = [item for item in cast("list[object]", marked) if item != kind]
            if left:
                data[list_key] = left
            else:
                data.pop(list_key, None)
    try:
        _store_manifest(appid, data)
    except Exception as e:
        log.debug("artwork manifest write failed: %s", e)


def _mark_cleared(appid: str) -> None:
    """Record that the user removed this AppID's art on purpose.

    The background fetch fills every hole on each window open, so without
    the mark a "Clear" would be undone by the next launch and the button
    would be cosmetic. The mark also hides every fallback (Steam's own
    art, the exe icon, the cover/banner siblings), so the tiles go empty.
    `fetch_best(force=True)` (the Fetch Artwork button) is the way back. A
    name lookup's SGDB or IGDB entry survives the Clear, so the next Fetch
    restores the same game's art.
    """
    data = read_manifest(appid)
    kept = {key: value for key, value in data.items() if key in (SGDB_KEY, IGDB_KEY, VNDB_KEY)}
    kept[CLEARED_KEY] = True
    try:
        _store_manifest(appid, kept)
    except Exception as e:
        log.warning("artwork: could not mark %s cleared: %s", appid, e)


def is_cleared(appid: str) -> bool:
    """True when the user cleared this AppID's downloaded art on purpose."""
    return bool(read_manifest(appid).get(CLEARED_KEY))


def is_kind_cleared(appid: str, kind: str) -> bool:
    """True when one kind is cleared, by its own mark or the whole AppID's."""
    data = read_manifest(appid)
    if data.get(CLEARED_KEY):
        return True
    marked = data.get(CLEARED_KINDS_KEY)
    return isinstance(marked, list) and kind in marked


def is_kind_evicted(appid: str, kind: str) -> bool:
    """True when the cache budget evicted this kind (background fetch skips it)."""
    marked = read_manifest(appid).get(EVICTED_KEY)
    return isinstance(marked, list) and kind in marked


def mark_evicted_key(key: str, kinds: Iterable[str]) -> None:
    """Mark the kinds the budget evicted for the grid owner `key`.

    `key` is the grids/ file stem (the manifest's own stem), so no
    AppID lookup is needed.
    """
    wanted = [kind for kind in kinds if kind in ART_KINDS]
    if not wanted:
        return
    data = read_manifest(key)
    existing = data.get(EVICTED_KEY)
    current = (
        [str(item) for item in cast("list[object]", existing)] if isinstance(existing, list) else []
    )
    merged = current + [kind for kind in wanted if kind not in current]
    if merged == existing:
        return
    data[EVICTED_KEY] = merged
    try:
        _store_manifest(key, data)
    except Exception as e:
        log.debug("artwork evicted mark write failed: %s", e)


def unmark_cleared(appid: str, kinds: Iterable[str] = ()) -> None:
    """Drop the cleared and evicted marks: an explicit fetch asked for the art."""
    data = read_manifest(appid)
    changed = bool(data.pop(CLEARED_KEY, None))
    for list_key in (CLEARED_KINDS_KEY, EVICTED_KEY):
        marked = data.get(list_key)
        if not isinstance(marked, list):
            continue
        left = (
            [item for item in cast("list[object]", marked) if str(item) not in kinds]
            if kinds
            else []
        )
        if left != marked:
            changed = True
        if left:
            data[list_key] = left
        else:
            data.pop(list_key, None)
    if not changed:
        return
    try:
        _store_manifest(appid, data)
    except Exception as e:
        log.debug("artwork manifest update failed: %s", e)


def clear_fetched(appid: str) -> int:
    """Delete the downloaded art of one AppID, kinds and sidecar. Count files.

    The cache belongs to the AppID, not the game: a local game borrowing a
    Steam AppID's art shares it with every other game pointing there.
    Manual slots live in their own directory and are never touched, but
    the mark hides them: the game shows no art until Fetch Artwork.
    """
    gid = _art_key(appid)
    removed = 0
    for kind in ART_KINDS:
        path = grid_path(gid, kind)
        stem = path.stem  # removes only ".png": an AppID may contain dots
        for suffix in _CACHE_SUFFIXES:
            cand = path.with_name(stem + suffix)
            try:
                if cand.is_file():
                    cand.unlink()
                    removed += 1
            except OSError as e:
                log.warning("artwork: could not remove %s: %s", cand, e)
    _mark_cleared(gid)
    return removed


def clear_kind(appid: str, kind: str) -> bool:
    """Delete one kind's downloaded file and keep every fallback away.

    Only that kind goes: clearing `background` leaves the banner file and
    clearing `icon` leaves the cover, but the mark hides both so the tile
    stays empty until Fetch Artwork. True when a file was deleted.
    """
    if kind not in ART_KINDS:
        return False
    gid = _art_key(appid)
    removed = False
    path = grid_path(gid, kind)
    stem = path.stem  # removes only ".png": an AppID may contain dots
    for suffix in _CACHE_SUFFIXES:
        cand = path.with_name(stem + suffix)
        try:
            if cand.is_file():
                cand.unlink()
                removed = True
        except OSError as e:
            log.warning("artwork: could not remove %s: %s", cand, e)
    data = read_manifest(gid)
    data.pop(kind, None)
    marked_obj = data.get(CLEARED_KINDS_KEY)
    marked: list[object] = cast("list[object]", marked_obj) if isinstance(marked_obj, list) else []
    marked = [item for item in marked if item != kind]
    marked.append(kind)
    data[CLEARED_KINDS_KEY] = marked
    try:
        _store_manifest(gid, data)
    except Exception as e:
        log.warning("artwork: could not mark %s/%s cleared: %s", gid, kind, e)
    return removed


def provider_for(appid: str, kind: str) -> str:
    """Recorded provider of one kind ("steam", "sgdb", "igdb", "vndb") or ""."""
    entry = read_manifest(appid).get(kind)
    if isinstance(entry, dict):
        value = str(cast("dict[str, object]", entry).get("provider", "")).strip()
        if value in PROVIDERS:
            return value
    return ""


def stored_sgdb_id(appid: str) -> str:
    """SteamGridDB game id a name lookup resolved for this game ("" one)."""
    entry = read_manifest(appid).get(SGDB_KEY)
    if isinstance(entry, dict):
        return str(cast("dict[str, object]", entry).get("game_id", "")).strip()
    return ""


def store_sgdb_id(appid: str, game_id: str, name: str) -> None:
    """Remember the resolved SteamGridDB entry for the next fetch."""
    data = read_manifest(appid)
    data[SGDB_KEY] = {"game_id": str(game_id), "name": str(name)}
    data.pop(CLEARED_KEY, None)
    try:
        _store_manifest(appid, data)
    except Exception as e:
        log.debug("artwork sgdb id write failed: %s", e)


def stored_igdb_id(appid: str) -> str:
    """IGDB game id a title search or a pick resolved for this game ("" one)."""
    entry = read_manifest(appid).get(IGDB_KEY)
    if isinstance(entry, dict):
        return str(cast("dict[str, object]", entry).get("game_id", "")).strip()
    return ""


def store_igdb_id(appid: str, game_id: str, name: str = "") -> None:
    """Remember the resolved IGDB entry for the next fetch."""
    data = read_manifest(appid)
    data[IGDB_KEY] = {"game_id": str(game_id), "name": str(name)}
    try:
        _store_manifest(appid, data)
    except Exception as e:
        log.debug("artwork igdb id write failed: %s", e)


def stored_vndb_id(appid: str) -> str:
    """VNDB id a title search or a pick resolved for this game ("" one)."""
    entry = read_manifest(appid).get(VNDB_KEY)
    if isinstance(entry, dict):
        return str(cast("dict[str, object]", entry).get("game_id", "")).strip()
    return ""


def store_vndb_id(appid: str, vn_id: str, name: str = "") -> None:
    """Remember the resolved VNDB visual novel for the next fetch."""
    data = read_manifest(appid)
    data[VNDB_KEY] = {"game_id": str(vn_id), "name": str(name)}
    try:
        _store_manifest(appid, data)
    except Exception as e:
        log.debug("artwork vndb id write failed: %s", e)


def _safe_downloads() -> bool:
    """True when the preference asks providers to hide explicit art."""
    try:
        return bool(cfgmod.load_preferences().hide_explicit_artwork)
    except Exception:
        return False


def _mark_icon_chain(appid: str) -> None:
    """Record that this cache's icon came from the current chain."""
    data = read_manifest(appid)
    data[ICON_CHAIN_KEY] = ICON_CHAIN
    try:
        _store_manifest(appid, data)
    except Exception as e:
        log.debug("artwork icon chain write failed: %s", e)


def _drop_stale_sgdb_icon(appid: str) -> None:
    """Drop an icon left by the old SteamGridDB-first chain, once.

    A numeric AppID's real icon is Steam's; the marker tells a post-fix
    download from an old one, and the next fetch replaces it. Manual slots,
    covers and banners are untouched.
    """
    gid = str(appid)
    if not gid.isdigit():
        return
    data = read_manifest(gid)
    entry_obj = data.get("icon")
    if not isinstance(entry_obj, dict):
        return
    entry = cast("dict[str, object]", entry_obj)
    if entry.get("provider") != "sgdb":
        return
    if data.get(ICON_CHAIN_KEY) == ICON_CHAIN:
        return
    path = grid_path(gid, "icon")
    for suffix in _CACHE_SUFFIXES:
        try:
            path.with_suffix(suffix).unlink()
        except OSError:
            pass
    data.pop("icon", None)
    try:
        _store_manifest(gid, data)
    except Exception as e:
        log.debug("artwork: stale icon cleanup failed: %s", e)


# --------------------------------------------------------------------
# Manual slots
def manual_dir(appid: str) -> Path:
    return xdg.app_cache_dir() / "artwork" / xdg.safe_stem(_cache_key(appid))


def manual_path(appid: str, kind: str) -> Path | None:
    """Stored manual file for a slot, or None (unknown kind or missing)."""
    if kind not in MANUAL_KINDS:
        return None
    for suffix in _MANUAL_SUFFIXES:
        cand = manual_dir(appid) / f"{kind}{suffix}"
        try:
            if cand.is_file():
                return cand
        except Exception:
            continue
    return None


def _manual_dest(appid: str, kind: str, suffix: str) -> Path:
    """Destination for one manual slot; its siblings drop after the write."""
    dest_dir = manual_dir(appid)
    dest_dir.mkdir(parents=True, exist_ok=True)
    return dest_dir / f"{kind}{suffix}"


def _drop_other_suffixes(dest: Path) -> None:
    """Remove the other stored formats of one manual slot."""
    for other in _MANUAL_SUFFIXES:
        old = dest.with_suffix(other)
        if old != dest:
            try:
                old.unlink()
            except OSError:
                pass


def store_manual_bytes(appid: str, kind: str, data: bytes) -> Path | None:
    """Store an image already in memory into the manual slot."""
    if kind not in MANUAL_KINDS:
        return None
    suffix = image_suffix(data)
    if not suffix:
        return None
    try:
        dest = _manual_dest(appid, kind, suffix)
        xdg.write_atomic_bytes(dest, data)
        _drop_other_suffixes(dest)
        return dest
    except Exception as e:
        log.debug("store_manual_bytes failed: %s", e)
        return None


def fetch_image(url: str, limit: int = URL_IMAGE_LIMIT) -> tuple[bytes | None, str]:
    """Download one pasted URL: (body, error token).

    The payload is not sniffed here: the GUI decodes it through Qt, which
    accepts every format the installed plugins read.
    """
    return _get(url, limit=limit)


def clear_manual(appid: str, kind: str) -> bool:
    """Remove a manual slot. True when something was deleted."""
    try:
        found = manual_path(appid, kind)
    except Exception:
        return False
    if found is None:
        return False
    try:
        found.unlink()
        return True
    except OSError:
        return False


def cache_files(appid: str) -> list[Path]:
    """Every cached artifact for one game: grids, sidecar, exe icon, manual art."""
    base = xdg.app_cache_dir() / "grids"
    key = xdg.safe_stem(_cache_key(appid))
    live = live_cache_keys()
    candidates = [base / f"{key}{ext}" for ext in _CACHE_SUFFIXES]
    candidates += [
        base / f"{key}-{kind}{ext}"
        for kind in ("icon", "banner", "background")
        for ext in _CACHE_SUFFIXES
        if f"{key}-{kind}" not in live
    ]
    candidates.append(base / f"{key}.json")
    candidates += [
        base / f"{key}-exe{ext}"
        for ext in (".avif", ".webp", ".png", ".ico")
        if f"{key}-exe" not in live
    ]
    out: list[Path] = []
    for cand in candidates:
        try:
            if cand.is_file():
                out.append(cand)
        except OSError:
            continue
    try:
        out.extend(p for p in manual_dir(appid).iterdir() if p.is_file())
    except OSError:
        pass
    return out


def clear_cache(appid: str) -> bool:
    """Delete every cached artifact for one game. True when something went."""
    removed = False
    for path in cache_files(appid):
        try:
            path.unlink()
            removed = True
        except OSError as e:
            log.debug("artwork: cannot remove %s: %s", path, e)
    try:
        manual_dir(appid).rmdir()
    except OSError:
        pass
    return removed


def cache_keys() -> set[str]:
    """Game IDs that still have artwork in the cache (grids or manual slots)."""
    keys: set[str] = set()
    try:
        names = [p.name for p in (xdg.app_cache_dir() / "grids").iterdir() if p.is_file()]
    except OSError:
        names = []
    live = live_cache_keys()
    for name in names:
        for ext in (".json", *_CACHE_SUFFIXES):
            if not name.endswith(ext):
                continue
            stem = name[: -len(ext)]
            if stem not in live:
                for suffix in ("-icon", "-banner", "-background", "-exe"):
                    if stem.endswith(suffix):
                        stem = stem[: -len(suffix)]
                        break
            keys.add(stem)
            break
    try:
        keys.update(p.name for p in (xdg.app_cache_dir() / "artwork").iterdir() if p.is_dir())
    except OSError:
        pass
    return keys


# --------------------------------------------------------------------
# Resolution (local only, never the network)
def _store(appid: str, kind: str, url: str) -> Path | None:
    """Download one URL into the kind's cache slot, keeping its suffix."""
    body, _error = _get(url, limit=URL_IMAGE_LIMIT)
    if not body:
        return None
    if body[:4] == b"\x00\x00\x01\x00":
        frame = ico_png_frame(body)
        if frame is None:
            return None
        body = frame
    if not image_suffix(body):
        # A challenge or error page can answer 200: keeping it would mark
        # the kind filled and the cache would never ask the provider again.
        log.warning("artwork: %s did not return an image", url)
        return None
    suffix = _stored_suffix(url, body)
    dest = grid_path(appid, kind).with_suffix(suffix)
    try:
        current = dest.stat().st_size if dest.is_file() else 0
    except OSError:
        current = 0
    if not cache_budget.ensure_room(max(0, len(body) - current)):
        log.warning("artwork: cache budget full; not storing %s", url)
        return None
    return replace_image(grid_path(appid, kind), body, suffix)


def replace_image(path: Path, body: bytes, suffix: str) -> Path | None:
    """Write an image in one stored file, dropping its other suffixes.

    Used by the cache rewrite and by the GUI's re-encoding pass. The new
    file lands before the other suffixes go, so the cache never points at
    a file that was not written.
    """
    dest = Path(path).with_suffix(suffix)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        xdg.write_atomic_bytes(dest, body)
    except Exception as e:
        log.warning("artwork: could not write %s: %s", dest, e)
        return None
    stem = dest.with_suffix("")
    for other in _CACHE_SUFFIXES:
        if other != suffix:
            try:
                stem.with_suffix(other).unlink()
            except OSError:
                pass
    return dest
