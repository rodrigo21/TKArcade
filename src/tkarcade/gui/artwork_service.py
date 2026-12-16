# pyright: strict
# pyright: reportPrivateUsage=false
"""Artwork fetch/store/gallery actions for the GUI.

Split from model.py: the GameListModel slots delegate here with the
model as host (signals and busy flags stay on the model).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from .model import GameListModel

import functools
import logging
import os
import threading
from pathlib import Path
from urllib.parse import unquote, urlparse

from .. import artwork as artmod
from .. import config as cfgmod
from .. import exeicon as exeiconmod
from .. import releasedate as rdmod
from .. import steam as steammod
from .. import xdg
from . import artwork_io as artio
from . import metadata_service

log = logging.getLogger("tkarcade.kirigami")

#: An official Steam client icon below this side is worse than the icon
#: a local executable ships or a community one; a fetch tries SteamGridDB.
WEAK_ICON_SIDE = 128


def fetch_on_save(host: GameListModel, appid: str, needed: bool) -> None:
    """Fill missing art after every save; new games also get metadata.

    The pass is cache-aware, so a game with all its art costs no
    request; a new game or a changed Steam store link also gets the
    store metadata (only a Steam id has one).
    """
    # A Steam game also gets its store metadata for a new game or a
    # changed link: the source is official and there is nothing to lose.
    fetch_async(host, [appid], enrich=needed)


def _set_manual_path(cfg: cfgmod.GameConfig, kind: str, value: str) -> bool:
    setattr(cfg.artwork, kind, value)
    return True


def _clear_manual_path(cfg: cfgmod.GameConfig, kind: str) -> bool:
    if kind not in artmod.MANUAL_KINDS:
        return False
    setattr(cfg.artwork, kind, "")
    return True


def store_artwork(host: GameListModel, appid: str, kind: str, src: str) -> str:
    """Store an image file (or the icon of a `.exe`) as a manual slot.

    A missing game or file answers here; the read, decode and encode
    run in a worker and report the outcome through `artworkStored`
    (same tokens as a pasted URL).
    """
    if not appid:
        return "Save the Game First."
    if kind not in artmod.MANUAL_KINDS:
        return "Could Not Save the Artwork."
    try:
        path = Path(str(src or "").strip()).expanduser()
        if not path.is_file():
            return "Could Not Read That File."
    except (OSError, ValueError):
        return "Could Not Read That File."
    threading.Thread(
        target=store_artwork_worker,
        args=(host, str(appid), kind, path),
        daemon=True,
    ).start()
    return ""


def _file_too_large(path: Path) -> bool:
    try:
        return path.stat().st_size > artmod.URL_IMAGE_LIMIT
    except OSError:
        return False


def store_artwork_worker(host: GameListModel, appid: str, kind: str, path: Path) -> None:
    """Read, convert and store one picked artwork file (worker only)."""
    token = ""
    try:
        if path.suffix.lower() == ".exe":
            data = exeiconmod.icon_bytes(path)
            if data is None:
                token = "no-icon"
        elif _file_too_large(path):
            data = None
            token = "too-large"
        else:
            data = path.read_bytes()
        if not token and data is not None:
            body, _suffix, token = artio.convert_to(data, kind)
            if body is None:
                token = token or "not-image"
            else:
                dest = artmod.store_manual_bytes(appid, kind, body)
                if dest is None:
                    token = "save"
                else:
                    cfgmod.update(
                        appid,
                        functools.partial(_set_manual_path, kind=kind, value=os.fspath(dest)),
                    )
                    artmod.unmark_cleared(appid, (kind,))
    except Exception as e:
        log.warning("storeArtwork(%s) failed: %s", appid, e)
        token = token or "file"
    host.backgroundDone.emit()
    host.artworkStored.emit(str(appid), kind, token)


def store_artwork_url(host: GameListModel, appid: str, kind: str, url: str) -> str:
    """Download an image from a pasted URL into a manual slot.

    Validation is synchronous (the token comes back at once); the
    download and the re-encode run in a worker and report through
    `artworkStored`.
    """
    if not appid:
        return "no-game"
    if kind not in artmod.MANUAL_KINDS:
        return "no-kind"
    link = str(url or "").strip()
    if not link.startswith(("http://", "https://")):
        return "bad-url"
    threading.Thread(
        target=store_url_worker,
        args=(host, str(appid), kind, link),
        daemon=True,
    ).start()
    return ""


def store_url_worker(host: GameListModel, appid: str, kind: str, link: str) -> None:
    """Fetch, convert and store one pasted URL (worker only)."""
    token = ""
    try:
        data, error = artmod.fetch_image(link)
        if data is None:
            token = error or "network"
        else:
            body, _suffix, token = artio.convert_to(data, kind)
            if body is None:
                token = token or "not-image"
            else:
                dest = artmod.store_manual_bytes(appid, kind, body)
                if dest is None:
                    token = "save"
                else:
                    cfgmod.update(
                        appid,
                        functools.partial(_set_manual_path, kind=kind, value=os.fspath(dest)),
                    )
                    artmod.unmark_cleared(appid, (kind,))
    except Exception as e:
        log.warning("storeArtworkUrl(%s) failed: %s", appid, e)
        token = "network"
    host.backgroundDone.emit()
    host.artworkStored.emit(str(appid), kind, token)


def reencode_artwork(host: GameListModel) -> None:
    """Re-encode every stored artwork file, off-thread.

    One pass under the current format/quality. The summary arrives
    as `artworkReencoded`; a second click while the worker runs is
    ignored.
    """
    if host._reencode_busy:
        return
    host._reencode_busy = True
    threading.Thread(target=reencode_worker, args=(host,), daemon=True).start()


def reencode_worker(host: GameListModel) -> None:
    try:
        converted, skipped, failed, _mapping = artio.reencode_all()
        summary = (
            f"Re-encoded {converted} Image(s); "
            f"{skipped} Already in the Target Format, {failed} Failed."
        )
    except Exception as e:
        log.warning("reencodeArtwork failed: %s", e)
        summary = "Could Not Re-encode the Artwork."
    finally:
        host._reencode_busy = False
    host.backgroundDone.emit()
    host.artworkReencoded.emit(summary)


def reencode_downloads(host: GameListModel, art: Mapping[str, Path] | None) -> None:
    """Rewrite freshly downloaded kinds in the configured format."""
    for kind, path in dict(art or {}).items():
        try:
            artio.convert_file(Path(path), str(kind))
        except Exception as e:
            log.warning("artwork re-encode(%s) failed: %s", path, e)


def icon_stamp(target: str) -> int:
    """mtime of the cached icon (0 when absent): a download changed it."""
    path = artmod.cached_path(str(target), "icon")
    try:
        return path.stat().st_mtime_ns if path is not None else 0
    except OSError:
        return 0


def icon_is_weak(target: str) -> bool:
    """A cached official Steam icon too small to draw (32x32 client)."""
    path = artmod.cached_path(str(target), "icon")
    if path is None or artmod.provider_for(str(target), "icon") != "steam":
        return False
    try:
        from PySide6.QtGui import QImageReader

        size = QImageReader(str(path)).size()
    except Exception:
        return False
    if not size.isValid():
        return False
    return max(size.width(), size.height()) < WEAK_ICON_SIDE


def upgrade_weak_icon(host: GameListModel, target: str, api_key: str) -> None:
    """Try SteamGridDB over a tiny official client icon.

    `fetch_sgdb` writes only when it has an icon to write: a game
    with no community icon keeps the official one.
    """
    target = str(target or "").strip()
    if not api_key or not icon_is_weak(target):
        return
    try:
        art, _error = artmod.fetch_sgdb(target, api_key, kinds=("icon",), force=True)
    except Exception as e:
        log.warning("icon upgrade(%s) failed: %s", target, e)
        return
    if art:
        reencode_downloads(host, art)


def convert_exe_icons(host: GameListModel) -> None:
    """Rewrite cached executable icons in the configured format."""
    for appid in cfgmod.list_appids():
        if not str(appid).startswith("local-"):
            continue
        try:
            cfg = cfgmod.load(str(appid))
            exe = str(cfg.general.custom_executable or "").strip()
        except Exception:
            continue
        if not exe:
            continue
        try:
            path = artmod.exe_icon(str(appid), exe)
            if path is not None:
                artio.convert_exe_icon(str(appid), path)
        except Exception as e:
            log.warning("exe icon conversion(%s) failed: %s", appid, e)


def icon_upgrade_targets(host: GameListModel) -> set[str]:
    """Cache slots the one-time icon upgrade looks at."""
    targets: set[str] = set()
    for appid in cfgmod.list_appids():
        targets.add(str(appid))
        numeric = host._steam_target(str(appid))
        if numeric:
            targets.add(numeric)
        try:
            source = cfgmod.load(str(appid)).artwork.artwork_appid.strip()
        except Exception:
            source = ""
        if source:
            targets.add(source)
    return targets


def upgrade_weak_icons_once(host: GameListModel, api_key: str) -> None:
    """One pass over the cached official icons, once per cache.

    The marker lives in the cache; deleting it runs the pass again.
    """
    if not api_key:
        return
    marker = xdg.app_cache_dir() / "grids" / ".icon-upgrade-v1"
    try:
        if marker.exists():
            return
    except OSError:
        return
    seen: set[Path] = set()
    for target in icon_upgrade_targets(
        host,
    ):
        cache = artmod.grid_path(target, "icon")
        if cache in seen:
            continue
        seen.add(cache)
        upgrade_weak_icon(host, target, api_key)
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("1", encoding="utf-8")
    except OSError as e:
        log.debug("icon upgrade marker failed: %s", e)


def clear_artwork(host: GameListModel, appid: str, kind: str) -> bool:
    """Empty one slot: manual file, downloaded copy and config path.

    The kind stays hidden — Steam's own art and the exec icon too —
    until Fetch Artwork is pressed.
    """
    try:
        cfgmod.update(appid, functools.partial(_clear_manual_path, kind=kind))
    except Exception as e:
        log.warning("clearArtwork(%s) failed: %s", appid, e)
        return False
    artmod.clear_manual(appid, kind)
    artmod.clear_kind(appid, kind)
    host.refresh()
    return True


def artwork_path(host: GameListModel, appid: str, kind: str) -> str:
    """Stored config path for a manual artwork slot ('' when none)."""
    try:
        art = cfgmod.load(appid).artwork
        value = getattr(art, kind, "") if kind in artmod.MANUAL_KINDS else ""
        return str(value or "")
    except Exception as e:
        log.debug("artworkPath(%s) failed: %s", appid, e)
        return ""


def effective_artwork(host: GameListModel, appid: str, kind: str, source: str = "") -> str:
    """Path the views actually use for one kind ('' when none).

    Follows `artwork.resolve`: the game's manual slot, the Artwork
    Source AppID (draft or saved), then the game's cache and Steam,
    then the local executable's embedded icon.
    """
    try:
        path, _source = artmod.resolve(
            appid, kind, host._art_source(appid, source), host._local_exe(appid)
        )
        return str(path) if path else ""
    except Exception:
        return ""


def artwork_preview(host: GameListModel, appid: str, kind: str, source: str = "") -> str:
    """`file://` URL of the art the views use, versioned by its mtime.

    QML caches an image by URL, so a file Fetch or Clear replaced
    would keep showing the previous picture without the `?v=` stamp.
    Empty when the slot has nothing to show.
    """
    try:
        path, _source = artmod.resolve(
            appid, kind, host._art_source(appid, source), host._local_exe(appid)
        )
        if path is None:
            return ""
        return f"file://{path}?v={path.stat().st_mtime_ns}"
    except Exception:
        return ""


def artwork_origin(host: GameListModel, appid: str, kind: str, source: str = "") -> str:
    """Token naming where one kind's art comes from ("" when empty).

    `manual`, `steam`, `exe`, `cache:<provider>` (`cache:steam`,
    `cache:sgdb`) or plain `cache` when the sidecar does not say.
    """
    try:
        path, origin = artmod.resolve(
            appid, kind, host._art_source(appid, source), host._local_exe(appid)
        )
    except Exception:
        return ""
    if path is None:
        return ""
    return art_origin(host, appid, kind, origin, source)


def art_origin(host: GameListModel, appid: str, kind: str, origin: str, source: str) -> str:
    """Origin token for a resolved kind (see `artworkOrigin`)."""
    if origin in ("manual", "steam", "exe"):
        return origin
    gid = str(appid)
    provider = artmod.provider_for(gid, kind)
    if not provider and origin.startswith("appid-") and source:
        gid = host._art_source(appid, source)
        provider = artmod.provider_for(gid, kind)
    if not provider:
        # The icon falls back to the cached cover, whose provider is
        # recorded under its own kind; the background falls back to
        # the banner the same way.
        if kind == "icon":
            provider = artmod.provider_for(gid, "cover")
        elif kind == "background":
            provider = artmod.provider_for(gid, "banner")
    return f"cache:{provider}" if provider in artmod.PROVIDERS else "cache"


def artwork_provider(host: GameListModel, appid: str, source: str = "") -> str:
    """Provider of the downloaded art: "steam", "sgdb" or "".

    Read from the cache sidecar, preferring the Artwork Source AppID.
    """
    return art_provider(host._art_source(appid, source), str(appid))


def art_provider(source_appid: str, appid: str) -> str:
    """First provider recorded across the source AppID's kinds."""
    chain = [source_appid, str(appid)] if source_appid else [str(appid)]
    for gid in chain:
        for kind in ("cover", "icon", "banner"):
            value = artmod.provider_for(gid, kind)
            if value:
                return value
    return ""


