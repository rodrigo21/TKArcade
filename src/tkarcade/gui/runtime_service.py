# pyright: strict
# pyright: reportPrivateUsage=false
"""Runtime archives and version management for the GUI.

Split from model.py: the GameListModel slots delegate here with the
model as host (archive signals and busy flags stay on the model).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from .. import presets as presetsmod
    from .model import GameListModel

import functools
import io
import logging
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, cast

from .. import config as cfgmod
from .. import graphics as graphicsmod
from .. import running, runtimes, xdg
from .. import runtime_archives as archivesmod
from .. import steam as steammod
from .. import winetricks as wtmod
from ..backends import split_args

log = logging.getLogger("tkarcade.kirigami")

#: Wine-version probe cache: (path, mtime) -> version text.
_WINE_VERSION_CACHE: dict[tuple[str, float], str] = {}
#: Keys a background thread is probing right now (one probe per binary).
_WINE_PROBING: set[tuple[str, float]] = set()


def wine_version(path: str) -> str:
    """`wine --version` for one manager row (cached by binary + mtime)."""
    if not path:
        return ""
    key = _version_key(path)
    if key is None:
        return ""
    if key in _WINE_VERSION_CACHE:
        return _WINE_VERSION_CACHE[key]
    text = ""
    try:
        done = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=1.5)
        lines = (done.stdout or done.stderr or "").strip().splitlines()
        text = lines[0].strip() if lines else ""
    except (OSError, subprocess.SubprocessError):
        text = ""
    _WINE_VERSION_CACHE[key] = text
    return text


def _version_key(path: str) -> tuple[str, float] | None:
    try:
        return (path, os.stat(path).st_mtime)
    except OSError:
        return None


def _cached_version(path: str) -> str:
    """Cached version text, starting a probe off the GUI thread when cold."""
    if not path:
        return ""
    key = _version_key(path)
    if key is None:
        return ""
    text = _WINE_VERSION_CACHE.get(key)
    if text is not None:
        return text
    if key not in _WINE_PROBING:
        _WINE_PROBING.add(key)
        threading.Thread(target=_probe_version, args=(path, key), daemon=True).start()
    return ""


def _probe_version(path: str, key: tuple[str, float]) -> None:
    """Worker: fill the cache; the next open reads it without a freeze."""
    try:
        wine_version(path)
    finally:
        _WINE_PROBING.discard(key)


def wine_version_rows(_host: GameListModel) -> list[dict[str, object]]:
    """Wine manager rows: PATH first, then the configured entries."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return []
    path = runtimes.wine_path()
    rows: list[dict[str, object]] = [
        {
            "name": "",
            "path": path,
            "version": _cached_version(path),
            "ok": bool(path),
            "default": not str(prefs.wine_default or "").strip(),
        }
    ]
    default = str(prefs.wine_default or "").strip().casefold()
    rows += cast(
        "list[dict[str, object]]",
        [
            {
                "name": entry.name,
                "path": entry.path,
                "version": _cached_version(entry.path) if entry.ok else "",
                "ok": entry.ok,
                "default": entry.name.casefold() == default,
            }
            for entry in runtimes.wine_versions(prefs.wine_versions)
        ],
    )
    return rows


def add_wine_version(host: GameListModel, path: str) -> str:
    """Append a Wine binary to the managed list ("" = saved)."""
    resolved = runtimes.wine_executable(str(path or "").strip())
    if not resolved:
        return "Not an Executable Wine Binary."
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return "Could Not Load Preferences."
    pairs = cfgmod.parse_wine_versions(prefs.wine_versions)
    real = os.path.realpath(resolved)
    for name, stored in pairs:
        if os.path.realpath(runtimes.wine_executable(stored) or stored) == real:
            return f"{name} Is Already in the List."
    pairs.append((cfgmod.wine_entry_name(resolved, [n for n, _ in pairs]), resolved))
    prefs.wine_versions = cfgmod.format_wine_versions(pairs)
    cfgmod.save_preferences(prefs)
    return ""


def remove_wine_version(host: GameListModel, name: str) -> str:
    """Drop one entry ("" = saved); the default falls back to PATH."""
    wanted = str(name or "").strip().casefold()
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return "Could Not Load Preferences."
    pairs = cfgmod.parse_wine_versions(prefs.wine_versions)
    kept = [(n, p) for n, p in pairs if n.casefold() != wanted]
    if len(kept) == len(pairs):
        return "Not in the List."
    prefs.wine_versions = cfgmod.format_wine_versions(kept)
    if str(prefs.wine_default or "").strip().casefold() == wanted:
        prefs.wine_default = ""
    cfgmod.save_preferences(prefs)
    return ""


def rename_wine_version(host: GameListModel, name: str, new_name: str) -> str:
    """Rename one entry and every game that selects it ("" = saved)."""
    old = str(name or "").strip()
    clean = re.sub(r"[=:]", "-", str(new_name or "").strip()).strip()
    if not old or not clean:
        return "The Name Cannot Be Empty."
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return "Could Not Load Preferences."
    pairs = cfgmod.parse_wine_versions(prefs.wine_versions)
    if not any(n.casefold() == old.casefold() for n, _ in pairs):
        return "Not in the List."
    if any(n.casefold() == clean.casefold() and n.casefold() != old.casefold() for n, _ in pairs):
        return f"{clean} Is Already in the List."
    prefs.wine_versions = cfgmod.format_wine_versions(
        [(clean, path) if n.casefold() == old.casefold() else (n, path) for n, path in pairs]
    )
    if str(prefs.wine_default or "").strip().casefold() == old.casefold():
        prefs.wine_default = clean
    cfgmod.save_preferences(prefs)
    rename_wine_in_games(old, clean)
    return ""


def _rename_wine_tool(cfg: cfgmod.GameConfig, old: str, new: str) -> bool:
    if cfg.runtime.type != "wine":
        return False
    if cfg.runtime.tool.strip().casefold() != old.casefold():
        return False
    cfg.runtime.tool = new
    return True


def rename_wine_in_games(old: str, new: str) -> None:
    """Keep [runtime] tool pointing at the entry after a rename."""
    for appid in cfgmod.list_appids():
        try:
            cfgmod.update(appid, functools.partial(_rename_wine_tool, old=old, new=new))
        except Exception as e:
            log.warning("renameWineInGames(%s) failed: %s", appid, e)


