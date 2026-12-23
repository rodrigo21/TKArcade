# pyright: strict
# pyright: reportPrivateUsage=false
"""Game dialog backend: file picking and form loading for the GUI.

Split from model.py: the GameListModel slots delegate here with the
model as host (dialog state and signals stay on the model).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from .model import GameListModel

import logging
import threading
from pathlib import Path

from .. import config as cfgmod
from .. import steam as steammod
from .. import xdg
from ..backends import split_args
from . import library_service, runtime_service
from .library_service import validate_local_game
from .metadata_service import apply_metadata_fields

log = logging.getLogger("tkarcade.kirigami")


def suggest_game_name(host: GameListModel, path: str) -> str:
    """Game name derived from a chosen executable ('' when none)."""
    return suggest_name_from_path(path)


def add_local(host: GameListModel, name: str, exe: str) -> str:
    """Create a native local game. Returns the new id, or '' + logs."""
    err = validate_local_game(name, exe)
    if err:
        log.warning("addLocal rejected: %s", err)
        return ""
    appid = cfgmod.new_local_id(name.strip())
    cfg = cfgmod.load_defaults()
    cfg.general.appid = appid
    cfg.general.name = name.strip()
    cfg.general.custom_executable = exe.strip()
    cfg.runtime.type = "native"
    cfgmod.save(cfg)
    host.refresh()
    # The new game's art comes from a name lookup now, not at next start.
    host._fetch_async([appid])
    return appid


def browse_executable(host: GameListModel) -> None:
    """Native file picker off the GUI thread; result via browseFinished.

    Blocking D-Bus round-trips must never freeze the interface: the
    worker reports back ("" included) through the signal.
    """
    threading.Thread(
        target=pick_worker,
        args=(host, "Game Executable", "Select", False, ""),
        daemon=True,
    ).start()


def browse_executable_at(host: GameListModel, start_dir: str) -> None:
    """Game Executable picker starting in a store's install folder."""
    threading.Thread(
        target=pick_worker,
        args=(host, "Game Executable", "Select", False, "", start_dir or ""),
        daemon=True,
    ).start()


def pick_dir(host: GameListModel, title: str, accept_label: str) -> None:
    """Generic folder picker off the GUI thread; result via browseFinished."""
    threading.Thread(
        target=pick_dir_worker,
        args=(host, title or "Pick a Folder", accept_label or "Select"),
        daemon=True,
    ).start()


def pick_dir_worker(host: GameListModel, title: str, accept_label: str) -> None:
    from ..backends import portal as portalmod

    try:
        path = portalmod.pick_dir(title, accept_label)
    except Exception as e:
        log.warning("pick dir worker failed: %s", e)
        path = ""
    host.browseFinished.emit(path)


def pick_path(host: GameListModel, title: str, accept_label: str) -> None:
    """Generic open picker off the GUI thread; result via browseFinished."""
    threading.Thread(
        target=pick_worker,
        args=(host, title or "Pick a File", accept_label or "Open", False, ""),
        daemon=True,
    ).start()


def pick_save_path(host: GameListModel, title: str, accept_label: str, filename: str) -> None:
    """Generic save picker off the GUI thread; result via browseFinished."""
    threading.Thread(
        target=pick_worker,
        args=(host, title or "Save File", accept_label or "Save", True, filename or ""),
        daemon=True,
    ).start()


def pick_worker(
    host: GameListModel,
    title: str,
    accept_label: str,
    save: bool,
    filename: str,
    start_dir: str = "",
) -> None:
    from ..backends import portal as portalmod

    try:
        if save:
            path = portalmod.pick_save_file(title, accept_label, filename)
        else:
            path = portalmod.pick_file(title, accept_label, start_dir=start_dir)
    except Exception as e:  # never kill the thread pool on a picker bug
        log.warning("pick worker failed: %s", e)
        path = ""
    host.browseFinished.emit(path)