def artwork_panel(host: GameListModel, appid: str, source: str = "") -> dict[str, str]:
    """Every art slot in one pass (the dialog asks on each edit).

    One config load and four `artwork.resolve()` calls replace the eight
    resolvers plus the status and the provider, each of which reloaded
    the config and re-statted the cache.
    """
    try:
        gcfg = cfgmod.load(str(appid))
    except Exception:
        gcfg = None
    source_appid = host._art_source(appid, source, gcfg)
    exe = host._local_exe(appid, gcfg)
    out: dict[str, str] = {}
    own = missing = 0
    for kind in artmod.ART_KINDS:
        try:
            path, origin = artmod.resolve(appid, kind, source_appid, exe)
        except Exception:
            path, origin = None, ""
        if path is None:
            missing += 1
            out[f"{kind}Preview"] = ""
            out[f"{kind}Origin"] = ""
            continue
        own += 1
        try:
            out[f"{kind}Preview"] = f"file://{path}?v={path.stat().st_mtime_ns}"
        except OSError:
            out[f"{kind}Preview"] = ""
        out[f"{kind}Origin"] = art_origin(host, appid, kind, origin, source)
    if artmod.is_cleared(source_appid or str(appid)):
        out["status"] = "cleared"
    elif own and not missing:
        out["status"] = "own"
    else:
        out["status"] = "partial" if own else "none"
    out["provider"] = art_provider(source_appid, str(appid))
    return out