def set_wine_default(host: GameListModel, name: str) -> str:
    """Mark one entry as the default ("" = Wine from PATH)."""
    wanted = str(name or "").strip()
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return "Could Not Load Preferences."
    if wanted:
        names = {n.casefold() for n, _ in cfgmod.parse_wine_versions(prefs.wine_versions)}
        if wanted.casefold() not in names:
            return "Not in the List."
    prefs.wine_default = wanted
    cfgmod.save_preferences(prefs)
    return ""


def runtime_options(host: GameListModel, appid: str) -> dict[str, object]:
    """Global runtime choices and discovered Proton installs for the dialog."""
    prefs = cfgmod.load_preferences()
    protons = runtimes.proton_installs()
    default_proton = runtimes.pick_proton(protons, prefs.proton_default)
    default_prefix = ""
    if appid:
        try:
            cfg = cfgmod.load(appid)
            default_prefix = os.fspath(
                cfgmod.prefix_dir(
                    appid,
                    "",
                    prefs.prefix_base,
                    cfg.runtime.prefix_name,
                    cfg.general.name,
                )
            )
        except Exception:
            default_prefix = ""
    return {
        "wine": runtimes.wine_binary(prefs.wine_default, prefs.wine_versions),
        "wine_default": str(prefs.wine_default or ""),
        "wine_versions": [
            {"name": entry.name, "path": entry.path, "ok": entry.ok}
            for entry in runtimes.wine_versions(prefs.wine_versions)
        ],
        "prefix_base": str(prefs.prefix_base or ""),
        "default_prefix": default_prefix,
        "protons": [{"name": p.name, "path": os.fspath(p.path)} for p in protons],
        "proton_default": default_proton.name if default_proton is not None else "",
    }


def proton_version_rows(host: GameListModel) -> list[dict[str, object]]:
    """Proton manager rows: discovered builds, system first."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return []
    installed = runtimes.proton_installs()
    chosen = runtimes.pick_proton(installed, prefs.proton_default)
    return [
        {
            "name": install.name,
            "path": os.fspath(install.path),
            "default": bool(chosen is not None and install.path == chosen.path),
        }
        for install in installed
    ]


def set_proton_default(host: GameListModel, name: str) -> str:
    """Mark one discovered build as the preselected one ("" = the first)."""
    wanted = str(name or "").strip()
    if wanted:
        names = {install.name.casefold() for install in runtimes.proton_installs()}
        if wanted.casefold() not in names:
            return "Not Installed."
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return "Could Not Load Preferences."
    prefs.proton_default = wanted
    cfgmod.save_preferences(prefs)
    return ""


def open_proton_manager(host: GameListModel) -> str:
    """Open ProtonPlus, else ProtonUp-Qt, detached from the GUI."""
    for exe in ("protonplus", "protonup-qt"):
        found = shutil.which(exe)
        if not found:
            continue
        try:
            subprocess.Popen(
                [found],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as e:
            log.warning("proton manager launch failed: %s", e)
            return f"Could Not Start {os.path.basename(found)}."
        return ""
    return "ProtonPlus or ProtonUp-Qt Was Not Found."


def proton_flavor(host: GameListModel, appid: str) -> tuple[bool, str]:
    """(known, flavor) of the Proton the game would launch with.

    ``known`` is False only when the mapping cannot be read (Steam
    game with no compat-tool mapping, unreadable config): the caller
    keeps offering the preset, as before. A local Wine/native game
    (or umu without a Proton) is known to have none.
    """
    from .. import proton as protonmod

    if steammod.is_steam_id(appid):
        try:
            tool = protonmod.compat_tool_name(appid) or ""
        except Exception:
            tool = ""
        return (bool(tool), protonmod.flavor(tool) if tool else "")
    try:
        cfg = cfgmod.load(appid)
    except Exception:
        return (False, "")
    if cfg.runtime.type != "umu":
        return (True, "")
    try:
        install = host._wine_env(cfg)[2]
    except Exception:
        install = None
    if install is None:
        return (True, "")
    return (True, protonmod.flavor(install.name))


def graphics_state(host: GameListModel, appid: str) -> dict[str, object]:
    """Installed layers (marker) and the installed versions per layer."""
    kick_archive_sync(
        host,
    )
    prefs = cfgmod.load_preferences()
    prefix = None
    if appid:
        try:
            cfg = cfgmod.load(appid)
            target = cfgmod.prefix_target(appid, cfg, prefs)
            prefix = target.wineprefix if target is not None else None
        except Exception:
            prefix = None
    available: dict[str, str] = {}
    versions: dict[str, list[str]] = {}
    defaults: dict[str, str] = {}
    for kind in ("dxvk", "vkd3d"):
        found = runtimes.graphics_versions(kind)
        versions[kind] = [v.name for v in found]
        chosen = graphicsmod.selected_version(kind, prefs)
        defaults[kind] = chosen if chosen in versions[kind] else ""
        available[kind] = (
            chosen if chosen in versions[kind] else (versions[kind][0] if versions[kind] else "")
        )
    return {
        "prefix": os.fspath(prefix) if prefix is not None else "",
        "installed": graphicsmod.installed(prefix) if prefix is not None else {},
        "available": available,
        "defaults": defaults,
        "versions": versions,
    }


def remove_graphics(host: GameListModel, appid: str) -> str:
    """Delete the graphics files TKArcade copied into the prefix ('' = ok)."""
    if not appid:
        return "Choose a Game First."
    try:
        cfg = cfgmod.load(appid)
    except Exception as e:
        return f"Could Not Read the Config: {e}"
    prefs = cfgmod.load_preferences()
    target = cfgmod.prefix_target(appid, cfg, prefs)
    prefix = target.wineprefix if target is not None else None
    if prefix is None:
        return "No Prefix for This Game."
    removed, warnings = graphicsmod.uninstall(prefix)
    log.info("graphics: removed %d file(s) from %s", removed, prefix)
    host.refresh()
    return warnings[0] if warnings else ""


def runtime_archive_dirs(host: GameListModel) -> dict[str, str]:
    """Where downloads land and where dropped archives are picked up."""
    return {
        "managed": os.fspath(xdg.runtimes_dir()),
        "cache": os.fspath(xdg.archives_cache_dir()),
    }


def runtime_versions(host: GameListModel, kind: str) -> list[dict[str, object]]:
    """Managed versions of one layer with their recorded source."""
    if kind not in runtimes.GRAPHICS_DLLS:
        return []
    prefs = cfgmod.load_preferences()
    default = str(prefs.dxvk_default if kind == "dxvk" else prefs.vkd3d_default).strip()
    managed = xdg.runtimes_dir() / kind
    system_roots = {path.resolve() for path in runtimes.system_graphics_roots(kind)}
    known = archivesmod.sources()
    out: list[dict[str, object]] = []
    for version in runtimes.graphics_versions(kind):
        source = known.get(f"{kind}/{version.name}", {})
        root = version.root.resolve()
        system = root in system_roots or root.parent in system_roots
        external = system or managed.resolve() not in root.parents
        origin = "system" if system else ("external" if external else "")
        out.append(
            {
                "name": version.name,
                "origin": origin or str(source.get("origin") or ""),
                "repo": str(source.get("repo") or ""),
                "tag": str(source.get("tag") or ""),
                "url": str(source.get("url") or ""),
                "external": external,
                "system": system,
                "default": version.name == default,
            }
        )
    return out


def graphics_source(host: GameListModel, kind: str) -> str:
    """Stored source id for a layer (preset id or custom:owner/repo)."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return "official"
    return str(prefs.dxvk_source if kind == "dxvk" else prefs.vkd3d_source)


