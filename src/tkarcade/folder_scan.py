# pyright: strict
"""Scan a folder for locally launchable game files (GUI helper, stdlib only).

Walks the chosen folder down to a configurable recursion depth and reports
every launch candidate (`.sh`, `.AppImage`, `.jar`, `.exe`, `.html`/`.htm`),
with the same launch mapping the itch.io reader uses. Hidden folders,
`__macosx`, `.git`, `node_modules` and known installer/helper executables
are skipped. Each candidate carries its resolved runtime/executable/args,
a problem message when something is missing, and whether a configured game
already points at the same path.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

from . import config as cfgmod
from .itch import launch_mapping

MAX_DEPTH = 10
DEFAULT_DEPTH = 2
MAX_CANDIDATES = 500
#: The two scan filters the UI exposes; Wine and UMU are not split here.
SCAN_KINDS = ("native", "windows")
_SUFFIXES = {
    ".sh": "native",
    ".appimage": "native",
    ".jar": "java",
    ".exe": "windows",
    ".html": "html",
    ".htm": "html",
}
_KIND_GROUP = {
    "native": "native",
    "java": "native",
    "html": "native",
    "windows": "windows",
}
_HELPER_RE = re.compile(
    r"^(unitycrashhandler|unins|uninstall|vc_?redist|dxsetup|setup|install|crashreport)",
    re.IGNORECASE,
)
_SKIP_DIRS = {".git", "node_modules", "__macosx"}


def _configured_games() -> dict[str, str]:
    out: dict[str, str] = {}
    for appid in cfgmod.list_appids():
        try:
            cfg = cfgmod.load(appid)
        except Exception:
            continue
        exe = cfg.general.custom_executable.strip()
        if not exe:
            continue
        name = cfg.general.name.strip() or appid
        try:
            out[os.path.realpath(os.path.expanduser(exe))] = name
        except OSError:
            out[os.path.abspath(os.path.expanduser(exe))] = name
    return out


def normalize_kinds(kinds: Iterable[str] | None) -> set[str]:
    """The selected scan filters; None means both."""
    if kinds is None:
        return set(SCAN_KINDS)
    wanted = {str(kind).strip().casefold() for kind in kinds}
    return {kind for kind in wanted if kind in SCAN_KINDS}


def _candidate(
    path: Path, browser: str, configured: dict[str, str], kinds: set[str]
) -> dict[str, object] | None:
    suffix = path.suffix.lower()
    kind = _SUFFIXES.get(suffix)
    if kind is None:
        return None
    if _KIND_GROUP[kind] not in kinds:
        return None
    if kind == "windows" and _HELPER_RE.match(path.name):
        return None
    target = os.fspath(path)
    runtime, executable, args, problem, _note = launch_mapping(kind, target, browser)
    if kind == "native" and not os.access(path, os.X_OK):
        problem = "Not executable."
    try:
        real = os.path.realpath(target)
    except OSError:
        real = os.path.abspath(target)
    already_as = configured.get(real, "")
    already = bool(already_as)
    enabled = not already and (kind == "windows" or not problem)
    return {
        "path": target,
        "name": path.parent.name or path.stem,
        "kind": kind,
        "runtime": runtime,
        "custom_executable": executable,
        "launch_args": args,
        "launch_cwd": os.fspath(path.parent),
        "problem": problem,
        "already_added": already,
        "already_as": already_as,
        "folder_duplicate": False,
        "enabled": enabled,
    }


def _rel_depth(current: str, root: Path) -> int:
    if current == os.fspath(root):
        return 0
    try:
        return os.path.relpath(current, root).count(os.sep) + 1
    except ValueError:
        return 0


def _walk_rows(
    root: Path,
    max_rel: int,
    browser: str,
    configured: dict[str, str],
    chosen: set[str],
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for current, dirs, files in os.walk(root):
        rel_depth = _rel_depth(current, root)
        dirs[:] = sorted(
            name for name in dirs if not name.startswith(".") and name.casefold() not in _SKIP_DIRS
        )
        if rel_depth >= max_rel:
            dirs[:] = []
        for name in sorted(files):
            if name.startswith("."):
                continue
            candidate = _candidate(Path(current) / name, browser, configured, chosen)
            if candidate is not None:
                rows.append(candidate)
                if len(rows) >= MAX_CANDIDATES:
                    return rows
    return rows


def _mark_duplicates(rows: list[dict[str, object]]) -> None:
    """Flag Windows candidates when one folder also holds native ones."""
    groups: dict[str, set[str]] = {}
    for row in rows:
        group = _KIND_GROUP.get(str(row.get("kind") or ""), "")
        parent = str(row.get("launch_cwd") or "")
        if group and parent:
            groups.setdefault(parent, set()).add(group)
    for row in rows:
        group = _KIND_GROUP.get(str(row.get("kind") or ""), "")
        parent = str(row.get("launch_cwd") or "")
        row["folder_duplicate"] = group == "windows" and len(groups.get(parent, set())) > 1


def scan_folder(
    folder: str,
    depth: int = DEFAULT_DEPTH,
    browser: str = "",
    kinds: Iterable[str] | None = None,
) -> list[dict[str, object]]:
    """Every launch candidate under `folder` up to `depth` levels deep.

    `depth` counts directory levels visited including the chosen folder
    itself (1 = files directly in the folder, 2 = plus one sublevel).
    `kinds` filters the candidates by the UI's two groups: `native`
    (scripts, AppImage, jar, HTML) and `windows` (`.exe`).
    """
    root = Path(str(folder or "").strip()).expanduser()
    if not root.is_dir():
        return []
    levels = max(1, min(MAX_DEPTH, int(depth or DEFAULT_DEPTH)))
    chosen = normalize_kinds(kinds)
    if not chosen:
        return []
    rows = _walk_rows(root, levels - 1, browser, _configured_games(), chosen)
    _mark_duplicates(rows)
    return rows