def artwork_status(host: GameListModel, appid: str, source: str = "") -> str:
    """Where a game's three images come from: a token for the dialog.

    "own" (all three present), "partial" (some missing), "none", or
    "cleared" (the downloaded art was removed on purpose).
    """
    source_appid = host._art_source(appid, source)
    if artmod.is_cleared(source_appid or str(appid)):
        return "cleared"
    own = missing = 0
    exe = host._local_exe(appid)
    for kind in artmod.ART_KINDS:
        try:
            path = artmod.resolve(appid, kind, source_appid, exe)[0]
        except Exception:
            path = None
        if path is None:
            missing += 1
        else:
            own += 1
    if own and not missing:
        return "own"
    return "partial" if own else "none"


def clear_fetched_artwork(host: GameListModel, appid: str, source: str = "") -> str:
    """Delete the downloaded art this game points at ("no-game" if empty).

    With an Artwork Source AppID the cache belongs to that AppID, so
    every game pointing there loses it; the confirmation says so. The
    game shows no art — no Steam fallback, no exe icon — until Fetch
    Artwork is pressed.
    """
    if not appid:
        return "no-game"
    target = host._art_source(appid, source)
    if not target.isdigit():
        target = steammod.steam_appid(str(appid)) or str(appid)
    try:
        artmod.clear_fetched(target)
    except Exception as e:
        log.warning("clearFetchedArtwork(%s) failed: %s", appid, e)
        return "no-appid"
    host.refresh()
    return "done"


