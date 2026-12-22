# pyright: strict
"""Downloadable-cache budget: one limit for eviction and write refusal.

The budget (`[ui] cache_budget_mb`, 0 = off) covers only what can be
downloaded again: grid artwork plus the ProtonDB, release-date and
metadata provider JSONs. Manual artwork (picked by the user) and the
IGDB token are never counted and never evicted. When a write would
cross the budget, the least recently touched owner groups go first;
a single item larger than the whole budget is refused instead.
"""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

from . import config as cfgmod
from . import xdg

if TYPE_CHECKING:
    from pathlib import Path

log = logging.getLogger("tkarcade.cache_budget")

#: Serializes the walk+evict decision between parallel fetch workers.
_LOCK = threading.Lock()

#: (mtime_ns, size, bytes) of the last parsed preferences cache budget.
_budget_cache: tuple[int, int, int] | None = None


def budget_bytes() -> int:
    """Configured budget in bytes (0 = off), cached by prefs file signature.

    Every artwork/provider write calls this, so re-parsing preferences
    each time is wasted I/O; the file signature catches any edit.
    """
    global _budget_cache
    try:
        st = xdg.preferences_file().stat()
    except OSError:
        return 0
    sig = (st.st_mtime_ns, st.st_size)
    if _budget_cache is not None and _budget_cache[:2] == sig:
        return _budget_cache[2]
    try:
        mb = cfgmod.load_preferences().cache_budget_mb
    except Exception:
        return 0
    value = mb * 1024 * 1024 if mb > 0 else 0
    _budget_cache = (sig[0], sig[1], value)
    return value


def provider_dirs() -> tuple[str, ...]:
    """Cache subdirectories holding regenerable provider JSON files."""
    from . import metadata as metamod

    return ("protondb", "steam-release", *metamod.cache_dirs())


def _grid_entries() -> list[tuple[str, Path]]:
    """(owner key, file) per evictable grid artwork file.

    Dotfiles and the `.json` manifests are skipped: the manifest holds
    the user's cleared marks and the stored provider ids, state that
    must survive eviction.
    """
    try:
        files = [p for p in (xdg.app_cache_dir() / "grids").iterdir() if p.is_file()]
    except OSError:
        return []
    entries: list[tuple[str, Path]] = []
    for path in files:
        if path.name.startswith(".") or path.name.endswith(".json"):
            continue
        stem = path.name.rsplit(".", 1)[0] if "." in path.name else path.name
        for suffix in ("-icon", "-banner", "-background", "-exe"):
            if stem.endswith(suffix):
                stem = stem[: -len(suffix)]
                break
        entries.append((stem, path))
    return entries


def _provider_entries() -> list[tuple[str, Path]]:
    """(owner key, file) per provider JSON; the IGDB token excluded."""
    base = xdg.app_cache_dir()
    entries: list[tuple[str, Path]] = []
    for dirname in provider_dirs():
        try:
            files = [p for p in (base / dirname).glob("*.json") if p.is_file()]
        except OSError:
            continue
        entries.extend(
            (f"provider:{path.stem}", path) for path in files if path.name != ".token.json"
        )
    return entries


def _groups() -> list[tuple[str, float, list[Path], int]]:
    """(owner key, newest mtime, files, bytes) per evictable owner, oldest first."""
    grouped: dict[str, tuple[float, list[Path], int]] = {}
    for key, path in (*_grid_entries(), *_provider_entries()):
        try:
            st = path.stat()
        except OSError:
            continue
        newest, files, total = grouped.get(key, (0.0, [], 0))
        files.append(path)
        grouped[key] = (max(newest, st.st_mtime), files, total + st.st_size)
    return [
        (key, newest, files, total)
        for key, (newest, files, total) in sorted(grouped.items(), key=lambda item: item[1][0])
    ]


def _grid_kinds(files: list[Path]) -> list[str]:
    """Art kinds represented by the evicted grid files of one owner."""
    kinds: list[str] = []
    for path in files:
        name = path.name
        stem = name.rsplit(".", 1)[0] if "." in name else name
        if stem.endswith("-icon"):
            kind = "icon"
        elif stem.endswith("-banner"):
            kind = "banner"
        elif stem.endswith("-background"):
            kind = "background"
        elif stem.endswith("-exe"):
            continue  # extracted locally, not a downloadable fetch kind
        else:
            kind = "cover"
        if kind not in kinds:
            kinds.append(kind)
    return kinds


def _record_evicted(key: str, files: list[Path]) -> None:
    """Remember the eviction in the kept manifest so auto-fetch skips it."""
    kinds = _grid_kinds(files)
    if not kinds:
        return
    from . import artwork_cache

    artwork_cache.mark_evicted_key(key, kinds)


def ensure_room(incoming: int) -> bool:
    """Make room for `incoming` new bytes; False when the item cannot fit.

    Evicts least recently touched owner groups (oldest newest-mtime
    first) until the downloadable total plus the incoming item fits
    the budget. With the budget off this is a no-op True. The
    walk+evict decision is serialized; writes landing after it can
    still overshoot by the in-flight items.
    """
    budget = budget_bytes()
    if budget <= 0:
        return True
    if incoming > budget:
        log.warning(
            "cache budget: item of %d bytes exceeds the %d-byte budget; not caching",
            incoming,
            budget,
        )
        return False
    with _LOCK:
        groups = _groups()
        total = sum(size for _key, _mtime, _files, size in groups)
        for key, _mtime, files, size in groups:
            if total + incoming <= budget:
                break
            for path in files:
                try:
                    path.unlink()
                except OSError as e:
                    log.debug("cache budget: cannot evict %s: %s", path, e)
            if not key.startswith("provider:"):
                _record_evicted(key, files)
            log.debug("cache budget: evicted %d file(s), %d bytes", len(files), size)
            total -= size
        return total + incoming <= budget


def room_for(path: Path, incoming: int) -> bool:
    """`ensure_room` for rewriting `path`: its current size is free room."""
    try:
        current = path.stat().st_size if path.is_file() else 0
    except OSError:
        current = 0
    return ensure_room(max(0, incoming - current))