def load_game(host: GameListModel, appid: str) -> dict[str, object]:
    """Settings form fields plus profile names for one game."""
    try:
        cfg, warning = cfgmod.load_with_warning(appid)
    except Exception as e:  # unknown id: empty form, never a traceback
        log.warning("loadGame(%s) failed: %s", appid, e)
        return {}
    return host._game_to_map(cfg, appid, warning or "")


def needs_newer_app(host: GameListModel, appid: str, _profile: str) -> bool:
    """True when the source behind the dialog stamps a newer version.

    `appid` empty means the Global Defaults template. Gates Save and
    Reset so a downgrade is explicit.
    """
    path = cfgmod.game_file(appid) if appid else xdg.defaults_file()
    try:
        return cfgmod.needs_newer_app(path)
    except Exception as e:
        log.warning("needsNewerApp(%s) failed: %s", appid, e)
        return False


def metadata_date_valid(host: GameListModel, value: str) -> bool:
    """Release-date shape accepted by the metadata field."""
    return cfgmod.metadata_date_valid(str(value or ""))


def follow_name_id(host: GameListModel, appid: str, cfg: cfgmod.GameConfig, old_name: str) -> str:
    """The new ID when a local game's name move should carry it."""
    base = cfgmod.local_id_base(cfg.general.name)
    if base == appid:
        return appid
    state = host.shortcutState(appid)
    err = cfgmod.rename_game_id(appid, base, cfg)
    if err:
        log.info("saveGame(%s): ID kept (%s)", appid, err)
        return appid
    host._migrate_shortcuts(appid, base, state)
    return base


def load_or_new(appid: str) -> cfgmod.GameConfig | None:
    """The saved config, defaults for an unsaved Steam id, else None.

    Uses load_with_warning, so a config written by a newer TKArcade (or
    an unreadable one) can still be overwritten once the GUI gate has
    asked -- the widgets saved the same fallback config.
    """
    if cfgmod.game_file(appid).is_file():
        try:
            cfg, _warning = cfgmod.load_with_warning(appid)
            return cfg
        except Exception as e:
            log.warning("saveGame(%s) failed: %s", appid, e)
            return None
    if not steammod.is_steam_id(appid):
        log.warning("saveGame(%s) rejected: unknown game", appid)
        return None
    cfg = cfgmod.load_defaults()
    cfg.general.appid = appid
    return cfg