def art_target(host: GameListModel, appid: str, source: str = "") -> tuple[str, tuple[str, ...]]:
    """(fetch target, name queries) for a game, or ("", ()) when none.

    The typed Artwork Source AppID wins; otherwise a Steam game uses
    its own AppID and a local game its name. A typed value that is
    not numeric is a user error, not a name to search.
    """
    source_appid = host._art_source(appid, source)
    if source_appid and not source_appid.isdigit():
        return "", ()
    target = source_appid or steammod.steam_appid(str(appid)) or str(appid)
    names = () if target.isdigit() else tuple(host._name_queries(appid))
    if not target.isdigit() and not names:
        return "", ()
    return target, names


def owns_art_target(appid: str, source: str = "") -> bool:
    """True when the art target is the game itself, not a source AppID."""
    if str(source or "").strip():
        return False
    try:
        return not cfgmod.load(str(appid)).artwork.artwork_appid.strip()
    except Exception:
        return False


def store_art_identity(
    host: GameListModel, appid: str, result: Mapping[str, object], owns_target: bool
) -> None:
    """Write the resolved IGDB/VNDB id and tell the open dialog.

    A source AppID's identity belongs to that AppID, not this game.
    """
    if not owns_target:
        return
    for key, store, signal in (
        ("igdb_id", host._store_igdb_metadata, host.igdbResolved),
        ("vndb_id", host._store_vndb_metadata, host.vndbResolved),
    ):
        resolved = str(result.get(key) or "")
        if not resolved:
            continue
        ident = store(appid, resolved)
        if ident:
            signal.emit(str(appid), ident)


