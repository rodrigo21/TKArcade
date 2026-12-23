# pyright: strict
# pyright: reportPrivateUsage=false
"""Global profiles and preference persistence for the GUI.

Split from model.py: the GameListModel slots delegate here with the
model as host (configs are read/written through cfgmod directly).
"""

from __future__ import annotations

import functools
import logging
import threading
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from .model import GameListModel

from .. import config as cfgmod
from .. import config_history
from .. import steam as steammod

log = logging.getLogger("tkarcade.kirigami")


def global_profiles(host: GameListModel) -> list[str]:
    """Profile names for the selector: Default first."""
    try:
        names = cfgmod.list_global_profiles()
    except Exception as e:
        log.warning("globalProfiles failed: %s", e)
        names = []
    return ["Default"] + names


def load_profile_editor(host: GameListModel, name: str) -> dict[str, object]:
    """Form fields for a global profile (Default is defaults.toml)."""
    name = str(name or "").strip()
    if not name or name.casefold() == "default":
        return host.loadDefaults()
    try:
        cfg = cfgmod.load_global_profile(name)
    except cfgmod.ConfigVersionError as e:
        log.error("profile %s needs a newer app: %s", name, e)
        return {
            "newer": True,
            "load_warning": (
                f"This Profile Was Written by a Newer TKArcade ({e}). Saving Now Will Downgrade It."
            ),
        }
    except Exception as e:
        log.warning("loadProfileEditor(%s) failed: %s", name, e)
        return {}
    data = host._game_to_map(cfg, "")
    err = cfgmod.toml_error(cfgmod.global_profile_file(name))
    if err:
        data["load_warning"] = (
            "The Saved Profile Could Not Be Read (Invalid TOML): "
            f"{err}\nShowing Built-In Defaults Instead. Saving Will Overwrite the File."
        )
    return data


def save_profile_editor(
    host: GameListModel, name: str, values: Mapping[str, object] | None
) -> bool:
    """Persist a global profile, or the Default template."""
    name = str(name or "").strip()
    if not name or name.casefold() == "default":
        return host.saveDefaults(values)
    try:
        cfg = cfgmod.GameConfig()
        host._apply_map(cfg, dict(values or {}))
        cfgmod.save_global_profile(name, cfg)
    except Exception as e:
        log.warning("saveProfileEditor(%s) failed: %s", name, e)
        return False
    return True


def global_profile_exists(host: GameListModel, name: str) -> bool:
    try:
        wanted = str(name or "").strip()
        return wanted != "" and wanted in cfgmod.list_global_profiles()
    except Exception:
        return False


def game_profile(host: GameListModel, appid: str) -> str:
    """The profile last applied to a game (provenance marker)."""
    try:
        return cfgmod.load(appid).general.profile
    except Exception:
        return ""


def profile_diff(host: GameListModel, appid: str, profile: str) -> list[dict[str, object]]:
    """Shareable fields with the game and profile values."""
    try:
        cfg = cfgmod.load(appid)
        name = str(profile or "").strip()
        wanted = (
            cfgmod.load_defaults()
            if not name or name.casefold() == "default"
            else cfgmod.load_global_profile(name)
        )
        rows = cfgmod.profile_field_diff(cfg, wanted)
        if steammod.is_steam_id(appid):
            rows = [row for row in rows if row["group"] != "runtime"]
        if not name or name.casefold() == "default":
            rows = [row for row in rows if row["group"] != "details"]
        return rows
    except Exception as e:
        log.warning("profileDiff(%s) failed: %s", appid, e)
        return []


def profile_group_fields(host: GameListModel, groups: Iterable[str]) -> list[str]:
    try:
        return cfgmod.profile_group_fields(groups)
    except Exception:
        return []