def set_graphics_source(host: GameListModel, kind: str, source: str, repo: str = "") -> str:
    """Store the manager's source picker ("" = saved)."""
    if kind not in runtimes.GRAPHICS_DLLS:
        return "Unknown Runtime Layer."
    value = cfgmod.graphics_source_value(kind, source, repo)
    if str(source or "").strip() == "custom" and not value.startswith("custom:"):
        return "Enter a GitHub owner/repo."
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return "Could Not Load Preferences."
    if kind == "dxvk":
        prefs.dxvk_source = value
    else:
        prefs.vkd3d_source = value
    cfgmod.save_preferences(prefs)
    return ""


def set_graphics_default(host: GameListModel, kind: str, name: str) -> str:
    """Mark one installed version as the layer default ("" = newest)."""
    if kind not in runtimes.GRAPHICS_DLLS:
        return "Unknown Runtime Layer."
    wanted = str(name or "").strip()
    if wanted:
        names = {v.name for v in runtimes.graphics_versions(kind)}
        if wanted not in names:
            return "Not Installed."
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return "Could Not Load Preferences."
    if kind == "dxvk":
        prefs.dxvk_default = wanted
    else:
        prefs.vkd3d_default = wanted
    cfgmod.save_preferences(prefs)
    return ""


def graphics_folders(host: GameListModel, kind: str) -> list[str]:
    """Extra version roots registered for a layer."""
    return cfgmod.external_dirs(kind)


def add_graphics_folder(host: GameListModel, kind: str, path: str) -> str:
    """Register a directory holding versions TKArcade did not install."""
    return cfgmod.add_external_dir(kind, path)


def remove_graphics_folder(host: GameListModel, kind: str, path: str) -> str:
    """Forget a registered root; the files stay where they are."""
    return cfgmod.remove_external_dir(kind, path)


