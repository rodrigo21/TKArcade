# pyright: strict
"""Read the itch.io app's installed games (GUI/helper-only, read-only).

The itch app owns downloads and updates. This module only reads its
SQLite database and the install receipts: it never writes to either, and
the launcher never imports it.
"""

from __future__ import annotations

import gzip
import json
import logging
import os
import re
import shlex
import shutil
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from . import config as cfgmod
from . import runtimes

log = logging.getLogger("tkarcade.itch")

SOURCE = "itch"
#: The database is small; a locked app should fail fast, not freeze the UI.
TIMEOUT = 0.8
_HTML_NAMES = ("index.html", "index.htm")


@dataclass
class ItchGame:
    """One installed itch.io cave, resolved to a launch mapping."""

    store_id: str
    slug: str
    source_name: str
    name: str
    version: str = ""
    tag: str = ""
    url: str = ""
    install_path: str = ""
    target: str = ""  # relative to install_path
    target_path: str = ""
    runtime: str = ""  # native|wine|umu
    custom_executable: str = ""
    launch_args: str = ""
    working_dir: str = ""
    kind: str = ""  # native|windows|java|html
    problem: str = ""
    notes: list[str] = field(default_factory=list[str])


def database_paths() -> list[Path]:
    """Native and Flatpak itch app database locations, in order."""
    home = Path.home()
    return [
        home / ".config" / "itch" / "db" / "butler.db",
        home / ".var" / "app" / "io.itch.itch" / "config" / "itch" / "db" / "butler.db",
    ]


def find_database() -> Path | None:
    """The first existing itch app database (None when the app is absent)."""
    for path in database_paths():
        try:
            if path.is_file():
                return path
        except OSError:
            continue
    return None


def _read_rows(path: Path) -> list[sqlite3.Row]:
    uri = path.as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=TIMEOUT)
    con.row_factory = sqlite3.Row
    try:
        return list(
            con.execute(
                """
                select c.game_id, g.title, g.url, g.classification,
                       c.install_folder_name, c.verdict,
                       il.path as install_root
                from caves c
                left join games g on g.id = c.game_id
                left join install_locations il on il.id = c.install_location_id
                """
            )
        )
    finally:
        con.close()


def _json(value: object) -> dict[str, object]:
    try:
        data = json.loads(str(value or ""))
    except (TypeError, ValueError):
        return {}
    return cast("dict[str, object]", data) if isinstance(data, dict) else {}


def _base_path(verdict: dict[str, object], root: str, folder: str) -> str:
    base = str(verdict.get("basePath") or "").strip()
    if base:
        return base
    if root and folder:
        return os.path.join(root, folder)
    return ""


def _first_candidate(verdict: dict[str, object]) -> tuple[str, str]:
    """(relative path, flavor) from the itch app's resolved candidates."""
    raw = verdict.get("candidates")
    candidates = cast("list[object]", raw) if isinstance(raw, list) else []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        entry = cast("dict[str, object]", candidate)
        path = str(entry.get("path") or "").strip()
        if path:
            return path, str(entry.get("flavor") or "").strip().lower()
    return "", ""


def _receipt_files(base: str) -> list[str]:
    """Installed files from ``.itch/receipt.json.gz`` (never raises)."""
    if not base:
        return []
    path = os.path.join(base, ".itch", "receipt.json.gz")
    try:
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            receipt = json.load(handle)
    except (OSError, ValueError):
        return []
    if not isinstance(receipt, dict):
        return []
    files = cast("dict[str, object]", receipt).get("files")
    return [str(rel) for rel in cast("list[object]", files or []) if str(rel).strip()]


def _depth(path: str) -> int:
    return path.replace("\\", "/").count("/")


def _receipt_candidate(files: list[str], base: str) -> tuple[str, str]:
    """Best launch file in a receipt, by depth and known extension."""
    wanted = (
        (".sh", "script"),
        (".appimage", "executable"),
        (".jar", "jar"),
        (".exe", "windows"),
        (".html", "html"),
        (".htm", "html"),
    )
    for suffix, flavor in wanted:
        hits = [rel for rel in files if rel.lower().endswith(suffix)]
        if not hits:
            continue
        hits.sort(key=lambda rel: (_depth(rel), rel.casefold()))
        if suffix in (".html", ".htm"):
            named = [rel for rel in hits if os.path.basename(rel).lower() in _HTML_NAMES]
            if named:
                hits = named
        return hits[0], flavor
    return "", ""