def apply_profile_to_games(
    host: GameListModel, appids: Iterable[str] | None, profile: str, keys: Iterable[str] | None
) -> str:
    """Copy the chosen fields from a profile into the given games."""
    name = str(profile or "").strip() or "Default"
    try:
        wanted = (
            cfgmod.load_defaults()
            if name.casefold() == "default"
            else cfgmod.load_global_profile(name)
        )
    except Exception as e:
        log.warning("applyProfileToGames(%s) failed: %s", name, e)
        return "Could Not Read the Profile."
    targets: list[tuple[str, list[str]]] = []
    for appid in [str(a) for a in appids or []]:
        try:
            cfg = cfgmod.load(appid)
            use = list(keys or [])
            if steammod.is_steam_id(appid):
                use = [key for key in use if not str(key).startswith("runtime.")]
            cfgmod.apply_profile_fields(cfg, wanted, use, name=name)
        except Exception as e:
            log.warning("applyProfileToGames(%s) failed: %s", appid, e)
            return f"Could Not Apply the Profile to {appid}."
        targets.append((appid, use))
    try:
        for appid, use in targets:
            config_history.snapshot(appid, "before-profile")
            cfgmod.update(
                appid,
                functools.partial(_apply_profile_fields, wanted=wanted, keys=use, name=name),
            )
    except Exception as e:
        log.warning("applyProfileToGames(%s) save failed: %s", name, e)
        return "Could Not Save Every Game; Some May Be Unchanged."
    host.refresh()
    return f"Applied Profile '{name}' to {len(targets)} Game(s)."


def _apply_profile_fields(
    cfg: cfgmod.GameConfig, *, wanted: cfgmod.GameConfig, keys: list[str], name: str
) -> bool:
    cfgmod.apply_profile_fields(cfg, wanted, keys, name=name)
    return True


def rename_global_profile(host: GameListModel, old: str, new: str) -> bool:
    return cfgmod.rename_global_profile(old, new) == ""


def delete_global_profile(host: GameListModel, name: str) -> bool:
    name = str(name or "").strip()
    if not name or name.casefold() == "default":
        return False
    try:
        cfgmod.delete_global_profile(name)
    except Exception as e:
        log.warning("deleteGlobalProfile(%s) failed: %s", name, e)
        return False
    return True


def import_library_profile(
    host: GameListModel, source: str, keys: Iterable[str], profile: str, groups: Iterable[str]
) -> str:
    """Import with a global profile applied to the new games."""
    report, _created = host._library_import_report(
        source, list(keys or []), str(profile or ""), list(groups or [])
    )
    host.refresh()
    return report


def start_library_import_profile(
    host: GameListModel, source: str, keys: Iterable[str], profile: str, groups: Iterable[str]
) -> None:
    """Import with a profile on a worker; finished via the signal."""
    source = str(source or "")
    if source in host._library_busy:
        return
    host._library_busy.add(source)
    threading.Thread(
        target=host._library_import_worker,
        args=(source, list(keys or []), str(profile or ""), list(groups or [])),
        daemon=True,
    ).start()


def import_profile(profile: str) -> tuple[cfgmod.GameConfig | None, str]:
    """(config, name) for the import profile; Default means no overlay."""
    name = str(profile or "").strip()
    if not name or name.casefold() == "default":
        return None, ""
    try:
        return cfgmod.load_global_profile(name), name
    except Exception as e:
        log.warning("importProfile(%s) failed: %s", name, e)
        return None, ""