def runtime_repo(host: GameListModel, kind: str) -> str:
    """GitHub owner/repo behind the layer's source picker ("" = official)."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return ""
    source = prefs.dxvk_source if kind == "dxvk" else prefs.vkd3d_source
    return runtimes.graphics_repo(source)


def fetch_runtime_releases(host: GameListModel, kind: str) -> None:
    """List installable releases for a layer off the GUI thread."""
    if kind not in runtimes.GRAPHICS_DLLS:
        host.runtimeReleases.emit(str(kind), [], "Unknown Runtime Layer.")
        return
    repo = runtime_repo(host, kind)
    threading.Thread(target=releases_worker, args=(host, kind, repo), daemon=True).start()


def releases_worker(host: GameListModel, kind: str, repo: str) -> None:
    try:
        rows = [
            {
                "tag": str(item.get("tag") or ""),
                "name": str(item.get("name") or ""),
                "url": str(item.get("url") or ""),
                "size": int(cast("int | float | str", item.get("size") or 0)),
                "digest": str(item.get("digest") or ""),
                "prerelease": bool(item.get("prerelease")),
            }
            for item in archivesmod.releases(kind, repo=repo)
        ]
        message = ""
    except Exception as e:
        rows, message = [], str(e)
    host.runtimeReleases.emit(kind, rows, message)


def begin_archive(host: GameListModel, kind: str) -> bool:
    """Claim the per-layer install slot (False = one is already running)."""
    with host._archive_lock:
        if kind in host._archive_busy:
            return False
        host._archive_busy.add(kind)
    return True


def run_archive(
    host: GameListModel, kind: str, work: Callable[[Callable[[str], None]], str]
) -> None:
    """Run one install worker off the GUI thread."""
    threading.Thread(target=archive_worker, args=(host, kind, work), daemon=True).start()


def archive_worker(
    host: GameListModel, kind: str, work: Callable[[Callable[[str], None]], str]
) -> None:
    try:
        with host._archive_work_lock:
            message = work(lambda text: host.archiveProgress.emit(kind, text))
    except Exception as e:  # never kill the signal path on a helper bug
        message = f"{kind} download failed: {e}"
    with host._archive_lock:
        host._archive_busy.discard(kind)
    host.archiveFinished.emit(kind, message)
    if not message:
        host.archivesChanged.emit()


def download_latest_graphics(host: GameListModel, kind: str) -> None:
    """Download and install the latest release off the GUI thread."""
    if kind not in runtimes.GRAPHICS_DLLS:
        host.archiveFinished.emit(str(kind), "Unknown Runtime Layer.")
        return
    if not begin_archive(host, kind):
        return
    host.archiveProgress.emit(kind, "Checking the Latest Release…")
    repo = runtime_repo(host, kind)
    run_archive(host, kind, lambda say: archivesmod.download_latest(kind, progress=say, repo=repo))


def install_runtime_release(host: GameListModel, kind: str, asset: object) -> None:
    """Install one release the manager listed."""
    if kind not in runtimes.GRAPHICS_DLLS:
        host.archiveFinished.emit(str(kind), "Unknown Runtime Layer.")
        return
    release: dict[str, object] = (
        {
            key: cast("dict[str, object]", asset).get(key, "")
            for key in ("name", "url", "size", "digest", "tag")
        }
        if isinstance(asset, dict)
        else {}
    )
    if not str(release.get("url") or ""):
        host.archiveFinished.emit(str(kind), "Choose a Release First.")
        return
    if not begin_archive(host, kind):
        return
    repo = runtime_repo(host, kind)
    run_archive(
        host,
        kind,
        lambda say: archivesmod.download_release(kind, release, progress=say, repo=repo),
    )


def install_runtime_from_url(host: GameListModel, kind: str, url: str) -> None:
    """Install a layer from an archive URL the user pasted."""
    text = str(url or "").strip()
    if kind not in runtimes.GRAPHICS_DLLS:
        host.archiveFinished.emit(str(kind), "Unknown Runtime Layer.")
        return
    if not text:
        host.archiveFinished.emit(kind, "Enter an Archive URL First.")
        return
    if not begin_archive(host, kind):
        return
    run_archive(host, kind, lambda say: archivesmod.install_from_url(kind, text, progress=say))


def install_runtime_from_file(host: GameListModel, kind: str, path: str) -> None:
    """Install a layer from an archive already on disk; no network."""
    text = str(path or "").strip()
    if kind not in runtimes.GRAPHICS_DLLS:
        host.archiveFinished.emit(str(kind), "Unknown Runtime Layer.")
        return
    if not text:
        host.archiveFinished.emit(kind, "Choose an Archive File First.")
        return
    archive = Path(text)
    if not archive.is_file():
        host.archiveFinished.emit(kind, f"Archive not found: {archive.name}")
        return
    if not archivesmod.supported(archive.name):
        host.archiveFinished.emit(kind, "Use a .tar.gz, .tar.zst or .zip archive.")
        return
    if not begin_archive(host, kind):
        return
    host.archiveProgress.emit(kind, f"Installing {archive.name}…")

    def work(_say: Callable[[str], None]) -> str:
        try:
            archivesmod.extract_archive(archive, kind)
        except archivesmod.ArchiveError as e:
            return str(e)
        return ""

    run_archive(host, kind, work)


def remove_runtime_version(host: GameListModel, kind: str, name: str) -> str:
    """Delete one managed version; "" on success, else a message."""
    message = archivesmod.remove_version(kind, name)
    if not message:
        log.info("runtime: removed %s/%s", kind, name)
        host.archivesChanged.emit()
    return message


def kick_archive_sync(host: GameListModel) -> None:
    """Extract pending cache archives in the background (once at a time)."""
    try:
        pending = any(
            entry.is_file()
            and not entry.name.endswith(".part")
            and archivesmod.supported(entry.name)
            for entry in xdg.archives_cache_dir().iterdir()
        )
    except OSError:
        return
    if not pending:
        return
    with host._archive_lock:
        if host._archive_sync_running:
            return
        host._archive_sync_running = True
    threading.Thread(target=sync_archive_worker, args=(host,), daemon=True).start()


def sync_archive_worker(host: GameListModel) -> None:
    try:
        with host._archive_work_lock:
            changed = archivesmod.sync_archives(
                progress=lambda text: log.info("runtime archives: %s", text)
            )
    except Exception as e:
        log.warning("runtime archive sync failed: %s", e)
        changed = []
    with host._archive_lock:
        host._archive_sync_running = False
    if changed:
        host.archivesChanged.emit()


def pin_prefix_name(cfg: cfgmod.GameConfig, previous_name: str = "") -> None:
    """Pin the folder name derived from the game name.

    A rename must never move the prefix, so the derived name is kept
    in ``[runtime] prefix_name`` (the dialog shows it from then on).
    A rename of an unpinned game pins the name the prefix was created
    with, not the new one.
    """
    if (
        cfg.runtime.prefix_exact
        or cfg.runtime.prefix_name
        or steammod.is_steam_id(cfg.general.appid)
    ):
        return
    stem = xdg.folder_stem(previous_name or cfg.general.name)
    if stem:
        cfg.runtime.prefix_name = stem


def ensure_prefix(host: GameListModel, appid: str, target: str = "") -> str:
    """Create a prefix dir: the dialog's target, else the saved one."""
    if target.strip():
        chosen = Path(target.strip()).expanduser()
        try:
            chosen.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            return f"Could Not Create {chosen}: {e}"
        return ""
    try:
        cfg = cfgmod.load(appid)
    except Exception as e:
        return f"Could Not Read the Config: {e}"
    resolved = cfgmod.prefix_target(appid, cfg)
    if resolved is None or (steammod.is_steam_id(appid) and not resolved.managed):
        return "Set a Custom Prefix Dir First (Steam Creates Its Own)."
    try:
        resolved.container.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        return f"Could Not Create {resolved.container}: {e}"
    return ""


def clear_custom_prefix(host: GameListModel, appid: str) -> str:
    """Delete the game's prefix dir (guarded).

    The guards run here; the tree goes in a worker and the result
    arrives as ``prefixCleared``.
    """
    try:
        cfg = cfgmod.load(appid)
    except Exception as e:
        return f"Could Not Read the Config: {e}"
    if running.read(appid):
        return "Close the Game First."
    target, error = prefix_to_clear(host, appid, cfg)
    if error:
        return error
    assert target is not None  # prefix_to_clear pairs a None target with a message
    try:
        resolved = target.resolve()
        home = Path.home().resolve()
        if resolved == home or resolved == home.parent or len(resolved.parts) <= 2:
            return f"Refusing to Delete {resolved}."
        if not target.is_dir():
            return f"Not a Directory: {target}."
    except Exception as e:
        return f"Could Not Inspect {target}: {e}"
    threading.Thread(
        target=clear_prefix_worker, args=(host, appid, str(target)), daemon=True
    ).start()
    return ""


def clear_prefix_worker(host: GameListModel, appid: str, target: str) -> None:
    """Delete one guarded prefix off the GUI thread and report back."""
    try:
        shutil.rmtree(target)
    except Exception as e:
        host.prefixCleared.emit(appid, f"Could Not Delete {target}: {e}")
        return
    host.backgroundDone.emit()
    host.prefixCleared.emit(appid, f"Cleared {target}.")


