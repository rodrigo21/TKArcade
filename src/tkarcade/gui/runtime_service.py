"""Runtime archives and version management for the GUI.

Split from model.py: the GameListModel slots delegate here with the
model as host (archive signals and busy flags stay on the model).
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

from .. import config as cfgmod
from .. import graphics as graphicsmod
from .. import runtime_archives as archivesmod
from .. import runtimes, xdg
from .. import steam as steammod

log = logging.getLogger("tkarcade.kirigami")

#: Wine-version probe cache: (path, mtime) -> version text.
_WINE_VERSION_CACHE: dict[tuple[str, float], str] = {}


def wine_version(path: str) -> str:
    """`wine --version` for one manager row (cached by binary + mtime)."""
    if not path:
        return ""
    try:
        stamp = os.stat(path).st_mtime
    except OSError:
        return ""
    key = (path, stamp)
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


def wine_version_rows(host) -> list:
    """Wine manager rows: PATH first, then the configured entries."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return []
    path = runtimes.wine_path()
    rows = [
        {
            "name": "",
            "path": path,
            "version": wine_version(path),
            "ok": bool(path),
            "default": not str(prefs.wine_default or "").strip(),
        }
    ]
    default = str(prefs.wine_default or "").strip().casefold()
    rows += [
        {
            "name": entry.name,
            "path": entry.path,
            "version": wine_version(entry.path) if entry.ok else "",
            "ok": entry.ok,
            "default": entry.name.casefold() == default,
        }
        for entry in runtimes.wine_versions(prefs.wine_versions)
    ]
    return rows


def add_wine_version(host, path: str) -> str:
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


def remove_wine_version(host, name: str) -> str:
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


def rename_wine_version(host, name: str, new_name: str) -> str:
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


def rename_wine_in_games(old: str, new: str) -> None:
    """Keep [runtime] tool pointing at the entry after a rename."""
    for appid in cfgmod.list_appids():
        try:
            cfg = cfgmod.load(appid)
        except Exception:
            continue
        if cfg.runtime.type != "wine":
            continue
        if cfg.runtime.tool.strip().casefold() != old.casefold():
            continue
        cfg.runtime.tool = new
        cfgmod.save(cfg)


def set_wine_default(host, name: str) -> str:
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


def runtime_options(host, appid: str) -> dict:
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


def proton_version_rows(host) -> list:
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


def set_proton_default(host, name: str) -> str:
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


def open_proton_manager(host) -> str:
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


def proton_flavor(host, appid: str) -> tuple[bool, str]:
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


def graphics_state(host, appid: str) -> dict:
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
    available = {}
    versions = {}
    defaults = {}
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


def remove_graphics(host, appid: str) -> str:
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


def runtime_archive_dirs(host) -> dict:
    """Where downloads land and where dropped archives are picked up."""
    return {
        "managed": os.fspath(xdg.runtimes_dir()),
        "cache": os.fspath(xdg.archives_cache_dir()),
    }


def runtime_versions(host, kind: str) -> list:
    """Managed versions of one layer with their recorded source."""
    if kind not in runtimes.GRAPHICS_DLLS:
        return []
    prefs = cfgmod.load_preferences()
    default = str(prefs.dxvk_default if kind == "dxvk" else prefs.vkd3d_default).strip()
    managed = xdg.runtimes_dir() / kind
    system_roots = {path.resolve() for path in runtimes.system_graphics_roots(kind)}
    known = archivesmod.sources()
    out = []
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


def graphics_source(host, kind: str) -> str:
    """Stored source id for a layer (preset id or custom:owner/repo)."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return "official"
    return str(prefs.dxvk_source if kind == "dxvk" else prefs.vkd3d_source)


def set_graphics_source(host, kind: str, source: str, repo: str = "") -> str:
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


def set_graphics_default(host, kind: str, name: str) -> str:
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


def graphics_folders(host, kind: str) -> list:
    """Extra version roots registered for a layer."""
    return cfgmod.external_dirs(kind)


def add_graphics_folder(host, kind: str, path: str) -> str:
    """Register a directory holding versions TKArcade did not install."""
    return cfgmod.add_external_dir(kind, path)


def remove_graphics_folder(host, kind: str, path: str) -> str:
    """Forget a registered root; the files stay where they are."""
    return cfgmod.remove_external_dir(kind, path)


def runtime_repo(host, kind: str) -> str:
    """GitHub owner/repo behind the layer's source picker ("" = official)."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return ""
    source = prefs.dxvk_source if kind == "dxvk" else prefs.vkd3d_source
    return runtimes.graphics_repo(source)


def fetch_runtime_releases(host, kind: str) -> None:
    """List installable releases for a layer off the GUI thread."""
    if kind not in runtimes.GRAPHICS_DLLS:
        host.runtimeReleases.emit(str(kind), [], "Unknown Runtime Layer.")
        return
    repo = runtime_repo(host, kind)
    threading.Thread(target=releases_worker, args=(host, kind, repo), daemon=True).start()


def releases_worker(host, kind: str, repo: str) -> None:
    try:
        rows = [
            {
                "tag": str(item.get("tag") or ""),
                "name": str(item.get("name") or ""),
                "url": str(item.get("url") or ""),
                "size": int(item.get("size") or 0),
                "digest": str(item.get("digest") or ""),
                "prerelease": bool(item.get("prerelease")),
            }
            for item in archivesmod.releases(kind, repo=repo)
        ]
        message = ""
    except Exception as e:
        rows, message = [], str(e)
    host.runtimeReleases.emit(kind, rows, message)


def begin_archive(host, kind: str) -> bool:
    """Claim the per-layer install slot (False = one is already running)."""
    with host._archive_lock:
        if kind in host._archive_busy:
            return False
        host._archive_busy.add(kind)
    return True


def run_archive(host, kind: str, work) -> None:
    """Run one install worker off the GUI thread."""
    threading.Thread(target=archive_worker, args=(host, kind, work), daemon=True).start()


def archive_worker(host, kind: str, work) -> None:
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


def download_latest_graphics(host, kind: str) -> None:
    """Download and install the latest release off the GUI thread."""
    if kind not in runtimes.GRAPHICS_DLLS:
        host.archiveFinished.emit(str(kind), "Unknown Runtime Layer.")
        return
    if not begin_archive(host, kind):
        return
    host.archiveProgress.emit(kind, "Checking the Latest Release…")
    repo = runtime_repo(host, kind)
    run_archive(host, kind, lambda say: archivesmod.download_latest(kind, progress=say, repo=repo))


def install_runtime_release(host, kind: str, asset) -> None:
    """Install one release the manager listed."""
    if kind not in runtimes.GRAPHICS_DLLS:
        host.archiveFinished.emit(str(kind), "Unknown Runtime Layer.")
        return
    release = (
        {key: asset.get(key, "") for key in ("name", "url", "size", "digest", "tag")}
        if hasattr(asset, "get")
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


def install_runtime_from_url(host, kind: str, url: str) -> None:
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


def install_runtime_from_file(host, kind: str, path: str) -> None:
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

    def work(_say) -> str:
        try:
            archivesmod.extract_archive(archive, kind)
        except archivesmod.ArchiveError as e:
            return str(e)
        return ""

    run_archive(host, kind, work)


def remove_runtime_version(host, kind: str, name: str) -> str:
    """Delete one managed version; "" on success, else a message."""
    message = archivesmod.remove_version(kind, name)
    if not message:
        log.info("runtime: removed %s/%s", kind, name)
        host.archivesChanged.emit()
    return message


def kick_archive_sync(host) -> None:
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


def sync_archive_worker(host) -> None:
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
