# pyright: strict
# pyright: reportPrivateUsage=false
"""Desktop shortcuts and leftover cleanup for the GUI.

Split from model.py: the GameListModel slots delegate here with the
model as host (the leftoversCleaned signal stays on the model).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from .model import GameListModel

import logging
import os
import shlex
import shutil
import threading
from pathlib import Path

from .. import artwork as artmod
from .. import cache_budget, config_history, xdg
from .. import config as cfgmod
from .. import history as histmod
from .. import install_size as installmod
from .. import launcher as launchermod
from .. import steam as steammod

log = logging.getLogger("tkarcade.kirigami")


def desktop_dir(host: GameListModel) -> str:
    """The existing XDG desktop directory, or "" (GUI disables the box)."""
    folder = xdg.user_desktop_dir()
    return os.fspath(folder) if folder is not None else ""


def create_shortcut(host: GameListModel, appid: str, in_menu: bool, on_desktop: bool) -> str:
    """Write the chosen .desktop entries for a local game."""
    appid = str(appid or "").strip()
    if not appid or steammod.is_steam_id(appid):
        return "Desktop Shortcuts Are for Local Games."
    targets, error = shortcut_targets(appid, in_menu, on_desktop)
    if error:
        return error
    try:
        cfg = cfgmod.load(appid)
    except Exception as e:
        return f"Could Not Read the Game: {e}"
    text = shortcut_text(cfg, appid)
    try:
        for target in targets:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        if on_desktop:
            targets[-1].chmod(0o755)
    except OSError as e:
        return f"Could Not Create Shortcut: {e}"
    return "Shortcut Created: " + " and ".join(os.fspath(t) for t in targets)


def create_shortcuts(
    host: GameListModel, appids: Iterable[str], in_menu: bool, on_desktop: bool
) -> str:
    """Write the checked targets for every selected local game."""
    ids = host.localGameIds(appids)
    if not ids:
        return "No Local Games Selected."
    created = 0
    errors: list[str] = []
    for appid in ids:
        message = create_shortcut(host, appid, in_menu, on_desktop)
        if message.startswith("Shortcut Created:"):
            created += 1
        else:
            errors.append(message)
    if errors:
        return f"Created {created} Shortcut(s); {len(errors)} Failed: {errors[0]}"
    return f"Created {created} Shortcut(s)."


def remove_shortcuts(
    host: GameListModel, appids: Iterable[str], in_menu: bool, on_desktop: bool
) -> str:
    """Delete the checked existing targets for every selected local game."""
    ids = host.localGameIds(appids)
    if not ids:
        return "No Local Games Selected."
    removed = missing = 0
    errors: list[str] = []
    for appid in ids:
        gone, absent, error = remove_shortcut_targets(host, appid, in_menu, on_desktop)
        if error:
            errors.append(error)
        else:
            removed += gone
            missing += absent
    if errors:
        return f"Removed {removed} Shortcut(s); {len(errors)} Failed: {errors[0]}"
    if removed and missing:
        return f"Removed {removed} Shortcut Target(s); {missing} Not Found."
    if removed:
        return f"Removed {removed} Shortcut(s)." if removed != 1 else "Shortcut Removed."
    return "No Shortcut to Remove."


def shortcut_state(host: GameListModel, appid: str) -> dict[str, object]:
    """Which shortcut targets already exist for a local game."""
    appid = str(appid or "").strip()
    if not appid or steammod.is_steam_id(appid):
        return {"menu": False, "desktop": False, "menuPath": "", "desktopPath": ""}
    filename = f"tkarcade-{xdg.safe_stem(appid)}.desktop"
    menu = xdg.data_home() / "applications" / filename
    desktop_dir = xdg.user_desktop_dir()
    desktop = desktop_dir / filename if desktop_dir is not None else None
    return {
        "menu": menu.is_file(),
        "desktop": bool(desktop and desktop.is_file()),
        "menuPath": os.fspath(menu),
        "desktopPath": os.fspath(desktop) if desktop is not None else "",
    }


def shortcut_state_many(host: GameListModel, appids: Iterable[str]) -> dict[str, object]:
    """Existing shortcut counts across the selected local games."""
    ids = host.localGameIds(appids)
    menu = desktop = 0
    for appid in ids:
        state = shortcut_state(host, appid)
        menu += 1 if state["menu"] else 0
        desktop += 1 if state["desktop"] else 0
    return {"local": len(ids), "menu": menu, "desktop": desktop}


def remove_shortcut(host: GameListModel, appid: str, in_menu: bool, on_desktop: bool) -> str:
    """Delete the chosen existing shortcut entries."""
    removed, missing, error = remove_shortcut_targets(host, appid, in_menu, on_desktop)
    if error:
        return error
    if removed and missing:
        return f"Removed {removed} Shortcut Target(s); {missing} Not Found."
    if removed:
        return "Shortcut Removed."
    return "No Shortcut to Remove."


def remove_shortcut_targets(
    host: GameListModel, appid: str, in_menu: bool, on_desktop: bool
) -> tuple[int, int, str]:
    appid = str(appid or "").strip()
    if not appid or steammod.is_steam_id(appid):
        return 0, 0, "Desktop Shortcuts Are for Local Games."
    targets, error = shortcut_targets(appid, in_menu, on_desktop)
    if error:
        return 0, 0, error
    removed = missing = 0
    try:
        for target in targets:
            if target.is_file():
                target.unlink()
                removed += 1
            else:
                missing += 1
    except OSError as e:
        return 0, 0, f"Could Not Remove Shortcut: {e}"
    return removed, missing, ""


def migrate_shortcuts(host: GameListModel, old: str, new: str, state: dict[str, object]) -> None:
    """Move existing menu/desktop entries to a renamed game ID."""
    if state.get("menu"):
        message = create_shortcut(host, new, True, False)
        if message.startswith("Shortcut Created"):
            remove_shortcut(host, old, True, False)
        else:
            log.warning("shortcut rename (%s): %s", old, message)
    if state.get("desktop"):
        message = create_shortcut(host, new, False, True)
        if message.startswith("Shortcut Created"):
            remove_shortcut(host, old, False, True)
        else:
            log.warning("shortcut rename (%s): %s", old, message)


def refresh_shortcut_names(host: GameListModel, appid: str) -> None:
    """Rewrite existing shortcuts after a name edit kept the ID."""
    state = shortcut_state(host, appid)
    if state["menu"]:
        create_shortcut(host, appid, True, False)
    if state["desktop"]:
        create_shortcut(host, appid, False, True)


def remove_all_shortcuts(host: GameListModel, appid: str) -> None:
    """Best-effort cleanup when a game leaves the library."""
    try:
        remove_shortcut(host, appid, True, False)
        if xdg.user_desktop_dir() is not None:
            remove_shortcut(host, appid, False, True)
    except Exception as e:
        log.warning("shortcut cleanup (%s) failed: %s", appid, e)


def shortcut_targets(appid: str, in_menu: bool, on_desktop: bool) -> tuple[list[Path], str]:
    if not in_menu and not on_desktop:
        return [], "Choose Application Menu, Desktop or Both."
    desktop = xdg.user_desktop_dir() if on_desktop else None
    if on_desktop and desktop is None:
        return [], "No Desktop Folder Found."
    filename = f"tkarcade-{xdg.safe_stem(appid)}.desktop"
    targets: list[Path] = []
    if in_menu:
        targets.append(xdg.data_home() / "applications" / filename)
    if desktop is not None:
        targets.append(desktop / filename)
    return targets, ""


def shortcut_text(cfg: cfgmod.GameConfig, appid: str) -> str:
    name = (cfg.general.name or appid).replace("\n", " ").strip()
    icon = artmod.resolve_icon(appid)
    if icon is None:
        icon = Path(__file__).resolve().parent.parent / "icons" / "tkarcade.svg"
    exec_line = shlex.join(launchermod.app_command("--game-id", appid))
    return "\n".join(
        [
            "[Desktop Entry]",
            "Type=Application",
            f"Name={name}",
            f"Comment=Play {name} with TKArcade",
            f"Exec={exec_line}",
            f"Icon={icon}",
            "Terminal=false",
            "Categories=Game;",
            "StartupNotify=false",
            "",
        ]
    )


def leftover_row(
    host: GameListModel,
    appid: str,
    names: dict[str, str],
    stats: dict[str, histmod.GameStats],
    live_prefixes: set[str],
) -> dict[str, object] | None:
    """One cleanup row for an appid, or None when nothing is left."""
    appid = str(appid)
    try:
        profiles = sum(
            1
            for p in (xdg.app_config_dir() / "profiles" / xdg.safe_stem(appid)).glob("*.toml")
            if p.is_file()
        )
    except Exception:
        profiles = 0
    session_log = xdg.game_log_file(appid).is_file()
    proton_log = (xdg.games_log_dir() / xdg.safe_stem(appid)).is_dir()
    game_stats = stats.get(appid)
    history = int(game_stats.runs) if game_stats is not None else 0
    artwork_bytes = 0
    artwork_latest = 0.0
    try:
        cached = list(artmod.cache_files(appid))
        cached += [
            path
            for name in cache_budget.provider_dirs()
            if (path := xdg.app_cache_dir() / name / f"{xdg.safe_stem(appid)}.json").is_file()
        ]
        artwork = len(cached)
        for path in cached:
            try:
                st = path.stat()
            except OSError:
                continue
            artwork_bytes += st.st_size
            artwork_latest = max(artwork_latest, st.st_mtime)
    except Exception:
        artwork = 0
    prefix = host._removed_prefixes.get(appid, "")
    if not prefix:
        found = host._resolved_prefix(appid)
        prefix = str(found) if found is not None else ""
    if prefix and prefix in live_prefixes:
        prefix = ""
    if not (profiles or session_log or proton_log or history or prefix or artwork):
        return None
    return {
        "appid": appid,
        "name": names.get(appid, appid),
        "session_log": session_log,
        "proton_log": proton_log,
        "history": history,
        "artwork": artwork,
        "artwork_bytes": artwork_bytes,
        "artwork_latest": artwork_latest,
        "profiles": profiles,
        "prefix": prefix,
    }


def leftover_names(host: GameListModel) -> dict[str, str]:
    try:
        return host._all_names()
    except Exception:
        return {}


def leftover_stats() -> dict[str, histmod.GameStats]:
    try:
        return histmod.summarize(histmod.parse_log(xdg.log_file()))
    except Exception:
        return {}


def leftover_candidates(host: GameListModel, stats: Mapping[str, object]) -> set[str]:
    candidates: set[str] = set()
    legacy_profiles = xdg.app_config_dir() / "profiles"
    try:
        candidates.update(p.name for p in legacy_profiles.iterdir() if p.is_dir())
    except OSError:
        pass
    games = xdg.games_log_dir()
    if games.is_dir():
        for entry in games.iterdir():
            if entry.is_file() and entry.suffix == ".log":
                candidates.add(entry.stem)
            elif entry.is_dir():
                candidates.add(entry.name)
    candidates.update(stats)
    try:
        candidates.update(artmod.cache_keys())
    except Exception:
        pass
    for name in cache_budget.provider_dirs():
        try:
            candidates.update(p.stem for p in (xdg.app_cache_dir() / name).glob("*.json"))
        except OSError:
            pass
    return candidates


def leftover_rows(
    host: GameListModel, appids: Iterable[str] | None = None
) -> list[dict[str, object]]:
    """Cleanup rows for the given appids (None = every orphan)."""
    names = leftover_names(host)
    names.update(host._removed_names)
    stats = leftover_stats()
    live = set(cfgmod.list_appids())
    if appids is None:
        candidates = leftover_candidates(host, stats) - live
    else:
        candidates = [str(a) for a in appids]
    live_prefixes = host._live_prefixes()
    rows: list[dict[str, object]] = []
    for appid in sorted(candidates):
        if appid in live:
            continue
        row = leftover_row(host, appid, names, stats, live_prefixes)
        if row is not None:
            rows.append(row)
    return rows


def orphaned_leftovers(host: GameListModel) -> list[dict[str, object]]:
    """Profiles, logs and history of games with no live config."""
    try:
        return leftover_rows(
            host,
        )
    except Exception as e:
        log.warning("orphanedLeftovers failed: %s", e)
        return []


def leftover_data(host: GameListModel, appids: Iterable[str]) -> list[dict[str, object]]:
    """Cleanup rows for just-removed appids (prefix captured before)."""
    try:
        return leftover_rows(host, appids)
    except Exception as e:
        log.warning("leftoverData(%s) failed: %s", appids, e)
        return []


def clean_game_files(appid: str) -> bool:
    """Delete profiles, the per-game session log and the Proton logs."""
    touched = False
    for target in (
        (xdg.app_config_dir() / "profiles" / xdg.safe_stem(appid)),
        xdg.game_log_file(appid),
    ):
        try:
            if target.is_dir():
                shutil.rmtree(target)
                touched = True
            elif target.exists():
                target.unlink()
                touched = True
        except Exception as e:
            log.warning("cleanLeftovers(%s) %s: %s", appid, target, e)
    game_dir = xdg.games_log_dir() / xdg.safe_stem(appid)
    try:
        if game_dir.is_dir():
            shutil.rmtree(game_dir)
            touched = True
    except Exception as e:
        log.warning("cleanLeftovers(%s) logs: %s", appid, e)
    try:
        if config_history.forget(appid):
            touched = True
    except Exception as e:
        log.warning("cleanLeftovers(%s) config history: %s", appid, e)
    return touched


def clean_game_cache(appid: str) -> bool:
    """Delete cached artwork, ProtonDB, release-date and metadata entries."""
    touched = False
    try:
        if artmod.clear_cache(appid):
            touched = True
    except Exception as e:
        log.warning("cleanLeftovers(%s) artwork: %s", appid, e)
    for name in cache_budget.provider_dirs():
        try:
            cached = xdg.app_cache_dir() / name / f"{xdg.safe_stem(appid)}.json"
            if cached.is_file():
                cached.unlink()
                touched = True
        except Exception as e:
            log.warning("cleanLeftovers(%s) %s cache: %s", appid, name, e)
    try:
        if installmod.forget(appid):
            touched = True
    except Exception as e:
        log.warning("cleanLeftovers(%s) install size: %s", appid, e)
    return touched


def clean_game_leftovers(appid: str) -> bool:
    """Delete profiles, session log, Proton logs, history and cached art."""
    touched = clean_game_files(appid)
    if clean_game_cache(appid):
        touched = True
    try:
        if histmod.clear_appid(xdg.log_file(), appid):
            touched = True
    except Exception as e:
        log.warning("cleanLeftovers(%s) history: %s", appid, e)
    return touched


def clean_leftovers(
    host: GameListModel, appids: Iterable[str], delete_prefixes: bool = False
) -> int:
    """Delete profiles, logs, history and (optionally) the prefix.

    Prefixes go in a worker; when one is queued the call returns -1
    and ``leftoversCleaned`` reports the final game count.
    """
    live_prefixes = host._live_prefixes()
    touched: set[str] = set()
    prefixes: list[tuple[str, str]] = []
    for appid in [str(a) for a in appids]:
        if clean_game_leftovers(appid):
            touched.add(appid)
        if delete_prefixes:
            prefix = host._owned_prefix_target(appid, live_prefixes)
            if prefix:
                prefixes.append((appid, prefix))
    host._removed_prefixes.clear()
    host._removed_names.clear()
    host.refresh()
    if not prefixes:
        return len(touched)
    threading.Thread(
        target=host._clean_prefixes_worker, args=(touched, prefixes), daemon=True
    ).start()
    return -1


def cache_usage() -> dict[str, int]:
    """Byte totals for the artwork and provider caches (best effort).

    Artwork is the downloadable grids; manual is the user-picked slots
    (exempt from the budget); providers is the ProtonDB, release-date
    and metadata JSON caches. Runtime archives waiting in the cache
    dir are a separate, already-reported total.
    """
    base = xdg.app_cache_dir()
    provider_dirs = cache_budget.provider_dirs()
    return {
        "artwork": steammod.dir_size(base / "grids"),
        "manual": steammod.dir_size(base / "artwork"),
        "providers": sum(steammod.dir_size(base / name) for name in provider_dirs),
    }


def cache_info(host: GameListModel) -> dict[str, int]:
    """Last computed cache totals; every call re-walks in the background.

    ``dir_size`` can touch thousands of files, so the preferences page
    must never wait for it: return the last known totals (zeros first
    time) and let the walk report fresh numbers through
    ``cacheInfoReady`` — reopening Preferences never shows stale ones.
    """
    request_cache_info(host)
    return (
        dict(host._cache_info)
        if host._cache_info is not None
        else {"artwork": 0, "manual": 0, "providers": 0}
    )


def request_cache_info(host: GameListModel) -> None:
    if host._cache_info_busy:
        return
    host._cache_info_busy = True
    threading.Thread(target=cache_info_worker, args=(host,), daemon=True).start()


def cache_info_worker(host: GameListModel) -> None:
    try:
        usage = cache_usage()
    except Exception as e:
        log.debug("cache_info failed: %s", e)
        usage = {"artwork": 0, "manual": 0, "providers": 0}
    host._cache_info = usage
    host._cache_info_busy = False
    try:
        host.cacheInfoReady.emit(usage["artwork"], usage["manual"], usage["providers"])
    except Exception:
        pass
