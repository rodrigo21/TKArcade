# pyright: strict
# pyright: reportPrivateUsage=false
"""Status probes and play statistics for the GUI.

Split from model.py: the GameListModel slots delegate here with the
model as host (caches, busy sets and signals stay on the model).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from .model import GameListModel

import logging
import os
import shutil
import threading
from pathlib import Path

from .. import config as cfgmod
from .. import history as histmod
from .. import install_size as installmod
from .. import protondb as pdbmod
from .. import steam as steammod
from .. import xdg
from ..backends import split_args
from ..backends.notify import format_duration

log = logging.getLogger("tkarcade.kirigami")


def prefix_overview(host: GameListModel) -> list[dict[str, object]]:
    """Every managed prefix: path, games sharing it and size (worker)."""
    try:
        prefs = cfgmod.load_preferences()
        names = host._all_names()
    except Exception as e:
        log.debug("prefix_overview inputs failed: %s", e)
        return []
    grouped: dict[str, list[str]] = {}
    for appid in cfgmod.list_appids():
        try:
            cfg = cfgmod.load(appid)
            target = cfgmod.prefix_target(appid, cfg, prefs, migrate=False)
        except Exception:
            continue
        if target is None or not target.managed:
            continue
        container = target.container
        try:
            key = str(container.resolve()) if container.exists() else os.path.abspath(container)
        except OSError:
            key = os.fspath(container)
        grouped.setdefault(key, []).append(str(appid))
    rows: list[dict[str, object]] = []
    for path in sorted(grouped):
        appids = sorted(grouped[path])
        exists = os.path.isdir(path)
        size = ""
        if exists:
            try:
                size = steammod.format_size(steammod.dir_size(Path(path)))
            except Exception as e:
                log.debug("prefix_overview size(%s) failed: %s", path, e)
        rows.append(
            {
                "path": path,
                "appids": appids,
                "games": [names.get(appid, appid) for appid in appids],
                "count": len(appids),
                "shared": len(appids) > 1,
                "exists": exists,
                "size": size,
            }
        )
    return rows


def play_stats(host: GameListModel, appid: str) -> dict[str, object]:
    """Sessions + total playtime for one game ({} when never played).

    The pre-launch menu shows this; both pieces are formatted here so
    the QML side only lays out translatable text.
    """
    try:
        stats = histmod.summarize(histmod.parse_log(xdg.log_file())).get(appid or "")
    except Exception:
        return {}
    if stats is None or not stats.runs:
        return {}
    return {"runs": stats.runs, "total": format_duration(stats.total_dur)}


def refresh_display_modes(host: GameListModel, provider: str, output: str) -> None:
    """Backend mode query off the GUI thread; rows via displayModesFinished."""
    threading.Thread(target=dmodes_worker, args=(host, provider, output), daemon=True).start()


def display_modes_match(host: GameListModel, a: str, b: str) -> bool:
    """Same WxH (and rate within 1Hz): the dip-workaround condition."""
    from ..backends import display as dispmod

    try:
        want = dispmod.parse_mode((a or "").strip())
        cur = dispmod.parse_mode((b or "").strip())
    except Exception:
        return False
    return (
        want is not None
        and cur is not None
        and want[0] == cur[0]
        and want[1] == cur[1]
        and (want[2] is None or cur[2] is None or abs(want[2] - cur[2]) < 1.0)
    )


def dmodes_worker(host: GameListModel, provider: str, output: str) -> None:
    from ..backends import display as dispmod

    rows: list[list[object]] = []
    try:
        for num, text, is_current in dispmod.offered_modes(provider, output):
            label = text if num is None else f"{num}: {text}{'' if not is_current else ' ★'}"
            rows.append([label, text, bool(is_current)])
    except Exception as e:  # backends must never break the dialog
        log.warning("display modes query failed: %s", e)
    host.displayModesFinished.emit(rows)


def dep_draft(
    host: GameListModel, appid: str, values: Mapping[str, object] | None
) -> cfgmod.GameConfig | None:
    """Config for the dialog (unsaved) state, or None on any failure."""
    try:
        return host._draft_cfg(appid, values)
    except Exception as e:
        log.warning("dependencyStatus failed: %s", e)
        return None


def dep_path_entries(cfg: cfgmod.GameConfig) -> list[dict[str, object]]:
    """custom-exe/pre-hook/post-hook lines; empty fields stay hidden."""
    rows: list[dict[str, object]] = []
    for key, command in (
        ("custom_exe", cfg.general.custom_executable),
        ("pre_hook", cfg.pre_post.pre_command),
        ("post_hook", cfg.pre_post.post_command),
    ):
        parts = split_args(str(command or "").strip())
        if not parts:
            continue
        first = parts[0]
        name = key.replace("_", "-")
        if key in ("pre_hook", "post_hook") and cfg.pre_post.run_in_shell:
            # The shell resolves builtins, variables and chains.
            rows.append({"key": key, "kind": "ok", "msg": "hook-ok", "args": [name, command]})
            continue
        expanded = os.path.expanduser(first)
        if os.path.exists(expanded) or shutil.which(first):
            rows.append({"key": key, "kind": "ok", "msg": "hook-ok", "args": [name, first]})
            continue
        entry: dict[str, object] = {
            "key": key,
            "kind": "warn",
            "msg": "hook-missing",
            "args": [name, first],
        }
        parent = os.path.dirname(expanded)
        if parent and os.path.isdir(parent):
            entry["link"] = parent
        rows.append(entry)
    return rows


def dep_steam_entry(host: GameListModel, appid: str, check_steam: bool) -> dict[str, object] | None:
    """Steam launch-options line (Steam ids only)."""
    if not steammod.is_steam_id(appid):
        return None
    status, options = steam_launch_options(host, appid, check_steam)
    if status == "ok":
        return host._steam_options_entry(options)
    if status == "missing":
        return {"key": "steam-options", "kind": "warn", "msg": "steam-missing"}
    return {"key": "steam-options", "kind": "ok", "msg": "steam-unknown"}


def dependency_status(
    host: GameListModel, appid: str, values: Mapping[str, object] | None, check_steam: bool = False
) -> list[dict[str, object]]:
    """Widgets Dependency Status lines for the dialog (unsaved) state.

    Only the visible lines come back, in the widgets order: the
    caller packs them into two columns (the widgets reflows the same
    way). Every line is {key, kind, msg, args?}: the QML table
    (`GameSettings.statusText`) owns the wording and its translation,
    so lupdate never has to parse this module. `check_steam` gates
    the launch-options probe, which reads each Steam profile's
    localconfig.vdf: the dialog asks for it on open and on tool
    toggles, never on every keystroke.
    """
    cfg = dep_draft(host, appid, values)
    if cfg is None:
        return []
    rows: list[dict[str, object]] = []
    prefix = host._dep_prefix_entry(cfg)
    if prefix:
        rows.append(prefix)
    rows.extend(dep_path_entries(cfg))
    rows.extend(host._dep_tool_entries(cfg))
    steam = dep_steam_entry(host, appid, check_steam)
    if steam is not None:
        rows.append(steam)
    return rows


def steam_launch_options(host: GameListModel, appid: str, check_steam: bool) -> tuple[str, str]:
    """(status, options) for the Steam launch options, cached per game.

    The probe reads and parses every profile's localconfig.vdf, so a
    forced check runs off the GUI thread and reports back through
    ``steamStatusReady``; the dialog re-renders with the cache. Tests
    (and headless runs) keep the synchronous path.
    """
    cached = host._steam_status.get(appid)
    if check_steam:
        if not os.environ.get("TKARCADE_NO_BG_FETCH"):
            request_steam_status(host, appid)
            return cached if cached is not None else ("unknown", "")
        return probe_steam_status(host, appid)
    if cached is not None:
        return cached
    if os.environ.get("TKARCADE_NO_BG_FETCH"):
        return probe_steam_status(host, appid)
    request_steam_status(host, appid)
    return "unknown", ""


def request_steam_status(host: GameListModel, appid: str) -> None:
    if appid in host._steam_status_busy:
        return
    host._steam_status_busy.add(appid)
    threading.Thread(
        target=steam_status_worker,
        args=(
            host,
            appid,
        ),
        daemon=True,
    ).start()


def probe_steam_status(host: GameListModel, appid: str) -> tuple[str, str]:
    try:
        status, options = steammod.launch_options_status(appid)
    except Exception as e:
        log.warning("launch_options_status(%s) failed: %s", appid, e)
        status, options = "unknown", ""
    host._steam_status[appid] = (status, options)
    return status, options


def steam_status_worker(host: GameListModel, appid: str) -> None:
    probe_steam_status(host, appid)
    host._steam_status_busy.discard(appid)
    try:
        host.steamStatusReady.emit(appid)
    except Exception:
        pass


def proton_db_info(host: GameListModel, appid: str, target: str = "") -> dict[str, object]:
    """Cached ProtonDB tier for the settings dialog ({} without a link).

    ``target`` is the unsaved Steam AppID field, so the badge follows
    the dialog before Save.
    """
    numeric = host._steam_target(appid, None, target)
    if not numeric:
        return {}
    try:
        data, _fresh = pdbmod.cached(appid, numeric)
    except Exception:
        data = None
    tier = str((data or {}).get("tier", "") or "").lower()
    bg, fg = pdbmod.TIER_STYLE.get(tier, ("", ""))
    return {"tier": tier.title(), "bg": bg, "fg": fg}


def open_proton_db(host: GameListModel, appid: str, target: str = "") -> bool:
    """Open the ProtonDB page for a game with a Steam AppID."""
    try:
        numeric = host._steam_target(appid, None, target)
        if not numeric:
            return False
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        return bool(QDesktopServices.openUrl(QUrl(pdbmod.GAME_URL.format(appid=numeric))))
    except Exception as e:  # never crash the list on a browser failure
        log.warning("openProtonDB(%s) failed: %s", appid, e)
        return False


def refresh_protondb(host: GameListModel, appid: str, target: str) -> None:
    """Refresh one game's cached tier; failures leave the cache alone."""
    try:
        _data, fresh = pdbmod.cached(appid, target)
        if not fresh:
            pdbmod.refresh(appid, target)
    except Exception as e:
        log.debug("protondb refresh(%s) failed: %s", appid, e)


