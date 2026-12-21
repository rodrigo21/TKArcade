# pyright: strict
# pyright: reportPrivateUsage=false
"""Library import discovery and application for the GUI.

Split from model.py: the GameListModel slots delegate here with the
model as host (busy state and ready signals stay on the model).
"""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

    from .model import GameListModel

from .. import config as cfgmod
from .. import steam as steammod

log = logging.getLogger("tkarcade.kirigami")


def library_candidates(host: GameListModel, source: str) -> dict[str, object]:
    """Rows and hint for one foreign library (synchronous, tests)."""
    return host._library_candidates_data(source)


def library_candidates_data(host: GameListModel, source: str) -> dict[str, object]:
    from .. import library_import as libmod

    try:
        found, hint = libmod.candidates(source)
    except Exception as e:  # never break the dialog on a reader bug
        log.warning("libraryCandidates(%s) failed: %s", source, e)
        return {"rows": [], "hint": f"Could not read the library: {e}"}
    rows: list[list[str]] = [
        [
            candidate.game.source_id,
            candidate.game.source_name or candidate.game.name,
            candidate.detail,
            candidate.state,
            candidate.target,
        ]
        for candidate in found
    ]
    return {"rows": rows, "hint": hint or ""}


def start_library_candidates(host: GameListModel, source: str) -> None:
    """Read one foreign library on a worker; result via the signal."""
    source = str(source or "")
    if source in host._library_busy:
        return
    host._library_busy.add(source)
    threading.Thread(
        target=library_candidates_worker,
        args=(
            host,
            source,
        ),
        daemon=True,
    ).start()


def library_candidates_worker(host: GameListModel, source: str) -> None:
    try:
        data: dict[str, object] = host._library_candidates_data(source)
    except Exception as e:  # a worker bug must not leave the dialog spinning
        log.warning("libraryCandidates(%s) worker failed: %s", source, e)
        data = {"rows": [], "hint": f"Could not read the library: {e}"}
    finally:
        host._library_busy.discard(source)
    host.libraryCandidatesReady.emit(source, data)


def import_library(host: GameListModel, source: str, keys: list[str]) -> str:
    """Import the selected rows (synchronous, tests)."""
    return host.importLibraryProfile(source, keys, "", [])


def start_library_import(host: GameListModel, source: str, keys: list[str]) -> None:
    """Import on a worker; the caller refreshes on the finished signal."""
    host.startLibraryImportProfile(source, keys, "", [])


def library_import_worker(
    host: GameListModel, source: str, keys: list[str], profile: str = "", groups: Iterable[str] = ()
) -> None:
    try:
        report, created = library_import_report(host, source, keys, profile, groups)
    finally:
        host._library_busy.discard(source)
    host.libraryImportFinished.emit(report, created)


def library_import_report(
    host: GameListModel, source: str, keys: list[str], profile: str = "", groups: Iterable[str] = ()
) -> tuple[str, list[str]]:
    from .. import library_import as libmod

    profile_cfg, profile_name = host._import_profile(profile)
    try:
        result = libmod.import_games(
            source,
            list(keys or []),
            profile=profile_cfg,
            groups=list(groups or []),
            profile_name=profile_name,
        )
    except Exception as e:
        log.warning("importLibrary(%s) failed: %s", source, e)
        return f"Import Failed: {e}", []
    label = libmod.SOURCE_LABELS.get(source, source)
    lines: list[str] = []
    if result.created:
        lines.append(f"Imported {len(result.created)} New Game(s) from {label}.")
    if result.skipped:
        lines.append(f"Skipped {len(result.skipped)} Game(s):")
        lines += [f"  • {name}: {reason}" for name, reason in result.skipped[:10]]
        if len(result.skipped) > 10:
            lines.append(f"  … and {len(result.skipped) - 10} more")
    if result.notes:
        lines.append("Notes:")
        for name, notes in list(result.notes.items())[:10]:
            lines.append(f"  {name}: {'; '.join(notes)}")
        if len(result.notes) > 10:
            lines.append(f"  … and {len(result.notes) - 10} more")
    return ("\n".join(lines) or "Nothing Selected."), list(result.created)


def _export_message(path: str, include_artwork: bool, appids: list[str] | None) -> str:
    try:
        saved = cfgmod.export_configs(path, include_artwork=bool(include_artwork), appids=appids)
    except Exception as e:
        return f"Export Failed: {e}"
    return f"Exported to {saved}"


def start_export(
    host: GameListModel,
    path: str,
    include_artwork: bool,
    appids: Iterable[str] | None = None,
) -> str:
    """Start an export worker; returns an immediate validation message or ''."""
    path = (path or "").strip()
    if not path:
        return ""
    selected = None if appids is None else [str(appid) for appid in appids]
    if selected is not None and not selected:
        return "Choose at Least One Game."
    threading.Thread(
        target=export_worker,
        args=(host, path, bool(include_artwork), selected),
        daemon=True,
    ).start()
    return ""