def prefix_to_clear(
    host: GameListModel, appid: str, cfg: cfgmod.GameConfig
) -> tuple[Path | None, str]:
    """The dir Clear deletes: Steam's custom one, or the local prefix.

    A local prefix is a subfolder of the base: only it is deleted,
    and never one another game still points at. A directory that is
    not a Wine prefix is refused: a misconfigured path must never
    turn Clear into a recursive delete of an unrelated folder.
    """
    target = cfgmod.prefix_target(appid, cfg)
    if target is None or not target.managed:
        return None, "No Custom Prefix Set."
    try:
        users = prefix_users(cfgmod.load_preferences()).get(os.fspath(target.container), [])
    except Exception:
        users = []
    others = [a for a in users if a != appid]
    if others:
        return None, f"Shared Prefix: Still Used by {', '.join(others)}."
    if not deletable_prefix(target.container):
        return None, f"Refusing to Delete {target.container}: Not a Wine Prefix."
    return target.container, ""


def deletable_prefix(target: Path) -> bool:
    """True when deleting `target` cannot destroy an unrelated folder.

    An empty directory is harmless; a real prefix has ``drive_c``
    directly (local WINEPREFIX) or under ``pfx`` (Steam container).
    Anything else is refused, so a wrong prefix path cannot wipe a
    games or documents folder.
    """
    try:
        if not target.is_dir():
            return False
        if not any(target.iterdir()):
            return True
        return (target / "drive_c").is_dir() or (target / "pfx" / "drive_c").is_dir()
    except OSError:
        return False


def prefix_dir(host: GameListModel, appid: str) -> str:
    """Effective prefix: Steam's compatdata (or custom), or the local WINEPREFIX."""
    try:
        cfg = cfgmod.load(appid)
        target = cfgmod.prefix_target(appid, cfg)
    except Exception:
        return ""
    return os.fspath(target.container) if target is not None else ""


def prefix_users(prefs: cfgmod.Preferences) -> dict[str, list[str]]:
    """AppIDs resolved to each prefix directory they own.

    A Steam game joins only through a custom prefix: its compatdata
    dir is Steam's own layout (a ``pfx`` inside), never a local
    base/subfolder resolution.
    """
    usage: dict[str, list[str]] = {}
    for appid in cfgmod.list_appids():
        try:
            cfg = cfgmod.load(appid)
            target = cfgmod.prefix_target(appid, cfg, prefs)
        except Exception:
            continue
        if target is None or not target.managed:
            continue
        usage.setdefault(os.fspath(target.container), []).append(appid)
    return usage


def prefix_users_cached(host: GameListModel, prefs: cfgmod.Preferences) -> dict[str, list[str]]:
    """`_prefix_users` for the per-keystroke prefix hint, cached."""
    key = os.fspath(prefs.prefix_base)
    if host._prefix_users_cache is not None and host._prefix_users_cache[0] == key:
        return host._prefix_users_cache[1]
    usage = prefix_users(prefs)
    host._prefix_users_cache = (key, usage)
    return usage


def prefix_name_state(
    host: GameListModel,
    appid: str,
    name: str,
    path: str = "",
    game_name: str = "",
    exact: bool = False,
) -> dict[str, object]:
    """Resolved prefix for the name and dir fields, plus sharing info.

    A Steam game's field is its compatdata dir itself (empty = Steam's
    default). A local prefix is always ``<base>/<stem>``: the stem is
    the explicit name, else the game name normalised, else the AppID.
    An imported exact prefix is taken as the WINEPREFIX ithost.
    """
    prefs = cfgmod.load_preferences()
    typed = name.strip()
    is_steam = steammod.is_steam_id(appid)
    if is_steam:
        custom = path.strip()
        target = Path(custom).expanduser() if custom else None
    elif exact and path.strip():
        target = Path(path.strip()).expanduser()
    else:
        target = cfgmod.prefix_dir(appid, path.strip(), prefs.prefix_base, name, game_name)
    usage = prefix_users_cached(host, prefs)
    others = []
    if target is not None:
        others = [a for a in usage.get(os.fspath(target), []) if a != appid]
    names = host._all_names()
    sanitized = ""
    renamed = False
    if target is not None and not is_steam and not exact:
        sanitized = target.name
        renamed = bool(typed) and target.name != typed
    return {
        "target": os.fspath(target) if target is not None else "",
        "sanitized": sanitized,
        "renamed": renamed,
        "shared": [names.get(a, a) for a in others],
        "exists": target is not None and target.is_dir(),
        "is_prefix": target is not None and xdg.is_wine_prefix(target),
        "steam": is_steam,
    }


def prefix_choices(host: GameListModel, appid: str, base: str = "") -> list[dict[str, object]]:
    """Existing Wine prefixes under the base, with the games using each.

    `base` is the game's own `[runtime] prefix` when set; the
    Preferences base is the fallback.
    """
    prefs = cfgmod.load_preferences()
    root = base.strip() or prefs.prefix_base
    usage = prefix_users(prefs)
    names = host._all_names()
    out: list[dict[str, object]] = []
    for path in xdg.iter_prefixes(root):
        users = usage.get(os.fspath(path), [])
        out.append(
            {
                "name": path.name,
                "path": os.fspath(path),
                "games": [names.get(a, a) for a in users],
                "current": appid in users,
            }
        )
    return out


def resolved_prefix(host: GameListModel, appid: str) -> Path | None:
    """Prefix owned by a game, excluding Steam's compatdata (Steam's)."""
    appid = str(appid)
    try:
        cfg = cfgmod.load(appid)
    except Exception:
        cfg = None
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        prefs = None
    try:
        target = cfgmod.prefix_target(appid, cfg, prefs)
        if target is None or not target.managed:
            return None
        resolved = target.container.resolve()
    except Exception:
        return None
    if steammod.is_steam_id(appid) and "compatdata" in resolved.parts:
        return None
    return resolved if resolved.is_dir() else None


def live_prefixes(host: GameListModel) -> set[str]:
    """Prefixes still referenced by configured games (shared = keep)."""
    out: set[str] = set()
    for appid in cfgmod.list_appids():
        prefix = resolved_prefix(host, appid)
        if prefix is not None:
            out.add(str(prefix))
    return out