def shader_dir(host: GameListModel, appid: str) -> str:
    """Shader cache path, or '' when unknown."""
    try:
        target = steammod.shader_dir(appid)
    except Exception:
        target = None
    return str(target) if target is not None else ""


def shader_size(host: GameListModel, appid: str) -> str:
    """Cached shader-cache size; a miss walks it in the background.

    ``dir_size`` can touch thousands of files, so the context menu must
    never wait for it: the first call returns "" and the walk reports
    through ``shaderSizeReady``.
    """
    if appid in host._shader_sizes:
        return host._shader_sizes[appid]
    request_shader_size(host, appid)
    return ""


def request_shader_size(host: GameListModel, appid: str) -> None:
    if appid in host._shader_size_busy:
        return
    host._shader_size_busy.add(appid)
    threading.Thread(
        target=shader_size_worker,
        args=(
            host,
            appid,
        ),
        daemon=True,
    ).start()


def shader_size_worker(host: GameListModel, appid: str) -> None:
    try:
        target = steammod.shader_dir(appid)
        size = steammod.format_size(steammod.dir_size(target)) if target else ""
    except Exception:
        size = ""
    host._shader_sizes[appid] = size
    host._shader_size_busy.discard(appid)
    try:
        host.shaderSizeReady.emit(appid, size)
    except Exception:
        pass