def apply_map(cfg: cfgmod.GameConfig, data: dict[str, object], previous_name: str = "") -> None:
    """Write settings form fields into a config (no save, no refresh)."""
    cfg.general.hidden = bool(data.get("hidden", cfg.general.hidden))
    cfg.general.favorite = bool(data.get("favorite", cfg.general.favorite))
    cfg.general.profile = str(data.get("profile", cfg.general.profile)).strip()
    cfg.general.custom_executable = str(data.get("custom_executable", "")).strip()
    cfg.runtime.type = cfgmod.normalize_runtime(data.get("runtime_type", ""))
    cfg.general.show_menu = bool(data.get("show_menu", False))
    try:
        cfg.general.menu_timeout = max(
            0, min(600, int(cast("int | float | str", data.get("menu_timeout", 0) or 0)))
        )
    except (TypeError, ValueError):
        cfg.general.menu_timeout = 0
    cfg.general.custom_prefix = str(data.get("custom_prefix", "")).strip()
    cfg.general.edit_unlocked = cfgmod.normalize_edit_unlocked(
        data.get("edit_unlocked", cfg.general.edit_unlocked)
    )
    cfg.runtime.prefix = str(data.get("runtime_prefix", "")).strip()
    cfg.runtime.prefix_exact = (
        bool(data.get("runtime_prefix_exact", False))
        and bool(cfg.runtime.prefix)
        and cfg.runtime.type in ("wine", "umu")
        and not steammod.is_steam_id(cfg.general.appid)
    )
    cfg.runtime.prefix_name = str(data.get("runtime_prefix_name", "")).strip()
    runtime_service.pin_prefix_name(cfg, previous_name)
    cfg.runtime.tool = str(data.get("runtime_tool", "")).strip()
    cfg.runtime.steam_runtime = cfgmod.normalize_steam_runtime(
        data.get("runtime_steam_runtime", "")
    )
    cfg.graphics.dxvk = bool(data.get("graphics_dxvk", False))
    cfg.graphics.dxvk_version = str(data.get("graphics_dxvk_version", "")).strip()
    cfg.graphics.vkd3d = cfgmod.normalize_graphics_vkd3d(data.get("graphics_vkd3d", ""))
    cfg.graphics.vkd3d_version = str(data.get("graphics_vkd3d_version", "")).strip()
    cats = data.get("categories", [])
    if isinstance(cats, str):
        cats = [c.strip() for c in cats.split(",")]
    cfg.general.categories = cfgmod.normalize_categories(
        cast("list[object]", cats) if isinstance(cats, list) else cats
    )
    cfg.general.launch_args = str(data.get("launch_args", "")).strip()
    cfg.general.launch_cwd = str(data.get("launch_cwd", "")).strip()
    library_service.apply_store(cfg, data)
    apply_metadata_fields(cfg, data)
    cfg.artwork.icon = str(data.get("art_icon", "")).strip()
    cfg.artwork.cover = str(data.get("art_cover", "")).strip()
    cfg.artwork.banner = str(data.get("art_banner", "")).strip()
    cfg.artwork.background = str(data.get("art_background", "")).strip()
    cfg.artwork.artwork_appid = str(data.get("art_source", "")).strip()
    cfg.artwork.provider = cfgmod.normalize_artwork_provider(data.get("art_provider", ""))
    cfg.notes.text = str(data.get("notes", ""))
    env_vars: dict[str, str] = {}
    for raw_row in cast("list[object]", data.get("env_vars", []) or []):
        if isinstance(raw_row, dict):
            row = cast("dict[str, object]", raw_row)
            key = str(row.get("key", "")).strip()
            if key:
                env_vars[key] = str(row.get("value", ""))
    cfg.env.vars = env_vars
    cfg.pre_post.pre_command = str(data.get("pre_command", "")).strip()
    cfg.pre_post.pre_args = split_args(str(data.get("pre_args", "")))
    cfg.pre_post.post_command = str(data.get("post_command", "")).strip()
    cfg.pre_post.post_args = split_args(str(data.get("post_args", "")))
    try:
        cfg.pre_post.timeout = max(
            1, min(3600, int(cast("int | float | str", data.get("pp_timeout", 60) or 60)))
        )
    except (TypeError, ValueError):
        cfg.pre_post.timeout = 60
    cfg.pre_post.run_in_shell = bool(data.get("run_in_shell", False))
    cfg.gamemode.feral_gamemode = bool(data.get("gamemode_feral", False))
    cfg.gamemode.cachyos_game_performance = bool(data.get("gamemode_cachy", False))
    provider = str(data.get("display_provider", "auto"))
    cfg.display.provider = (
        provider if provider in ("auto", "plasma", "gnome", "wlroots", "x11", "off") else "auto"
    )
    cfg.display.output = str(data.get("display_output", "")).strip()
    cfg.display.mode = str(data.get("display_mode", "")).strip()
    try:
        cfg.display.dip_seconds = max(
            3, min(15, int(cast("int | float | str", data.get("dip_seconds", 8) or 8)))
        )
    except (TypeError, ValueError):
        cfg.display.dip_seconds = 8
    cfg.gamescope.enable = bool(data.get("gamescope_enable", False))
    cfg.gamescope.args = str(data.get("gamescope_args", "")).strip()
    cfg.mangohud.enable = bool(data.get("mangohud_enable", False))
    cfg.mangohud.args = str(data.get("mangohud_args", "")).strip()
    cfg.mangohud.config_file = str(data.get("mangohud_config", "")).strip()
    try:
        cfg.mangohud.fps_limit = max(
            0, int(cast("int | float | str", data.get("mangohud_fps", 0) or 0))
        )
    except (TypeError, ValueError):
        cfg.mangohud.fps_limit = 0
    cfg.rtupscale.enable = bool(data.get("rt_enable", False))
    cfg.rtupscale.args = str(data.get("rt_args", "")).strip()
    cfg.ludusavi.enable = bool(data.get("ludusavi_enable", False))
    cfg.ludusavi.restore = bool(data.get("ludusavi_restore", True))
    cfg.ludusavi.backup = bool(data.get("ludusavi_backup", True))
    cfg.ludusavi.name_override = str(data.get("ludusavi_name", "")).strip()
    cfg.ludusavi.use_gui = bool(data.get("ludusavi_gui", True))
    cfg.notifications.notify_on_launch = bool(data.get("notify_on_launch", True))
    cfg.session.inhibit_idle = bool(data.get("inhibit_idle", False))
    cfg.network.block_internet = bool(data.get("block_internet", False))
    cfg.nightlight.disable_during_game = bool(data.get("nl_disable", False))
    nl_provider = str(data.get("nl_provider", "auto"))
    cfg.nightlight.provider = (
        nl_provider if nl_provider in ("auto", "plasma", "gnome", "off") else "auto"
    )
    cfg.runtime.fresh_prefix = bool(data.get("fresh_prefix", False))
    cfg.runtime.winetricks_verbs = split_args(str(data.get("winetricks_verbs", "")))
    cfg.audio.sink = str(data.get("audio_sink", "")).strip()
    cfg.debug.proton_log = bool(data.get("proton_log", False))
    cfg.debug.winedebug = str(data.get("winedebug", ""))