def fetch_artwork(
    host: GameListModel,
    appid: str,
    provider: str = "",
    source: str = "",
    igdb_id: str = "",
    vndb_id: str = "",
    game_id: str = "",
) -> str:
    """Collect this game's art candidates for the chooser. '' = ok.

    Target: the Artwork Source AppID typed in the dialog, then the
    game's own Steam AppID, then the SteamGridDB name lookup for a
    local game (IGDB or VNDB, when chosen, use the stored id or the
    dialog draft, which wins when set; ``game_id`` is the entry the
    game picker just resolved).
    `provider` is the dialog draft, so a just-changed combo applies
    before Save; empty falls back to the game's key and then to the
    global preference. Nothing is downloaded here: the outcome
    arrives as `artworkGallery(appid, data)`, `artworkChoices(appid,
    rows)` when a title search needs a game pick, or
    `artworkFetched(appid, status, provider)` on error. The dialog
    stays responsive.
    """
    if not appid:
        return "no-game"
    try:
        prefs = cfgmod.load_preferences()
        api_key = prefs.sgdb_api_key.strip()
        default = prefs.artwork_source
    except Exception:
        api_key, default = "", "steam"
    provider = provider if provider in artmod.PROVIDERS else ""
    provider = provider or host._game_provider(appid, default)
    target, names = art_target(host, appid, source)
    if not target:
        return "no-appid"

    threading.Thread(
        target=artwork_gallery_worker,
        args=(
            host,
            appid,
            target,
            provider,
            api_key,
            names,
            str(igdb_id or "").strip(),
            str(vndb_id or "").strip(),
            str(game_id or "").strip(),
        ),
        daemon=True,
    ).start()
    return ""


LOCAL_ART_NAMES: dict[str, tuple[str, ...]] = {
    "cover": ("cover",),
    "banner": ("banner", "header"),
    "background": ("background", "backdrop", "hero"),
    "icon": ("icon", "logo"),
}
_LOCAL_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".bmp", ".ico"}
_LOCAL_SCAN_LIMIT = 4000