def load_prefs(host: GameListModel) -> dict[str, object]:
    """App preferences for the QML form."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return {}
    return {
        "showPreview": bool(prefs.show_preview),
        "libraryBackdrop": bool(prefs.library_backdrop),
        "backgroundPreview": bool(prefs.background_preview),
        "infoPanel": bool(prefs.info_panel),
        "backdropVisibility": int(prefs.backdrop_visibility),
        "backdropBold": bool(prefs.backdrop_bold),
        "libraryView": str(prefs.library_view),
        "listArt": str(prefs.list_art),
        "cardColumns": int(prefs.card_columns),
        "showDependencyStatus": bool(prefs.show_dependency_status),
        "trashDays": int(prefs.trash_days),
        "cacheBudgetMb": int(prefs.cache_budget_mb),
        "trayEnable": bool(prefs.tray_enable),
        "trayIcon": str(prefs.tray_icon),
        "minimizeToTray": bool(prefs.minimize_to_tray),
        "closeToTray": bool(prefs.close_to_tray),
        "closeToTrayOnGameStart": bool(prefs.close_to_tray_on_game_start),
        "trayQuickLaunch": bool(prefs.tray_quick_launch),
        "trayQuickCount": int(prefs.tray_quick_count),
        "sgdbApiKey": str(prefs.sgdb_api_key),
        "igdbClientId": str(prefs.igdb_client_id),
        "igdbClientSecret": str(prefs.igdb_client_secret),
        "artworkSource": str(prefs.artwork_source),
        "artworkFormat": str(prefs.artwork_format),
        "artworkQuality": int(prefs.artwork_quality),
        "hideExplicitArtwork": bool(prefs.hide_explicit_artwork),
        "language": str(prefs.language),
        "prefixBase": str(prefs.prefix_base),
        "wineVersions": str(prefs.wine_versions),
        "wineDefault": str(prefs.wine_default),
        "protonDefault": str(prefs.proton_default),
        "dxvkDefault": str(prefs.dxvk_default),
        "vkd3dDefault": str(prefs.vkd3d_default),
        "dxvkSource": str(prefs.dxvk_source),
        "vkd3dSource": str(prefs.vkd3d_source),
        "downloadMirror": str(prefs.download_mirror),
        "webBrowser": str(prefs.web_browser),
    }


def save_library_view(host: GameListModel, view: str, list_art: str, columns: int) -> bool:
    """Persist the library view state as it changes (not a dialog)."""
    try:
        prefs = cfgmod.load_preferences()
        prefs.library_view = view if view in ("list", "cards") else "list"
        prefs.list_art = list_art if list_art in ("icon", "banner") else "icon"
        prefs.card_columns = max(2, min(6, int(columns)))
        cfgmod.save_preferences(prefs)
        return True
    except Exception as e:
        log.warning("saveLibraryView failed: %s", e)
        return False


def save_prefs(host: GameListModel, values: Mapping[str, object] | None) -> bool:
    """Persist app preferences from the QML form."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return False
    try:
        source: Mapping[str, object] = values or {}
        get = source.get
        prefs.show_preview = bool(get("showPreview", prefs.show_preview))
        prefs.library_backdrop = bool(get("libraryBackdrop", prefs.library_backdrop))
        prefs.background_preview = bool(get("backgroundPreview", prefs.background_preview))
        prefs.info_panel = bool(get("infoPanel", prefs.info_panel))
        prefs.backdrop_visibility = cfgmod.clean_backdrop_visibility(
            get("backdropVisibility", prefs.backdrop_visibility)
        )
        prefs.backdrop_bold = bool(get("backdropBold", prefs.backdrop_bold))
        prefs.show_dependency_status = bool(
            get("showDependencyStatus", prefs.show_dependency_status)
        )
        prefs.trash_days = cfgmod.clamp_trash_days(get("trashDays", prefs.trash_days))
        prefs.cache_budget_mb = cfgmod.clamp_cache_budget_mb(
            get("cacheBudgetMb", prefs.cache_budget_mb)
        )
        prefs.tray_enable = bool(get("trayEnable", prefs.tray_enable))
        prefs.tray_icon = str(get("trayIcon", prefs.tray_icon))
        prefs.minimize_to_tray = bool(get("minimizeToTray", prefs.minimize_to_tray))
        prefs.close_to_tray = bool(get("closeToTray", prefs.close_to_tray))
        prefs.close_to_tray_on_game_start = bool(
            get("closeToTrayOnGameStart", prefs.close_to_tray_on_game_start)
        )
        prefs.tray_quick_launch = bool(get("trayQuickLaunch", prefs.tray_quick_launch))
        prefs.tray_quick_count = max(
            1,
            min(10, int(cast("int | float | str", get("trayQuickCount", prefs.tray_quick_count)))),
        )
        prefs.sgdb_api_key = str(get("sgdbApiKey", prefs.sgdb_api_key))
        prefs.igdb_client_id = str(get("igdbClientId", prefs.igdb_client_id)).strip()
        prefs.igdb_client_secret = str(get("igdbClientSecret", prefs.igdb_client_secret)).strip()
        pref_source = str(get("artworkSource", prefs.artwork_source)).strip()
        prefs.artwork_source = cfgmod.normalize_artwork_provider(pref_source) or "steam"
        prefs.artwork_format = cfgmod.normalize_artwork_format(
            get("artworkFormat", prefs.artwork_format)
        )
        prefs.artwork_quality = cfgmod.clean_artwork_quality(
            get("artworkQuality", prefs.artwork_quality)
        )
        prefs.hide_explicit_artwork = bool(get("hideExplicitArtwork", prefs.hide_explicit_artwork))
        lang = str(get("language", prefs.language)).strip() or "system"
        prefs.language = lang
        prefs.prefix_base = str(get("prefixBase", prefs.prefix_base)).strip()
        prefs.wine_versions = cfgmod.clean_wine_versions(get("wineVersions", prefs.wine_versions))
        prefs.wine_default = str(get("wineDefault", prefs.wine_default)).strip()
        prefs.proton_default = str(get("protonDefault", prefs.proton_default)).strip()
        prefs.dxvk_default = str(get("dxvkDefault", prefs.dxvk_default)).strip()
        prefs.vkd3d_default = str(get("vkd3dDefault", prefs.vkd3d_default)).strip()
        prefs.dxvk_source = str(get("dxvkSource", prefs.dxvk_source)).strip()
        prefs.vkd3d_source = str(get("vkd3dSource", prefs.vkd3d_source)).strip()
        prefs.download_mirror = cfgmod.clean_download_mirror(
            get("downloadMirror", prefs.download_mirror)
        )
        prefs.web_browser = str(get("webBrowser", prefs.web_browser)).strip()
        cfgmod.save_preferences(prefs)
    except Exception as e:
        log.warning("savePrefs failed: %s", e)
        return False
    refresher = host.tray_refresher
    if callable(refresher):
        try:
            host.setTrayActive(bool(refresher()))
        except Exception as e:
            log.warning("tray refresh failed: %s", e)
    return True