def owned_prefix_target(host: GameListModel, appid: str, live_prefixes: set[str]) -> str:
    """The removed game's prefix when it can be deleted, else ''."""
    prefix = host._removed_prefixes.pop(appid, "")
    if running.read(appid):
        # A record can outlive the config: drop the request instead of a
        # delayed delete, and never touch a live prefix.
        return ""
    if not prefix:
        found = resolved_prefix(host, appid)
        prefix = str(found) if found is not None else ""
    if not prefix or prefix in live_prefixes:
        return ""
    if not deletable_prefix(Path(prefix)):
        log.warning("cleanup: refusing to delete %s: not a Wine prefix", prefix)
        return ""
    return prefix


def clean_prefixes_worker(
    host: GameListModel, touched: set[str], prefixes: list[tuple[str, str]]
) -> None:
    """Delete queued prefixes off the GUI thread and report the count."""
    for appid, prefix in prefixes:
        # Recheck and delete under the per-game lock, which the trash
        # restore also takes: a restored game must never land on a
        # prefix that is halfway deleted.
        with cfgmod._game_lock(appid):
            # The queue-time checks can be stale by now: a restored or
            # relaunched game owns this path again and must keep it.
            if cfgmod.game_file(appid).is_file() or running.read(appid):
                continue
            if not deletable_prefix(Path(prefix)):
                continue
            try:
                shutil.rmtree(prefix)
            except Exception as e:
                log.warning("cleanLeftovers(%s) prefix: %s", appid, e)
                continue
            touched.add(appid)
    host.backgroundDone.emit()
    host.leftoversCleaned.emit(len(touched))


def dep_prefix_entry(cfg: cfgmod.GameConfig) -> dict[str, object]:
    """Custom prefix line: no prefix, or the wrapper's own path check."""
    prefix = str(cfg.general.custom_prefix or "").strip()
    if not prefix:
        return {"key": "custom_prefix", "kind": "ok", "msg": "prefix-none"}
    parts = split_args(prefix)
    if not parts:
        return {}
    return {"key": "custom_prefix", **_dep_binary(parts[0], True, "fail")}


def wine_tools(host: GameListModel) -> list[list[str]]:
    """[[tool, version]] installed Proton builds."""
    from .. import proton as protonmod

    try:
        return [[t, protonmod.tool_version(t) or ""] for t in protonmod.list_compat_tools()]
    except Exception:
        return []


def runtime_bulk_kind(host: GameListModel, appids: Iterable[str] | None) -> str:
    """'steam', 'local' or 'mixed' for a selection ('' when empty)."""
    ids = [str(a) for a in appids or [] if str(a)]
    if not ids:
        return ""
    origins = {steammod.origin(a) for a in ids}
    if origins == {"steam"}:
        return "steam"
    if "steam" in origins:
        return "mixed"
    return "local"


def _set_runtime_fields(
    cfg: cfgmod.GameConfig, kind: str, runtime_type: str, tool: str, steam_runtime: str
) -> bool:
    changed = False
    if cfg.runtime.type != runtime_type:
        cfg.runtime.type = runtime_type
        changed = True
    if kind == "steam":
        value = steam_runtime if runtime_type == "native" else ""
        if cfg.runtime.steam_runtime != value:
            cfg.runtime.steam_runtime = value
            changed = True
    else:
        value = tool.strip() if runtime_type in ("wine", "umu") else ""
        if cfg.runtime.tool != value:
            cfg.runtime.tool = value
            changed = True
    return changed


def apply_runtime_bulk(
    host: GameListModel,
    appids: Iterable[str] | None,
    runtime_type: str,
    tool: str = "",
    steam_runtime: str = "",
) -> str:
    """Set runtime.type/tool (local) or type/steam_runtime (Steam) on a selection."""
    import functools

    ids = [str(a) for a in appids or [] if str(a)]
    kind = runtime_bulk_kind(host, ids)
    if not ids:
        return "Select at Least One Game."
    if kind == "mixed":
        return "Select Only Steam or Only Local Games."
    rtype = cfgmod.normalize_runtime(runtime_type)
    allowed = ("proton", "native") if kind == "steam" else ("native", "umu", "wine")
    if rtype not in allowed:
        return (
            "Steam Games Take Proton or Native."
            if kind == "steam"
            else ("Local Games Take Native, UMU or Wine.")
        )
    steam_code = steam_runtime.strip().lower()
    if steam_code not in ("", "scout", "soldier", "sniper", "steamrt4"):
        steam_code = ""
    mutate = functools.partial(
        _set_runtime_fields,
        kind=kind,
        runtime_type=rtype,
        tool=str(tool or ""),
        steam_runtime=steam_code,
    )
    done = 0
    for appid in ids:
        try:
            cfgmod.update(appid, mutate)
            done += 1
        except Exception as e:
            log.warning("applyRuntimeBulk(%s) failed: %s", appid, e)
    host.refresh()
    if done == 0:
        return "Could Not Set the Runtime."
    return f"Runtime Set on {done} Game(s)."


def apply_wine_version(host: GameListModel, appid: str, tool: str) -> str:
    """Point Steam's compat mapping at a tool. '' on success, else why."""
    numeric = steammod.steam_appid(appid)
    if not numeric:
        return "Version Selection Needs a Steam Game."
    tool = str(tool or "").strip()
    if not tool:
        return "Pick a Compat Tool First."
    if host.steamRunning():
        return "Quit Steam First: It Rewrites config.vdf on Exit."
    try:
        import vdf  # pyright: ignore[reportMissingTypeStubs]
    except ImportError:
        return "The vdf Module Is Missing."
    for root in steammod.steam_roots():
        path = root / "config" / "config.vdf"
        if not path.is_file():
            continue
        try:
            with open(path, encoding="utf-8") as handle:
                data: Any = vdf.load(handle)  # pyright: ignore[reportUnknownMemberType,reportUnknownVariableType]
            node = data["InstallConfigStore"]["Software"]["Valve"]["Steam"]
            mapping = node.setdefault("CompatToolMapping", {})
            mapping[numeric] = {"name": tool}
            backup = path.with_suffix(".vdf.tkarcade-bak")
            backup.write_bytes(path.read_bytes())
            buffer = io.StringIO()
            vdf_dump: Any = vdf.dump  # pyright: ignore[reportUnknownMemberType,reportUnknownVariableType]
            vdf_dump(data, buffer, pretty=True)
            # Dump to memory first: a failing dump must never truncate
            # Steam's config.vdf.
            cfgmod.write_atomic(path, buffer.getvalue())
        except Exception as e:
            log.warning("applyWineVersion(%s) failed: %s", appid, e)
            return f"Could Not Update {path}: {e}"
        try:
            cfg = cfgmod.load(appid)
            cfg.runtime.tool = tool
            cfgmod.save(cfg)
        except Exception as e:
            log.warning("applyWineVersion record failed: %s", e)
        from .. import proton as protonmod

        protonmod.clear_tool_cache()
        host.refresh()
        return ""
    return "No Steam config.vdf Found."


