# pyright: strict
"""Cached per-game install folder sizes (GUI helper, stdlib only).

A game's install folder is resolved from Steam's install directory, a
store path, the working directory, or the executable's folder. Its size
is persisted under the cache dir alongside the metadata version and the
resolved folder so it is recalculated only when either changes (or when
the user presses Refresh).
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import cast

from . import config as cfgmod
from . import steam as steammod
from . import xdg

log = logging.getLogger("tkarcade.install_size")

#: Sentinel shown by the UI as "Unavailable" when no folder can be resolved.
UNAVAILABLE = "-"

#: System bin directories whose parent must never be walked as a game folder
#: (a wrapper such as java or xdg-open is not the installation).
_SYSTEM_BINS = ("/bin", "/usr/bin", "/usr/local/bin", "/usr/sbin")


def cache_file(appid: str) -> Path:
    return xdg.app_cache_dir() / "install-size" / f"{xdg.safe_stem(appid)}.json"


def _normalized(path: Path) -> Path:
    try:
        return path.expanduser().resolve()
    except OSError:
        return path.expanduser().absolute()


def _local_install_candidates(cfg: cfgmod.GameConfig) -> list[Path]:
    candidates: list[Path] = []
    store_path = cfg.store.path.strip()
    if store_path:
        candidates.append(Path(store_path))
    cwd = cfg.general.launch_cwd.strip()
    if cwd:
        candidates.append(Path(cwd))
    exe = cfg.general.custom_executable.strip()
    if exe and os.path.dirname(exe):
        parent = _normalized(Path(exe)).parent
        if os.fspath(parent) not in _SYSTEM_BINS:
            candidates.append(parent)
    return candidates


def resolve_install_dir(appid: str, cfg: cfgmod.GameConfig | None) -> Path | None:
    """The game's installation folder, or None when it cannot be resolved."""
    try:
        install = steammod.install_dir(appid)
    except Exception as e:
        log.debug("installDir(%s) steam failed: %s", appid, e)
        install = None
    if install is not None:
        folder = _normalized(install)
        return folder if folder.is_dir() else None
    if cfg is None:
        return None
    for candidate in _local_install_candidates(cfg):
        folder = _normalized(candidate)
        if folder.is_dir():
            return folder
    return None


def cached_size(appid: str, folder: Path, version: str) -> str:
    """Formatted cached size when folder and version still match, else ''."""
    try:
        raw = cache_file(appid).read_text(encoding="utf-8")
        data = json.loads(raw)
    except Exception:
        return ""
    if not isinstance(data, dict):
        return ""
    entry = cast("dict[str, object]", data)
    if str(entry.get("dir", "")) != os.fspath(folder):
        return ""
    if str(entry.get("version", "")) != str(version):
        return ""
    try:
        size = int(str(entry.get("bytes", "-1")))
    except (TypeError, ValueError):
        return ""
    return steammod.format_size(size) if size >= 0 else ""


def store_size(appid: str, folder: Path, version: str, size_bytes: int) -> None:
    try:
        path = cache_file(appid)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"dir": os.fspath(folder), "version": str(version), "bytes": int(size_bytes)}
        cfgmod.write_atomic(path, json.dumps(payload, indent=2, sort_keys=True) + "\n")
    except Exception as e:
        log.debug("storeInstallSize(%s) failed: %s", appid, e)


def measure(appid: str, folder: Path, version: str) -> str:
    """Walk the folder, persist the byte count and return the formatted size."""
    try:
        size = int(steammod.dir_size(folder))
    except Exception as e:
        log.debug("measureInstallSize(%s) failed: %s", appid, e)
        return UNAVAILABLE
    store_size(appid, folder, version, size)
    return steammod.format_size(size)


def forget(appid: str) -> bool:
    """Remove the cached install size for a forgotten game."""
    path = cache_file(appid)
    try:
        if path.is_file():
            path.unlink()
            return True
    except OSError as e:
        log.debug("forgetInstallSize(%s) failed: %s", appid, e)
    return False