def _local_dir_entries(directory: Path, depth: int) -> tuple[list[Path], list[tuple[Path, int]]]:
    try:
        entries = sorted(directory.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return [], []
    files: list[Path] = []
    dirs: list[tuple[Path, int]] = []
    for entry in entries:
        if entry.is_symlink():
            continue
        try:
            if entry.is_dir():
                if depth < 2:
                    dirs.append((entry, depth + 1))
            elif entry.is_file():
                files.append(entry)
        except OSError:
            continue
    return files, dirs


def _iter_local_files(base: Path, limit: int = _LOCAL_SCAN_LIMIT) -> Iterable[Path]:
    """Regular files under base (depth 2, no symlinks, capped)."""
    stack: list[tuple[Path, int]] = [(base, 0)]
    scanned = 0
    while stack and scanned < limit:
        directory, depth = stack.pop()
        files, dirs = _local_dir_entries(directory, depth)
        stack.extend(dirs)
        for entry in files:
            if scanned >= limit:
                return
            scanned += 1
            yield entry


def _local_kind_for(entry: Path, found: Mapping[str, Path]) -> str | None:
    suffix = entry.suffix.lower()
    if suffix not in _LOCAL_IMAGE_SUFFIXES:
        return None
    stem = entry.stem.casefold()
    for kind, names in LOCAL_ART_NAMES.items():
        if kind in found:
            continue
        if kind == "icon" and suffix == ".ico":
            return kind
        if suffix != ".ico" and stem in names:
            return kind
    return None


_SYSTEM_DIRS = {
    Path("/"),
    Path("/bin"),
    Path("/usr/bin"),
    Path("/usr/local/bin"),
    Path("/sbin"),
    Path("/usr/sbin"),
}


def _local_art_base(cfg: cfgmod.GameConfig) -> Path | None:
    """The game folder to scan, or None (no exe, missing or a system bin)."""
    exe = str(cfg.general.custom_executable or "").strip()
    if not exe:
        return None
    cwd_text = str(cfg.general.launch_cwd or "").strip()
    cwd = Path(os.path.expanduser(cwd_text)) if cwd_text else None
    base = cwd if cwd is not None and cwd.is_dir() else Path(os.path.expanduser(exe)).parent
    if not base.is_dir():
        return None
    try:
        if base.resolve() in _SYSTEM_DIRS:
            return None
    except OSError:
        return None
    return base


def local_folder_candidates(appid: str) -> dict[str, list[dict[str, object]]]:
    """Art files in the game folder and up to two subfolder levels.

    Conventional names only (cover.*, banner.*/header.*, background.*/
    backdrop.*/hero.*, icon.*/logo.* plus any single .ico for icon);
    case-insensitive, no symlinks, capped at 4000 entries. Rows use file
    URLs so the chooser previews them; the confirm copies them into the
    cache. Empty when the game has no local executable folder.
    """
    try:
        base = _local_art_base(cfgmod.load(appid))
    except Exception:
        return {}
    if base is None:
        return {}
    found: dict[str, Path] = {}
    for entry in _iter_local_files(base):
        kind = _local_kind_for(entry, found)
        if kind is not None:
            found[kind] = entry
        if len(found) == len(LOCAL_ART_NAMES):
            break
    out: dict[str, list[dict[str, object]]] = {}
    for kind, path in found.items():
        uri = path.as_uri()
        out[kind] = [
            {
                "url": uri,
                "thumb": uri,
                "auto": False,
                "label": str(path.relative_to(base)),
                "note": "Local Folder",
            }
        ]
    return out


def _store_local_pick(appid: str, kind: str, url: str) -> Path | None:
    """Copy a chosen local-folder image into the game's manual slot."""
    try:
        source = Path(unquote(urlparse(url).path))
        if _file_too_large(source):
            log.debug("local art %s/%s rejected: too-large", appid, kind)
            return None
        data = source.read_bytes()
    except (OSError, ValueError):
        return None
    body, _suffix, token = artio.convert_to(data, kind)
    if body is None:
        log.debug("local art %s/%s rejected: %s", appid, kind, token)
        return None
    dest = artmod.store_manual_bytes(appid, kind, body)
    if dest is None:
        return None
    try:
        cfgmod.update(
            appid,
            functools.partial(_set_manual_path, kind=kind, value=os.fspath(dest)),
        )
        artmod.unmark_cleared(appid, (kind,))
    except Exception as e:
        log.warning("local art config update(%s) failed: %s", appid, e)
    return dest


def artwork_gallery_worker(
    host: GameListModel,
    appid: str,
    target: str,
    provider: str,
    api_key: str,
    names: Iterable[str],
    draft_id: str,
    draft_vndb: str = "",
    game_id: str = "",
    local_rows: Mapping[str, list[dict[str, object]]] | None = None,
) -> None:
    """Collect one explicit Fetch Artwork request without downloading."""
    status = "network"
    try:
        result = artmod.art_gallery(
            target,
            provider,
            api_key,
            names=names,
            igdb_id=draft_id,
            vndb_id=draft_vndb,
            game_id=game_id,
        )
        choices = cast("list[dict[str, object]]", result.get("candidates") or [])
        if choices:
            # A title search needs a human pick before the images.
            host.artworkChoices.emit(appid, choices)
            host.artworkFetched.emit(appid, "choose", result.get("provider") or provider)
            return
        groups_obj = cast("Mapping[str, list[dict[str, object]]]", result.get("groups") or {})
        groups = {kind: list(rows) for kind, rows in groups_obj.items() if rows}
        local = local_rows if local_rows is not None else local_folder_candidates(appid)
        for kind, rows in local.items():
            target_rows = groups.setdefault(kind, [])
            target_rows.extend(rows)
        if groups:
            host.artworkGallery.emit(
                appid,
                {
                    "provider": result.get("provider") or provider,
                    "groups": groups,
                    "igdb_id": str(result.get("igdb_id") or ""),
                    "vndb_id": str(result.get("vndb_id") or ""),
                    "game_id": str(result.get("game_id") or ""),
                },
            )
            return
        status = result.get("error") or "no-art"
    except Exception as e:  # pragma: no cover - defensive
        log.warning("fetchArtwork(%s) failed: %s", appid, e)
    host.artworkFetched.emit(appid, status, provider)


def download_artwork_choices(
    host: GameListModel,
    appid: str,
    provider: str = "",
    source: str = "",
    igdb_id: str = "",
    vndb_id: str = "",
    game_id: str = "",
    picks: Iterable[object] | None = None,
) -> str:
    """Download the gallery's chosen images, then fill the missing kinds.

    `picks` is [{"kind", "url", "provider"}, ...] from the chooser;
    only those kinds are replaced. A pick with an empty URL is a kind
    the chooser offered and the user kept: the chain leaves it alone.
    Kinds the chosen source does not serve are filled by the normal
    chain when their slot is empty. The outcome arrives as
    `artworkFetched(appid, status, provider)` and the dialog stays
    responsive.
    """
    if not appid:
        return "no-game"
    selections = [
        cast("dict[str, object]", pick) for pick in (picks or []) if isinstance(pick, dict)
    ]
    if not selections:
        return "no-art"
    try:
        prefs = cfgmod.load_preferences()
        api_key = prefs.sgdb_api_key.strip()
        default = prefs.artwork_source
    except Exception:
        api_key, default = "", "steam"
    provider = provider if provider in artmod.PROVIDERS else ""
    provider = provider or host._game_provider(appid, default)
    target, names = art_target(host, appid, source)
    if not target:
        return "no-appid"
    owns_target = owns_art_target(appid, source)

    threading.Thread(
        target=artwork_download_worker,
        args=(
            host,
            appid,
            target,
            provider,
            api_key,
            names,
            str(igdb_id or "").strip(),
            str(vndb_id or "").strip(),
            str(game_id or "").strip(),
            owns_target,
            selections,
        ),
        daemon=True,
    ).start()
    return ""


def store_gallery_picks(
    target: str, picks: Iterable[Mapping[str, object]], provider: str, appid: str = ""
) -> tuple[dict[str, Path], set[str]]:
    """Store the chosen candidate URLs: (paths by kind, offered kinds).

    A pick with an empty URL is a kind the chooser offered and the
    user kept: it counts as offered, so the chain leaves it alone,
    and nothing is written. A URL already stored for another kind is
    copied instead of downloaded twice (the banner as background).
    """
    stored: dict[str, Path] = {}
    offered: set[str] = set()
    by_url: dict[str, Path] = {}
    for pick in picks:
        kind = str(pick.get("kind") or "")
        url = str(pick.get("url") or "")
        picked_from = str(pick.get("provider") or provider)
        if kind not in artmod.ART_KINDS:
            continue
        offered.add(kind)
        if not url:
            continue
        if url.startswith("file://"):
            path = _store_local_pick(appid or target, kind, url)
        elif url in by_url:
            path = artmod.store_kind_copy(target, kind, by_url[url], picked_from)
        else:
            path = artmod.store_choice(target, kind, url, picked_from)
            if path is not None:
                by_url[url] = path
        if path is not None:
            stored[kind] = path
    return stored, offered


def fill_gallery_kinds(
    host: GameListModel,
    appid: str,
    target: str,
    provider: str,
    api_key: str,
    names: Iterable[str],
    igdb_id: str,
    vndb_id: str,
    fill: list[str],
    owns_target: bool,
) -> tuple[dict[str, Path], str]:
    """Fill the kinds the source lacks: (paths, error token)."""
    result = artmod.fetch_best(
        target,
        provider,
        api_key,
        kinds=tuple(fill),
        force=True,
        names=names,
        igdb_id=igdb_id,
        vndb_id=vndb_id,
    )
    store_art_identity(host, appid, result, owns_target)
    return cast("dict[str, Path]", result.get("art") or {}), str(result.get("error") or "")


def artwork_download_worker(
    host: GameListModel,
    appid: str,
    target: str,
    provider: str,
    api_key: str,
    names: Iterable[str],
    igdb_id: str,
    vndb_id: str,
    game_id: str,
    owns_target: bool,
    picks: Iterable[Mapping[str, object]],
) -> None:
    """Download one gallery confirmation and report the outcome."""
    status = "network"
    provider_used = provider
    stored: dict[str, Path] = {}
    error = ""
    offered: set[str] = set()
    try:
        # Fetch is explicit: the game's own Clear mark and the target's
        # must both go, or the tiles stay hidden after the download.
        artmod.unmark_cleared(str(appid))
        artmod.unmark_cleared(target)
        stored, offered = store_gallery_picks(target, picks, provider, appid=str(appid))
        if game_id and not target.isdigit():
            # The sidecar id belongs to a name lookup, like the
            # automatic fetch stores it.
            artmod.store_sgdb_id(target, game_id, "")
        store_art_identity(host, appid, {"igdb_id": igdb_id, "vndb_id": vndb_id}, owns_target)
        fill = [
            kind
            for kind in artmod.FETCH_KINDS
            if kind not in offered and artmod.cached_path(target, kind) is None
        ]
        filled: dict[str, Path] = {}
        if fill:
            filled, error = fill_gallery_kinds(
                host,
                appid,
                target,
                provider,
                api_key,
                names,
                igdb_id,
                vndb_id,
                fill,
                owns_target,
            )
        reencode_downloads(host, {**stored, **filled})
        if "icon" not in offered:
            # The chain filled the icon: the weak-icon upgrade still
            # applies. A user-picked icon always wins over it.
            upgrade_weak_icon(host, target, api_key)
        if stored or filled:
            status = "ok"
        elif error:
            status = error
        else:
            status = "no-art"
    except Exception as e:  # pragma: no cover - defensive
        log.warning("downloadArtworkChoices(%s) failed: %s", appid, e)
    host.artworkFetched.emit(appid, status, provider_used)
    try:
        host.backgroundDone.emit()
    except Exception:
        pass


def fetch_missing(host: GameListModel) -> None:
    """Refresh stale ProtonDB tiers, release dates and missing artwork off-thread.

    Only explicit UI entry calls this (never refresh() itself), so
    headless tests stay offline. Emits backgroundDone -> refresh.
    """
    fetch_async(
        host,
    )


def fetch_async(
    host: GameListModel, appids: Iterable[str] | None = None, enrich: bool = False
) -> None:
    """Start the stale-data fetch off-thread: every game, or a subset.

    ``enrich`` also writes the store metadata of a Steam id; only the
    save path asks for it, never the startup pass.
    """
    if os.environ.get("TKARCADE_NO_BG_FETCH"):
        return
    threading.Thread(target=fetch_worker, args=(host, appids, enrich), daemon=True).start()


def fetch_worker(
    host: GameListModel, appids: Iterable[str] | None = None, enrich: bool = False
) -> None:
    try:
        prefs = cfgmod.load_preferences()
        api_key = prefs.sgdb_api_key.strip()
        default = prefs.artwork_source
    except Exception:
        api_key, default = "", "steam"
    for appid in list(appids) if appids is not None else cfgmod.list_appids():
        fetch_game(host, str(appid), api_key, default, enrich)
    upgrade_weak_icons_once(host, api_key)
    convert_exe_icons(
        host,
    )
    try:
        host.backgroundDone.emit()
    except Exception:
        pass


def fetch_game(host: GameListModel, appid: str, api_key: str, default: str, enrich: bool) -> None:
    """Refresh one game's stale tier, release date and art (worker only)."""
    if not steammod.is_steam_id(appid):
        target = host._steam_target(appid)
        if target:
            host._refresh_protondb(appid, target)
    provider = host._game_provider(appid, default)
    source = host._art_source(appid)
    target = source if source.isdigit() else steammod.steam_appid(appid)
    before = icon_stamp(target) if target else 0
    if source.isdigit():
        # The Artwork Source AppID is a plain Steam appid, never a
        # configured one: download it on its own.
        fetch_steam_art(host, source, api_key, provider)
    elif steammod.is_steam_id(appid):
        fetch_one(host, appid, api_key, provider, steammod.steam_appid(appid))
    else:
        # A local game without an AppID: its art comes from the name.
        names = host._name_queries(appid)
        if names:
            fetch_local(host, appid, names, api_key, provider)
    # Only a pass that downloaded the icon is worth the upgrade call:
    # the one-time pass already covered the icons cached before it.
    if target and icon_stamp(target) != before:
        upgrade_weak_icon(host, str(target), api_key)
    if enrich and steammod.is_steam_id(appid):
        metadata_service.enrich_steam(host, appid)


def fetch_one(host: GameListModel, appid: str, api_key: str, provider: str, target: str) -> None:
    """Refresh ProtonDB, the release date (and art) for one Steam appid."""
    host._refresh_protondb(appid, target)
    try:
        if not cfgmod.load(appid).metadata.date.strip():
            _date, fresh = rdmod.cached(appid)
            if not fresh:
                rdmod.refresh(appid)
    except Exception as e:
        log.debug("release-date refresh(%s) failed: %s", appid, e)
    fetch_steam_art(host, target, api_key, provider)


def fetch_steam_art(host: GameListModel, target: str, api_key: str, provider: str) -> None:
    """Download whatever art kinds are missing for one Steam AppID."""
    numeric = steammod.steam_appid(target)
    if not numeric:
        return
    try:
        art = artmod.fetch_best(numeric, provider, api_key)
        reencode_downloads(host, cast("dict[str, Path]", art.get("art") or {}))
    except Exception as e:
        log.warning("artwork fetch(%s) failed: %s", target, e)


def fetch_local(
    host: GameListModel, appid: str, names: Iterable[str], api_key: str, provider: str
) -> None:
    """Download a local game's art by name (exact match only, no UI)."""
    try:
        art = artmod.fetch_best(appid, provider, api_key, names=tuple(names))
        reencode_downloads(host, cast("dict[str, Path]", art.get("art") or {}))
    except Exception as e:
        log.warning("artwork name fetch(%s) failed: %s", appid, e)


def artwork_format_description(host: GameListModel, choice: str, quality: int) -> str:
    """What the storage setting actually writes (AVIF, Quality 85…)."""
    return artio.describe(
        cfgmod.normalize_artwork_format(choice),
        cfgmod.clean_artwork_quality(quality),
    )