def prefix_size(host: GameListModel, appid: str, refresh: bool = False) -> str:
    """Cached prefix size; a miss (or refresh) walks it in the background."""
    if refresh:
        host._prefix_sizes.pop(appid, None)
    if appid in host._prefix_sizes:
        return host._prefix_sizes[appid]
    request_prefix_size(host, appid)
    return ""


def request_prefix_size(host: GameListModel, appid: str) -> None:
    if appid in host._prefix_size_busy:
        return
    host._prefix_size_busy.add(appid)
    threading.Thread(
        target=prefix_size_worker,
        args=(
            host,
            appid,
        ),
        daemon=True,
    ).start()


def prefix_size_worker(host: GameListModel, appid: str) -> None:
    from pathlib import Path

    from . import runtime_service

    size = ""
    try:
        path = runtime_service.prefix_dir(host, appid)
        if path and Path(path).is_dir():
            size = steammod.format_size(steammod.dir_size(Path(path)))
    except Exception as e:
        log.debug("prefix_size(%s) failed: %s", appid, e)
    host._prefix_sizes[appid] = size
    host._prefix_size_busy.discard(appid)


def install_size(host: GameListModel, appid: str, refresh: bool = False) -> str:
    """Cached install size; recalculated on version/folder change or refresh."""
    if refresh:
        host._install_sizes.pop(appid, None)
    try:
        cfg = cfgmod.load(appid)
    except Exception as e:
        log.warning("installSize(%s) failed: %s", appid, e)
        return installmod.UNAVAILABLE
    folder = installmod.resolve_install_dir(appid, cfg)
    if folder is None:
        return installmod.UNAVAILABLE
    directory = os.fspath(folder)
    version = cfg.metadata.version
    if appid in host._install_size_busy:
        return ""
    if not refresh:
        session = host._install_sizes.get(appid)
        if session is not None and session[0] == directory and session[1] == version:
            return session[2]
        cached = installmod.cached_size(appid, folder, version)
        if cached:
            host._install_sizes[appid] = (directory, version, cached)
            return cached
    request_install_size(host, appid, folder, version)
    return ""