#: An installer-only receipt lists the archive, not the extracted files.
#: Scanning is the last resort, bounded so a huge game tree stays cheap.
_SCAN_DEPTH = 4
_SCAN_ORDER = (
    (".sh", "script"),
    (".appimage", "executable"),
    (".jar", "jar"),
    (".exe", "windows"),
    (".html", "html"),
    (".htm", "html"),
)
_SCAN_HELPER = re.compile(
    r"^(unitycrashhandler|unins|uninstall|vc_?redist|dxsetup|setup|install|crashreport)",
    re.IGNORECASE,
)


def _scan_candidate(base: str) -> tuple[str, str]:
    """Find a launch file in an install whose receipt lists only an archive."""
    if not base or not os.path.isdir(base):
        return "", ""
    ranks = {suffix: rank for rank, (suffix, _flavor) in enumerate(_SCAN_ORDER)}
    best: tuple[tuple[int, int, int, str], str, str] | None = None
    for root, dirs, files in os.walk(base):
        depth = os.path.relpath(root, base).count(os.sep) if root != base else 0
        dirs[:] = [
            name for name in dirs if not name.startswith(".") and name.casefold() != "__macosx"
        ]
        if depth >= _SCAN_DEPTH:
            dirs[:] = []
        for name in files:
            suffix = os.path.splitext(name.lower())[1]
            flavor = next((f for s, f in _SCAN_ORDER if s == suffix), "")
            if not flavor or name.startswith("."):
                continue
            if suffix == ".exe" and _SCAN_HELPER.match(name):
                continue
            rel = os.path.relpath(os.path.join(root, name), base)
            index_bonus = 0 if os.path.basename(name).lower() in _HTML_NAMES else 1
            key = (ranks[suffix], depth, index_bonus, rel.casefold())
            if best is None or key < best[0]:
                best = (key, rel, flavor)
    if best is None:
        return "", ""
    return best[1], best[2]


def _kind(flavor: str, rel: str) -> str:
    suffix = os.path.splitext(rel.lower())[1]
    if flavor == "html" or suffix in (".html", ".htm"):
        return "html"
    if flavor == "jar" or suffix == ".jar":
        return "java"
    if suffix == ".exe":
        return "windows"
    if flavor in ("script", "executable", "") or suffix in (".sh", ".appimage"):
        return "native"
    return "native"


def html_launch(target: str, browser: str = "") -> tuple[str, str, str, str, str]:
    """(runtime, executable, args, problem, note) for an HTML target."""
    note = "HTML game: opens in the browser; some games need the itch app."
    if browser.strip():
        opener = shutil.which(browser.strip())
        if not opener:
            return "native", "", "", "The configured web browser was not found.", ""
        return "native", opener, shlex.quote(target), "", note
    opener = shutil.which("xdg-open")
    if opener:
        return "native", opener, shlex.quote(target), "", note
    opener = shutil.which("gio")
    if opener:
        return "native", opener, shlex.join(["open", target]), "", note
    return "native", "", "", "No browser opener is available.", ""


def launch_mapping(kind: str, target: str, browser: str = "") -> tuple[str, str, str, str, str]:
    """(runtime, executable, args, problem, note) for a launch target."""
    if kind == "windows":
        if runtimes.wine_path():
            return "wine", target, "", "", ""
        if shutil.which("umu-run"):
            return "umu", target, "", "", ""
        return "wine", target, "", "Wine or UMU is not installed.", ""
    if kind == "java":
        java = shutil.which("java")
        if not java:
            return "native", "", "", "Java is not installed.", ""
        return "native", java, shlex.join(["-jar", target]), "", "Runs with Java."
    if kind == "html":
        return html_launch(target, browser)
    return "native", target, "", "", ""


def _game(row: sqlite3.Row, browser: str = "") -> ItchGame | None:
    store_id = str(row["game_id"] or "").strip()
    title = str(row["title"] or "").strip()
    if not store_id or not title:
        return None
    folder = str(row["install_folder_name"] or "").strip()
    verdict = _json(row["verdict"])
    base = _base_path(verdict, str(row["install_root"] or ""), folder)
    rel, flavor = _first_candidate(verdict)
    if not rel:
        rel, flavor = _receipt_candidate(_receipt_files(base), base)
    if not rel:
        rel, flavor = _scan_candidate(base)
    source_name = title
    name, version, tag = cfgmod.split_name_suffixes(source_name)
    slug = (
        cfgmod.local_slug(name)
        or cfgmod.local_slug(folder)
        or cfgmod.local_slug(source_name)
        or store_id
    )
    game = ItchGame(
        store_id=store_id,
        slug=slug,
        source_name=source_name,
        name=name or title,
        version=version,
        tag=tag,
        url=str(row["url"] or "").strip(),
        install_path=base,
        target=rel,
    )
    if not base:
        game.problem = "The install folder is unknown."
        return game
    if not rel:
        game.problem = "No launch target was found."
        return game
    target = os.path.normpath(os.path.join(base, rel))
    game.target_path = target
    game.working_dir = os.path.dirname(target)
    kind = _kind(flavor, rel)
    game.kind = kind
    runtime, executable, args, problem, note = launch_mapping(kind, target, browser)
    game.runtime = runtime
    game.custom_executable = executable
    game.launch_args = args
    game.problem = problem
    if note:
        game.notes.append(note)
    return game


