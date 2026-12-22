# pyright: strict
# The host is the model itself (same-package collaborator), so its
# protected members are used deliberately throughout this module.
# pyright: reportPrivateUsage=false
"""Play routing and running-game lifecycle for the GUI.

Split from model.py: the GameListModel slots delegate here with the
model as host (running state, timers and signals stay on the model).
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from .. import config as cfgmod
from .. import history as histmod
from .. import launcher as launchermod
from .. import running as runningmod
from .. import steam as steammod
from .. import xdg

if TYPE_CHECKING:
    from .model import GameListModel

log = logging.getLogger("tkarcade.kirigami")

#: How long a just-pressed Play counts as running while the launcher
#: is still starting (its record appears only once the game spawns).
STARTING_SECONDS = 60.0


def _starting_active(host: GameListModel, appid: str) -> bool:
    """True while a Play pressed for `appid` is still starting up.

    Expired entries are dropped here so the guard in `play` stays the
    only reader of the startup window.
    """
    started_at = host._starting.get(appid)
    if started_at is None:
        return False
    if time.monotonic() - started_at > STARTING_SECONDS:
        host._starting.pop(appid, None)
        return False
    return True


def play(host: GameListModel, appid: str) -> bool:
    """Play routing: Steam ids via the client, local ids direct."""
    kind = steammod.origin(appid)
    try:
        # A second Play for a running local/itch game would spawn a
        # second launcher on the same prefix; Steam dedups its own path.
        # Pressing Play during launcher startup counts as running too:
        # the record only appears once the game actually spawns.
        if kind != "steam" and (_starting_active(host, appid) or runningmod.read(appid)):
            host.launchReported.emit(False, kind, host._display_name(appid), "")
            return False
        if kind == "steam":
            numeric = steammod.steam_appid(appid)
            if not numeric:
                log.warning("play refused: not a Steam App ID: %s", appid)
                host.launchReported.emit(False, kind, host._display_name(appid), "")
                return False
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            launchermod.plant_menu_skip(appid)
            ok = bool(QDesktopServices.openUrl(QUrl(f"steam://rungameid/{numeric}")))
            if not ok:
                launchermod.consume_menu_skip(appid)
                host.launchReported.emit(False, kind, host._display_name(appid), "")
            return ok
        if kind == "itch":
            try:
                cfg = cfgmod.load(appid)
                error = host._repair_itch_target(appid, cfg)
            except Exception:
                error = ""
            if error:
                host.launchReported.emit(False, kind, host._display_name(appid), error)
                return False
        launchermod.launch_local_detached(appid)
        host._starting[appid] = time.monotonic()
        # Steam handoffs report nothing: the client owns the launch.
        host.launchReported.emit(True, kind, host._display_name(appid), "")
        return True
    except Exception as e:  # never crash the list on a launch failure
        host._starting.pop(appid, None)
        log.warning("play(%s) failed: %s", appid, e)
        host.launchReported.emit(False, kind, host._display_name(appid), str(e))
        return False


def load_running(host: GameListModel) -> dict[str, dict[str, object]]:
    """Live running records by AppID (never raises: a poll, not a load)."""
    try:
        return runningmod.list_running()
    except Exception as e:
        log.warning("running records unreadable: %s", e)
        return {}


def stop_timers(host: GameListModel) -> None:
    host._closing = True
    for timer in (host._running_timer, host._kill_timer, host._warm_timer):
        try:
            timer.stop()
        except RuntimeError:
            pass  # already deleted with the C++ parent


def refresh_running(host: GameListModel) -> None:
    """Re-read the launcher's records; repaint only on a change."""
    if host._closing:
        return
    running = load_running(
        host,
    )
    changed = running.keys() != host._running.keys()
    host._running = running
    for appid in [a for a in host._starting if a in running]:
        del host._starting[appid]
    pending = host._kill_record
    if pending is not None:
        live = running.get(str(pending.get("appid")))
        # The game exited (or a new launch replaced it): the escalating
        # SIGKILL would hit the launcher's post-hook instead.
        if live is None or live.get("pid") != pending.get("pid"):
            host._kill_timer.stop()
            host._kill_record = None
    if not changed:
        return
    if host._rows:
        host.dataChanged.emit(
            host.index(0, 0),
            host.index(len(host._rows) - 1, host.columnCount() - 1),
            [host.RunningRole],
        )
    host.runningChanged.emit()


def _clear_finished_starting(host: GameListModel) -> None:
    """End the startup window of the AppID the newest log line names.

    A launcher exiting before its running record exists (fast failure:
    missing exe, runtime not set, hook failure) never writes a record;
    every exit still appends a global log line, so that line ends the
    window and a retry needs no 60 s wait.
    """
    if not host._starting:
        return
    try:
        sessions = histmod.parse_log(xdg.log_file())
    except Exception:
        return
    if sessions:
        host._starting.pop(sessions[-1].appid, None)


def poll_history(host: GameListModel) -> None:
    """Reload rows when the launcher appended a session line."""
    if host._closing:
        return
    if host._log_signature() != host._log_sig:
        _clear_finished_starting(host)
        host.refresh()


def running_ids(host: GameListModel) -> list[str]:
    return list(host._running)


# QML bindings cannot depend on isRunning(); this list is their
# notifying dependency (menu entries, badges).


def is_running(host: GameListModel, appid: str) -> bool:
    """True while a launcher we started still has the game open."""
    return str(appid) in host._running


def terminate(host: GameListModel, appid: str) -> bool:
    """Ask the game's launcher to stop it (SIGTERM, then SIGKILL)."""
    record = runningmod.terminate(appid)
    name = host._display_name(appid)
    if record is None:
        refresh_running(
            host,
        )
        host.terminateReported.emit(False, name, "")
        return False
    host._kill_record = record
    host._kill_timer.start(host.TERMINATE_GRACE_MS)
    host.terminateReported.emit(True, name, "")
    return True


def force_kill(host: GameListModel) -> None:
    """A launcher that ignored SIGTERM takes the group down with it."""
    if host._closing:
        return
    record, host._kill_record = host._kill_record, None
    # Only while that very launcher still holds the record: after the
    # game exits the launcher runs its post-hook with the record gone,
    # and SIGKILL there would skip the display/audio restore.
    live = runningmod.read(str(record.get("appid"))) if record else None
    if (
        record is not None
        and live is not None
        and live.get("pid") == record.get("pid")
        and runningmod.kill(record)
    ):
        log.warning("terminate: SIGKILL to the process group of pid %s", record.get("pid"))
    refresh_running(
        host,
    )