def request_install_size(host: GameListModel, appid: str, folder: Path, version: str) -> None:
    if appid in host._install_size_busy:
        return
    host._install_size_busy.add(appid)
    threading.Thread(
        target=install_size_worker,
        args=(host, appid, folder, version),
        daemon=True,
    ).start()


def install_size_worker(host: GameListModel, appid: str, folder: Path, version: str) -> None:
    size = installmod.measure(appid, folder, version)
    host._install_sizes[appid] = (os.fspath(folder), version, size)
    host._install_size_busy.discard(appid)


def clear_shader_cache(host: GameListModel, appid: str) -> str:
    """Delete precompiled shaders (Steam rebuilds) in a worker.

    The size and the final message arrive as ``shaderCacheCleared``.
    """
    try:
        target = steammod.shader_dir(appid)
    except Exception:
        return ""
    if target is None:
        return ""
    threading.Thread(
        target=clear_shader_worker, args=(host, appid, str(target)), daemon=True
    ).start()
    return ""


def clear_shader_worker(host: GameListModel, appid: str, target: str) -> None:
    """Delete one shader cache off the GUI thread and report back."""
    try:
        size = steammod.format_size(steammod.dir_size(Path(target)))
        shutil.rmtree(target)
    except Exception as e:
        host.shaderCacheCleared.emit(appid, f"{appid}: {e}")
        return
    host._shader_sizes.pop(appid, None)
    host.shaderCacheCleared.emit(appid, f"Cleared {size} of Shader Cache.")


def clear_history(host: GameListModel, appid: str) -> int:
    """Delete session history for one game; returns sessions removed."""
    try:
        removed = histmod.clear_appid(xdg.log_file(), appid)
    except Exception as e:
        log.warning("clearHistory(%s) failed: %s", appid, e)
        return 0
    host.refresh()
    return int(removed)


def clear_all_history(host: GameListModel) -> bool:
    """Truncate the session log (bulk "Clear History..."); True on success."""
    try:
        histmod.clear_all(xdg.log_file())
    except OSError as e:
        log.warning("clearAllHistory failed: %s", e)
        return False
    host.refresh()
    return True


def history_summary(host: GameListModel) -> list[dict[str, object]]:
    """Per-game session aggregates (newest first), for the history view."""
    try:
        names = host._all_names()
        stats = histmod.summarize(histmod.parse_log(xdg.log_file()))
    except Exception:
        return []
    rows = sorted(stats.values(), key=lambda s: s.last, reverse=True)
    out: list[dict[str, object]] = []
    for s in rows:
        if not host._is_app_visible(s.appid):
            continue
        if len(out) >= 500:
            break
        try:
            cfg = cfgmod.load(s.appid)
        except Exception:
            cfg = None
        out.append(
            {
                "appid": s.appid,
                "name": names.get(s.appid, s.appid),
                "last": s.last.replace("T", " "),
                "installed": host._row_installed(s.appid, cfg),
                "runs": s.runs,
                "total": format_duration(s.total_dur),
                "fails": s.fails,
            }
        )
    return out