def wine_env(
    host: GameListModel, cfg: cfgmod.GameConfig
) -> tuple[Path, str, runtimes.ProtonInstall | None]:
    """(prefix dir, wine binary, Proton install) for a local game."""
    prefs = cfgmod.load_preferences()
    target = cfgmod.prefix_target(cfg.general.appid, cfg, prefs)
    prefix = target.wineprefix if target is not None else Path("")
    wine = runtimes.wine_binary(cfg.runtime.tool or prefs.wine_default, prefs.wine_versions)
    proton = runtimes.find_proton(cfg.runtime.tool)
    return prefix, wine, proton


def steam_runtime_state(host: GameListModel, name: str) -> dict[str, object]:
    """A Steam Linux Runtime's label, dir and whether umu already has it.

    A missing runtime is only a hint: umu downloads it on the first launch
    that asks for it, so this never blocks Save or Play.
    """
    code = cfgmod.normalize_steam_runtime(name)
    if not code:
        return {"installed": False, "label": "", "path": ""}
    path = runtimes.steam_runtime_dir(code)
    return {
        "installed": runtimes.steam_runtime_installed(code),
        "label": cfgmod.steam_runtime_label(code),
        "path": os.fspath(path) if path is not None else "",
    }


def installed_verbs(host: GameListModel, appid: str, verbs: str = "") -> dict[str, object]:
    """Verbs in the prefix's winetricks.log, plus the draft's pending ones.

    ``verbs`` is the dialog's field text: what it names and the log
    does not is installed at the next launch, so the dialog shows the
    two lists apart. A Steam game reads its compatdata container (the
    ``pfx`` inside it); a local game reads its WINEPREFIX.
    """
    prefix: Path | None = None
    try:
        cfg = cfgmod.load(appid)
        target = cfgmod.prefix_target(appid, cfg)
        if target is not None:
            prefix = target.container
    except Exception:
        prefix = None
    installed = wtmod.installed_verbs(prefix) if prefix is not None else []
    try:
        wanted = split_args(str(verbs or ""))
    except Exception:
        wanted = str(verbs or "").split()
    return {"installed": installed, "pending": [v for v in wanted if v not in installed]}


def open_winetricks_gui(host: GameListModel, appid: str) -> str:
    """Open protontricks/winetricks interactively. '' = started, else why."""

    try:
        cfg = cfgmod.load(appid)
    except Exception as e:
        return f"Could Not Read the Config: {e}"
    env: dict[str, str] = {}
    target = cfgmod.prefix_target(appid, cfg)
    if steammod.is_steam_id(appid) and target is not None and target.managed:
        # protontricks only ever targets Steam's own compatdata dir, so a
        # custom [runtime] prefix takes winetricks instead: the game's
        # Proton supplies wine, the container's pfx is the WINEPREFIX.
        proton = host._steam_proton(cfg)
        if proton is None:
            return "Could Not Resolve the Game's Proton: Pick One in the Runtime Tab."
        argv, env, message = wtmod.local_gui(target.wineprefix, "proton", "", proton)
    elif steammod.is_steam_id(appid):
        # protontricks needs the game installed and launched once: it
        # targets the compatdata prefix and refuses with a message on
        # stdout that the GUI would never show.
        if target is None:
            return (
                "Protontricks Needs the Game Installed and Launched Once: "
                "No Proton Prefix Found for This AppID."
            )
        from .. import proton as protonmod

        argv, message = protonmod.gui_command(appid)
    else:
        environment = cfgmod.normalize_runtime(cfg.runtime.type)
        if environment not in ("wine", "umu"):
            return "Winetricks Verbs Need a Wine or Proton Runtime."
        prefix, wine, proton = wine_env(host, cfg)
        argv, env, message = wtmod.local_gui(prefix, environment, wine, proton)
    if message:
        return message
    return spawn_verb_tool(host, appid, argv, env)


def spawn_verb_tool(host: GameListModel, appid: str, argv: list[str], env: dict[str, str]) -> str:
    """Start the tool with its output in a per-game log ('' = started)."""

    # protontricks reports "app could not be found" on stdout and
    # winetricks prints its own failures there: keep them somewhere
    # the dialog can point at instead of discarding them.
    log_path: Path | None = xdg.games_log_dir() / f"{xdg.safe_stem(appid)}-winetricks.log"
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("w", encoding="utf-8") as handle:
            proc = subprocess.Popen(
                argv,
                env={**os.environ, **env},
                start_new_session=True,
                stdout=handle,
                stderr=subprocess.STDOUT,
            )
    except OSError:
        # No writable log (read-only state dir): still open the tool.
        try:
            proc = subprocess.Popen(argv, env={**os.environ, **env}, start_new_session=True)
        except OSError as e:
            return f"Could Not Open the Tool: {e}"
        log_path = None
    threading.Thread(
        target=wait_verb_tool,
        args=(host, proc, os.fspath(log_path) if log_path is not None else ""),
        daemon=True,
    ).start()
    return ""


def wait_verb_tool(host: GameListModel, proc: subprocess.Popen[bytes], log_path: str = "") -> None:
    """Report the tool's exit so the dialog re-reads the log and errors."""
    try:
        code = proc.wait()
    except Exception as e:
        log.debug("verb tool wait failed: %s", e)
        code = 0
    try:
        host.verbToolClosed.emit("" if code == 0 else "failed", log_path if code else "")
    except Exception:
        pass