def migrate_old_ids() -> list[tuple[str, str]]:
    """Rename IDs generated from the install folder to the title slug.

    Only an ID that still equals ``itch-<install folder slug>`` moves;
    a hand-picked ID or one that already follows the title stays.
    Returns the (old, new) pairs actually renamed.
    """
    from . import steam as steammod

    moved: list[tuple[str, str]] = []
    for appid in cfgmod.list_appids():
        if not steammod.is_itch_id(appid):
            continue
        try:
            cfg = cfgmod.load(appid)
        except Exception:
            continue
        if cfg.store.kind != "itch" or not cfg.store.path:
            continue
        folder = Path(cfg.store.path).name
        folder_slug = cfgmod.local_slug(folder)
        if not folder_slug or appid != f"itch-{folder_slug}":
            continue
        body = cfgmod.local_slug(cfg.general.name) or cfgmod.local_name_hash(cfg.general.name)
        wanted = f"itch-{body}"
        if wanted == appid or cfgmod.game_file(wanted).exists():
            continue
        error = cfgmod.rename_game_id(appid, wanted, cfg)
        if error:
            log.warning("itch id migration(%s -> %s) failed: %s", appid, wanted, error)
            continue
        moved.append((appid, wanted))
        log.info("itch id migrated: %s -> %s", appid, wanted)
    return moved


@dataclass
class ItchCollection:
    """One itch.io collection from the local app database."""

    key: str
    name: str
    game_ids: list[str]


def list_collections() -> tuple[list[ItchCollection], str]:
    """Collections read-only from butler.db (`collections` + `collection_games`)."""
    path = find_database()
    if path is None:
        return [], "The itch.io app database was not found."
    uri = path.as_uri() + "?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True, timeout=TIMEOUT)
    except sqlite3.Error as e:
        log.warning("itch collections open failed: %s", e)
        return [], "Could not open the itch.io database."
    try:
        rows = list(
            con.execute(
                """
                select c.id, c.title, cg.game_id
                from collections c
                left join collection_games cg on cg.collection_id = c.id
                """
            )
        )
    except sqlite3.Error as e:
        log.warning("itch collections read failed: %s", e)
        return [], "No Collections in the itch.io Database."
    finally:
        con.close()
    grouped: dict[str, tuple[str, set[str]]] = {}
    for row in rows:
        key = str(row[0])
        title = str(row[1] or "").strip() or key
        grouped.setdefault(key, (title, set()))
        game_id = row[2]
        if game_id is not None:
            grouped[key][1].add(str(game_id))
    out = [
        ItchCollection(key=key, name=name, game_ids=sorted(ids))
        for key, (name, ids) in grouped.items()
        if ids
    ]
    out.sort(key=lambda collection: collection.name.casefold())
    return out, ""


def list_games() -> tuple[list[ItchGame], str]:
    """Installed itch.io games, deduped by game ID, plus a reader hint."""
    path = find_database()
    if path is None:
        return [], "The itch.io app database was not found."
    try:
        rows = _read_rows(path)
    except sqlite3.Error as e:
        log.warning("itch database read failed: %s", e)
        return [], "Could not read the itch.io database; close the app and try again."
    except OSError as e:
        log.warning("itch database open failed: %s", e)
        return [], "Could not open the itch.io database."
    try:
        browser = cfgmod.load_preferences().web_browser
    except Exception:
        browser = ""
    games: list[ItchGame] = []
    seen: set[str] = set()
    for row in rows:
        game = _game(row, browser)
        if game is None or game.store_id in seen:
            continue
        seen.add(game.store_id)
        games.append(game)
    games.sort(key=lambda item: item.source_name.casefold())
    if not games:
        return [], "No installed itch.io games were found."
    return games, ""
