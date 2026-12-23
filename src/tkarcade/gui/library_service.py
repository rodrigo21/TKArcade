# pyright: strict
# pyright: reportPrivateUsage=false
"""Library editing for the GUI: form maps, save, clone, reset, remove.

Split from model.py: the GameListModel slots delegate here with the
model as host (QML-facing signals and dialog state stay on the model).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from .model import GameListModel

import logging
import os
import re
import shlex
import shutil
from pathlib import Path

from .. import config as cfgmod
from .. import config_history, running, xdg
from .. import steam as steammod
from .metadata_service import split_display_suffixes

log = logging.getLogger("tkarcade.kirigami")


def validate_local_game(name: str, exe: str) -> str:
    """Return an error string, or '' when the pair is acceptable."""
    if not name.strip():
        return "Give the Game a Name."
    if not exe.strip():
        return "Pick the Game Executable."
    if not os.path.isfile(exe.strip()) and shutil.which(exe.strip()) is None:
        return f"Executable Not Found: {exe.strip()}"
    return ""


def game_to_map(cfg: cfgmod.GameConfig, appid: str, warning: str = "") -> dict[str, object]:
    """Settings form fields for a config (games, factory, defaults)."""
    g = cfg.general
    return {
        "appid": g.appid,
        "load_warning": warning or "",
        "name": g.name,
        "profile": g.profile,
        "hidden": bool(g.hidden),
        "favorite": bool(g.favorite),
        "version": cfg.metadata.version,
        "date": cfg.metadata.date,
        "tag": cfg.metadata.tag,
        "description": cfg.metadata.description,
        "developer": cfg.metadata.developer,
        "publisher": cfg.metadata.publisher,
        "genre": cfg.metadata.genre,
        "series": cfg.metadata.series,
        "age_ratings": list(cfg.metadata.age_ratings),
        "region": cfg.metadata.region,
        "status": cfg.metadata.status,
        "locked": cfg.metadata.locked,
        "steam_appid": cfg.metadata.steam_appid,
        "vndb_id": cfg.metadata.vndb_id,
        "vndb_release": cfg.metadata.vndb_release,
        "igdb_id": cfg.metadata.igdb_id,
        "tags": list(cfg.metadata.tags),
        "links": [dict(row) for row in cfg.metadata.links],
        "custom_executable": g.custom_executable,
        "runtime_type": cfgmod.normalize_runtime(cfg.runtime.type),
        "show_menu": bool(g.show_menu),
        "menu_timeout": max(0, min(600, int(g.menu_timeout or 0))),
        "custom_prefix": g.custom_prefix,
        "edit_unlocked": g.edit_unlocked,
        "categories": list(g.categories),
        "launch_args": g.launch_args,
        "launch_cwd": g.launch_cwd,
        "art_icon": cfg.artwork.icon,
        "art_cover": cfg.artwork.cover,
        "art_banner": cfg.artwork.banner,
        "art_background": cfg.artwork.background,
        "art_source": cfg.artwork.artwork_appid,
        "art_provider": cfg.artwork.provider,
        "notes": cfg.notes.text,
        "is_steam": bool(steammod.is_steam_id(appid)),
        "new_id": (
            str(appid)
            if appid and steammod.is_itch_id(appid) and not cfgmod.game_file(appid).exists()
            else ""
        ),
        "store_kind": cfg.store.kind,
        "store_id": cfg.store.id,
        "store_path": cfg.store.path,
        "store_target": cfg.store.target,
        "env_vars": [{"key": k, "value": v} for k, v in cfg.env.vars.items()],
        "pre_command": cfg.pre_post.pre_command,
        "pre_args": shlex.join(cfg.pre_post.pre_args),
        "post_command": cfg.pre_post.post_command,
        "post_args": shlex.join(cfg.pre_post.post_args),
        "pp_timeout": max(1, min(3600, int(cfg.pre_post.timeout or 60))),
        "run_in_shell": bool(cfg.pre_post.run_in_shell),
        "gamemode_feral": bool(cfg.gamemode.feral_gamemode),
        "gamemode_cachy": bool(cfg.gamemode.cachyos_game_performance),
        "display_provider": cfg.display.provider
        if cfg.display.provider in ("auto", "plasma", "gnome", "wlroots", "x11", "off")
        else "auto",
        "display_output": cfg.display.output,
        "display_mode": cfg.display.mode,
        "dip_seconds": max(3, min(15, int(cfg.display.dip_seconds or 8))),
        "gamescope_enable": bool(cfg.gamescope.enable),
        "gamescope_args": cfg.gamescope.args,
        "mangohud_enable": bool(cfg.mangohud.enable),
        "mangohud_args": cfg.mangohud.args,
        "mangohud_config": cfg.mangohud.config_file,
        "mangohud_fps": max(0, int(cfg.mangohud.fps_limit or 0)),
        "rt_enable": bool(cfg.rtupscale.enable),
        "rt_args": cfg.rtupscale.args,
        "ludusavi_enable": bool(cfg.ludusavi.enable),
        "ludusavi_restore": bool(cfg.ludusavi.restore),
        "ludusavi_backup": bool(cfg.ludusavi.backup),
        "ludusavi_name": cfg.ludusavi.name_override,
        "ludusavi_gui": bool(cfg.ludusavi.use_gui),
        "notify_on_launch": bool(cfg.notifications.notify_on_launch),
        "inhibit_idle": bool(cfg.session.inhibit_idle),
        "block_internet": bool(cfg.network.block_internet),
        "nl_disable": bool(cfg.nightlight.disable_during_game),
        "nl_provider": cfg.nightlight.provider
        if cfg.nightlight.provider in ("auto", "plasma", "gnome", "off")
        else "auto",
        "fresh_prefix": bool(cfg.runtime.fresh_prefix),
        "audio_sink": cfg.audio.sink,
        "winetricks_verbs": " ".join(cfg.runtime.winetricks_verbs),
        "proton_log": bool(cfg.debug.proton_log),
        "winedebug": cfg.debug.winedebug,
        "runtime_prefix": cfg.runtime.prefix,
        "runtime_prefix_exact": cfg.runtime.prefix_exact,
        "runtime_prefix_name": cfg.runtime.prefix_name,
        "runtime_tool": cfg.runtime.tool,
        "runtime_steam_runtime": cfg.runtime.steam_runtime,
        "graphics_dxvk": bool(cfg.graphics.dxvk),
        "graphics_dxvk_version": cfg.graphics.dxvk_version,
        "graphics_vkd3d": cfgmod.normalize_graphics_vkd3d(cfg.graphics.vkd3d),
        "graphics_vkd3d_version": cfg.graphics.vkd3d_version,
    }


def new_local_draft(host: GameListModel, profile: str = "") -> dict[str, object]:
    """Unsaved local-game fields seeded by a global profile, if chosen."""
    try:
        cfg = cfgmod.load_defaults()
        profile_cfg, profile_name = host._import_profile(profile)
        if profile_cfg is not None:
            cfgmod.apply_profile(cfg, profile_cfg, cfgmod.PROFILE_GROUPS, name=profile_name)
        return game_to_map(cfg, "")
    except Exception as e:
        log.warning("newLocalDraft(%s) failed: %s", profile, e)
        return load_defaults(host)


def load_defaults(host: GameListModel) -> dict[str, object]:
    """Global defaults template for the settings UI."""
    try:
        cfg = cfgmod.load_defaults()
        err = cfgmod.toml_error(xdg.defaults_file())
        warning = (
            "The Saved Global Defaults Could Not Be Read (Invalid TOML): "
            f"{err}\nShowing Built-In Defaults Instead. Saving Will Overwrite the File."
            if err
            else ""
        )
        return game_to_map(cfg, "", warning)
    except Exception as e:
        log.warning("loadDefaults failed: %s", e)
        return {}


def factory_game(host: GameListModel, appid: str) -> dict[str, object]:
    """Built-in factory fields (defaults editor Reset, unsaved until Save)."""
    cfg = cfgmod.GameConfig()
    cfg.general.appid = appid
    return game_to_map(cfg, appid)


def keep_local_identity(cfg: cfgmod.GameConfig, live: cfgmod.GameConfig) -> None:
    """Keep what identifies and launches a local game across a Reset."""
    cfg.general.name = live.general.name
    cfg.general.custom_executable = live.general.custom_executable
    cfg.runtime.type = live.runtime.type
    cfg.runtime.tool = live.runtime.tool
    cfg.runtime.prefix = live.runtime.prefix
    cfg.runtime.prefix_exact = live.runtime.prefix_exact
    cfg.runtime.prefix_name = live.runtime.prefix_name


def template_game(host: GameListModel, appid: str) -> dict[str, object]:
    """The user's Global Defaults template as fields for one game.

    Widgets parity (_on_reset): Reset applies defaults.toml, never the
    built-in factory values, and the AppID is kept. A local-family game
    keeps its identity (name, executable, runtime); profiles are not
    touched (the caller clears the active profile).
    """
    try:
        cfg = cfgmod.load_defaults()
        cfg.general.appid = appid
        if appid:
            live = cfgmod.load(appid)
            cfg.general.hidden = live.general.hidden
            cfg.general.favorite = live.general.favorite
            if steammod.is_local_family(appid):
                keep_local_identity(cfg, live)
    except Exception as e:
        log.warning("templateGame(%s) failed: %s", appid, e)
        return {}
    return game_to_map(cfg, appid)


def rename_game_id(host: GameListModel, old: str, new: str) -> dict[str, object]:
    """Manual ID change for a local game; answers {id, error}."""
    state = host.shortcutState(old)
    err = cfgmod.rename_game_id(old, new)
    if err:
        return {"id": "", "error": err}
    host._migrate_shortcuts(old, new.strip(), state)
    host.refresh()
    return {"id": new.strip(), "error": ""}


def _save_existing_locked(
    host: GameListModel, appid: str, data: dict[str, object]
) -> tuple[cfgmod.GameConfig, bool, str, bool, str] | None:
    """Load, apply and save an existing game under its per-game lock.

    A background writer (metadata, artwork) landing between the load
    and the save would otherwise be overwritten by the stale snapshot.
    Returns (cfg, is_new, old_name, follows_id, old_link); None on failure.
    """
    with cfgmod._game_lock(appid):
        config_history.snapshot(appid, "before-save")
        cfg = host._load_or_new(appid)
        if cfg is None:
            return None
        is_new = not cfgmod.game_file(appid).is_file()
        follows_id = False
        old_name = ""
        if not steammod.is_steam_id(appid):
            old_name = cfg.general.name
            # A local ID that still follows the name moves with it; a
            # hand-picked ID stays put (Change Game ID is available).
            follows_id = appid == cfgmod.local_id_base(old_name)
            cfg.general.name = str(data.get("name", "")).strip()
        old_link = cfgmod.normalize_steam_appid(cfg.metadata.steam_appid)
        host._apply_map(cfg, data, old_name)
        try:
            cfgmod.save(cfg)
        except Exception as e:
            log.warning("saveGame(%s) failed: %s", appid, e)
            return None
        return cfg, is_new, old_name, follows_id, old_link


def save_game(host: GameListModel, appid: str, values: Mapping[str, object] | None) -> str:
    """Persist the General-section fields. Returns the id, or ''."""
    data: dict[str, object] = dict(values or {})
    # The form says whether the ID lock may be overridden by a name
    # edit; the marker never reaches the config.
    auto_id = bool(data.pop("_auto_id", True))
    # A trailing [version] typed into the name moves into its own
    # field; Steam names are Steam's and never rewritten.
    if not appid or not steammod.is_steam_id(appid):
        split_display_suffixes(data)
    if not appid:
        cfg = new_local_game(data)
        if cfg is None:
            return ""
        appid = cfg.general.appid
        follows_id = False
        old_name = ""
        is_new = not cfgmod.game_file(appid).is_file()
        old_link = cfgmod.normalize_steam_appid(cfg.metadata.steam_appid)
        host._apply_map(cfg, data, old_name)
        try:
            cfgmod.save(cfg)
        except Exception as e:
            log.warning("saveGame(%s) failed: %s", appid, e)
            return ""
    else:
        saved = _save_existing_locked(host, appid, data)
        if saved is None:
            return ""
        cfg, is_new, old_name, follows_id, old_link = saved
    name_changed = cfg.general.name.strip() != old_name.strip()
    if auto_id and follows_id and name_changed:
        appid = host._follow_name_id(appid, cfg, old_name)
    elif name_changed:
        # A fixed ID keeps its shortcut path; rewrite the label.
        host._refresh_shortcut_names(appid)
    host.refresh()
    host._fetch_on_save(appid, is_new or cfg.metadata.steam_appid != old_link)
    return appid


def new_local_game(data: dict[str, object]) -> cfgmod.GameConfig | None:
    """Defaults config for a brand-new local game, or None when invalid."""
    err = validate_local_game(str(data.get("name", "")), str(data.get("custom_executable", "")))
    if err:
        log.warning("saveGame create rejected: %s", err)
        return None
    name = str(data.get("name", "")).strip()
    cfg = cfgmod.load_defaults()
    new_id = str(data.get("new_id", "")).strip()
    if new_id and steammod.is_itch_id(new_id):
        appid = new_id if not cfgmod.game_file(new_id).exists() else cfgmod.new_itch_id(name)
    else:
        appid = cfgmod.new_local_id(name)
    cfg.general.appid = appid
    cfg.general.name = name
    return cfg


def apply_store(cfg: cfgmod.GameConfig, data: dict[str, object]) -> None:
    """Store identity and repair paths from the settings map."""
    if "store_kind" in data:
        cfg.store.kind = str(data.get("store_kind", "")).strip().casefold()
    if "store_id" in data:
        cfg.store.id = str(data.get("store_id", "")).strip()
    if "store_path" in data:
        cfg.store.path = str(data.get("store_path", "")).strip()
    if "store_target" in data:
        cfg.store.target = str(data.get("store_target", "")).strip()


def save_defaults(host: GameListModel, values: Mapping[str, object] | None) -> bool:
    """Persist the global defaults template."""
    try:
        cfg = cfgmod.load_defaults()
        host._apply_map(cfg, dict(values or {}))
        cfgmod.save_defaults(cfg)
    except Exception as e:
        log.warning("saveDefaults failed: %s", e)
        return False
    return True


def diff_defaults(host: GameListModel, appid: str, values: Mapping[str, object] | None) -> str:
    """Unified diff of dialog state vs Global Defaults ('' when same)."""
    try:
        return cfgmod.diff_vs_defaults(host._draft_cfg(appid, values))
    except Exception as e:
        return f"(Diff Unavailable: {e})"


def clone_targets(host: GameListModel, exclude: str) -> list[list[str]]:
    """Configured games except one: [[appid, name]], by name."""
    try:
        names = host._all_names()
        rows = [[a, names.get(a, a)] for a in sorted(set(cfgmod.list_appids()) - {exclude})]
    except Exception:
        return []
    return sorted(rows, key=lambda r: r[1].lower())


def clone_game_to(host: GameListModel, src: str, dest: str, force: bool) -> str:
    """Clone live config plus profiles; '' on success, else a message."""

    m = re.search(r"\[(.+)\]\s*$", dest or "")
    cand = (m.group(1) if m else (dest or "")).strip()
    if not cand or xdg.safe_stem(cand) != cand:
        return f"Invalid game ID: {dest}"
    cand = steammod.canonical_new_id(cand)
    if cand == src:
        return "Source and Target Are the Same."
    if cfgmod.game_file(cand).is_file() and not force:
        return "OVERWRITE"
    try:
        cfgmod.clone_game(src, cand)
    except (OSError, ValueError) as e:
        return str(e)
    host.refresh()
    msg = f"Cloned {src} to {cand}."
    if steammod.origin(src) != steammod.origin(cand):
        msg += " Review the Runtime for the New Origin."
    return msg


def set_games_hidden(host: GameListModel, appids: Iterable[str], hidden: bool) -> str:
    """Set the library-hidden flag on games; visual state only."""
    ids = [str(a) for a in appids or [] if str(a)]
    if not ids:
        return "Select a Game First."
    value = bool(hidden)
    changed = 0
    errors = 0
    for appid in ids:

        def mutate(cfg: cfgmod.GameConfig) -> bool:
            if cfg.general.hidden == value:
                return False
            cfg.general.hidden = value
            return True

        try:
            if cfgmod.update(appid, mutate):
                changed += 1
        except Exception as e:
            errors += 1
            log.warning("set_hidden(%s) failed: %s", appid, e)
    host.refresh()
    if errors and changed == 0:
        return "Could Not Update the Hidden State."
    if value:
        return f"Hidden {changed} Game(s)." if changed else "No Games Hidden."
    return f"Unhidden {changed} Game(s)." if changed else "No Games Shown."


def _real_path(path: str) -> str:
    try:
        return os.path.realpath(path)
    except OSError:
        return os.path.abspath(path)


def _configured_executables() -> set[str]:
    existing: set[str] = set()
    for cfg_id in cfgmod.list_appids():
        try:
            exe = cfgmod.load(cfg_id).general.custom_executable.strip()
        except Exception:
            continue
        if exe:
            existing.add(_real_path(os.path.expanduser(exe)))
    return existing


def _create_scanned_game(
    row: Mapping[str, object],
    existing: set[str],
    profile_cfg: cfgmod.GameConfig | None,
    profile_name: str,
) -> str | None:
    path = str(row.get("path") or "").strip()
    if not path or not os.path.isfile(path):
        return None
    real = _real_path(path)
    if real in existing:
        return None
    kind = str(row.get("kind") or "native")
    if kind != "windows" and str(row.get("problem") or ""):
        return None
    name = str(row.get("name") or "").strip() or Path(path).parent.name or Path(path).stem
    runtime = str(row.get("runtime") or "native")
    if runtime not in ("native", "wine", "umu"):
        runtime = "native"
    appid = cfgmod.new_local_id(name)
    cfg = cfgmod.load_defaults()
    if profile_cfg is not None:
        cfgmod.apply_profile(cfg, profile_cfg, cfgmod.PROFILE_GROUPS, name=profile_name)
    cfg.general.appid = appid
    cfg.general.name = name
    cfg.general.custom_executable = str(row.get("custom_executable") or "") or path
    cfg.general.launch_args = str(row.get("launch_args") or "")
    cfg.general.launch_cwd = str(row.get("launch_cwd") or "") or os.fspath(Path(path).parent)
    cfg.runtime.type = runtime
    cfgmod.save(cfg)
    existing.add(real)
    return appid


def add_scanned_games(
    host: GameListModel, rows: Iterable[Mapping[str, object]], profile: str = ""
) -> str:
    """Create local configs for the chosen folder-scan candidates."""
    entries = list(rows or [])
    if not entries:
        return "No Games Selected."
    profile_cfg, profile_name = host._import_profile(profile)
    existing = _configured_executables()
    added: list[str] = []
    errors = 0
    for row in entries:
        path = str(row.get("path") or "").strip()
        try:
            appid = _create_scanned_game(row, existing, profile_cfg, profile_name)
        except Exception as e:
            errors += 1
            log.warning("addScannedGames(%s) failed: %s", path, e)
            continue
        if appid is not None:
            added.append(appid)
    host.refresh()
    if added:
        host._fetch_async(added)
        return f"Added {len(added)} Game(s)."
    if errors:
        return "Could Not Add the Games."
    return "No Games Added."


def add_steam_games(host: GameListModel, appids: Iterable[str]) -> str:
    """Create default configs for unconfigured Steam games in one go."""
    wanted = {steammod.canonical_id(str(a)) for a in appids or [] if str(a)}
    if not wanted:
        return "Select a Game First."
    try:
        candidates = {a for a, _name in steammod.unconfigured_games(set(cfgmod.list_appids()))}
    except Exception as e:
        log.warning("addSteamGames list failed: %s", e)
        return "Could Not Read the Steam Library."
    added: list[str] = []
    errors = 0
    for appid in sorted(wanted):
        if appid not in candidates or cfgmod.game_file(appid).exists():
            continue
        try:
            cfg = cfgmod.load_defaults()
            cfg.general.appid = appid
            cfgmod.save(cfg)
            added.append(appid)
        except Exception as e:
            errors += 1
            log.warning("addSteamGames(%s) failed: %s", appid, e)
    host.refresh()
    if added:
        host._fetch_async(added)
        return f"Added {len(added)} Steam Game(s)."
    if errors:
        return "Could Not Add the Steam Games."
    return "No Games Added."


def set_favorites(host: GameListModel, appids: Iterable[str], favorite: bool) -> str:
    """Set the favorite mark on games; visual state only."""
    ids = [str(a) for a in appids or [] if str(a)]
    if not ids:
        return "Select a Game First."
    value = bool(favorite)
    changed = 0
    errors = 0
    for appid in ids:

        def mutate(cfg: cfgmod.GameConfig) -> bool:
            if cfg.general.favorite == value:
                return False
            cfg.general.favorite = value
            return True

        try:
            if cfgmod.update(appid, mutate):
                changed += 1
        except Exception as e:
            errors += 1
            log.warning("set_favorite(%s) failed: %s", appid, e)
    host.refresh()
    if errors and changed == 0:
        return "Could Not Update the Favorite State."
    if value:
        return f"Favorited {changed} Game(s)." if changed else "No Games Favorited."
    return f"Unfavorited {changed} Game(s)." if changed else "No Games Unfavorited."


def reset_games(host: GameListModel, appids: Iterable[str] | None) -> str:
    """Reset live configs to the Global Defaults template (keeps profiles)."""
    ids = [str(a) for a in appids or []]
    if not ids:
        return "Select Games First."
    count = 0
    for appid in ids:
        try:
            config_history.snapshot(appid, "before-reset")
            cfg = cfgmod.load_defaults()
            cfg.general.appid = appid
            live = cfgmod.load(appid)
            cfg.general.hidden = live.general.hidden
            cfg.general.favorite = live.general.favorite
            if steammod.is_local_family(appid):
                keep_local_identity(cfg, live)
            cfgmod.save(cfg)
            count += 1
        except Exception as e:
            log.warning("resetGames(%s) failed: %s", appid, e)
    host.refresh()
    return f"Reset {count} Game(s) to the Global Defaults Template."


def _apply_bulk_edit(cfg: cfgmod.GameConfig, edits: Mapping[str, object]) -> bool:
    changed = False
    if "status" in edits and cfg.metadata.status != edits["status"]:
        cfg.metadata.status = str(edits["status"])
        changed = True
    if "region" in edits and cfg.metadata.region != edits["region"]:
        cfg.metadata.region = str(edits["region"])
        changed = True
    if "age_ratings" in edits:
        value = list(cast("list[str]", edits["age_ratings"]))
        if cfg.metadata.age_ratings != value:
            cfg.metadata.age_ratings = value
            changed = True
    if "developer" in edits and cfg.metadata.developer != edits["developer"]:
        cfg.metadata.developer = str(edits["developer"])
        changed = True
    if "publisher" in edits and cfg.metadata.publisher != edits["publisher"]:
        cfg.metadata.publisher = str(edits["publisher"])
        changed = True
    return changed


def _bulk_edits(source: Mapping[str, object]) -> dict[str, object]:
    edits: dict[str, object] = {}
    if "status" in source:
        status = str(source.get("status") or "").strip()
        edits["status"] = status if status in cfgmod.GAME_STATUSES else ""
    if "region" in source:
        region = str(source.get("region") or "").strip().lower()
        edits["region"] = region if region in cfgmod.REGIONS else ""
    if "age_ratings" in source:
        raw_obj = source.get("age_ratings")
        raw = cast("list[object]", raw_obj) if isinstance(raw_obj, list) else []
        allowed = cfgmod.AGE_RATINGS
        picked = {str(item).strip() for item in raw if str(item).strip() in allowed}
        edits["age_ratings"] = [rating for rating in allowed if rating in picked]
    if "developer" in source:
        edits["developer"] = str(source.get("developer") or "").strip()
    if "publisher" in source:
        edits["publisher"] = str(source.get("publisher") or "").strip()
    return edits


def bulk_edit(
    host: GameListModel, appids: Iterable[str], values: Mapping[str, object] | None
) -> str:
    """Set or clear Status, Region, Age Ratings, Developer and Publisher."""
    ids = [str(a) for a in appids or [] if str(a)]
    if not ids:
        return "Select at Least One Game."
    edits = _bulk_edits(values or {})
    if not edits:
        return "Nothing to Change."
    done = 0
    for appid in ids:
        try:
            config_history.snapshot(appid, "before-bulk")
            cfgmod.update(appid, lambda cfg: _apply_bulk_edit(cfg, edits))
            done += 1
        except Exception as e:
            log.warning("bulkEdit(%s) failed: %s", appid, e)
    host.refresh()
    if done == 0:
        return "Could Not Edit the Games."
    return f"Edited {done} Game(s)."


def remove_games(host: GameListModel, appids: Iterable[str]) -> str:
    """Delete configs; returns '' or joined errors. Refreshes the list."""
    ids = [str(a) for a in appids]
    if any(running.read(appid) for appid in ids):
        return "Close the Game First."
    errors: list[str] = []
    try:
        days = cfgmod.clamp_trash_days(cfgmod.load_preferences().trash_days)
    except Exception:
        days = cfgmod.TRASH_DAYS_DEFAULT
    host._removed_prefixes = {}
    host._removed_names = {}
    for appid in ids:
        # Capture name and prefix while the config still exists.
        try:
            host._removed_names[appid] = host._display_name(appid)
        except Exception as e:
            log.debug("removed name capture(%s) failed: %s", appid, e)
        try:
            prefix = host._resolved_prefix(appid)
            if prefix is not None:
                host._removed_prefixes[appid] = str(prefix)
        except Exception as e:
            log.warning("prefix capture(%s) failed: %s", appid, e)
        try:
            cfgmod.trash_game(appid, days)
        except Exception as e:
            errors.append(f"{appid}: {e}")
        host._remove_all_shortcuts(appid)
    host.refresh()
    return "\n".join(errors)