def drawer_mode(host: GameListModel) -> str:
    """Persisted Kirigami drawer mode (overlay|collapsible)."""
    try:
        return cfgmod.load_preferences().drawer_mode
    except Exception:
        return "collapsible"


def save_drawer_mode(host: GameListModel, mode: str) -> None:
    """Persist the drawer mode (best effort, never raises)."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        prefs = cfgmod.Preferences()
    prefs.drawer_mode = mode if mode in ("overlay", "collapsible") else "collapsible"
    try:
        cfgmod.save_preferences(prefs)
    except Exception as e:
        log.warning("saveDrawerMode failed: %s", e)


def drawer_collapsed(host: GameListModel) -> bool:
    """Persisted collapsible-drawer state (open by default is False)."""
    try:
        return bool(cfgmod.load_preferences().drawer_collapsed)
    except Exception:
        return True


def save_drawer_collapsed(host: GameListModel, collapsed: bool) -> None:
    """Persist the collapsible-drawer state (best effort)."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        prefs = cfgmod.Preferences()
    prefs.drawer_collapsed = bool(collapsed)
    try:
        cfgmod.save_preferences(prefs)
    except Exception as e:
        log.warning("saveDrawerCollapsed failed: %s", e)


def drawer_width(host: GameListModel) -> int:
    """Persisted sidebar width in grid units (0 = the built-in default)."""
    try:
        return cfgmod.clamp_drawer_width(cfgmod.load_preferences().drawer_width)
    except Exception:
        return 0


def save_drawer_width(host: GameListModel, units: int) -> None:
    """Persist a dragged sidebar width (best effort)."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        prefs = cfgmod.Preferences()
    prefs.drawer_width = cfgmod.clamp_drawer_width(units)
    try:
        cfgmod.save_preferences(prefs)
    except Exception as e:
        log.warning("saveDrawerWidth failed: %s", e)