def suggest_name_from_path(path: str) -> str:
    """Best-effort game name from an executable path ('' when there is none).

    Drops the executable suffix; a generic wrapper (``start.sh``) uses the
    distribution folder instead, without its platform suffix; a Ren'Py
    ``.sh`` with a non-generic ``.exe`` beside it uses that stem.
    """
    text = str(path or "").strip()
    if not text:
        return ""
    p = Path(text)
    name = _name_without_suffix(p.name)
    if name.lower() not in _NAME_GENERIC:
        return name
    if p.suffix.lower() == ".sh":
        sibling = p.with_suffix(".exe")
        try:
            if sibling.is_file() and sibling.stem.strip():
                candidate = sibling.stem.strip()
                if candidate.lower() not in _NAME_GENERIC:
                    return candidate
        except OSError:
            pass
    return _name_from_folder(p) or name


#: Wrapper names that say nothing about the game: fall back to the folder.
_NAME_GENERIC = {
    "game",
    "start",
    "launch",
    "run",
    "play",
    "renpy",
    "start_game",
    "startgame",
}


def _name_without_suffix(name: str) -> str:
    """Executable file name without one known suffix."""
    lower = name.lower()
    for suffix in _NAME_EXE_SUFFIXES:
        if lower.endswith(suffix) and len(name) > len(suffix):
            return name[: -len(suffix)]
    return name


def _name_from_folder(path: Path) -> str:
    """Parent folder without its platform suffix ('' when there is none)."""
    folder = path.parent.name.strip()
    lowered = folder.lower()
    for suffix in _NAME_FOLDER_SUFFIXES:
        if lowered.endswith(suffix) and len(folder) > len(suffix):
            return folder[: -len(suffix)].strip()
    return folder


#: Executable suffixes a suggested game name drops. Lowercase.
_NAME_EXE_SUFFIXES = (
    ".appimage",
    ".x86_64",
    ".x86",
    ".sh",
    ".exe",
    ".bat",
    ".bin",
    ".run",
)


#: Platform suffixes a distribution folder carries.
_NAME_FOLDER_SUFFIXES = (
    "-linux",
    "_linux",
    "-windows",
    "_windows",
    "-win",
    "_win",
    "-x86_64",
    "_x86_64",
)