def export_worker(
    host: GameListModel, path: str, include_artwork: bool, appids: list[str] | None
) -> None:
    host.exportFinished.emit(_export_message(path, include_artwork, appids))


def _import_message(path: str) -> str:
    try:
        imported = cfgmod.import_configs(path)
    except Exception as e:
        return f"Import Failed: {e}"
    message = f"Imported {len(imported)} Game(s)"
    hooked = cfgmod.games_with_hooks(imported)
    if hooked:
        message += (
            f"; {len(hooked)} Carry Pre/Post Launch Commands — "
            f"Review Before Playing: {', '.join(hooked)}"
        )
    return message


def import_tarball(host: GameListModel, path: str) -> str:
    """Import an export tarball synchronously (tests/script callers)."""
    path = (path or "").strip()
    if not path:
        return ""
    message = _import_message(path)
    if message.startswith("Imported"):
        host.refresh()
    return message


def start_import(host: GameListModel, path: str) -> str:
    """Start an import worker; returns the immediate result or ''."""
    path = (path or "").strip()
    if not path:
        return ""
    threading.Thread(target=import_worker, args=(host, path), daemon=True).start()
    return ""


def import_worker(host: GameListModel, path: str) -> None:
    message = _import_message(path)
    if message.startswith("Imported"):
        host.backgroundDone.emit()
    host.importFinished.emit(message)


def stl_candidates(host: GameListModel) -> list[list[str]]:
    """Configured games that also have an STL config: [[appid, name]]."""
    try:
        names = {a: n for a, n in steammod.list_games()}
    except Exception:
        names = {}
    try:
        configured: set[str] = set(cfgmod.list_appids())
    except Exception:
        configured = set()
    try:
        from .. import stl_import as stimod

        stl = set(stimod.list_stl_appids())
    except Exception:
        return []
    games = [[a, names.get(a, a)] for a in sorted(configured & stl)]
    return sorted(games, key=lambda g: g[1].lower())


def import_stl(host: GameListModel, appids: Iterable[str]) -> str:
    """Import STL snapshots as profiles; returns the usage notice."""
    from .. import stl_import as stimod

    imported: list[str] = []
    skipped: list[str] = []
    reports: dict[str, list[str]] = {}
    for appid in appids or []:
        numeric = steammod.steam_appid(str(appid))
        raw = (
            stimod.parse_stl_conf(stimod.stl_config_dir() / "gamecfgs" / "id" / f"{numeric}.conf")
            if numeric
            else {}
        )
        if not raw:
            skipped.append(appid)
            continue
        cfg, report = stimod.map_to_gameconfig(appid, raw, base=cfgmod.load(appid))
        try:
            cfgmod.save(cfg)
        except Exception as e:
            skipped.append(appid)
            reports[appid] = [f"save failed: {e}"]
            continue
        imported.append(appid)
        if report:
            reports[appid] = report
    host.refresh()
    lines: list[str] = []
    if imported:
        lines.append("Applied the SteamTinkerLaunch Settings to the Live Config:")
        lines += [f"  • {a}" for a in imported]
    if skipped:
        lines.append("Skipped (No STL Config Found):")
        lines += [f"  • {a}" for a in skipped]
    details = "\n".join(f"{a}: {'; '.join(r)}" for a, r in reports.items() if r)
    if details:
        lines += ["", "Notes:", details]
    return "\n".join(lines) or "Nothing Selected."


def import_predecessor(host: GameListModel) -> str:
    """Copy TKSteamLaunch configs (missing files only); status message."""
    try:
        imported, skipped = cfgmod.import_tksteamlaunch()
    except (OSError, ValueError) as e:
        return f"Import Failed: {e}"
    lines = [f"Imported {len(imported)} File(s)."]
    if skipped:
        lines.append(f"Skipped {len(skipped)} Existing File(s).")
    host.refresh()
    return "\n".join(lines)


def itch_candidates(host: GameListModel) -> list[dict[str, object]]:
    """Installed itch.io games not configured yet, for Add Game."""
    from .. import itch as itchmod

    try:
        games, _hint = itchmod.list_games()
        configured = host._itch_configured()
    except Exception as e:
        log.warning("itchCandidates failed: %s", e)
        return []
    rows: list[dict[str, object]] = []
    for game in games:
        if game.store_id in configured:
            continue
        rows.append(
            {
                "id": game.store_id,
                "title": game.source_name,
                "kind": game.kind,
                "problem": game.problem,
                "enabled": not game.problem,
            }
        )
    return rows


def scan_candidates(host: GameListModel) -> list[list[str]]:
    """Unconfigured Steam games as [appid, name] pairs."""
    try:
        configured: set[str] = set(cfgmod.list_appids())
        cands = steammod.unconfigured_games(configured)
    except Exception:
        return []
    return [[str(a), str(n)] for a, n in cands]