def request_verb_catalog(host: GameListModel) -> None:
    """Publish `winetricks list-all`; the first call pays its ~2s."""
    if wtmod.catalog_ready():
        host.verbCatalogReady.emit(wtmod.list_all())
        return
    threading.Thread(target=catalog_worker, args=(host,), daemon=True).start()


def catalog_worker(host: GameListModel) -> None:
    try:
        rows = wtmod.list_all()
    except Exception as e:  # never break the dialog on a probe
        log.warning("winetricks list-all failed: %s", e)
        rows = []
    try:
        host.verbCatalogReady.emit(rows)
    except Exception:
        pass


def preset_label(name: str, preset: presetsmod.Preset) -> str:
    tags: list[str] = []
    try:
        if preset.drivers:
            tags.append("/".join(preset.drivers))
        if preset.proton:
            tags.append("/".join(preset.proton))
    except Exception:
        pass
    return f"{name} [{'/'.join(tags)}]" if tags else name


def env_preset_labels(host: GameListModel) -> list[str]:
    """Preset chooser labels, with driver/proton tags."""
    from .. import presets as presetsmod

    try:
        names = sorted(presetsmod.PRESETS)
        return [preset_label(n, presetsmod.PRESETS[n]) for n in names]
    except Exception:
        return []


def env_preset_name(host: GameListModel, label: str) -> str:
    """Preset key for a chooser label, or ''."""
    from .. import presets as presetsmod

    try:
        names = sorted(presetsmod.PRESETS)
        labels = {n: preset_label(n, presetsmod.PRESETS[n]) for n in names}
        return next(n for n in names if labels[n] == label)
    except Exception:
        return ""


def env_preset_mismatch(host: GameListModel, name: str, appid: str) -> str:
    """Why a preset may not apply here, or '' when it fits."""
    from .. import presets as presetsmod

    try:
        preset = presetsmod.PRESETS.get(name)
        if preset is None:
            return ""
        if preset.drivers:
            from .. import gpu as gpumod

            try:
                vendors: set[str] = gpumod.detect_vendors()
            except Exception:
                vendors = set()
            if vendors and not (set(preset.drivers) & set(vendors)):
                return "/".join(preset.drivers) + " GPUs"
        if preset.proton and appid:
            known, flavor = host._proton_flavor(appid)
            if known and flavor not in preset.proton:
                return "/".join(preset.proton) + " Proton"
    except Exception as e:
        log.warning("envPresetMismatch failed: %s", e)
    return ""


def apply_env_preset(
    host: GameListModel, rows: Iterable[object] | None, name: str
) -> dict[str, object]:
    """Merge missing preset entries. Returns {rows, added}."""
    from .. import presets as presetsmod

    clean: list[dict[str, str]] = []
    for raw_row in rows or []:
        if not isinstance(raw_row, dict):
            continue
        row = cast("dict[str, object]", raw_row)
        if str(row.get("key", "")).strip():
            clean.append({"key": str(row["key"]).strip(), "value": str(row.get("value", ""))})
    env = {r["key"]: r["value"] for r in clean}
    try:
        added = presetsmod.apply_preset(env, name)
    except Exception as e:
        log.warning("applyEnvPreset failed: %s", e)
        return {"rows": clean, "added": 0}
    return {"rows": [{"key": k, "value": v} for k, v in env.items()], "added": len(added)}


def tool_available(host: GameListModel, binary: str) -> bool:
    """Whether a helper binary exists on PATH (disables its toggle)."""
    try:
        return shutil.which(binary or "") is not None
    except Exception:
        return False


def gamescope_presets(host: GameListModel) -> list[str]:
    """Starter Gamescope option sets, by name."""
    from ..backends import overlay as ovmod

    try:
        return sorted(ovmod.GAMESCOPE_PRESETS)
    except Exception:
        return []


def gamescope_preset(host: GameListModel, name: str) -> str:
    """Args for a starter preset, or ''."""
    from ..backends import overlay as ovmod

    try:
        return ovmod.GAMESCOPE_PRESETS.get(str(name or ""), "")
    except Exception:
        return ""


def dep_tool_entries(cfg: cfgmod.GameConfig) -> list[dict[str, object]]:
    """Tool lines in the widgets order, missing binaries included."""
    rows: list[dict[str, object]] = []
    feral = bool(cfg.gamemode.feral_gamemode)
    cachy = bool(cfg.gamemode.cachyos_game_performance)
    if not cachy:  # the wheels are mutually exclusive: hide the sidelined one
        rows.append({"key": "gamemoderun", **_dep_binary("gamemoderun", feral)})
    if not feral:
        rows.append({"key": "game-performance", **_dep_binary("game-performance", cachy)})
    rows.append({"key": "gamescope", **_dep_binary("gamescope", bool(cfg.gamescope.enable))})
    rows.append({"key": "mangohud", **_dep_binary("mangohud", bool(cfg.mangohud.enable))})
    rows.append({"key": "rt-upscale", **_dep_binary("upscale", bool(cfg.rtupscale.enable))})
    rows.append({"key": "ludusavi", **_ludusavi_status(cfg)})
    return rows


def _dep_binary(name: str, enabled: bool, note: str = "") -> dict[str, object]:
    """Widgets _binary_status: a missing binary only warns when enabled.

    `note` is "fail" for the custom-prefix probe, where a missing
    binary kills the launch instead of being skipped. The text stays in
    QML (`GameSettings.statusText`): the model only names the message.
    """
    path = shutil.which(name)
    if path:
        msg = "binary-ok" if enabled else "binary-off"
        return {"kind": "ok", "msg": msg, "args": [name, path]}
    if enabled:
        msg = "binary-missing-fatal" if note == "fail" else "binary-missing"
        return {"kind": "warn", "msg": msg, "args": [name]}
    return {"kind": "note", "msg": "binary-absent", "args": [name]}


def _ludusavi_status(cfg: cfgmod.GameConfig) -> dict[str, object]:
    """Flatpak Ludusavi cannot see Wine/Proton prefixes: always warn."""
    exe = shutil.which("ludusavi")
    if exe and "flatpak" in exe:
        return {"kind": "note", "msg": "ludusavi-flatpak", "args": [exe]}
    return _dep_binary("ludusavi", bool(cfg.ludusavi.enable))
