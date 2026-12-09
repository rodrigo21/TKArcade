"""QML game list model: stdlib core underneath, QtCore only on top."""

from __future__ import annotations

import io
import logging
import os
import re
import shlex
import shutil
import subprocess
import threading
import unicodedata
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QAbstractTableModel,
    QEvent,
    QMetaObject,
    QModelIndex,
    QObject,
    QSortFilterProxyModel,
    Qt,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtQuick import QQuickItem

from .. import artwork as artmod
from .. import config as cfgmod
from .. import exeicon as exeiconmod
from .. import graphics as graphicsmod
from .. import history as histmod
from .. import launcher as launchermod
from .. import metadata as metamod
from .. import protondb as pdbmod
from .. import releasedate as rdmod
from .. import running as runningmod
from .. import runtime_archives as archivesmod
from .. import runtimes, xdg
from .. import steam as steammod
from .. import winetricks as wtmod
from ..backends import network as net_backend
from ..backends.notify import format_duration
from . import artwork_io as artio

log = logging.getLogger("tkarcade.kirigami")

#: An official Steam client icon below this side is worse than the icon
#: a local executable ships or a community one; a fetch tries SteamGridDB.
WEAK_ICON_SIDE = 128


def _apply_metadata(cfg, data: dict) -> None:
    """Write the Details metadata fields into a config (helper keeps lint sane)."""
    md = cfg.metadata
    md.version = str(data.get("version", "")).strip()
    md.date = str(data.get("date", "")).strip()
    md.tag = str(data.get("tag", "")).strip()
    md.description = str(data.get("description", "")).strip()
    md.developer = str(data.get("developer", "")).strip()
    md.publisher = str(data.get("publisher", "")).strip()
    md.genre = cfgmod.normalize_genre(data.get("genre", ""))
    md.series = str(data.get("series", "")).strip()
    raw_ratings = data.get("age_ratings", [])
    if isinstance(raw_ratings, str):
        raw_ratings = [part.strip() for part in raw_ratings.split(",")]
    elif not isinstance(raw_ratings, (list, tuple)):
        raw_ratings = []
    ratings = []
    for value in raw_ratings:
        rating = str(value).strip()
        if rating in cfgmod.AGE_RATINGS and rating not in ratings:
            ratings.append(rating)
    md.age_ratings = ratings
    region = str(data.get("region", "")).strip().lower()
    md.region = region if region in cfgmod.REGIONS else ""
    status = str(data.get("status", "")).strip().lower()
    md.status = status if status in cfgmod.GAME_STATUSES else ""
    md.locked = cfgmod.normalize_locked_fields(data.get("locked", ""))
    md.steam_appid = cfgmod.normalize_steam_appid(data.get("steam_appid", ""))
    md.vndb_id = cfgmod.normalize_vndb_id(data.get("vndb_id", ""))
    md.vndb_release = (
        cfgmod.normalize_vndb_release(data.get("vndb_release", "")) if md.vndb_id else ""
    )
    md.igdb_id = cfgmod.normalize_igdb_id(data.get("igdb_id", ""))
    # Only a caller that carries the field writes it: an older form map
    # without tags must not clear the list on save.
    if "tags" in data:
        raw_tags = data.get("tags", [])
        if isinstance(raw_tags, str):
            raw_tags = raw_tags.split(",")
        md.tags = cfgmod.normalize_tags(raw_tags)
    # Same guard as tags: an older form map without links must not
    # clear the rows on save.
    if "links" in data:
        md.links = cfgmod.clean_links(data.get("links", []))


def _split_display_suffixes(data: dict) -> None:
    """Move a name's ``[version]``/``(state tag)`` into empty form fields."""
    name, version, tag = cfgmod.split_name_suffixes(str(data.get("name", "")))
    data["name"] = name
    if version and not str(data.get("version", "")).strip():
        data["version"] = version
    if tag and not str(data.get("tag", "")).strip():
        data["tag"] = tag


def _fill_metadata(cfg, data: dict) -> bool:
    """Fill a config's empty metadata fields from any provider payload.

    Fill-empty only, and a locked field stays out even when it is empty: a
    lock is a decision, not a default. The two list fields are written
    only when the game has none, because a fill nobody previewed must not
    merge (`decisions/metadata-merge.md` §5). Links are the exception:
    they append by url, so manual rows stay put and a known page never
    lands twice. Returns whether anything changed.
    """
    md = cfg.metadata
    locked = set(cfgmod.normalize_locked_fields(md.locked).split(","))
    changed = False
    for name in ("description", "developer", "publisher", "genre", "series"):
        value = str(data.get(name, "") or "").strip()
        if name == "genre":
            value = cfgmod.normalize_genre(value)
        if value and name not in locked and not getattr(md, name):
            setattr(md, name, value)
            changed = True
    date = str(data.get("date", "") or "").strip()
    if date and "date" not in locked and not md.date and cfgmod.metadata_date_valid(date):
        md.date = date
        changed = True
    ratings = data.get("age_ratings")
    known = [
        str(value).strip()
        for value in (ratings if isinstance(ratings, list) else [])
        if str(value).strip() in cfgmod.AGE_RATINGS
    ]
    if known and "age_ratings" not in locked and not md.age_ratings:
        md.age_ratings = list(dict.fromkeys(known))
        changed = True
    raw_tags = data.get("tags")
    tags = cfgmod.normalize_tags(raw_tags if isinstance(raw_tags, list) else [])
    if tags and "tags" not in locked and not md.tags:
        md.tags = tags
        changed = True
    known_urls = {row["url"] for row in md.links}
    incoming = [
        row for row in cfgmod.clean_links(data.get("links")) if row["url"] not in known_urls
    ]
    if incoming:
        md.links = [*md.links, *incoming]
        changed = True
    return changed


#: Solid status badge colors (background, text). The text is always black:
#: every background is light enough for WCAG AA at badge size.
STATUS_STYLE: dict[str, tuple[str, str]] = {
    "abandoned": ("#F44336", "#000000"),
    "beaten": ("#9CCC65", "#000000"),
    "completed": ("#66BB6A", "#000000"),
    "not_played": ("#BDBDBD", "#000000"),
    "on_hold": ("#FFC107", "#000000"),
    "plan_to_play": ("#4FC3F7", "#000000"),
    "played": ("#4DD0E1", "#000000"),
    "playing": ("#81C784", "#000000"),
}

#: Preferred symbol fonts for the Unicode status glyphs, in fallback order.
SYMBOL_FONTS = (
    "Noto Sans Symbols 2",
    "Noto Sans Symbols",
    "DejaVu Sans",
    "Segoe UI Symbol",
    "Apple Symbols",
    "Symbola",
)
_SYMBOL_FONT_FAMILY: str | None = None

#: `wine --version` per (binary, mtime): the manager probes on open, never
#: on the launch path.
_WINE_VERSION_CACHE: dict[tuple[str, float], str] = {}

# `tkarcade --version` of the binary Steam resolves from PATH, cached by
# path plus mtime: the launch-options row compares it with this build.
_PATH_VERSION_CACHE: dict[str, tuple[int, str]] = {}


def _path_tkarcade_version() -> tuple[str, str]:
    """(path, version) of the `tkarcade` on PATH, along with which Steam runs."""
    import subprocess

    exe = shutil.which("tkarcade")
    if not exe:
        return "", ""
    try:
        mtime = Path(exe).stat().st_mtime_ns
    except OSError:
        mtime = 0
    hit = _PATH_VERSION_CACHE.get(exe)
    if hit is not None and hit[0] == mtime:
        return exe, hit[1]
    version = ""
    try:
        proc = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=5)
        if proc.returncode == 0:
            version = (proc.stdout or "").strip().splitlines()[0]
    except Exception:
        version = ""
    _PATH_VERSION_CACHE[exe] = (mtime, version)
    return exe, version


def validate_local_game(name: str, exe: str) -> str:
    """Return an error string, or '' when the pair is acceptable."""
    if not name.strip():
        return "Give the Game a Name."
    if not exe.strip():
        return "Pick the Game Executable."
    if not os.path.isfile(exe.strip()) and shutil.which(exe.strip()) is None:
        return f"Executable Not Found: {exe.strip()}"
    return ""


#: Executable suffixes a suggested game name drops. Lowercase.
_NAME_EXE_SUFFIXES = (
    ".appimage",
    ".x86_64",
    ".x86",
    ".sh",
    ".exe",
    ".bat",
    ".bin",
    ".run",
)
#: Wrapper names that say nothing about the game: fall back to the folder.
_NAME_GENERIC = {
    "game",
    "start",
    "launch",
    "run",
    "play",
    "renpy",
    "start_game",
    "startgame",
}
#: Platform suffixes a distribution folder carries.
_NAME_FOLDER_SUFFIXES = (
    "-linux",
    "_linux",
    "-windows",
    "_windows",
    "-win",
    "_win",
    "-x86_64",
    "_x86_64",
)


def _name_without_suffix(name: str) -> str:
    """Executable file name without one known suffix."""
    lower = name.lower()
    for suffix in _NAME_EXE_SUFFIXES:
        if lower.endswith(suffix) and len(name) > len(suffix):
            return name[: -len(suffix)]
    return name


def _name_from_folder(path: Path) -> str:
    """Parent folder without its platform suffix ('' when there is none)."""
    folder = path.parent.name.strip()
    lowered = folder.lower()
    for suffix in _NAME_FOLDER_SUFFIXES:
        if lowered.endswith(suffix) and len(folder) > len(suffix):
            return folder[: -len(suffix)].strip()
    return folder


def suggest_game_name(path: str) -> str:
    """Best-effort game name from an executable path ('' when there is none).

    Drops the executable suffix; a generic wrapper (``start.sh``) uses the
    distribution folder instead, without its platform suffix; a Ren'Py
    ``.sh`` with a non-generic ``.exe`` beside it uses that stem.
    """
    text = str(path or "").strip()
    if not text:
        return ""
    p = Path(text)
    name = _name_without_suffix(p.name)
    if name.lower() not in _NAME_GENERIC:
        return name
    if p.suffix.lower() == ".sh":
        sibling = p.with_suffix(".exe")
        try:
            if sibling.is_file() and sibling.stem.strip():
                candidate = sibling.stem.strip()
                if candidate.lower() not in _NAME_GENERIC:
                    return candidate
        except OSError:
            pass
    return _name_from_folder(p) or name


def _split_args(text: str) -> list[str]:
    """Shell-like split for the args fields (falls back to whitespace)."""
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


def _dep_binary(name: str, enabled: bool, note: str = "") -> dict:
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


def _played_cells(st) -> tuple[str, int, str, str, int]:
    """(duration, seconds, tooltip, last played, last epoch) for one game."""
    if st is None:
        return "—", -1, "No Recorded Sessions", "—", -1
    last = st.last.replace("T", " ")
    try:
        from datetime import datetime

        last_secs = int(datetime.fromisoformat(st.last).timestamp())
    except (ValueError, TypeError):
        last_secs = -1
    tip = f"{st.runs} sessions · last {last} · {st.fails} failures"
    return format_duration(st.total_dur), st.total_dur, tip, last[:16], last_secs


def _assignment_rows(rows) -> tuple[dict[str, str], set[str]]:
    """Split picker rows into labels to add and keys to drop.

    A checked row (state 2) reaches every selected game, an unchecked row
    (state 0) leaves every one, and a partial row (state 1) leaves each
    game as it is, as Lutris does with its inconsistent boxes.
    """
    add: dict[str, str] = {}
    drop: set[str] = set()
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        label = str(row.get("name", "")).strip()
        if not label:
            continue
        try:
            state = int(row.get("state", 0))
        except (TypeError, ValueError):
            continue
        if state >= 2:
            add.setdefault(label.lower(), label)
        elif state == 0:
            drop.add(label.lower())
    drop -= add.keys()
    return add, drop


def _assign_onto(values, add: dict[str, str], drop: set[str], normalize):
    """(current, wanted) after the drop and add passes, both normalized."""
    current = normalize(values)
    wanted = [value for value in current if value.lower() not in drop]
    seen = {value.lower() for value in wanted}
    for key, label in add.items():
        if key not in seen:
            wanted.append(label)
            seen.add(key)
    return current, normalize(wanted)


class _QuitFilter(QObject):
    """Ctrl+Q to quit for watched windows (never raises).

    Installed per top-level window (never application-wide: wrapping
    arbitrary QML watched objects aborts shiboken at startup).
    """

    def __init__(self, quit_fn=None, parent=None):
        super().__init__(parent)
        self._quit_fn = quit_fn

    def eventFilter(self, watched, event):
        try:
            if (
                event.type() == QEvent.Type.KeyPress
                and event.key() == Qt.Key.Key_Q
                and event.modifiers() & Qt.KeyboardModifier.ControlModifier
                and not event.isAutoRepeat()
            ):
                if self._quit_fn is not None:
                    self._quit_fn()
                else:
                    from PySide6.QtCore import QCoreApplication

                    QCoreApplication.quit()
                return True
        except Exception:
            pass
        return False


class _DialogKeyFilter(QObject):
    """Escape closes a watched dialog; Enter stays with the dialog body.

    A QML `Window` is not a `QDialog`: nothing maps Escape to reject() for
    it, and with no field focused its focus item is the window root, so the
    key never reaches a QML `Keys` handler on the body. An open popup (a
    combo list, a menu) handles Escape itself, so the filter only closes
    the window when none is open. Enter is left to the body's
    `Keys.onReturnPressed` (it knows the window's default buttons).
    """

    def eventFilter(self, watched, event):
        try:
            if (
                event.type() == QEvent.Type.KeyPress
                and not event.isAutoRepeat()
                and event.key() == Qt.Key.Key_Escape
            ):
                if _popup_open(watched):
                    # Let the popup take it; Qt closes the list itself.
                    return False
                watched.close()
                return True
        except Exception:
            pass
        return False


def _popup_open(window) -> bool:
    """Whether a popup (menu, combo list) is open in `window`.

    Walks the popup's visual items, never the `Controls.Menu` object: a
    Python wrapper of a Menu damages PySide's wrapper cache for the rest
    of the process (docs/QML-NOTES.md). `QQuickPopupItem` exists for every
    declared popup and is visible only while it is open.
    """
    try:
        for item in window.findChildren(QQuickItem):
            if item.metaObject().className() == "QQuickPopupItem" and item.property("visible"):
                return True
    except Exception:
        pass
    return False


class GameListModel(QAbstractTableModel):
    """Configured games for QML (id, name and source roles)."""

    # One table for the roles: (attribute, QML name) in UserRole order.
    # The constants are generated right below the class; ROLE_NAMES_BY_ID
    # and ROLE_NAMES derive from this same table, so the views cannot
    # drift the way the old dual declaration once did.
    _ROLE_TABLE = (
        ("IdRole", "gameId"),
        ("NameRole", "gameName"),
        ("OriginRole", "gameOrigin"),
        ("PlayedRole", "gamePlayed"),
        ("TierRole", "gameTier"),
        ("TierBgRole", "gameTierBg"),
        ("TierFgRole", "gameTierFg"),
        ("IconRole", "gameIcon"),
        ("PlayedSecsRole", "gamePlayedSecs"),
        ("PlayedTipRole", "gamePlayedTip"),
        ("LastPlayedRole", "gameLastPlayed"),
        ("LastSecsRole", "gameLastSecs"),
        ("PlatformRole", "gamePlatform"),
        ("RuntimeRole", "gameRuntime"),
        ("WineRole", "gameWine"),
        ("InstallDirRole", "gameInstallDir"),
        ("CategoryRole", "gameCategory"),
        ("RunningRole", "gameRunning"),
        ("CoverRole", "gameCover"),
        ("IssueLevelRole", "gameIssueLevel"),
        ("IssuesTipRole", "gameIssuesTip"),
        ("ReleaseDateRole", "gameReleaseDate"),
        ("InstalledAtRole", "gameInstalledAt"),
        ("StatusRole", "gameStatus"),
        ("StatusBgRole", "gameStatusBg"),
        ("StatusFgRole", "gameStatusFg"),
        ("TagsRole", "gameTags"),
        ("BannerRole", "gameBanner"),
    )

    refreshed = Signal()
    browseFinished = Signal(str)
    displayModesFinished = Signal("QVariantList")
    coverageFinished = Signal(str, str)
    # Parsed `winetricks list-all` rows for the verb picker (verb,
    # description, category); [] when winetricks is missing.
    verbCatalogReady = Signal("QVariantList")
    # The interactive protontricks/winetricks window exited: the dialog
    # re-reads the prefix log, which the tool may have just written to.
    # status is "" for a clean exit, "failed" otherwise; detail is the
    # tool's log file when it failed.
    verbToolClosed = Signal(str, str)
    # Widgets parity: every launch path reported itself (the status line
    # said "Launched X.", the handoff failures warned — the tray recents
    # ran the same code). The model only says what happened; the QML side
    # owns the wording. kind is "steam" or "local".
    launchReported = Signal(bool, str, str, str)
    # The GUI asked a running game's launcher to stop (ok, name, error).
    terminateReported = Signal(bool, str, str)
    # The set of running AppIDs changed (indicator repaint).
    runningChanged = Signal()
    # Foreign library import (Lutris/Faugus): the reader runs off the GUI
    # thread, because a large YAML set or a slow mount must not freeze it.
    libraryCandidatesReady = Signal(str, dict)
    libraryImportFinished = Signal(str, "QVariantList")
    # Runtime archive work: download/extraction progress (kind, message),
    # the end of one download (kind, "" = installed) and the managed
    # versions changed. GUI-only; the launcher never imports that helper.
    archiveProgress = Signal(str, str)
    archiveFinished = Signal(str, str)
    archivesChanged = Signal()
    # Releases the manager can install (kind, rows, "" or an error message).
    runtimeReleases = Signal(str, "QVariantList", str)
    # A background shader-cache walk finished (appid, human size).
    shaderSizeReady = Signal(str, str)
    # A background Steam launch-options probe finished (appid).
    steamStatusReady = Signal(str)

    # How often the running records are re-read, and how long a
    # terminating launcher gets before its process group is SIGKILLed.
    RUNNING_POLL_MS = 2000
    TERMINATE_GRACE_MS = 10_000

    @Slot(str, result=int)
    def roleId(self, roleName: str) -> int:
        """Numeric role id for a game* role name (-1 when unknown)."""
        ids = {bytes(v).decode(): k for k, v in self.roleNames().items()}
        return int(ids.get(roleName, -1))

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rows: list[tuple[str, ...]] = []
        # AppID -> source row, rebuilt with the rows: proxy selection and
        # highlight lookups no longer scan the table.
        self._row_by_id: dict[str, int] = {}
        # Validation results with the signatures they were computed from.
        self._issues_cache: dict[str, tuple[tuple, list[tuple[str, str]]]] = {}
        # Names and prefix owners are rebuilt on refresh, then read from
        # the field editor on every keystroke.
        self._names_cache: dict[str, str] | None = None
        self._prefix_users_cache: tuple[str, dict[str, list[str]]] | None = None
        # Sidebar categories, filled once per refresh.
        self._categories: list[str] = []
        self._category_counts: dict[str, int] = {}
        self._category_icons: dict[str, str] = {}
        # Global tag store, filled once per refresh; tags never reach the
        # sidebar.
        self._tags: list[str] = []
        self._tag_counts: dict[str, int] = {}
        self._steam_detected = 0
        self._tray_active = False
        self._tray_refresher = None
        self._tray_actions: dict = {}
        self._quit_filter = _QuitFilter()
        self._dialog_key_filter = _DialogKeyFilter()
        # Last Steam launch-options probe: (appid, status, detail). The
        # scan reads every profile's localconfig.vdf, so the dependency
        # status reuses it between the dialog's explicit refreshes.
        self._steam_status: dict[str, tuple[str, str]] = {}
        self._steam_status_busy: set[str] = set()
        # Shader-cache sizes are walked off the GUI thread (a large cache
        # can take seconds); the context menu fills in when the walk ends.
        self._shader_sizes: dict[str, str] = {}
        self._shader_size_busy: set[str] = set()
        # Live running records by AppID (the launcher owns the files).
        self._running: dict[str, dict] = {}
        # Global log signature at the last refresh, so the poll notices a
        # session line written after the game (and its post-hook) ends.
        self._log_sig: tuple[int, int] | None = None
        # Runtime archive downloads/extraction (one of each at a time).
        self._archive_lock = threading.Lock()
        self._archive_work_lock = threading.Lock()
        self._archive_busy: set[str] = set()
        self._archive_sync_running = False
        self._reencode_busy = False
        # One foreign-library read or import per source (worker thread).
        self._library_busy: set[str] = set()
        # A batch metadata resolution stops between games when this is set;
        # the worker never writes, so Apply can run while it finishes.
        self._batch_cancel = False
        self._batch_gen = 0
        self._batch_rows: dict[int, dict] = {}
        # Resolve the image writers before any worker queries them.
        artio.preload()
        self.backgroundDone.connect(self.refresh, Qt.ConnectionType.QueuedConnection)
        self._running_timer = QTimer(self)
        self._running_timer.setInterval(self.RUNNING_POLL_MS)
        self._running_timer.timeout.connect(self._refresh_running)
        self._running_timer.timeout.connect(self._poll_history)
        self._running_timer.start()
        # Escalation for a launcher that ignored the SIGTERM (model-owned
        # so a destroyed model cannot fire into nothing).
        self._kill_record: dict | None = None
        self._kill_timer = QTimer(self)
        self._kill_timer.setSingleShot(True)
        self._kill_timer.timeout.connect(self._force_kill)
        # Timers outlive a Python-side test teardown if left running: the
        # event loop may deliver a queued timeout after the C++ object is
        # gone. Stop them with the object they belong to, and let the
        # callbacks check the flag in case a timeout is already in flight.
        self._closing = False
        # Prefix paths captured before a removal deletes the config: the
        # cleanup offer needs them to show/delete the prefix.
        self._removed_prefixes: dict[str, str] = {}
        self._removed_names: dict[str, str] = {}
        self.destroyed.connect(self._stop_timers)
        self.refresh()

    def _count_total(self) -> int:
        return len(self._rows)

    def rowForId(self, appid: str) -> int:
        """Source row of an AppID (-1 when it is not in the model)."""
        return self._row_by_id.get(str(appid), -1)

    def _count_steam(self) -> int:
        return sum(1 for row in self._rows if steammod.is_steam_id(row[0]))

    def _count_local(self) -> int:
        return sum(1 for row in self._rows if steammod.origin(row[0]) == "local")

    def _count_itch(self) -> int:
        return sum(1 for row in self._rows if steammod.origin(row[0]) == "itch")

    def _count_steam_detected(self) -> int:
        return self._steam_detected

    totalCount = Property(int, _count_total, notify=refreshed)
    steamCount = Property(int, _count_steam, notify=refreshed)
    localCount = Property(int, _count_local, notify=refreshed)
    itchCount = Property(int, _count_itch, notify=refreshed)
    steamDetectedCount = Property(int, _count_steam_detected, notify=refreshed)

    def _has_tags(self) -> bool:
        return bool(self._tags)

    hasTags = Property(bool, _has_tags, notify=refreshed)

    def roleNames(self) -> dict:
        # game-prefixed: bare Qt6 delegate properties must never collide
        # with the delegate item's own properties (name/source do).
        return {role: name.encode() for role, name in GameListModel.ROLE_NAMES_BY_ID.items()}

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        return 0 if (parent is not None and parent.isValid()) else len(self._rows)

    def columnCount(self, parent: QModelIndex | None = None) -> int:
        # Fixed logical columns (proxy permutes/hides them for the view).
        return 0 if (parent is not None and parent.isValid()) else 14

    def index(self, row: int, column: int, parent: QModelIndex | None = None):
        # Table models own their indexes (unlike proxy mapping, this is safe).
        if parent is not None and parent.isValid():
            return QModelIndex()
        if 0 <= row < len(self._rows) and 0 <= column < 14:
            return self.createIndex(row, column)
        return QModelIndex()

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        row = self._rows[index.row()]
        if role == GameListModel.RunningRole:
            return self.isRunning(str(row[0]))
        if role == GameListModel.IssueLevelRole:
            return self._issue_level(str(row[0]))
        if role == GameListModel.IssuesTipRole:
            return self._issue_tip(str(row[0]))
        cols = {
            GameListModel.IdRole: 0,
            GameListModel.NameRole: 1,
            GameListModel.OriginRole: 2,
            GameListModel.PlayedRole: 3,
            GameListModel.TierRole: 4,
            GameListModel.TierBgRole: 5,
            GameListModel.TierFgRole: 6,
            GameListModel.IconRole: 7,
            GameListModel.PlayedSecsRole: 8,
            GameListModel.PlayedTipRole: 9,
            GameListModel.LastPlayedRole: 10,
            GameListModel.LastSecsRole: 11,
            GameListModel.PlatformRole: 12,
            GameListModel.RuntimeRole: 13,
            GameListModel.WineRole: 14,
            GameListModel.InstallDirRole: 15,
            GameListModel.CategoryRole: 16,
            GameListModel.CoverRole: 17,
            GameListModel.ReleaseDateRole: 18,
            GameListModel.InstalledAtRole: 19,
            GameListModel.StatusRole: 20,
            GameListModel.StatusBgRole: 21,
            GameListModel.StatusFgRole: 22,
            GameListModel.TagsRole: 23,
            GameListModel.BannerRole: 24,
        }
        return row[cols[role]] if role in cols else None

    @Slot(int, result="QVariantMap")
    def rowData(self, row: int) -> dict:
        """Display roles for one source row (feeds the proxy rowData)."""
        keys = (
            "gameId",
            "gameName",
            "gameOrigin",
            "gamePlayed",
            "gameTier",
            "gameTierBg",
            "gameTierFg",
            "gameIcon",
            "gamePlayedSecs",
            "gamePlayedTip",
            "gameLastPlayed",
            "gameLastSecs",
            "gamePlatform",
            "gameRuntime",
            "gameWine",
            "gameInstallDir",
            "gameCategory",
            "gameCover",
            "gameReleaseDate",
            "gameInstalledAt",
            "gameStatus",
            "gameStatusBg",
            "gameStatusFg",
            "gameTags",
            "gameBanner",
        )
        if not 0 <= row < len(self._rows):
            return {}
        data = dict(zip(keys, self._rows[row], strict=True))
        data["gameRunning"] = self.isRunning(str(self._rows[row][0]))
        return data

    def _all_names(self) -> dict[str, str]:
        """Display names of every game: Steam library first, locals merged."""
        if self._names_cache is not None:
            return self._names_cache
        names = {a: n for a, n in steammod.list_games()}
        names.update(steammod.local_names())
        self._names_cache = names
        return names

    @Slot()
    def refresh(self) -> None:
        """Reload rows from disk (Steam names first, local names merged)."""
        if self._closing:
            return
        # Captured before parsing: a line appended mid-read changes the
        # signature again and the next poll refreshes.
        self._log_sig = self._log_signature()
        self._names_cache = None
        self._prefix_users_cache = None
        self._steam_detected = len(steammod.list_games())
        names = self._all_names()
        try:
            stats = histmod.summarize(histmod.parse_log(xdg.log_file()))
        except Exception:
            stats = {}
        per_game: list[list[str]] = []
        per_game_tags: list[list[str]] = []
        rows = [
            self._row(appid, names, stats, per_game, per_game_tags)
            for appid in cfgmod.list_appids()
        ]
        rows.sort(key=lambda r: r[1].lower())
        running = self._load_running()
        running_changed = running.keys() != self._running.keys()
        self._running = running
        try:
            self._reload_categories(per_game)
        except Exception as e:
            log.warning("category store not synced: %s", e)
        try:
            self._reload_tags(per_game_tags)
        except Exception as e:
            log.warning("tag store not synced: %s", e)
        index = {str(row[0]): row_no for row_no, row in enumerate(rows)}
        self.beginResetModel()
        self._rows = rows
        self._row_by_id = index
        self.endResetModel()
        if running_changed:
            self.runningChanged.emit()
        self.refreshed.emit()

    @Slot()
    def reload(self) -> None:
        """Reload rows and drop the Steam games cache first (the Reload action)."""
        steammod.clear_games_cache()
        # Explicit reload: forget every validation result, including one
        # whose inputs (a tool, a profile file) changed behind our back.
        self._issues_cache.clear()
        self.refresh()

    def _load_running(self) -> dict[str, dict]:
        """Live running records by AppID (never raises: a poll, not a load)."""
        try:
            return runningmod.list_running()
        except Exception as e:
            log.warning("running records unreadable: %s", e)
            return {}

    def _stop_timers(self) -> None:
        self._closing = True
        for timer in (self._running_timer, self._kill_timer):
            try:
                timer.stop()
            except RuntimeError:
                pass  # already deleted with the C++ parent

    def _refresh_running(self) -> None:
        """Re-read the launcher's records; repaint only on a change."""
        if self._closing:
            return
        running = self._load_running()
        changed = running.keys() != self._running.keys()
        self._running = running
        pending = self._kill_record
        if pending is not None:
            live = running.get(str(pending.get("appid")))
            # The game exited (or a new launch replaced it): the escalating
            # SIGKILL would hit the launcher's post-hook instead.
            if live is None or live.get("pid") != pending.get("pid"):
                self._kill_timer.stop()
                self._kill_record = None
        if not changed:
            return
        if self._rows:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self._rows) - 1, self.columnCount() - 1),
                [GameListModel.RunningRole],
            )
        self.runningChanged.emit()

    @staticmethod
    def _log_signature() -> tuple[int, int] | None:
        """(mtime_ns, size) of the global log; None when it is absent."""
        try:
            st = xdg.log_file().stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def _poll_history(self) -> None:
        """Reload rows when the launcher appended a session line."""
        if self._closing:
            return
        if self._log_signature() != self._log_sig:
            self.refresh()

    def _running_ids(self) -> list[str]:
        return list(self._running)

    # QML bindings cannot depend on isRunning(); this list is their
    # notifying dependency (menu entries, badges).
    runningIds = Property("QVariantList", _running_ids, notify=runningChanged)

    @Slot(str, result=bool)
    def isRunning(self, appid: str) -> bool:
        """True while a launcher we started still has the game open."""
        return str(appid) in self._running

    @Slot(str, result=bool)
    def terminate(self, appid: str) -> bool:
        """Ask the game's launcher to stop it (SIGTERM, then SIGKILL)."""
        record = runningmod.terminate(appid)
        name = self._display_name(appid)
        if record is None:
            self._refresh_running()
            self.terminateReported.emit(False, name, "")
            return False
        self._kill_record = record
        self._kill_timer.start(self.TERMINATE_GRACE_MS)
        self.terminateReported.emit(True, name, "")
        return True

    def _force_kill(self) -> None:
        """A launcher that ignored SIGTERM takes the group down with it."""
        if self._closing:
            return
        record, self._kill_record = self._kill_record, None
        # Only while that very launcher still holds the record: after the
        # game exits the launcher runs its post-hook with the record gone,
        # and SIGKILL there would skip the display/audio restore.
        live = runningmod.read(str(record.get("appid"))) if record else None
        if live is not None and live.get("pid") == record.get("pid") and runningmod.kill(record):
            log.warning("terminate: SIGKILL to the process group of pid %s", record.get("pid"))
        self._refresh_running()

    def _row(
        self,
        appid: str,
        names: dict,
        stats: dict,
        per_game: list | None = None,
        per_game_tags: list | None = None,
    ) -> tuple:
        """One table row for an AppID (column order mirrors `rowData`).

        `per_game` collects this game's categories for the sidebar summary,
        and `per_game_tags` its tags for the global store, so neither needs
        a second read of the config.
        """
        played, played_secs, played_tip, last_played, last_secs = _played_cells(stats.get(appid))
        try:
            gcfg = cfgmod.load(appid)
        except Exception:
            gcfg = None
        origin = steammod.origin(appid)
        is_steam = origin == "steam"
        # ProtonDB needs a Steam AppID: the game's own or its store link.
        target = self._steam_target(appid, gcfg)
        data, _fresh = pdbmod.cached(appid, target) if target else (None, False)
        tier = str(((data or {}).get("tier", "")) or "").lower()
        bg, fg = pdbmod.TIER_STYLE.get(tier, ("", ""))
        icon = self._row_icon(appid, gcfg)
        cover = self._row_cover(appid, gcfg)
        banner = self._row_banner(appid, gcfg)
        label = cfgmod.game_display_name(names.get(appid, appid), gcfg)
        status = gcfg.metadata.status if gcfg is not None else ""
        status_bg, status_fg = STATUS_STYLE.get(status, ("", ""))
        categories = list(gcfg.general.categories) if gcfg is not None else []
        tags = list(gcfg.metadata.tags) if gcfg is not None else []
        if per_game is not None:
            per_game.append(categories)
        if per_game_tags is not None:
            per_game_tags.append(tags)
        return (
            appid,
            label,
            steammod.origin_label(origin),
            played,
            tier.title(),
            bg,
            fg,
            str(icon) if icon else "",
            played_secs,
            played_tip,
            last_played,
            last_secs,
            cfgmod.platform_for(gcfg.runtime.type) if gcfg is not None else "",
            (
                cfgmod.runtime_short_label(gcfg.runtime.type, is_steam, gcfg.runtime.steam_runtime)
                or "Not Set"
            )
            if gcfg is not None
            else "",
            self._row_wine(appid, gcfg, is_steam),
            self._row_install_dir(appid, gcfg),
            ", ".join(categories),
            str(cover) if cover else "",
            self._row_release_date(appid, gcfg, is_steam),
            self._row_installed(appid, gcfg),
            status,
            status_bg,
            status_fg,
            tags,
            str(banner) if banner else "",
        )

    @staticmethod
    def _steam_target(appid: str, gcfg=None, draft: str = "") -> str:
        """Numeric Steam AppID for store lookups ("" when the game has none).

        A Steam ID derives its AppID. A local game uses the Steam store
        link typed in the dialog (``draft``), else ``[metadata]
        steam_appid``; ProtonDB, the store metadata and the release date
        share this target. The Artwork Source AppID is art-only and never
        used here.
        """
        numeric = steammod.steam_appid(appid)
        if numeric:
            return numeric
        value = str(draft or "").strip()
        if value:
            return value if value.isdigit() else ""
        if gcfg is None:
            try:
                gcfg = cfgmod.load(str(appid))
            except Exception:
                return ""
        return cfgmod.normalize_steam_appid(gcfg.metadata.steam_appid) if gcfg is not None else ""

    @staticmethod
    def _art_source(appid: str, draft: str = "", gcfg=None) -> str:
        """Artwork Source AppID: the dialog draft when given, else the config."""
        value = str(draft or "").strip()
        if value:
            return value
        try:
            cfg = gcfg if gcfg is not None else cfgmod.load(str(appid))
            return cfg.artwork.artwork_appid.strip()
        except Exception:
            return ""

    @staticmethod
    def _row_cover(appid: str, gcfg) -> Path | None:
        """Card cover: the Artwork Source AppID's art first, then the game's."""
        source = ""
        if gcfg is not None:
            source = gcfg.artwork.artwork_appid.strip()
        try:
            return artmod.resolve(appid, "cover", source)[0]
        except Exception as e:
            log.warning("artwork resolve(%s, cover) failed: %s", appid, e)
            return None

    @staticmethod
    def _row_banner(appid: str, gcfg) -> Path | None:
        """List banner: the wide art, same source order as the cover."""
        source = ""
        if gcfg is not None:
            source = gcfg.artwork.artwork_appid.strip()
        try:
            return artmod.resolve(appid, "banner", source)[0]
        except Exception as e:
            log.warning("artwork resolve(%s, banner) failed: %s", appid, e)
            return None

    @staticmethod
    def _row_icon(appid: str, gcfg) -> Path | None:
        """Row icon: the Artwork Source AppID's art first, then the game's."""
        source = ""
        if gcfg is not None:
            source = gcfg.artwork.artwork_appid.strip()
        try:
            return artmod.resolve(appid, "icon", source, GameListModel._local_exe(appid, gcfg))[0]
        except Exception as e:
            log.warning("artwork resolve(%s) failed: %s", appid, e)
            return None

    @staticmethod
    def _local_exe(appid: str, gcfg=None) -> str:
        """Executable whose embedded icon fills a local game's icon slot."""
        if not str(appid).startswith("local-"):
            return ""
        try:
            cfg = gcfg if gcfg is not None else cfgmod.load(str(appid))
        except Exception:
            return ""
        return (cfg.general.custom_executable or "").strip() if cfg is not None else ""

    @staticmethod
    def _row_wine(appid: str, gcfg, is_steam: bool, with_version: bool = False) -> str:
        """Wine/Proton label; a dash when the game runs natively."""
        if is_steam:
            from .. import proton as protonmod

            try:
                if gcfg is not None and gcfg.runtime.type == cfgmod.RuntimeType.NATIVE:
                    return "—"
                tool = protonmod.compat_tool_name(appid)
                if tool and protonmod.is_steam_runtime_tool(tool):
                    return "—"
                return protonmod.tool_display(appid, with_version=with_version)
            except Exception:
                return "—"
        tool = (gcfg.runtime.tool or "").strip() if gcfg is not None else ""
        if not tool or gcfg.runtime.type == cfgmod.RuntimeType.NATIVE:
            return "—"
        if gcfg.runtime.type == cfgmod.RuntimeType.UMU:
            return Path(tool.rstrip("/")).name or tool
        return tool

    @staticmethod
    def _row_release_date(appid: str, gcfg, is_steam: bool) -> str:
        """Manual metadata date first, else the cached Steam store date."""
        if gcfg is not None and gcfg.metadata.date.strip():
            return gcfg.metadata.date.strip()
        if not is_steam:
            return "—"
        try:
            date, _fresh = rdmod.cached(appid)
        except Exception:
            date = ""
        return date or "—"

    @staticmethod
    def _row_installed(appid: str, gcfg) -> str:
        """First-save timestamp, falling back to the config file's birth time."""
        stamp = gcfg.general.installed_at if gcfg is not None else ""
        if not stamp:
            try:
                stamp = cfgmod.installed_stamp(cfgmod.game_file(appid))
            except Exception:
                stamp = ""
        return stamp.replace("T", " ")[:16] if stamp else "—"

    @staticmethod
    def _row_install_dir(appid: str, gcfg) -> str:
        """Steam install dir, falling back to the custom executable's folder."""
        try:
            install = steammod.install_dir(appid)
            install_dir = os.fspath(install) if install else ""
        except Exception:
            install_dir = ""
        if not install_dir and gcfg is not None and gcfg.general.custom_executable:
            exe = Path(gcfg.general.custom_executable).expanduser()
            install_dir = str(exe.parent) if exe.name else ""
        return install_dir

    @Slot(str, result=str)
    def suggestGameName(self, path: str) -> str:
        """Game name derived from a chosen executable ('' when none)."""
        return suggest_game_name(path)

    @Slot(str, str, result=str)
    def addLocal(self, name: str, exe: str) -> str:
        """Create a native local game. Returns the new id, or '' + logs."""
        err = validate_local_game(name, exe)
        if err:
            log.warning("addLocal rejected: %s", err)
            return ""
        appid = cfgmod.new_local_id(name.strip())
        cfg = cfgmod.load_defaults()
        cfg.general.appid = appid
        cfg.general.name = name.strip()
        cfg.general.custom_executable = exe.strip()
        cfg.runtime.type = "native"
        cfgmod.save(cfg)
        self.refresh()
        # The new game's art comes from a name lookup now, not at next start.
        self._fetch_async([appid])
        return appid

    @Slot()
    def browseExecutable(self) -> None:
        """Native file picker off the GUI thread; result via browseFinished.

        Blocking D-Bus round-trips must never freeze the interface: the
        worker reports back ("" included) through the signal.
        """
        threading.Thread(
            target=self._pick_worker,
            args=("Game Executable", "Select", False, ""),
            daemon=True,
        ).start()

    @Slot(str)
    def browseExecutableAt(self, start_dir: str) -> None:
        """Game Executable picker starting in a store's install folder."""
        threading.Thread(
            target=self._pick_worker,
            args=("Game Executable", "Select", False, "", start_dir or ""),
            daemon=True,
        ).start()

    @Slot(str, str)
    def pickDir(self, title: str, accept_label: str) -> None:
        """Generic folder picker off the GUI thread; result via browseFinished."""
        threading.Thread(
            target=self._pick_dir_worker,
            args=(title or "Pick a Folder", accept_label or "Select"),
            daemon=True,
        ).start()

    def _pick_dir_worker(self, title: str, accept_label: str) -> None:
        from ..backends import portal as portalmod

        try:
            path = portalmod.pick_dir(title, accept_label)
        except Exception as e:
            log.warning("pick dir worker failed: %s", e)
            path = ""
        self.browseFinished.emit(path)

    @Slot(str, str)
    def pickPath(self, title: str, accept_label: str) -> None:
        """Generic open picker off the GUI thread; result via browseFinished."""
        threading.Thread(
            target=self._pick_worker,
            args=(title or "Pick a File", accept_label or "Open", False, ""),
            daemon=True,
        ).start()

    @Slot(str, str, str)
    def pickSavePath(self, title: str, accept_label: str, filename: str) -> None:
        """Generic save picker off the GUI thread; result via browseFinished."""
        threading.Thread(
            target=self._pick_worker,
            args=(title or "Save File", accept_label or "Save", True, filename or ""),
            daemon=True,
        ).start()

    def _pick_worker(
        self, title: str, accept_label: str, save: bool, filename: str, start_dir: str = ""
    ) -> None:
        from ..backends import portal as portalmod

        try:
            if save:
                path = portalmod.pick_save_file(title, accept_label, filename)
            else:
                path = portalmod.pick_file(title, accept_label, start_dir=start_dir)
        except Exception as e:  # never kill the thread pool on a picker bug
            log.warning("pick worker failed: %s", e)
            path = ""
        self.browseFinished.emit(path)

    @staticmethod
    def _game_to_map(cfg, appid: str, warning: str = "") -> dict:
        """Settings form fields for a config (games, factory, defaults)."""
        g = cfg.general
        return {
            "appid": g.appid,
            "load_warning": warning or "",
            "name": g.name,
            "version": cfg.metadata.version,
            "date": cfg.metadata.date,
            "tag": cfg.metadata.tag,
            "description": cfg.metadata.description,
            "developer": cfg.metadata.developer,
            "publisher": cfg.metadata.publisher,
            "genre": cfg.metadata.genre,
            "series": cfg.metadata.series,
            "age_ratings": list(cfg.metadata.age_ratings),
            "region": cfg.metadata.region,
            "status": cfg.metadata.status,
            "locked": cfg.metadata.locked,
            "steam_appid": cfg.metadata.steam_appid,
            "vndb_id": cfg.metadata.vndb_id,
            "vndb_release": cfg.metadata.vndb_release,
            "igdb_id": cfg.metadata.igdb_id,
            "tags": list(cfg.metadata.tags),
            "links": [dict(row) for row in cfg.metadata.links],
            "custom_executable": g.custom_executable,
            "runtime_type": cfgmod.normalize_runtime(cfg.runtime.type),
            "show_menu": bool(g.show_menu),
            "menu_timeout": max(0, min(600, int(g.menu_timeout or 0))),
            "custom_prefix": g.custom_prefix,
            "edit_unlocked": g.edit_unlocked,
            "categories": list(g.categories),
            "launch_args": g.launch_args,
            "launch_cwd": g.launch_cwd,
            "art_icon": cfg.artwork.icon,
            "art_cover": cfg.artwork.cover,
            "art_banner": cfg.artwork.banner,
            "art_background": cfg.artwork.background,
            "art_source": cfg.artwork.artwork_appid,
            "art_provider": cfg.artwork.provider,
            "notes": cfg.notes.text,
            "is_steam": bool(steammod.is_steam_id(appid)),
            "new_id": (
                str(appid)
                if appid and steammod.is_itch_id(appid) and not cfgmod.game_file(appid).exists()
                else ""
            ),
            "store_kind": cfg.store.kind,
            "store_id": cfg.store.id,
            "store_path": cfg.store.path,
            "store_target": cfg.store.target,
            "env_vars": [{"key": k, "value": v} for k, v in cfg.env.vars.items()],
            "pre_command": cfg.pre_post.pre_command,
            "pre_args": shlex.join(cfg.pre_post.pre_args),
            "post_command": cfg.pre_post.post_command,
            "post_args": shlex.join(cfg.pre_post.post_args),
            "pp_timeout": max(1, min(3600, int(cfg.pre_post.timeout or 60))),
            "run_in_shell": bool(cfg.pre_post.run_in_shell),
            "gamemode_feral": bool(cfg.gamemode.feral_gamemode),
            "gamemode_cachy": bool(cfg.gamemode.cachyos_game_performance),
            "display_provider": cfg.display.provider
            if cfg.display.provider in ("auto", "plasma", "gnome", "wlroots", "x11", "off")
            else "auto",
            "display_output": cfg.display.output,
            "display_mode": cfg.display.mode,
            "dip_seconds": max(3, min(15, int(cfg.display.dip_seconds or 8))),
            "gamescope_enable": bool(cfg.gamescope.enable),
            "gamescope_args": cfg.gamescope.args,
            "mangohud_enable": bool(cfg.mangohud.enable),
            "mangohud_args": cfg.mangohud.args,
            "mangohud_config": cfg.mangohud.config_file,
            "mangohud_fps": max(0, int(cfg.mangohud.fps_limit or 0)),
            "rt_enable": bool(cfg.rtupscale.enable),
            "rt_args": cfg.rtupscale.args,
            "ludusavi_enable": bool(cfg.ludusavi.enable),
            "ludusavi_restore": bool(cfg.ludusavi.restore),
            "ludusavi_backup": bool(cfg.ludusavi.backup),
            "ludusavi_name": cfg.ludusavi.name_override,
            "ludusavi_gui": bool(cfg.ludusavi.use_gui),
            "notify_on_launch": bool(cfg.notifications.notify_on_launch),
            "inhibit_idle": bool(cfg.session.inhibit_idle),
            "block_internet": bool(cfg.network.block_internet),
            "nl_disable": bool(cfg.nightlight.disable_during_game),
            "nl_provider": cfg.nightlight.provider
            if cfg.nightlight.provider in ("auto", "plasma", "gnome", "off")
            else "auto",
            "fresh_prefix": bool(cfg.runtime.fresh_prefix),
            "audio_sink": cfg.audio.sink,
            "winetricks_verbs": " ".join(cfg.runtime.winetricks_verbs),
            "proton_log": bool(cfg.debug.proton_log),
            "winedebug": cfg.debug.winedebug,
            "runtime_prefix": cfg.runtime.prefix,
            "runtime_prefix_exact": cfg.runtime.prefix_exact,
            "runtime_prefix_name": cfg.runtime.prefix_name,
            "runtime_tool": cfg.runtime.tool,
            "runtime_steam_runtime": cfg.runtime.steam_runtime,
            "graphics_dxvk": bool(cfg.graphics.dxvk),
            "graphics_dxvk_version": cfg.graphics.dxvk_version,
            "graphics_vkd3d": cfgmod.normalize_graphics_vkd3d(cfg.graphics.vkd3d),
            "graphics_vkd3d_version": cfg.graphics.vkd3d_version,
        }

    @Slot(str, result="QVariantMap")
    def loadGame(self, appid: str) -> dict:
        """Settings form fields plus profile names for one game."""
        try:
            cfg, warning = cfgmod.load_with_warning(appid)
        except Exception as e:  # unknown id: empty form, never a traceback
            log.warning("loadGame(%s) failed: %s", appid, e)
            return {}
        return self._game_to_map(cfg, appid, warning or "")

    @Slot(result="QVariantMap")
    def loadDefaults(self) -> dict:
        """Global defaults template for the settings UI."""
        try:
            return self._game_to_map(cfgmod.load_defaults(), "")
        except Exception as e:
            log.warning("loadDefaults failed: %s", e)
            return {}

    @Slot(str, result="QVariantMap")
    def factoryGame(self, appid: str) -> dict:
        """Built-in factory fields (defaults editor Reset, unsaved until Save)."""
        cfg = cfgmod.GameConfig()
        cfg.general.appid = appid
        return self._game_to_map(cfg, appid)

    @staticmethod
    def _keep_local_identity(cfg, live) -> None:
        """Keep what identifies and launches a local game across a Reset."""
        cfg.general.name = live.general.name
        cfg.general.custom_executable = live.general.custom_executable
        cfg.runtime.type = live.runtime.type
        cfg.runtime.tool = live.runtime.tool
        cfg.runtime.prefix = live.runtime.prefix
        cfg.runtime.prefix_exact = live.runtime.prefix_exact
        cfg.runtime.prefix_name = live.runtime.prefix_name

    @Slot(str, result="QVariantMap")
    def templateGame(self, appid: str) -> dict:
        """The user's Global Defaults template as fields for one game.

        Widgets parity (_on_reset): Reset applies defaults.toml, never the
        built-in factory values, and the AppID is kept. A local-family game
        keeps its identity (name, executable, runtime); profiles are not
        touched (the caller clears the active profile).
        """
        try:
            cfg = cfgmod.load_defaults()
            cfg.general.appid = appid
            if appid and steammod.is_local_family(appid):
                self._keep_local_identity(cfg, cfgmod.load(appid))
        except Exception as e:
            log.warning("templateGame(%s) failed: %s", appid, e)
            return {}
        return self._game_to_map(cfg, appid)

    @Slot(str, str, result=bool)
    def needsNewerApp(self, appid: str, _profile: str) -> bool:
        """True when the source behind the dialog stamps a newer version.

        `appid` empty means the Global Defaults template. Gates Save and
        Reset so a downgrade is explicit.
        """
        path = cfgmod.game_file(appid) if appid else xdg.defaults_file()
        try:
            return cfgmod.needs_newer_app(path)
        except Exception as e:
            log.warning("needsNewerApp(%s) failed: %s", appid, e)
            return False

    @Slot(str, result=bool)
    def metadataDateValid(self, value: str) -> bool:
        """Release-date shape accepted by the metadata field."""
        return cfgmod.metadata_date_valid(str(value or ""))

    @Slot(str, str, result="QVariantMap")
    def renameGameId(self, old: str, new: str) -> dict:
        """Manual ID change for a local game; answers {id, error}."""
        state = self.shortcutState(old)
        err = cfgmod.rename_game_id(old, new)
        if err:
            return {"id": "", "error": err}
        self._migrate_shortcuts(old, new.strip(), state)
        self.refresh()
        return {"id": new.strip(), "error": ""}

    @Slot(str, "QVariantMap", result=str)
    def saveGame(self, appid: str, values) -> str:
        """Persist the General-section fields. Returns the id, or ''."""
        data = dict(values or {})
        # The form says whether the ID lock may be overridden by a name
        # edit; the marker never reaches the config.
        auto_id = bool(data.pop("_auto_id", True))
        # A trailing [version] typed into the name moves into its own
        # field; Steam names are Steam's and never rewritten.
        if not appid or not steammod.is_steam_id(appid):
            _split_display_suffixes(data)
        if not appid:
            cfg = self._new_local_game(data)
            if cfg is None:
                return ""
            appid = cfg.general.appid
            follows_id = False
            old_name = ""
        else:
            cfg = self._load_or_new(appid)
            if cfg is None:
                return ""
            follows_id = False
            old_name = ""
            if not steammod.is_steam_id(appid):
                old_name = cfg.general.name
                # A local ID that still follows the name moves with it; a
                # hand-picked ID stays put (Change Game ID is available).
                follows_id = appid == cfgmod.local_id_base(old_name)
                cfg.general.name = str(data.get("name", "")).strip()
        is_new = not cfgmod.game_file(appid).is_file()
        old_link = cfgmod.normalize_steam_appid(cfg.metadata.steam_appid)
        self._apply_map(cfg, data, old_name)
        try:
            cfgmod.save(cfg)
        except Exception as e:
            log.warning("saveGame(%s) failed: %s", appid, e)
            return ""
        name_changed = cfg.general.name.strip() != old_name.strip()
        if auto_id and follows_id and name_changed:
            appid = self._follow_name_id(appid, cfg, old_name)
        elif name_changed:
            # A fixed ID keeps its shortcut path; rewrite the label.
            self._refresh_shortcut_names(appid)
        self.refresh()
        self._fetch_on_save(appid, is_new or cfg.metadata.steam_appid != old_link)
        return appid

    def _follow_name_id(self, appid: str, cfg, old_name: str) -> str:
        """The new ID when a local game's name move should carry it."""
        base = cfgmod.local_id_base(cfg.general.name)
        if base == appid:
            return appid
        state = self.shortcutState(appid)
        err = cfgmod.rename_game_id(appid, base, cfg)
        if err:
            log.info("saveGame(%s): ID kept (%s)", appid, err)
            return appid
        self._migrate_shortcuts(appid, base, state)
        return base

    def _fetch_on_save(self, appid: str, needed: bool) -> None:
        """Fill missing art after every save; new games also get metadata.

        The pass is cache-aware, so a game with all its art costs no
        request; a new game or a changed Steam store link also gets the
        store metadata (only a Steam id has one).
        """
        # A Steam game also gets its store metadata for a new game or a
        # changed link: the source is official and there is nothing to lose.
        self._fetch_async([appid], enrich=needed)

    @staticmethod
    def _new_local_game(data: dict):
        """Defaults config for a brand-new local game, or None when invalid."""
        err = validate_local_game(str(data.get("name", "")), str(data.get("custom_executable", "")))
        if err:
            log.warning("saveGame create rejected: %s", err)
            return None
        name = str(data.get("name", "")).strip()
        cfg = cfgmod.load_defaults()
        new_id = str(data.get("new_id", "")).strip()
        if new_id and steammod.is_itch_id(new_id):
            appid = new_id if not cfgmod.game_file(new_id).exists() else cfgmod.new_itch_id(name)
        else:
            appid = cfgmod.new_local_id(name)
        cfg.general.appid = appid
        cfg.general.name = name
        return cfg

    @staticmethod
    def _load_or_new(appid: str):
        """The saved config, defaults for an unsaved Steam id, else None.

        Uses load_with_warning, so a config written by a newer TKArcade (or
        an unreadable one) can still be overwritten once the GUI gate has
        asked -- the widgets saved the same fallback config.
        """
        if cfgmod.game_file(appid).is_file():
            try:
                cfg, _warning = cfgmod.load_with_warning(appid)
                return cfg
            except Exception as e:
                log.warning("saveGame(%s) failed: %s", appid, e)
                return None
        if not steammod.is_steam_id(appid):
            log.warning("saveGame(%s) rejected: unknown game", appid)
            return None
        cfg = cfgmod.load_defaults()
        cfg.general.appid = appid
        return cfg

    @staticmethod
    def _pin_prefix_name(cfg, previous_name: str = "") -> None:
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

    @staticmethod
    def _apply_store(cfg, data: dict) -> None:
        """Store identity and repair paths from the settings map."""
        if "store_kind" in data:
            cfg.store.kind = str(data.get("store_kind", "")).strip().casefold()
        if "store_id" in data:
            cfg.store.id = str(data.get("store_id", "")).strip()
        if "store_path" in data:
            cfg.store.path = str(data.get("store_path", "")).strip()
        if "store_target" in data:
            cfg.store.target = str(data.get("store_target", "")).strip()

    @staticmethod
    def _apply_map(cfg, data: dict, previous_name: str = "") -> None:
        """Write settings form fields into a config (no save, no refresh)."""
        cfg.general.custom_executable = str(data.get("custom_executable", "")).strip()
        cfg.runtime.type = cfgmod.normalize_runtime(data.get("runtime_type", ""))
        cfg.general.show_menu = bool(data.get("show_menu", False))
        try:
            cfg.general.menu_timeout = max(0, min(600, int(data.get("menu_timeout", 0) or 0)))
        except (TypeError, ValueError):
            cfg.general.menu_timeout = 0
        cfg.general.custom_prefix = str(data.get("custom_prefix", "")).strip()
        cfg.general.edit_unlocked = cfgmod.normalize_edit_unlocked(
            data.get("edit_unlocked", cfg.general.edit_unlocked)
        )
        cfg.runtime.prefix = str(data.get("runtime_prefix", "")).strip()
        cfg.runtime.prefix_exact = (
            bool(data.get("runtime_prefix_exact", False))
            and bool(cfg.runtime.prefix)
            and cfg.runtime.type in ("wine", "umu")
            and not steammod.is_steam_id(cfg.general.appid)
        )
        cfg.runtime.prefix_name = str(data.get("runtime_prefix_name", "")).strip()
        GameListModel._pin_prefix_name(cfg, previous_name)
        cfg.runtime.tool = str(data.get("runtime_tool", "")).strip()
        cfg.runtime.steam_runtime = cfgmod.normalize_steam_runtime(
            data.get("runtime_steam_runtime", "")
        )
        cfg.graphics.dxvk = bool(data.get("graphics_dxvk", False))
        cfg.graphics.dxvk_version = str(data.get("graphics_dxvk_version", "")).strip()
        cfg.graphics.vkd3d = cfgmod.normalize_graphics_vkd3d(data.get("graphics_vkd3d", ""))
        cfg.graphics.vkd3d_version = str(data.get("graphics_vkd3d_version", "")).strip()
        cats = data.get("categories", [])
        if isinstance(cats, str):
            cats = [c.strip() for c in cats.split(",")]
        cfg.general.categories = cfgmod.normalize_categories(cats)
        cfg.general.launch_args = str(data.get("launch_args", "")).strip()
        cfg.general.launch_cwd = str(data.get("launch_cwd", "")).strip()
        GameListModel._apply_store(cfg, data)
        _apply_metadata(cfg, data)
        cfg.artwork.icon = str(data.get("art_icon", "")).strip()
        cfg.artwork.cover = str(data.get("art_cover", "")).strip()
        cfg.artwork.banner = str(data.get("art_banner", "")).strip()
        cfg.artwork.background = str(data.get("art_background", "")).strip()
        cfg.artwork.artwork_appid = str(data.get("art_source", "")).strip()
        cfg.artwork.provider = cfgmod.normalize_artwork_provider(data.get("art_provider", ""))
        cfg.notes.text = str(data.get("notes", ""))
        env_vars = {}
        for row in data.get("env_vars", []) or []:
            if isinstance(row, dict):
                key = str(row.get("key", "")).strip()
                if key:
                    env_vars[key] = str(row.get("value", ""))
        cfg.env.vars = env_vars
        cfg.pre_post.pre_command = str(data.get("pre_command", "")).strip()
        cfg.pre_post.pre_args = _split_args(str(data.get("pre_args", "")))
        cfg.pre_post.post_command = str(data.get("post_command", "")).strip()
        cfg.pre_post.post_args = _split_args(str(data.get("post_args", "")))
        try:
            cfg.pre_post.timeout = max(1, min(3600, int(data.get("pp_timeout", 60) or 60)))
        except (TypeError, ValueError):
            cfg.pre_post.timeout = 60
        cfg.pre_post.run_in_shell = bool(data.get("run_in_shell", False))
        cfg.gamemode.feral_gamemode = bool(data.get("gamemode_feral", False))
        cfg.gamemode.cachyos_game_performance = bool(data.get("gamemode_cachy", False))
        provider = str(data.get("display_provider", "auto"))
        cfg.display.provider = (
            provider if provider in ("auto", "plasma", "gnome", "wlroots", "x11", "off") else "auto"
        )
        cfg.display.output = str(data.get("display_output", "")).strip()
        cfg.display.mode = str(data.get("display_mode", "")).strip()
        try:
            cfg.display.dip_seconds = max(3, min(15, int(data.get("dip_seconds", 8) or 8)))
        except (TypeError, ValueError):
            cfg.display.dip_seconds = 8
        cfg.gamescope.enable = bool(data.get("gamescope_enable", False))
        cfg.gamescope.args = str(data.get("gamescope_args", "")).strip()
        cfg.mangohud.enable = bool(data.get("mangohud_enable", False))
        cfg.mangohud.args = str(data.get("mangohud_args", "")).strip()
        cfg.mangohud.config_file = str(data.get("mangohud_config", "")).strip()
        try:
            cfg.mangohud.fps_limit = max(0, int(data.get("mangohud_fps", 0) or 0))
        except (TypeError, ValueError):
            cfg.mangohud.fps_limit = 0
        cfg.rtupscale.enable = bool(data.get("rt_enable", False))
        cfg.rtupscale.args = str(data.get("rt_args", "")).strip()
        cfg.ludusavi.enable = bool(data.get("ludusavi_enable", False))
        cfg.ludusavi.restore = bool(data.get("ludusavi_restore", True))
        cfg.ludusavi.backup = bool(data.get("ludusavi_backup", True))
        cfg.ludusavi.name_override = str(data.get("ludusavi_name", "")).strip()
        cfg.ludusavi.use_gui = bool(data.get("ludusavi_gui", True))
        cfg.notifications.notify_on_launch = bool(data.get("notify_on_launch", True))
        cfg.session.inhibit_idle = bool(data.get("inhibit_idle", False))
        cfg.network.block_internet = bool(data.get("block_internet", False))
        cfg.nightlight.disable_during_game = bool(data.get("nl_disable", False))
        nl_provider = str(data.get("nl_provider", "auto"))
        cfg.nightlight.provider = (
            nl_provider if nl_provider in ("auto", "plasma", "gnome", "off") else "auto"
        )
        cfg.runtime.fresh_prefix = bool(data.get("fresh_prefix", False))
        cfg.runtime.winetricks_verbs = _split_args(str(data.get("winetricks_verbs", "")))
        cfg.audio.sink = str(data.get("audio_sink", "")).strip()
        cfg.debug.proton_log = bool(data.get("proton_log", False))
        cfg.debug.winedebug = str(data.get("winedebug", ""))

    @Slot(result=bool)
    def networkIsolationAvailable(self) -> bool:
        """True when the launcher can build an unprivileged network namespace."""
        return net_backend.available()

    @Slot("QVariantMap", result=bool)
    def saveDefaults(self, values) -> bool:
        """Persist the global defaults template."""
        try:
            cfg = cfgmod.load_defaults()
            self._apply_map(cfg, dict(values or {}))
            cfgmod.save_defaults(cfg)
        except Exception as e:
            log.warning("saveDefaults failed: %s", e)
            return False
        return True

    @Slot(result=list)
    def globalProfiles(self) -> list:
        """Profile names for the selector: Default first."""
        try:
            names = cfgmod.list_global_profiles()
        except Exception as e:
            log.warning("globalProfiles failed: %s", e)
            names = []
        return ["Default"] + names

    @Slot(str, result="QVariantMap")
    def loadProfileEditor(self, name: str) -> dict:
        """Form fields for a global profile (Default is defaults.toml)."""
        name = str(name or "").strip()
        if not name or name.casefold() == "default":
            return self.loadDefaults()
        try:
            cfg = cfgmod.load_global_profile(name)
        except cfgmod.ConfigVersionError as e:
            log.error("profile %s needs a newer app: %s", name, e)
            return {
                "newer": True,
                "load_warning": (
                    f"This Profile Was Written by a Newer TKArcade ({e}). "
                    "Saving Now Will Downgrade It."
                ),
            }
        except Exception as e:
            log.warning("loadProfileEditor(%s) failed: %s", name, e)
            return {}
        return self._game_to_map(cfg, "")

    @Slot(str, "QVariantMap", result=bool)
    def saveProfileEditor(self, name, values) -> bool:
        """Persist a global profile, or the Default template."""
        name = str(name or "").strip()
        if not name or name.casefold() == "default":
            return self.saveDefaults(values)
        try:
            cfg = cfgmod.GameConfig()
            self._apply_map(cfg, dict(values or {}))
            cfgmod.save_global_profile(name, cfg)
        except Exception as e:
            log.warning("saveProfileEditor(%s) failed: %s", name, e)
            return False
        return True

    @Slot(str, result=bool)
    def globalProfileExists(self, name: str) -> bool:
        try:
            wanted = str(name or "").strip()
            return wanted != "" and wanted in cfgmod.list_global_profiles()
        except Exception:
            return False

    @Slot(str, result=str)
    def gameProfile(self, appid: str) -> str:
        """The profile last applied to a game (provenance marker)."""
        try:
            return cfgmod.load(appid).general.profile
        except Exception:
            return ""

    @Slot(str, str, result="QVariantList")
    def profileDiff(self, appid: str, profile: str) -> list:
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
            return rows
        except Exception as e:
            log.warning("profileDiff(%s) failed: %s", appid, e)
            return []

    @Slot(list, result=bool)
    def appidsAllSteam(self, appids) -> bool:
        ids = [str(a) for a in appids or []]
        return bool(ids) and all(steammod.is_steam_id(a) for a in ids)

    @Slot(list, result=list)
    def profileGroupFields(self, groups) -> list:
        try:
            return cfgmod.profile_group_fields(groups)
        except Exception:
            return []

    @Slot(list, str, list, result=str)
    def applyProfileToGames(self, appids, profile, keys) -> str:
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
        loaded = []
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
            loaded.append(cfg)
        try:
            for cfg in loaded:
                cfgmod.save(cfg)
        except Exception as e:
            log.warning("applyProfileToGames(%s) save failed: %s", name, e)
            return "Could Not Save Every Game; Some May Be Unchanged."
        self.refresh()
        return f"Applied Profile '{name}' to {len(loaded)} Game(s)."

    @Slot(str, str, result=bool)
    def renameGlobalProfile(self, old: str, new: str) -> bool:
        return cfgmod.rename_global_profile(old, new) == ""

    @Slot(str, result=bool)
    def deleteGlobalProfile(self, name: str) -> bool:
        name = str(name or "").strip()
        if not name or name.casefold() == "default":
            return False
        try:
            cfgmod.delete_global_profile(name)
        except Exception as e:
            log.warning("deleteGlobalProfile(%s) failed: %s", name, e)
            return False
        return True

    @Slot(str, result=list)
    def cloneTargets(self, exclude: str) -> list:
        """Configured games except one: [[appid, name]], by name."""
        try:
            names = self._all_names()
            rows = [[a, names.get(a, a)] for a in sorted(set(cfgmod.list_appids()) - {exclude})]
        except Exception:
            return []
        return sorted(rows, key=lambda r: r[1].lower())

    @Slot(result=list)
    def pickableGames(self) -> list:
        """Every game the standalone editor can pick: [[appid, name]].

        Configured games first (config order), then Steam/local ones not
        configured yet, sorted by name -- the order the widgets picker
        used. QML rebuilds a fresh JS array from it (never a list handed
        in from Python: Repeater models must stay JS).
        """
        try:
            names = self._all_names()
            configured = list(cfgmod.list_appids())
            rows = [[a, names.get(a, a)] for a in configured]
            known = set(configured)
            extra = sorted(
                ([a, n] for a, n in names.items() if a not in known),
                key=lambda r: str(r[1]).lower(),
            )
        except Exception:
            return []
        return rows + extra

    @Slot(str, result="QVariantMap")
    def playStats(self, appid: str) -> dict:
        """Sessions + total playtime for one game ({} when never played).

        The pre-launch menu shows this; both pieces are formatted here so
        the QML side only lays out translatable text.
        """
        try:
            stats = histmod.summarize(histmod.parse_log(xdg.log_file())).get(appid or "")
        except Exception:
            return {}
        if stats is None or not stats.runs:
            return {}
        return {"runs": stats.runs, "total": format_duration(stats.total_dur)}

    @Slot(str, result=str)
    def activeWrappers(self, appid: str) -> str:
        """Enabled wrappers for one game ("GameMode · MangoHud"; "" none)."""
        try:
            if not appid:
                return ""
            wrappers = launchermod.active_wrappers(cfgmod.load_effective(appid))
        except Exception:
            return ""
        return " · ".join(wrappers)

    @Slot(str, result=str)
    def detectedRuntime(self, appid: str) -> str:
        """Proton tool/version for a Steam game (widgets parity).

        The Native case is translated in QML ("Native (no Proton)").
        """
        try:
            if not appid or not steammod.is_steam_id(appid):
                return ""
            return self._row_wine(appid, None, True, with_version=True)
        except Exception:
            return ""

    @Slot(str, result=str)
    def detectedRuntimeKind(self, appid: str) -> str:
        """Runtime Steam will use for a game: "proton", "native" or "".

        Reads Steam's compat mapping: the game's own entry, else the
        default one. A Steam Linux Runtime tool means a native game.
        """
        try:
            if not appid or not steammod.is_steam_id(appid):
                return ""
            from .. import proton as protonmod

            tool = protonmod.compat_tool_name(appid) or protonmod.default_compat_tool()
            if not tool:
                return ""
            return "native" if protonmod.is_steam_runtime_tool(tool) else "proton"
        except Exception:
            return ""

    @Slot(str, result=str)
    def landscapeArt(self, appid: str) -> str:
        """Landscape artwork path for the pre-launch menu ('' when none)."""
        try:
            if not appid:
                return ""
            path = artmod.resolve(appid, "banner", self._art_source(appid))[0]
            return str(path) if path else ""
        except Exception:
            return ""

    @Slot(str, result=str)
    def launchRuntimeLabel(self, appid: str) -> str:
        """Runtime line for the pre-launch menu (widgets parity)."""
        appid = str(appid or "")
        if not appid:
            return "—"
        try:
            cfg = cfgmod.load(appid)
        except Exception:
            return "Runtime Not Set"
        is_steam = steammod.is_steam_id(appid)
        kind = cfg.runtime.type
        if kind == "proton" and is_steam:
            from .. import proton as protonmod

            try:
                tool = protonmod.tool_display(appid)
            except Exception:
                tool = "Proton"
            return f"Proton: {tool}" if tool != "Proton" else "Proton"
        if kind == "umu" and not is_steam:
            try:
                install = self._wine_env(cfg)[2]
            except Exception:
                install = None
            return f"UMU: {install.name}" if install is not None else "UMU"
        if kind == "wine" and not is_steam:
            try:
                wine = self._wine_env(cfg)[1]
            except Exception:
                wine = ""
            return f"Wine: {Path(wine).name}" if wine else "Wine"
        return cfgmod.runtime_label(kind, is_steam, cfg.runtime.steam_runtime) or "Runtime Not Set"

    @Slot(result=list)
    def allCategories(self) -> list:
        """Every category on record (store plus game tags), sorted."""
        return list(self._categories)

    @Slot(result="QVariantMap")
    def categoryIcons(self) -> dict:
        """Sidebar icon for each category on record (theme icon names)."""
        return dict(self._category_icons)

    @Slot(result=list)
    def allTags(self) -> list:
        """Every tag on record, sorted; never a sidebar entry."""
        return list(self._tags)

    @Slot(result="QVariantMap")
    def tagCounts(self) -> dict:
        """How many games carry each tag in use, by label."""
        return dict(self._tag_counts)

    @Slot(result="QVariantMap")
    def tagColors(self) -> dict:
        """Color per tag on record, by canonical label (`#rrggbb`)."""
        return cfgmod.load_tag_colors()

    @Slot(str, str, result=str)
    def setTagColor(self, name: str, color: str) -> str:
        """Set or clear one tag's color; colors never narrow a filter.

        No refresh: the tag manager reloads its rows itself, and no other
        window can hold the store open while the modal manager runs.
        """
        names = cfgmod.normalize_tags([name])
        if not names:
            return "Pick a Tag First."
        key = names[0].lower()
        store = cfgmod.load_tags()
        label = next((tag for tag in store if tag.lower() == key), None)
        if label is None:
            return "Tag Not Found."
        value = cfgmod.normalize_color(color)
        colors = cfgmod.load_tag_colors()
        if value:
            colors[label] = value
        else:
            colors.pop(label, None)
        cfgmod.save_tags(store, colors)
        return "Color Set." if value else "Color Cleared."

    def _rewrite_tag(self, old: str, target: str) -> int:
        """Replace one tag in every game carrying it; answer the count."""
        key = old.lower()
        changed = 0
        for appid in cfgmod.list_appids():
            try:
                cfg = cfgmod.load(appid)
                tags = list(cfg.metadata.tags)
                if not any(str(tag).strip().lower() == key for tag in tags):
                    continue
                replaced = [target if str(tag).strip().lower() == key else tag for tag in tags]
                cfg.metadata.tags = cfgmod.normalize_tags(replaced)
                cfgmod.save(cfg)
                changed += 1
            except Exception as e:
                log.warning("renameTag(%s) failed: %s", appid, e)
        return changed

    @Slot(str, str, result=str)
    def renameTag(self, oldName: str, newName: str) -> str:
        """Rename a tag everywhere; an existing name merges into it.

        The store alone is not enough: `refresh()` registers every tag in
        use, so the old name would come back from the games. Every config
        carrying it is rewritten, and a game carrying both names ends up
        with the target once.
        """
        names = cfgmod.normalize_tags([oldName])
        targets = cfgmod.normalize_tags([newName])
        if not names:
            return "Pick a Tag First."
        if not targets:
            return "Type a New Tag Name."
        old = next((tag for tag in self._tags if tag.lower() == names[0].lower()), None)
        if old is None:
            return "Tag Not Found."
        key = old.lower()
        wanted = targets[0]
        store = cfgmod.load_tags()
        merged = any(tag.lower() == wanted.lower() for tag in store if tag.lower() != key)
        target = next((tag for tag in store if tag.lower() == wanted.lower()), wanted)
        if target.lower() == key:
            return "That Is the Same Tag."
        changed = self._rewrite_tag(old, target)
        updated = [tag for tag in store if tag.lower() != key]
        if not any(tag.lower() == target.lower() for tag in updated):
            updated.append(target)
        # The target keeps its color when it has one; a plain rename or a
        # merge into an uncolored name inherits the old color.
        colors = cfgmod.load_tag_colors()
        old_color = colors.pop(old, "")
        if old_color and not colors.get(target):
            colors[target] = old_color
        cfgmod.save_tags(updated, colors)
        self.refresh()
        if merged:
            return f"Merged {old} into {target} ({changed} Game(s))."
        return f"Renamed {old} to {target} ({changed} Game(s))."

    @Slot(str, result=str)
    def deleteTag(self, name: str) -> str:
        """Delete a tag from the store and from every game carrying it.

        Removing the store entry alone is not enough: the next refresh
        registers it again from the game configs.
        """
        names = cfgmod.normalize_tags([name])
        if not names:
            return "Pick a Tag First."
        key = names[0].lower()
        store = cfgmod.load_tags()
        label = next((tag for tag in store if tag.lower() == key), None)
        if label is None:
            return "Tag Not Found."
        colors = cfgmod.load_tag_colors()
        colors.pop(label, None)
        cfgmod.save_tags([tag for tag in store if tag.lower() != key], colors)
        changed = 0
        for appid in cfgmod.list_appids():
            try:
                cfg = cfgmod.load(appid)
                tags = list(cfg.metadata.tags)
                kept = [tag for tag in tags if str(tag).strip().lower() != key]
                if len(kept) != len(tags):
                    cfg.metadata.tags = cfgmod.normalize_tags(kept)
                    cfgmod.save(cfg)
                    changed += 1
            except Exception as e:
                log.warning("deleteTag(%s) failed: %s", appid, e)
        self.refresh()
        return f"Deleted {label} ({changed} Game(s))."

    @Slot(result=str)
    def pruneTags(self) -> str:
        """Drop every store name that no game carries."""
        store = cfgmod.load_tags()
        kept = [tag for tag in store if self._tag_counts.get(tag, 0) > 0]
        removed = len(store) - len(kept)
        if not removed:
            return "No Unused Tags."
        cfgmod.save_tags(kept)
        self.refresh()
        return f"Removed {removed} Unused Tag(s)."

    def _register_categories(self, names) -> None:
        """Keep the given names in the store so they outlive their tags."""
        wanted = cfgmod.normalize_categories(names)
        if not wanted:
            return
        entries = cfgmod.load_categories()
        known = {cat.name.lower() for cat in entries}
        added = [cfgmod.Category(name) for name in wanted if name.lower() not in known]
        if added:
            cfgmod.save_categories(entries + added)

    def _reload_categories(self, per_game: list[list[str]]) -> None:
        """Names, icons and game counts in the pass `refresh()` already made.

        `per_game` holds each game's tags as its row was built, so the
        sidebar costs no extra config read. Tags seen on disk join the store
        so a category outlives the last game that carried it.
        """
        found = [tag for tags in per_game for tag in tags]
        self._register_categories(found)
        entries = cfgmod.load_categories()
        icons = {entry.name.lower(): entry.icon for entry in entries}
        labels = sorted(
            cfgmod.normalize_categories([entry.name for entry in entries] + found),
            key=str.lower,
        )
        canonical = {label.lower(): label for label in labels}
        counts = dict.fromkeys(labels, 0)
        for tags in per_game:
            seen: set[str] = set()
            for tag in tags:
                key = str(tag).strip().lower()
                label = canonical.get(key)
                if label is not None and key not in seen:
                    seen.add(key)
                    counts[label] += 1
        self._categories = labels
        self._category_counts = counts
        self._category_icons = {label: icons.get(label.lower(), "folder") for label in labels}

    def _register_tags(self, names) -> None:
        """Keep the given names in the store so they outlive their games."""
        wanted = cfgmod.normalize_tags(names)
        if not wanted:
            return
        entries = cfgmod.load_tags()
        known = {tag.lower() for tag in entries}
        added = [tag for tag in wanted if tag.lower() not in known]
        if added:
            cfgmod.save_tags(entries + added)

    def _reload_tags(self, per_game: list[list[str]]) -> None:
        """Global tags and their counts from the pass `refresh()` made.

        `per_game` holds each game's `[metadata] tags` as its row was built.
        Tags seen on disk join the store, so a tag outlives the last game
        that carried it; the sidebar never reads this.
        """
        found = [tag for tags in per_game for tag in tags]
        self._register_tags(found)
        labels = cfgmod.normalize_tags(cfgmod.load_tags() + found)
        canonical = {label.lower(): label for label in labels}
        counts = dict.fromkeys(labels, 0)
        for tags in per_game:
            seen: set[str] = set()
            for tag in tags:
                key = str(tag).strip().lower()
                label = canonical.get(key)
                if label is not None and key not in seen:
                    seen.add(key)
                    counts[label] += 1
        self._tags = labels
        self._tag_counts = counts

    @Slot(list, list, result=str)
    def applyCategories(self, appids, rows) -> str:
        """Patch every given game's category list from the picker rows."""
        ids = [str(a) for a in appids or []]
        if not ids:
            return "Select Games First."
        add, drop = _assignment_rows(rows)
        count = 0
        for appid in ids:
            try:
                cfg = cfgmod.load(appid)
                current, wanted = _assign_onto(
                    cfg.general.categories, add, drop, cfgmod.normalize_categories
                )
                if wanted == current:
                    continue
                cfg.general.categories = wanted
                cfgmod.save(cfg)
                count += 1
            except Exception as e:
                log.warning("applyCategories(%s) failed: %s", appid, e)
        self._register_categories(list(add.values()))
        self.refresh()
        return f"Updated {count} Game(s)."

    @Slot(list, list, result=str)
    def applyTags(self, appids, rows) -> str:
        """Patch every given game's tag list from the picker rows."""
        ids = [str(a) for a in appids or []]
        if not ids:
            return "Select Games First."
        add, drop = _assignment_rows(rows)
        count = 0
        for appid in ids:
            try:
                cfg = cfgmod.load(appid)
                current, wanted = _assign_onto(cfg.metadata.tags, add, drop, cfgmod.normalize_tags)
                if wanted == current:
                    continue
                cfg.metadata.tags = wanted
                cfgmod.save(cfg)
                count += 1
            except Exception as e:
                log.warning("applyTags(%s) failed: %s", appid, e)
        self.refresh()
        return f"Updated {count} Game(s)."

    @Slot(list, result="QVariantMap")
    def tagPresence(self, appids) -> dict:
        """How many of `appids` carry each tag in use, by label."""
        ids = [str(a) for a in appids or []]
        canonical = {name.lower(): name for name in self.allTags()}
        counts: dict[str, int] = {name: 0 for name in canonical.values()}
        for appid in ids:
            try:
                tags = cfgmod.load(appid).metadata.tags
            except Exception:
                continue
            seen: set[str] = set()
            for tag in tags:
                key = tag.lower()
                label = canonical.get(key)
                if label and key not in seen:
                    seen.add(key)
                    counts[label] += 1
        return counts

    @Slot(list, result="QVariantMap")
    def categoryPresence(self, appids) -> dict:
        """How many of `appids` carry each category in use, by label."""
        ids = [str(a) for a in appids or []]
        canonical = {name.lower(): name for name in self.allCategories()}
        counts: dict[str, int] = {name: 0 for name in canonical.values()}
        for appid in ids:
            try:
                cats = cfgmod.load(appid).general.categories
            except Exception:
                continue
            seen: set[str] = set()
            for cat in cats:
                key = cat.lower()
                label = canonical.get(key)
                if label and key not in seen:
                    seen.add(key)
                    counts[label] += 1
        return counts

    @Slot(result="QVariantMap")
    def categoryCounts(self) -> dict:
        """How many games carry each category in use, by label."""
        return dict(self._category_counts)

    @Slot(str, result="QVariantList")
    def categoryGameRows(self, name: str) -> list:
        """Every game and whether it carries `name` (category editor rows)."""
        key = str(name or "").strip().lower()
        ids = cfgmod.list_appids()
        labels = self.gameNames(ids)
        rows: list[dict] = []
        for appid, label in zip(ids, labels, strict=False):
            try:
                cats = cfgmod.load(appid).general.categories
            except Exception:
                cats = []
            has = key in [str(cat).strip().lower() for cat in cats]
            rows.append({"appid": appid, "name": label, "state": 2 if has else 0})
        rows.sort(key=lambda row: str(row["name"]).lower())
        return rows

    @Slot(str, list, result=str)
    def setCategoryGames(self, name: str, appids) -> str:
        """Apply `name` to the checked games and strip it from the rest."""
        names = cfgmod.normalize_categories([name])
        if not names:
            return "Pick a Category First."
        label, key = names[0], names[0].lower()
        checked = {str(appid) for appid in appids or []}
        changed = 0
        for appid in cfgmod.list_appids():
            try:
                cfg = cfgmod.load(appid)
                cats = list(cfg.general.categories)
                has = key in [str(cat).strip().lower() for cat in cats]
                want = appid in checked
                if want == has:
                    continue
                if want:
                    cats.append(label)
                else:
                    cats = [cat for cat in cats if str(cat).strip().lower() != key]
                cfg.general.categories = cfgmod.normalize_categories(cats)
                cfgmod.save(cfg)
                changed += 1
            except Exception as e:
                log.warning("setCategoryGames(%s) failed: %s", appid, e)
        self._register_categories([label])
        self.refresh()
        return f"Updated {changed} Game(s)."

    @Slot(str, str)
    def setCategoryIcon(self, name: str, icon: str) -> None:
        """Set the sidebar icon of a category (creates it when missing)."""
        names = cfgmod.normalize_categories([name])
        if not names:
            return
        label, key = names[0], names[0].lower()
        value = str(icon or "").strip() or "folder"
        entries = cfgmod.load_categories()
        for entry in entries:
            if entry.name.lower() == key:
                entry.icon = value
                break
        else:
            entries.append(cfgmod.Category(label, value))
        cfgmod.save_categories(entries)
        self.refresh()

    def _rewrite_category(self, old: str, target: str) -> int:
        """Replace one category in every game carrying it; answer the count."""
        key = old.lower()
        changed = 0
        for appid in cfgmod.list_appids():
            try:
                cfg = cfgmod.load(appid)
                cats = list(cfg.general.categories)
                if not any(str(cat).strip().lower() == key for cat in cats):
                    continue
                replaced = [target if str(cat).strip().lower() == key else cat for cat in cats]
                cfg.general.categories = cfgmod.normalize_categories(replaced)
                cfgmod.save(cfg)
                changed += 1
            except Exception as e:
                log.warning("renameCategory(%s) failed: %s", appid, e)
        return changed

    @Slot(str, str, result=str)
    def renameCategory(self, oldName: str, newName: str) -> str:
        """Rename a category everywhere; an existing name merges into it.

        The store alone is not enough: `refresh()` registers every
        category found on a config, so the old name would come back from
        the games. Every config carrying it is rewritten, and a game
        carrying both names ends up with the target once. A merge keeps
        the target's icon; a plain rename keeps the old one.
        """
        names = cfgmod.normalize_categories([oldName])
        targets = cfgmod.normalize_categories([newName])
        if not names:
            return "Pick a Category First."
        if not targets:
            return "Type a New Category Name."
        entries = cfgmod.load_categories()
        old = next(
            (cat for cat in entries if cat.name.lower() == names[0].lower()),
            None,
        )
        if old is None:
            return "Category Not Found."
        key = old.name.lower()
        wanted = targets[0]
        target_entry = next(
            (cat for cat in entries if cat.name.lower() == wanted.lower()),
            None,
        )
        merged = target_entry is not None and target_entry.name.lower() != key
        target = target_entry.name if target_entry is not None else wanted
        if target.lower() == key:
            return "That Is the Same Category."
        changed = self._rewrite_category(old.name, target)
        updated = [cat for cat in entries if cat.name.lower() != key]
        if target_entry is None:
            updated.append(cfgmod.Category(target, old.icon))
        cfgmod.save_categories(updated)
        self._register_categories([target])
        self.refresh()
        if merged:
            return f"Merged {old.name} into {target} ({changed} Game(s))."
        return f"Renamed {old.name} to {target} ({changed} Game(s))."

    @Slot(str, result=str)
    def deleteCategory(self, name: str) -> str:
        """Delete a category: drop it from the store and every game."""
        names = cfgmod.normalize_categories([name])
        if not names:
            return "Pick a Category First."
        label, key = names[0], names[0].lower()
        entries = cfgmod.load_categories()
        stored = next((cat.name for cat in entries if cat.name.lower() == key), label)
        cfgmod.save_categories([cat for cat in entries if cat.name.lower() != key])
        changed = 0
        for appid in cfgmod.list_appids():
            try:
                cfg = cfgmod.load(appid)
                cats = list(cfg.general.categories)
                kept = [cat for cat in cats if str(cat).strip().lower() != key]
                if len(kept) != len(cats):
                    cfg.general.categories = cfgmod.normalize_categories(kept)
                    cfgmod.save(cfg)
                    changed += 1
            except Exception as e:
                log.warning("deleteCategory(%s) failed: %s", appid, e)
        self.refresh()
        return f"Deleted {stored} ({changed} Game(s))."

    @Slot(str, str, str, result=str)
    def storeArtwork(self, appid: str, kind: str, src: str) -> str:
        """Store an image file (or the icon of a `.exe`) as a manual slot.

        A missing game or file answers here; the read, decode and encode
        run in a worker and report the outcome through `artworkStored`
        (same tokens as a pasted URL).
        """
        if not appid:
            return "Save the Game First."
        if kind not in artmod.MANUAL_KINDS:
            return "Could Not Save the Artwork."
        try:
            path = Path(str(src or "").strip()).expanduser()
            if not path.is_file():
                return "Could Not Read That File."
        except (OSError, ValueError):
            return "Could Not Read That File."
        threading.Thread(
            target=self._store_artwork_worker,
            args=(str(appid), kind, path),
            daemon=True,
        ).start()
        return ""

    def _store_artwork_worker(self, appid: str, kind: str, path: Path) -> None:
        """Read, convert and store one picked artwork file (worker only)."""
        token = ""
        try:
            if path.suffix.lower() == ".exe":
                data = exeiconmod.icon_bytes(path)
                if data is None:
                    token = "no-icon"
            else:
                data = path.read_bytes()
            if not token:
                body, _suffix, token = artio.convert_to(data, kind)
                if body is None:
                    token = token or "not-image"
                else:
                    dest = artmod.store_manual_bytes(appid, kind, body)
                    if dest is None:
                        token = "save"
                    else:
                        cfg = cfgmod.load(appid)
                        setattr(cfg.artwork, kind, os.fspath(dest))
                        cfgmod.save(cfg)
                        artmod.unmark_cleared(appid, (kind,))
        except Exception as e:
            log.warning("storeArtwork(%s) failed: %s", appid, e)
            token = token or "file"
        self.backgroundDone.emit()
        self.artworkStored.emit(str(appid), kind, token)

    @Slot(str, str, str, result=str)
    def storeArtworkUrl(self, appid: str, kind: str, url: str) -> str:
        """Download an image from a pasted URL into a manual slot.

        Validation is synchronous (the token comes back at once); the
        download and the re-encode run in a worker and report through
        `artworkStored`.
        """
        if not appid:
            return "no-game"
        if kind not in artmod.MANUAL_KINDS:
            return "no-kind"
        link = str(url or "").strip()
        if not link.startswith(("http://", "https://")):
            return "bad-url"
        threading.Thread(
            target=self._store_url_worker,
            args=(str(appid), kind, link),
            daemon=True,
        ).start()
        return ""

    def _store_url_worker(self, appid: str, kind: str, link: str) -> None:
        """Fetch, convert and store one pasted URL (worker only)."""
        token = ""
        try:
            data, error = artmod.fetch_image(link)
            if data is None:
                token = error or "network"
            else:
                body, _suffix, token = artio.convert_to(data, kind)
                if body is None:
                    token = token or "not-image"
                else:
                    dest = artmod.store_manual_bytes(appid, kind, body)
                    if dest is None:
                        token = "save"
                    else:
                        cfg = cfgmod.load(appid)
                        setattr(cfg.artwork, kind, os.fspath(dest))
                        cfgmod.save(cfg)
                        artmod.unmark_cleared(appid, (kind,))
        except Exception as e:
            log.warning("storeArtworkUrl(%s) failed: %s", appid, e)
            token = "network"
        self.backgroundDone.emit()
        self.artworkStored.emit(str(appid), kind, token)

    @Slot()
    def reencodeArtwork(self) -> None:
        """Re-encode every stored artwork file, off-thread.

        One pass under the current format/quality. The summary arrives
        as `artworkReencoded`; a second click while the worker runs is
        ignored.
        """
        if self._reencode_busy:
            return
        self._reencode_busy = True
        threading.Thread(target=self._reencode_worker, daemon=True).start()

    def _reencode_worker(self) -> None:
        try:
            converted, skipped, failed, _mapping = artio.reencode_all()
            summary = (
                f"Re-encoded {converted} Image(s); "
                f"{skipped} Already in the Target Format, {failed} Failed."
            )
        except Exception as e:
            log.warning("reencodeArtwork failed: %s", e)
            summary = "Could Not Re-encode the Artwork."
        finally:
            self._reencode_busy = False
        self.backgroundDone.emit()
        self.artworkReencoded.emit(summary)

    def _reencode_downloads(self, art) -> None:
        """Rewrite freshly downloaded kinds in the configured format."""
        for kind, path in dict(art or {}).items():
            try:
                artio.convert_file(Path(path), str(kind))
            except Exception as e:
                log.warning("artwork re-encode(%s) failed: %s", path, e)

    @staticmethod
    def _icon_stamp(target: str) -> int:
        """mtime of the cached icon (0 when absent): a download changed it."""
        path = artmod.cached_path(str(target), "icon")
        try:
            return path.stat().st_mtime_ns if path is not None else 0
        except OSError:
            return 0

    @staticmethod
    def _icon_is_weak(target: str) -> bool:
        """A cached official Steam icon too small to draw (32x32 client)."""
        path = artmod.cached_path(str(target), "icon")
        if path is None or artmod.provider_for(str(target), "icon") != "steam":
            return False
        try:
            from PySide6.QtGui import QImageReader

            size = QImageReader(str(path)).size()
        except Exception:
            return False
        if not size.isValid():
            return False
        return max(size.width(), size.height()) < WEAK_ICON_SIDE

    def _upgrade_weak_icon(self, target: str, api_key: str) -> None:
        """Try SteamGridDB over a tiny official client icon.

        `fetch_sgdb` writes only when it has an icon to write: a game
        with no community icon keeps the official one.
        """
        target = str(target or "").strip()
        if not api_key or not self._icon_is_weak(target):
            return
        try:
            art, _error = artmod.fetch_sgdb(target, api_key, kinds=("icon",), force=True)
        except Exception as e:
            log.warning("icon upgrade(%s) failed: %s", target, e)
            return
        if art:
            self._reencode_downloads(art)

    def _convert_exe_icons(self) -> None:
        """Rewrite cached executable icons in the configured format."""
        for appid in cfgmod.list_appids():
            if not str(appid).startswith("local-"):
                continue
            try:
                cfg = cfgmod.load(str(appid))
                exe = str(cfg.general.custom_executable or "").strip()
            except Exception:
                continue
            if not exe:
                continue
            try:
                path = artmod.exe_icon(str(appid), exe)
                if path is not None:
                    artio.convert_exe_icon(str(appid), path)
            except Exception as e:
                log.warning("exe icon conversion(%s) failed: %s", appid, e)

    def _icon_upgrade_targets(self) -> set[str]:
        """Cache slots the one-time icon upgrade looks at."""
        targets: set[str] = set()
        for appid in cfgmod.list_appids():
            targets.add(str(appid))
            numeric = self._steam_target(str(appid))
            if numeric:
                targets.add(numeric)
            try:
                source = cfgmod.load(str(appid)).artwork.artwork_appid.strip()
            except Exception:
                source = ""
            if source:
                targets.add(source)
        return targets

    def _upgrade_weak_icons_once(self, api_key: str) -> None:
        """One pass over the cached official icons, once per cache.

        The marker lives in the cache; deleting it runs the pass again.
        """
        if not api_key:
            return
        marker = xdg.app_cache_dir() / "grids" / ".icon-upgrade-v1"
        try:
            if marker.exists():
                return
        except OSError:
            return
        seen: set[Path] = set()
        for target in self._icon_upgrade_targets():
            cache = artmod.grid_path(target, "icon")
            if cache in seen:
                continue
            seen.add(cache)
            self._upgrade_weak_icon(target, api_key)
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text("1", encoding="utf-8")
        except OSError as e:
            log.debug("icon upgrade marker failed: %s", e)

    @Slot(str, str, result=bool)
    def clearArtwork(self, appid: str, kind: str) -> bool:
        """Empty one slot: manual file, downloaded copy and config path.

        The kind stays hidden — Steam's own art and the exec icon too —
        until Fetch Artwork is pressed.
        """
        try:
            cfg = cfgmod.load(appid)
            if kind in artmod.MANUAL_KINDS:
                setattr(cfg.artwork, kind, "")
            cfgmod.save(cfg)
        except Exception as e:
            log.warning("clearArtwork(%s) failed: %s", appid, e)
            return False
        artmod.clear_manual(appid, kind)
        artmod.clear_kind(appid, kind)
        self.refresh()
        return True

    @Slot(result=list)
    def wineTools(self) -> list:
        """[[tool, version]] installed Proton builds."""
        from .. import proton as protonmod

        try:
            return [[t, protonmod.tool_version(t) or ""] for t in protonmod.list_compat_tools()]
        except Exception:
            return []

    @Slot(result=bool)
    def steamRunning(self) -> bool:
        """Whether a Steam process is alive (mapping writes need it idle)."""
        import subprocess

        for argv in (
            ["pgrep", "-x", "steam"],
            ["pgrep", "-f", "[c]om.valvesoftware.Steam"],
        ):
            try:
                proc = subprocess.run(argv, capture_output=True, timeout=10, check=False)
            except Exception:
                return True
            if proc.returncode == 0:
                return True
            if proc.returncode != 1:  # pgrep error: cannot tell, assume alive
                return True
        return False

    @Slot(str, str, result=str)
    def applyWineVersion(self, appid: str, tool: str) -> str:
        """Point Steam's compat mapping at a tool. '' on success, else why."""
        numeric = steammod.steam_appid(appid)
        if not numeric:
            return "Version Selection Needs a Steam Game."
        tool = str(tool or "").strip()
        if not tool:
            return "Pick a Compat Tool First."
        if self.steamRunning():
            return "Quit Steam First: It Rewrites config.vdf on Exit."
        try:
            import vdf
        except ImportError:
            return "The vdf Module Is Missing."
        for root in steammod.steam_roots():
            path = root / "config" / "config.vdf"
            if not path.is_file():
                continue
            try:
                with open(path, encoding="utf-8") as handle:
                    data = vdf.load(handle)
                node = data["InstallConfigStore"]["Software"]["Valve"]["Steam"]
                mapping = node.setdefault("CompatToolMapping", {})
                mapping[numeric] = {"name": tool}
                backup = path.with_suffix(".vdf.tkarcade-bak")
                backup.write_bytes(path.read_bytes())
                buffer = io.StringIO()
                vdf.dump(data, buffer, pretty=True)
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
            self.refresh()
            return ""
        return "No Steam config.vdf Found."

    @Slot(str, str, result=str)
    def ensurePrefix(self, appid: str, target: str = "") -> str:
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
        target = cfgmod.prefix_target(appid, cfg)
        if target is None or (steammod.is_steam_id(appid) and not target.managed):
            return "Set a Custom Prefix Dir First (Steam Creates Its Own)."
        try:
            target.container.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            return f"Could Not Create {target.container}: {e}"
        return ""

    @Slot(str, result=str)
    def clearCustomPrefix(self, appid: str) -> str:
        """Delete the game's prefix dir (guarded).

        The guards run here; the tree goes in a worker and the result
        arrives as ``prefixCleared``.
        """
        try:
            cfg = cfgmod.load(appid)
        except Exception as e:
            return f"Could Not Read the Config: {e}"
        target, error = self._prefix_to_clear(appid, cfg)
        if error:
            return error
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
            target=self._clear_prefix_worker, args=(appid, str(target)), daemon=True
        ).start()
        return ""

    def _clear_prefix_worker(self, appid: str, target: str) -> None:
        """Delete one guarded prefix off the GUI thread and report back."""
        try:
            shutil.rmtree(target)
        except Exception as e:
            self.prefixCleared.emit(appid, f"Could Not Delete {target}: {e}")
            return
        self.backgroundDone.emit()
        self.prefixCleared.emit(appid, f"Cleared {target}.")

    def _prefix_to_clear(self, appid: str, cfg) -> tuple[Path | None, str]:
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
            users = self._prefix_users(cfgmod.load_preferences()).get(
                os.fspath(target.container), []
            )
        except Exception:
            users = []
        others = [a for a in users if a != appid]
        if others:
            return None, f"Shared Prefix: Still Used by {', '.join(others)}."
        if not self._deletable_prefix(target.container):
            return None, f"Refusing to Delete {target.container}: Not a Wine Prefix."
        return target.container, ""

    @staticmethod
    def _deletable_prefix(target: Path) -> bool:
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

    @staticmethod
    def _steam_proton(cfg) -> object:
        """The Proton install a Steam game launches with (None = unresolved).

        An explicit ``[runtime] tool`` wins; otherwise Steam's own compat
        mapping for the AppID decides, so the answer matches the launch.
        """
        from .. import proton as protonmod

        tool = cfg.runtime.tool.strip() or protonmod.compat_tool_name(cfg.general.appid) or ""
        if not tool:
            return None
        return runtimes.find_proton(tool)

    def _wine_env(self, cfg) -> tuple[Path, str, object]:
        """(prefix dir, wine binary, Proton install) for a local game."""
        prefs = cfgmod.load_preferences()
        prefix = cfgmod.prefix_target(cfg.general.appid, cfg, prefs).wineprefix
        wine = runtimes.wine_binary(cfg.runtime.tool or prefs.wine_default, prefs.wine_versions)
        proton = runtimes.find_proton(cfg.runtime.tool)
        return prefix, wine, proton

    @Slot(str, result="QVariantMap")
    def steamRuntimeState(self, name: str) -> dict:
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

    @Slot(str, str, result="QVariantMap")
    def installedVerbs(self, appid: str, verbs: str = "") -> dict:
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
            wanted = _split_args(str(verbs or ""))
        except Exception:
            wanted = str(verbs or "").split()
        return {"installed": installed, "pending": [v for v in wanted if v not in installed]}

    @Slot(str, result=str)
    def openWinetricksGui(self, appid: str) -> str:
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
            proton = self._steam_proton(cfg)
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
            prefix, wine, proton = self._wine_env(cfg)
            argv, env, message = wtmod.local_gui(prefix, environment, wine, proton)
        if message:
            return message
        return self._spawn_verb_tool(appid, argv, env)

    def _spawn_verb_tool(self, appid: str, argv: list[str], env: dict[str, str]) -> str:
        """Start the tool with its output in a per-game log ('' = started)."""
        import subprocess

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
            target=self._wait_verb_tool,
            args=(proc, os.fspath(log_path) if log_path is not None else ""),
            daemon=True,
        ).start()
        return ""

    def _wait_verb_tool(self, proc, log_path: str = "") -> None:
        """Report the tool's exit so the dialog re-reads the log and errors."""
        try:
            code = proc.wait()
        except Exception as e:
            log.debug("verb tool wait failed: %s", e)
            code = 0
        try:
            self.verbToolClosed.emit("" if code == 0 else "failed", log_path if code else "")
        except Exception:
            pass

    @Slot()
    def requestVerbCatalog(self) -> None:
        """Publish `winetricks list-all`; the first call pays its ~2s."""
        if wtmod.catalog_ready():
            self.verbCatalogReady.emit(wtmod.list_all())
            return
        threading.Thread(target=self._catalog_worker, daemon=True).start()

    def _catalog_worker(self) -> None:
        try:
            rows = wtmod.list_all()
        except Exception as e:  # never break the dialog on a probe
            log.warning("winetricks list-all failed: %s", e)
            rows = []
        try:
            self.verbCatalogReady.emit(rows)
        except Exception:
            pass

    @Slot(str, str, result=str)
    def artworkPath(self, appid: str, kind: str) -> str:
        """Stored config path for a manual artwork slot ('' when none)."""
        try:
            art = cfgmod.load(appid).artwork
            value = getattr(art, kind, "") if kind in artmod.MANUAL_KINDS else ""
            return str(value or "")
        except Exception as e:
            log.debug("artworkPath(%s) failed: %s", appid, e)
            return ""

    @Slot(str, str, str, result=str)
    def effectiveArtwork(self, appid: str, kind: str, source: str = "") -> str:
        """Path the views actually use for one kind ('' when none).

        Follows `artwork.resolve`: the game's manual slot, the Artwork
        Source AppID (draft or saved), then the game's cache and Steam,
        then the local executable's embedded icon.
        """
        try:
            path, _source = artmod.resolve(
                appid, kind, self._art_source(appid, source), self._local_exe(appid)
            )
            return str(path) if path else ""
        except Exception:
            return ""

    @Slot(str, str, str, result=str)
    def artworkPreview(self, appid: str, kind: str, source: str = "") -> str:
        """`file://` URL of the art the views use, versioned by its mtime.

        QML caches an image by URL, so a file Fetch or Clear replaced
        would keep showing the previous picture without the `?v=` stamp.
        Empty when the slot has nothing to show.
        """
        try:
            path, _source = artmod.resolve(
                appid, kind, self._art_source(appid, source), self._local_exe(appid)
            )
            if path is None:
                return ""
            return f"file://{path}?v={path.stat().st_mtime_ns}"
        except Exception:
            return ""

    @Slot(str, str, str, result=str)
    def artworkOrigin(self, appid: str, kind: str, source: str = "") -> str:
        """Token naming where one kind's art comes from ("" when empty).

        `manual`, `steam`, `exe`, `cache:<provider>` (`cache:steam`,
        `cache:sgdb`) or plain `cache` when the sidecar does not say.
        """
        try:
            path, origin = artmod.resolve(
                appid, kind, self._art_source(appid, source), self._local_exe(appid)
            )
        except Exception:
            return ""
        if path is None:
            return ""
        return self._art_origin(appid, kind, origin, source)

    def _art_origin(self, appid: str, kind: str, origin: str, source: str) -> str:
        """Origin token for a resolved kind (see `artworkOrigin`)."""
        if origin in ("manual", "steam", "exe"):
            return origin
        gid = str(appid)
        provider = artmod.provider_for(gid, kind)
        if not provider and origin.startswith("appid-") and source:
            gid = self._art_source(appid, source)
            provider = artmod.provider_for(gid, kind)
        if not provider:
            # The icon falls back to the cached cover, whose provider is
            # recorded under its own kind; the background falls back to
            # the banner the same way.
            if kind == "icon":
                provider = artmod.provider_for(gid, "cover")
            elif kind == "background":
                provider = artmod.provider_for(gid, "banner")
        return f"cache:{provider}" if provider in artmod.PROVIDERS else "cache"

    @Slot(str, str, result=str)
    def artworkProvider(self, appid: str, source: str = "") -> str:
        """Provider of the downloaded art: "steam", "sgdb" or "".

        Read from the cache sidecar, preferring the Artwork Source AppID.
        """
        return self._art_provider(self._art_source(appid, source), str(appid))

    @staticmethod
    def _art_provider(source_appid: str, appid: str) -> str:
        """First provider recorded across the source AppID's kinds."""
        chain = [source_appid, str(appid)] if source_appid else [str(appid)]
        for gid in chain:
            for kind in ("cover", "icon", "banner"):
                value = artmod.provider_for(gid, kind)
                if value:
                    return value
        return ""

    @Slot(str, str, result="QVariantMap")
    def artworkPanel(self, appid: str, source: str = "") -> dict:
        """Every art slot in one pass (the dialog asks on each edit).

        One config load and four `artwork.resolve()` calls replace the eight
        resolvers plus the status and the provider, each of which reloaded
        the config and re-statted the cache.
        """
        try:
            gcfg = cfgmod.load(str(appid))
        except Exception:
            gcfg = None
        source_appid = self._art_source(appid, source, gcfg)
        exe = self._local_exe(appid, gcfg)
        out: dict[str, str] = {}
        own = missing = 0
        for kind in artmod.ART_KINDS:
            try:
                path, origin = artmod.resolve(appid, kind, source_appid, exe)
            except Exception:
                path, origin = None, ""
            if path is None:
                missing += 1
                out[f"{kind}Preview"] = ""
                out[f"{kind}Origin"] = ""
                continue
            own += 1
            try:
                out[f"{kind}Preview"] = f"file://{path}?v={path.stat().st_mtime_ns}"
            except OSError:
                out[f"{kind}Preview"] = ""
            out[f"{kind}Origin"] = self._art_origin(appid, kind, origin, source)
        if artmod.is_cleared(source_appid or str(appid)):
            out["status"] = "cleared"
        elif own and not missing:
            out["status"] = "own"
        else:
            out["status"] = "partial" if own else "none"
        out["provider"] = self._art_provider(source_appid, str(appid))
        return out

    @Slot(str, str, result=str)
    def artworkStatus(self, appid: str, source: str = "") -> str:
        """Where a game's three images come from: a token for the dialog.

        "own" (all three present), "partial" (some missing), "none", or
        "cleared" (the downloaded art was removed on purpose).
        """
        source_appid = self._art_source(appid, source)
        if artmod.is_cleared(source_appid or str(appid)):
            return "cleared"
        own = missing = 0
        exe = self._local_exe(appid)
        for kind in artmod.ART_KINDS:
            try:
                path = artmod.resolve(appid, kind, source_appid, exe)[0]
            except Exception:
                path = None
            if path is None:
                missing += 1
            else:
                own += 1
        if own and not missing:
            return "own"
        return "partial" if own else "none"

    @staticmethod
    def _game_provider(appid: str, default: str) -> str:
        """Provider this game fetches with: its own key, else the global."""
        try:
            value = cfgmod.load(str(appid)).artwork.provider
        except Exception:
            value = ""
        return value or default

    @staticmethod
    def _name_queries(appid: str) -> list[str]:
        """Names to try on SteamGridDB for a game without a Steam AppID."""
        try:
            name = str(cfgmod.load(str(appid)).general.name or "").strip()
        except Exception:
            return []
        if not name:
            return []
        short = cfgmod.split_name_version(name)[0].strip()
        return [short, name] if short and short != name else [name]

    @Slot(str, str, result=str)
    def clearFetchedArtwork(self, appid: str, source: str = "") -> str:
        """Delete the downloaded art this game points at ("no-game" if empty).

        With an Artwork Source AppID the cache belongs to that AppID, so
        every game pointing there loses it; the confirmation says so. The
        game shows no art — no Steam fallback, no exe icon — until Fetch
        Artwork is pressed.
        """
        if not appid:
            return "no-game"
        target = self._art_source(appid, source)
        if not target.isdigit():
            target = steammod.steam_appid(str(appid)) or str(appid)
        try:
            artmod.clear_fetched(target)
        except Exception as e:
            log.warning("clearFetchedArtwork(%s) failed: %s", appid, e)
            return "no-appid"
        self.refresh()
        return "done"

    def _art_target(self, appid: str, source: str = "") -> tuple[str, tuple]:
        """(fetch target, name queries) for a game, or ("", ()) when none.

        The typed Artwork Source AppID wins; otherwise a Steam game uses
        its own AppID and a local game its name. A typed value that is
        not numeric is a user error, not a name to search.
        """
        source_appid = self._art_source(appid, source)
        if source_appid and not source_appid.isdigit():
            return "", ()
        target = source_appid or steammod.steam_appid(str(appid)) or str(appid)
        names = () if target.isdigit() else tuple(self._name_queries(appid))
        if not target.isdigit() and not names:
            return "", ()
        return target, names

    @staticmethod
    def _store_igdb_metadata(appid: str, igdb_id: str) -> str:
        """Write a resolved IGDB identity into ``[metadata] igdb_id``.

        Returns the normalized id ("" when invalid) even if the save
        failed, so the dialog draft can still carry it.
        """
        ident = cfgmod.normalize_igdb_id(igdb_id)
        if not ident:
            return ""
        try:
            cfg = cfgmod.load(str(appid))
            if cfg.metadata.igdb_id != ident:
                cfg.metadata.igdb_id = ident
                cfgmod.save(cfg)
        except Exception as e:
            log.warning("store igdb id(%s) failed: %s", appid, e)
        return ident

    @staticmethod
    def _store_vndb_metadata(appid: str, vndb_id: str) -> str:
        """Write a resolved VNDB identity into ``[metadata] vndb_id``.

        Returns the normalized id ("" when invalid) even if the save
        failed, so the dialog draft can still carry it. Another visual
        novel invalidates the stored release pick.
        """
        ident = cfgmod.normalize_vndb_id(vndb_id)
        if not ident:
            return ""
        try:
            cfg = cfgmod.load(str(appid))
            if cfg.metadata.vndb_id != ident:
                cfg.metadata.vndb_id = ident
                cfg.metadata.vndb_release = ""
                cfgmod.save(cfg)
        except Exception as e:
            log.warning("store vndb id(%s) failed: %s", appid, e)
        return ident

    @staticmethod
    def _owns_art_target(appid: str, source: str = "") -> bool:
        """True when the art target is the game itself, not a source AppID."""
        if str(source or "").strip():
            return False
        try:
            return not cfgmod.load(str(appid)).artwork.artwork_appid.strip()
        except Exception:
            return False

    def _store_art_identity(self, appid: str, result: dict, owns_target: bool) -> None:
        """Write the resolved IGDB/VNDB id and tell the open dialog.

        A source AppID's identity belongs to that AppID, not this game.
        """
        if not owns_target:
            return
        for key, store, signal in (
            ("igdb_id", self._store_igdb_metadata, self.igdbResolved),
            ("vndb_id", self._store_vndb_metadata, self.vndbResolved),
        ):
            resolved = str(result.get(key) or "")
            if not resolved:
                continue
            ident = store(appid, resolved)
            if ident:
                signal.emit(str(appid), ident)

    @Slot(str, str, str, str, str, str, result=str)
    def fetchArtwork(
        self,
        appid: str,
        provider: str = "",
        source: str = "",
        igdb_id: str = "",
        vndb_id: str = "",
        game_id: str = "",
    ) -> str:
        """Collect this game's art candidates for the chooser. '' = ok.

        Target: the Artwork Source AppID typed in the dialog, then the
        game's own Steam AppID, then the SteamGridDB name lookup for a
        local game (IGDB or VNDB, when chosen, use the stored id or the
        dialog draft, which wins when set; ``game_id`` is the entry the
        game picker just resolved).
        `provider` is the dialog draft, so a just-changed combo applies
        before Save; empty falls back to the game's key and then to the
        global preference. Nothing is downloaded here: the outcome
        arrives as `artworkGallery(appid, data)`, `artworkChoices(appid,
        rows)` when a title search needs a game pick, or
        `artworkFetched(appid, status, provider)` on error. The dialog
        stays responsive.
        """
        if not appid:
            return "no-game"
        try:
            prefs = cfgmod.load_preferences()
            api_key = prefs.sgdb_api_key.strip()
            default = prefs.artwork_source
        except Exception:
            api_key, default = "", "steam"
        provider = provider if provider in artmod.PROVIDERS else ""
        provider = provider or self._game_provider(appid, default)
        target, names = self._art_target(appid, source)
        if not target:
            return "no-appid"

        threading.Thread(
            target=self._artwork_gallery_worker,
            args=(
                appid,
                target,
                provider,
                api_key,
                names,
                str(igdb_id or "").strip(),
                str(vndb_id or "").strip(),
                str(game_id or "").strip(),
            ),
            daemon=True,
        ).start()
        return ""

    def _artwork_gallery_worker(
        self,
        appid: str,
        target: str,
        provider: str,
        api_key: str,
        names,
        draft_id: str,
        draft_vndb: str = "",
        game_id: str = "",
    ) -> None:
        """Collect one explicit Fetch Artwork request without downloading."""
        status = "network"
        try:
            result = artmod.art_gallery(
                target,
                provider,
                api_key,
                names=names,
                igdb_id=draft_id,
                vndb_id=draft_vndb,
                game_id=game_id,
            )
            choices = result.get("candidates") or []
            if choices:
                # A title search needs a human pick before the images.
                self.artworkChoices.emit(appid, choices)
                self.artworkFetched.emit(appid, "choose", result.get("provider") or provider)
                return
            groups = {kind: rows for kind, rows in (result.get("groups") or {}).items() if rows}
            if groups:
                self.artworkGallery.emit(
                    appid,
                    {
                        "provider": result.get("provider") or provider,
                        "groups": groups,
                        "igdb_id": str(result.get("igdb_id") or ""),
                        "vndb_id": str(result.get("vndb_id") or ""),
                        "game_id": str(result.get("game_id") or ""),
                    },
                )
                return
            status = result.get("error") or "no-art"
        except Exception as e:  # pragma: no cover - defensive
            log.warning("fetchArtwork(%s) failed: %s", appid, e)
        self.artworkFetched.emit(appid, status, provider)

    @Slot(str, str, str, str, str, str, "QVariantList", result=str)
    def downloadArtworkChoices(
        self,
        appid: str,
        provider: str = "",
        source: str = "",
        igdb_id: str = "",
        vndb_id: str = "",
        game_id: str = "",
        picks=None,
    ) -> str:
        """Download the gallery's chosen images, then fill the missing kinds.

        `picks` is [{"kind", "url", "provider"}, ...] from the chooser;
        only those kinds are replaced. A pick with an empty URL is a kind
        the chooser offered and the user kept: the chain leaves it alone.
        Kinds the chosen source does not serve are filled by the normal
        chain when their slot is empty. The outcome arrives as
        `artworkFetched(appid, status, provider)` and the dialog stays
        responsive.
        """
        if not appid:
            return "no-game"
        selections = [pick for pick in (picks or []) if isinstance(pick, dict)]
        if not selections:
            return "no-art"
        try:
            prefs = cfgmod.load_preferences()
            api_key = prefs.sgdb_api_key.strip()
            default = prefs.artwork_source
        except Exception:
            api_key, default = "", "steam"
        provider = provider if provider in artmod.PROVIDERS else ""
        provider = provider or self._game_provider(appid, default)
        target, names = self._art_target(appid, source)
        if not target:
            return "no-appid"
        owns_target = self._owns_art_target(appid, source)

        threading.Thread(
            target=self._artwork_download_worker,
            args=(
                appid,
                target,
                provider,
                api_key,
                names,
                str(igdb_id or "").strip(),
                str(vndb_id or "").strip(),
                str(game_id or "").strip(),
                owns_target,
                selections,
            ),
            daemon=True,
        ).start()
        return ""

    @staticmethod
    def _store_gallery_picks(target: str, picks, provider: str) -> tuple[dict, set[str]]:
        """Store the chosen candidate URLs: (paths by kind, offered kinds).

        A pick with an empty URL is a kind the chooser offered and the
        user kept: it counts as offered, so the chain leaves it alone,
        and nothing is written. A URL already stored for another kind is
        copied instead of downloaded twice (the banner as background).
        """
        stored: dict = {}
        offered: set[str] = set()
        by_url: dict[str, Path] = {}
        for pick in picks:
            kind = str(pick.get("kind") or "")
            url = str(pick.get("url") or "")
            picked_from = str(pick.get("provider") or provider)
            if kind not in artmod.ART_KINDS:
                continue
            offered.add(kind)
            if not url:
                continue
            if url in by_url:
                path = artmod.store_kind_copy(target, kind, by_url[url], picked_from)
            else:
                path = artmod.store_choice(target, kind, url, picked_from)
                if path is not None:
                    by_url[url] = path
            if path is not None:
                stored[kind] = path
        return stored, offered

    def _fill_gallery_kinds(
        self,
        appid: str,
        target: str,
        provider: str,
        api_key: str,
        names,
        igdb_id: str,
        vndb_id: str,
        fill: list[str],
        owns_target: bool,
    ) -> tuple[dict, str]:
        """Fill the kinds the source lacks: (paths, error token)."""
        result = artmod.fetch_best(
            target,
            provider,
            api_key,
            kinds=tuple(fill),
            force=True,
            names=names,
            igdb_id=igdb_id,
            vndb_id=vndb_id,
        )
        self._store_art_identity(appid, result, owns_target)
        return result.get("art") or {}, result.get("error") or ""

    def _artwork_download_worker(
        self,
        appid: str,
        target: str,
        provider: str,
        api_key: str,
        names,
        igdb_id: str,
        vndb_id: str,
        game_id: str,
        owns_target: bool,
        picks,
    ) -> None:
        """Download one gallery confirmation and report the outcome."""
        status = "network"
        provider_used = provider
        stored: dict = {}
        error = ""
        offered: set[str] = set()
        try:
            # Fetch is explicit: the game's own Clear mark and the target's
            # must both go, or the tiles stay hidden after the download.
            artmod.unmark_cleared(str(appid))
            artmod.unmark_cleared(target)
            stored, offered = self._store_gallery_picks(target, picks, provider)
            if game_id and not target.isdigit():
                # The sidecar id belongs to a name lookup, like the
                # automatic fetch stores it.
                artmod.store_sgdb_id(target, game_id, "")
            self._store_art_identity(appid, {"igdb_id": igdb_id, "vndb_id": vndb_id}, owns_target)
            fill = [
                kind
                for kind in artmod.FETCH_KINDS
                if kind not in offered and artmod.cached_path(target, kind) is None
            ]
            filled: dict = {}
            if fill:
                filled, error = self._fill_gallery_kinds(
                    appid,
                    target,
                    provider,
                    api_key,
                    names,
                    igdb_id,
                    vndb_id,
                    fill,
                    owns_target,
                )
            self._reencode_downloads({**stored, **filled})
            if "icon" not in offered:
                # The chain filled the icon: the weak-icon upgrade still
                # applies. A user-picked icon always wins over it.
                self._upgrade_weak_icon(target, api_key)
            if stored or filled:
                status = "ok"
            elif error:
                status = error
            else:
                status = "no-art"
        except Exception as e:  # pragma: no cover - defensive
            log.warning("downloadArtworkChoices(%s) failed: %s", appid, e)
        self.artworkFetched.emit(appid, status, provider_used)
        try:
            self.backgroundDone.emit()
        except Exception:
            pass

    @Slot(str, str, bool, result=str)
    def cloneGameTo(self, src: str, dest: str, force: bool) -> str:
        """Clone live config plus profiles; '' on success, else a message."""
        import re

        m = re.search(r"\[(.+)\]\s*$", dest or "")
        cand = (m.group(1) if m else (dest or "")).strip()
        if not cand or xdg.safe_stem(cand) != cand:
            return f"Invalid game ID: {dest}"
        cand = steammod.canonical_new_id(cand)
        if cand == src:
            return "Source and Target Are the Same."
        if cfgmod.game_file(cand).is_file() and not force:
            return "OVERWRITE"
        try:
            cfgmod.clone_game(src, cand)
        except (OSError, ValueError) as e:
            return str(e)
        self.refresh()
        msg = f"Cloned {src} to {cand}."
        if steammod.origin(src) != steammod.origin(cand):
            msg += " Review the Runtime for the New Origin."
        return msg

    @Slot(list, result=str)
    def resetGames(self, appids) -> str:
        """Reset live configs to the Global Defaults template (keeps profiles)."""
        ids = [str(a) for a in appids or []]
        if not ids:
            return "Select Games First."
        count = 0
        for appid in ids:
            try:
                cfg = cfgmod.load_defaults()
                cfg.general.appid = appid
                if steammod.is_local_family(appid):
                    self._keep_local_identity(cfg, cfgmod.load(appid))
                cfgmod.save(cfg)
                count += 1
            except Exception as e:
                log.warning("resetGames(%s) failed: %s", appid, e)
        self.refresh()
        return f"Reset {count} Game(s) to the Global Defaults Template."

    @Slot(list, result=str)
    def envToText(self, rows) -> str:
        """KEY=value lines for the bulk editor."""
        return "\n".join(
            f"{str(row['key']).strip()}={row.get('value', '')}"
            for row in rows or []
            if isinstance(row, dict) and str(row.get("key", "")).strip()
        )

    @Slot(str, result="QVariantList")
    def textToEnv(self, text: str) -> list:
        """Parse bulk-edit text into [{key, value}] rows."""
        out = []
        for line in (text or "").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            if key:
                out.append({"key": key, "value": value})
        return out

    @staticmethod
    def _preset_label(name, preset) -> str:
        tags = []
        try:
            if preset.drivers:
                tags.append("/".join(preset.drivers))
            if preset.proton:
                tags.append("/".join(preset.proton))
        except Exception:
            pass
        return f"{name} [{'/'.join(tags)}]" if tags else name

    @Slot(result=list)
    def envPresetLabels(self) -> list:
        """Preset chooser labels, with driver/proton tags."""
        from .. import presets as presetsmod

        try:
            names = sorted(presetsmod.PRESETS)
            return [self._preset_label(n, presetsmod.PRESETS[n]) for n in names]
        except Exception:
            return []

    @Slot(str, result=str)
    def envPresetName(self, label: str) -> str:
        """Preset key for a chooser label, or ''."""
        from .. import presets as presetsmod

        try:
            names = sorted(presetsmod.PRESETS)
            labels = {n: self._preset_label(n, presetsmod.PRESETS[n]) for n in names}
            return next(n for n in names if labels[n] == label)
        except Exception:
            return ""

    def _proton_flavor(self, appid: str) -> tuple[bool, str]:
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
            install = self._wine_env(cfg)[2]
        except Exception:
            install = None
        if install is None:
            return (True, "")
        return (True, protonmod.flavor(install.name))

    @Slot(str, str, result=str)
    def envPresetMismatch(self, name: str, appid: str) -> str:
        """Why a preset may not apply here, or '' when it fits."""
        from .. import presets as presetsmod

        try:
            preset = presetsmod.PRESETS.get(name)
            if preset is None:
                return ""
            if preset.drivers:
                from .. import gpu as gpumod

                try:
                    vendors = gpumod.detect_vendors()
                except Exception:
                    vendors = []
                if vendors and not (set(preset.drivers) & set(vendors)):
                    return "/".join(preset.drivers) + " GPUs"
            if preset.proton and appid:
                known, flavor = self._proton_flavor(appid)
                if known and flavor not in preset.proton:
                    return "/".join(preset.proton) + " Proton"
        except Exception as e:
            log.warning("envPresetMismatch failed: %s", e)
        return ""

    @Slot("QVariantList", str, result="QVariantMap")
    def applyEnvPreset(self, rows, name: str) -> dict:
        """Merge missing preset entries. Returns {rows, added}."""
        from .. import presets as presetsmod

        clean = [
            {"key": str(row["key"]).strip(), "value": str(row.get("value", ""))}
            for row in rows or []
            if isinstance(row, dict) and str(row.get("key", "")).strip()
        ]
        env = {r["key"]: r["value"] for r in clean}
        try:
            added = presetsmod.apply_preset(env, name)
        except Exception as e:
            log.warning("applyEnvPreset failed: %s", e)
            return {"rows": clean, "added": 0}
        return {"rows": [{"key": k, "value": v} for k, v in env.items()], "added": len(added)}

    @Slot(str, result=bool)
    def toolAvailable(self, binary: str) -> bool:
        """Whether a helper binary exists on PATH (disables its toggle)."""
        try:
            return shutil.which(binary or "") is not None
        except Exception:
            return False

    @Slot(str, bool, result=str)
    def exportTarball(self, path: str, include_artwork: bool = False) -> str:
        """Export configs to a tarball; returns the status message ('' skips)."""
        path = (path or "").strip()
        if not path:
            return ""
        try:
            saved = cfgmod.export_configs(path, include_artwork=bool(include_artwork))
        except (OSError, ValueError) as e:
            return f"Export Failed: {e}"
        return f"Exported to {saved}"

    @Slot(str, bool, "QVariantList", result=str)
    def exportSelectedTarball(self, path: str, include_artwork: bool, appids) -> str:
        """Export the selected games (and their profiles/art) to a tarball."""
        path = (path or "").strip()
        if not path:
            return ""
        selected = [str(appid) for appid in appids]
        if not selected:
            return "Choose at Least One Game."
        try:
            saved = cfgmod.export_configs(
                path, include_artwork=bool(include_artwork), appids=selected
            )
        except (OSError, ValueError) as e:
            return f"Export Failed: {e}"
        return f"Exported to {saved}"

    @Slot(str, result=str)
    def importTarball(self, path: str) -> str:
        """Import an export tarball; returns the status message ('' skips)."""
        path = (path or "").strip()
        if not path:
            return ""
        try:
            imported = cfgmod.import_configs(path)
        except (OSError, ValueError) as e:
            return f"Import Failed: {e}"
        self.refresh()
        return f"Imported {len(imported)} Game(s)"

    @Slot()
    def restartApp(self) -> None:
        """Relaunch the GUI after the single-instance server releases the name."""
        import sys

        from PySide6.QtCore import QCoreApplication, QProcess

        args = [sys.executable, "-m", "tkarcade", "--gui"]
        command = f"sleep 1; exec {shlex.join(args)}"
        log.info("restarting the GUI")
        try:
            result = QProcess.startDetached("/bin/sh", ["-c", command])
            started = result[0] if isinstance(result, tuple) else bool(result)
        except Exception as e:
            log.warning("restart failed: %s", e)
            started = False
        if not started:
            log.warning("restart failed: could not start the new process")
            return
        QCoreApplication.quit()

    @Slot(result=list)
    def stlCandidates(self) -> list:
        """Configured games that also have an STL config: [[appid, name]]."""
        try:
            names = {a: n for a, n in steammod.list_games()}
        except Exception:
            names = {}
        try:
            configured = set(cfgmod.list_appids())
        except Exception:
            configured = set()
        try:
            from .. import stl_import as stimod

            stl = set(stimod.list_stl_appids())
        except Exception:
            return []
        games = [[a, names.get(a, a)] for a in sorted(configured & stl)]
        return sorted(games, key=lambda g: g[1].lower())

    @Slot(list, result=str)
    def importStl(self, appids) -> str:
        """Import STL snapshots as profiles; returns the usage notice."""
        from .. import stl_import as stimod

        imported, skipped, reports = [], [], {}
        for appid in appids or []:
            numeric = steammod.steam_appid(str(appid))
            raw = (
                stimod.parse_stl_conf(
                    stimod.stl_config_dir() / "gamecfgs" / "id" / f"{numeric}.conf"
                )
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
        self.refresh()
        lines = []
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

    @Slot(result=str)
    def importPredecessor(self) -> str:
        """Copy TKSteamLaunch configs (missing files only); status message."""
        try:
            imported, skipped = cfgmod.import_tksteamlaunch()
        except (OSError, ValueError) as e:
            return f"Import Failed: {e}"
        lines = [f"Imported {len(imported)} File(s)."]
        if skipped:
            lines.append(f"Skipped {len(skipped)} Existing File(s).")
        self.refresh()
        return "\n".join(lines)

    @Slot(str, result="QVariantMap")
    def libraryCandidates(self, source: str) -> dict:
        """Rows and hint for one foreign library (synchronous, tests)."""
        return self._library_candidates_data(source)

    def _library_candidates_data(self, source: str) -> dict:
        from .. import library_import as libmod

        try:
            found, hint = libmod.candidates(source)
        except Exception as e:  # never break the dialog on a reader bug
            log.warning("libraryCandidates(%s) failed: %s", source, e)
            return {"rows": [], "hint": f"Could not read the library: {e}"}
        rows = [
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

    @Slot(str)
    def startLibraryCandidates(self, source: str) -> None:
        """Read one foreign library on a worker; result via the signal."""
        source = str(source or "")
        if source in self._library_busy:
            return
        self._library_busy.add(source)
        threading.Thread(
            target=self._library_candidates_worker, args=(source,), daemon=True
        ).start()

    def _library_candidates_worker(self, source: str) -> None:
        try:
            data = self._library_candidates_data(source)
        except Exception as e:  # a worker bug must not leave the dialog spinning
            log.warning("libraryCandidates(%s) worker failed: %s", source, e)
            data = {"rows": [], "hint": f"Could not read the library: {e}"}
        finally:
            self._library_busy.discard(source)
        self.libraryCandidatesReady.emit(source, data)

    @Slot(str, list, result=str)
    def importLibrary(self, source, keys) -> str:
        """Import the selected rows (synchronous, tests)."""
        return self.importLibraryProfile(source, keys, "", [])

    @Slot(str, list, str, list, result=str)
    def importLibraryProfile(self, source, keys, profile, groups) -> str:
        """Import with a global profile applied to the new games."""
        report, _created = self._library_import_report(
            source, list(keys or []), str(profile or ""), list(groups or [])
        )
        self.refresh()
        return report

    @Slot(str, list)
    def startLibraryImport(self, source, keys) -> None:
        """Import on a worker; the caller refreshes on the finished signal."""
        self.startLibraryImportProfile(source, keys, "", [])

    @Slot(str, list, str, list)
    def startLibraryImportProfile(self, source, keys, profile, groups) -> None:
        """Import with a profile on a worker; finished via the signal."""
        source = str(source or "")
        if source in self._library_busy:
            return
        self._library_busy.add(source)
        threading.Thread(
            target=self._library_import_worker,
            args=(source, list(keys or []), str(profile or ""), list(groups or [])),
            daemon=True,
        ).start()

    def _library_import_worker(
        self, source: str, keys: list[str], profile: str = "", groups=()
    ) -> None:
        try:
            report, created = self._library_import_report(source, keys, profile, groups)
        finally:
            self._library_busy.discard(source)
        self.libraryImportFinished.emit(report, created)

    @staticmethod
    def _import_profile(profile: str):
        """(config, name) for the import profile; Default means no overlay."""
        name = str(profile or "").strip()
        if not name or name.casefold() == "default":
            return None, ""
        try:
            return cfgmod.load_global_profile(name), name
        except Exception as e:
            log.warning("importProfile(%s) failed: %s", name, e)
            return None, ""

    def _library_import_report(
        self, source: str, keys: list[str], profile: str = "", groups=()
    ) -> tuple[str, list[str]]:
        from .. import library_import as libmod

        profile_cfg, profile_name = self._import_profile(profile)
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
        lines = []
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

    @Slot(str, str)
    def refreshDisplayModes(self, provider: str, output: str) -> None:
        """Backend mode query off the GUI thread; rows via displayModesFinished."""
        threading.Thread(target=self._dmodes_worker, args=(provider, output), daemon=True).start()

    def _dmodes_worker(self, provider: str, output: str) -> None:
        from ..backends import display as dispmod

        rows = []
        try:
            for num, text, is_current in dispmod.offered_modes(provider, output):
                label = text if num is None else f"{num}: {text}{'' if not is_current else ' ★'}"
                rows.append([label, text, bool(is_current)])
        except Exception as e:  # backends must never break the dialog
            log.warning("display modes query failed: %s", e)
        self.displayModesFinished.emit(rows)

    @Slot(str, str, result=bool)
    def displayModesMatch(self, a: str, b: str) -> bool:
        """Same WxH (and rate within 1Hz): the dip-workaround condition."""
        from ..backends import display as dispmod

        try:
            want = dispmod.parse_mode((a or "").strip())
            cur = dispmod.parse_mode((b or "").strip())
        except Exception:
            return False
        return (
            want is not None
            and cur is not None
            and want[0] == cur[0]
            and want[1] == cur[1]
            and (want[2] is None or cur[2] is None or abs(want[2] - cur[2]) < 1.0)
        )

    @Slot(result=list)
    def gamescopePresets(self) -> list:
        """Starter Gamescope option sets, by name."""
        from ..backends import overlay as ovmod

        try:
            return sorted(ovmod.GAMESCOPE_PRESETS)
        except Exception:
            return []

    @Slot(str, result=str)
    def gamescopePreset(self, name: str) -> str:
        """Args for a starter preset, or ''."""
        from ..backends import overlay as ovmod

        try:
            return ovmod.GAMESCOPE_PRESETS.get(str(name or ""), "")
        except Exception:
            return ""

    @Slot(result=list)
    def mangohudConfigs(self) -> list:
        """Saved MangoHud config filenames (default covered by entry '')."""
        from ..backends import overlay as ovmod

        try:
            return [n for n in ovmod.list_mangohud_configs() if n != ovmod.DEFAULT_MANGOHUD_CONF]
        except Exception:
            return []

    @Slot(str, str, result=str)
    def createMangohudConfig(self, name: str, template: str) -> str:
        """Create a MangoHud config; returns its path, or '' + logs."""
        from ..backends import overlay as ovmod

        try:
            path, _source, error = ovmod.create_mangohud_config(name, template)
        except Exception as e:
            log.warning("createMangohudConfig failed: %s", e)
            return ""
        if error or path is None:
            log.warning("createMangohudConfig refused: %s", error)
            return ""
        return os.fspath(path)

    @Slot(str, result=str)
    def gameLogFile(self, appid: str) -> str:
        """Per-game log file path (may not exist yet)."""
        try:
            return os.fspath(xdg.game_log_file(appid))
        except Exception:
            return ""

    @Slot(str, result=str)
    def protonLogDir(self, appid: str) -> str:
        """Per-game Proton log dir path (may not exist yet)."""
        try:
            return os.fspath(launchermod.proton_log_dir(appid))
        except Exception:
            return ""

    @staticmethod
    def _tail_file(path: Path, max_lines: int = 500, max_bytes: int = 256 * 1024) -> str:
        """Last lines of a log without reading a huge file into memory."""
        try:
            with path.open("rb") as f:
                f.seek(0, 2)
                size = f.tell()
                start = max(0, size - max_bytes)
                f.seek(start)
                data = f.read()
        except OSError:
            return ""
        text = data.decode("utf-8", errors="replace")
        if start:
            # Drop the partial first line after the seek.
            text = text.split("\n", 1)[-1] if "\n" in text else ""
        return "\n".join(text.splitlines()[-max_lines:])

    @Slot(str, str, result=str)
    def logPath(self, appid: str, kind: str) -> str:
        """Path of the current log for a source: game, proton or launcher."""
        try:
            if kind == "game":
                return os.fspath(xdg.game_log_file(appid))
            if kind == "launcher":
                return os.fspath(xdg.log_file())
            if kind == "proton":
                folder = launchermod.proton_log_dir(appid)
                files = [p for p in folder.iterdir() if p.is_file()] if folder.is_dir() else []
                if not files:
                    return ""
                return os.fspath(max(files, key=lambda p: p.stat().st_mtime))
        except OSError:
            pass
        return ""

    @Slot(str, str, result=str)
    def logTail(self, appid: str, kind: str) -> str:
        """Last 500 lines of a log source; empty when it does not exist."""
        path = self.logPath(appid, kind)
        return self._tail_file(Path(path)) if path else ""

    @Slot(str, result=str)
    def diagnostics(self, appid: str) -> str:
        """Plain-text support bundle: versions, paths, GPU and validation."""
        import platform

        from .. import __version__ as appversion
        from .. import gpu as gpumod

        lines = [
            f"TKArcade {appversion}",
            f"Python {platform.python_version()}",
            f"System {platform.platform()}",
        ]
        try:
            release = dict(
                line.split("=", 1)
                for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines()
                if "=" in line
            )
            if release.get("PRETTY_NAME"):
                lines.append(f"Distro {release['PRETTY_NAME'].strip(chr(34))}")
        except OSError:
            pass
        session = os.environ.get("XDG_SESSION_TYPE", "")
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
        if session or desktop:
            lines.append(f"Session {session or '?'} / {desktop or '?'}")
        vendors = sorted(gpumod.detect_vendors())
        lines.append(f"GPU {' '.join(vendors) if vendors else 'unknown'}")
        lines.extend(
            [
                f"Config {xdg.app_config_dir()}",
                f"State {xdg.app_state_dir()}",
                f"Cache {xdg.app_cache_dir()}",
                f"Launcher log {xdg.log_file()}",
            ]
        )
        if appid:
            try:
                cfg = cfgmod.load(appid)
                lines.append(f"Game {appid} — {cfg.general.name or appid}")
                lines.append(f"Game log {xdg.game_log_file(appid)}")
                issues = self.validateGame(appid)
                lines.append("Validation " + ("; ".join(issues) if issues else "clean"))
            except Exception as e:
                lines.append(f"Game {appid} — config unreadable: {e}")
        return "\n".join(lines)

    @Slot(result=str)
    def desktopDir(self) -> str:
        """The existing XDG desktop directory, or "" (GUI disables the box)."""
        folder = xdg.user_desktop_dir()
        return os.fspath(folder) if folder is not None else ""

    @Slot(str, bool, bool, result=str)
    def createShortcut(self, appid: str, in_menu: bool, on_desktop: bool) -> str:
        """Write the chosen .desktop entries for a local game."""
        appid = str(appid or "").strip()
        if not appid or steammod.is_steam_id(appid):
            return "Desktop Shortcuts Are for Local Games."
        targets, error = self._shortcut_targets(appid, in_menu, on_desktop)
        if error:
            return error
        try:
            cfg = cfgmod.load(appid)
        except Exception as e:
            return f"Could Not Read the Game: {e}"
        text = self._shortcut_text(cfg, appid)
        try:
            for target in targets:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            if on_desktop:
                targets[-1].chmod(0o755)
        except OSError as e:
            return f"Could Not Create Shortcut: {e}"
        return "Shortcut Created: " + " and ".join(os.fspath(t) for t in targets)

    @Slot("QVariantList", result="QVariantList")
    def localGameIds(self, appids) -> list:
        """Selected IDs that are local games (shortcut targets)."""
        return [
            str(appid)
            for appid in appids
            if str(appid or "").strip() and not steammod.is_steam_id(str(appid))
        ]

    @Slot("QVariantList", bool, bool, result=str)
    def createShortcuts(self, appids, in_menu: bool, on_desktop: bool) -> str:
        """Write the checked targets for every selected local game."""
        ids = self.localGameIds(appids)
        if not ids:
            return "No Local Games Selected."
        created = 0
        errors = []
        for appid in ids:
            message = self.createShortcut(appid, in_menu, on_desktop)
            if message.startswith("Shortcut Created:"):
                created += 1
            else:
                errors.append(message)
        if errors:
            return f"Created {created} Shortcut(s); {len(errors)} Failed: {errors[0]}"
        return f"Created {created} Shortcut(s)."

    @Slot("QVariantList", bool, bool, result=str)
    def removeShortcuts(self, appids, in_menu: bool, on_desktop: bool) -> str:
        """Delete the checked existing targets for every selected local game."""
        ids = self.localGameIds(appids)
        if not ids:
            return "No Local Games Selected."
        removed = missing = 0
        errors = []
        for appid in ids:
            gone, absent, error = self._remove_shortcut_targets(appid, in_menu, on_desktop)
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

    @Slot(str, result="QVariantMap")
    def shortcutState(self, appid: str) -> dict:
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

    @Slot("QVariantList", result="QVariantMap")
    def shortcutStateMany(self, appids) -> dict:
        """Existing shortcut counts across the selected local games."""
        ids = self.localGameIds(appids)
        menu = desktop = 0
        for appid in ids:
            state = self.shortcutState(appid)
            menu += 1 if state["menu"] else 0
            desktop += 1 if state["desktop"] else 0
        return {"local": len(ids), "menu": menu, "desktop": desktop}

    @Slot(str, bool, bool, result=str)
    def removeShortcut(self, appid: str, in_menu: bool, on_desktop: bool) -> str:
        """Delete the chosen existing shortcut entries."""
        removed, missing, error = self._remove_shortcut_targets(appid, in_menu, on_desktop)
        if error:
            return error
        if removed and missing:
            return f"Removed {removed} Shortcut Target(s); {missing} Not Found."
        if removed:
            return "Shortcut Removed."
        return "No Shortcut to Remove."

    def _remove_shortcut_targets(
        self, appid: str, in_menu: bool, on_desktop: bool
    ) -> tuple[int, int, str]:
        appid = str(appid or "").strip()
        if not appid or steammod.is_steam_id(appid):
            return 0, 0, "Desktop Shortcuts Are for Local Games."
        targets, error = self._shortcut_targets(appid, in_menu, on_desktop)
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

    def _migrate_shortcuts(self, old: str, new: str, state: dict) -> None:
        """Move existing menu/desktop entries to a renamed game ID."""
        if state.get("menu"):
            message = self.createShortcut(new, True, False)
            if message.startswith("Shortcut Created"):
                self.removeShortcut(old, True, False)
            else:
                log.warning("shortcut rename (%s): %s", old, message)
        if state.get("desktop"):
            message = self.createShortcut(new, False, True)
            if message.startswith("Shortcut Created"):
                self.removeShortcut(old, False, True)
            else:
                log.warning("shortcut rename (%s): %s", old, message)

    def _refresh_shortcut_names(self, appid: str) -> None:
        """Rewrite existing shortcuts after a name edit kept the ID."""
        state = self.shortcutState(appid)
        if state["menu"]:
            self.createShortcut(appid, True, False)
        if state["desktop"]:
            self.createShortcut(appid, False, True)

    def _remove_all_shortcuts(self, appid: str) -> None:
        """Best-effort cleanup when a game leaves the library."""
        try:
            self.removeShortcut(appid, True, False)
            if xdg.user_desktop_dir() is not None:
                self.removeShortcut(appid, False, True)
        except Exception as e:
            log.warning("shortcut cleanup (%s) failed: %s", appid, e)

    @staticmethod
    def _shortcut_targets(appid: str, in_menu: bool, on_desktop: bool) -> tuple[list[Path], str]:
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

    @staticmethod
    def _shortcut_text(cfg, appid: str) -> str:
        import sys

        name = (cfg.general.name or appid).replace("\n", " ").strip()
        icon = artmod.resolve_icon(appid)
        if icon is None:
            icon = Path(__file__).resolve().parent.parent / "icons" / "tkarcade.svg"
        exec_line = shlex.join([sys.executable, "-m", "tkarcade", "--game-id", appid])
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

    @Slot(str, str, str)
    def checkCoverage(self, appid: str, name_override: str, game_name: str = "") -> None:
        """Ludusavi coverage check off the GUI thread (coverageFinished).

        game_name is the dialog's (possibly unsaved) name: a local game
        resolves its saves by it, so the check must not wait for a Save.
        """
        threading.Thread(
            target=self._coverage_worker,
            args=(appid, name_override, game_name),
            daemon=True,
        ).start()

    def _coverage_worker(self, appid: str, name_override: str, game_name: str = "") -> None:
        from ..backends import ludusavi as lumod

        try:
            # Without a dialog name, a local game falls back to the saved one.
            if not game_name and not steammod.is_steam_id(appid):
                game_name = cfgmod.load(appid).general.name
            status, detail = lumod.check_coverage(
                appid, lumod.effective_name(appid, name_override, game_name)
            )
        except Exception as e:  # backends must never break the dialog
            status, detail = "unavailable", str(e)
        self.coverageFinished.emit(status, detail)

    @Slot(list, result=str)
    def iconName(self, candidates) -> str:
        """First candidate the icon theme ships (theme-relative icons)."""
        from PySide6.QtGui import QIcon

        try:
            for name in candidates or []:
                if name and QIcon.hasThemeIcon(str(name)):
                    return str(name)
        except Exception:
            pass
        try:
            return str((candidates or [""])[0])
        except Exception:
            return ""

    def _draft_cfg(self, appid: str, values) -> object:
        """Config for the dialog's unsaved state (raises on a load failure)."""
        if appid and cfgmod.game_file(appid).is_file():
            cfg = cfgmod.load(appid)
        else:
            cfg = cfgmod.load_defaults()
            cfg.general.appid = appid
        data = dict(values or {})
        self._apply_map(cfg, data)
        if not steammod.is_steam_id(appid):
            cfg.general.name = str(data.get("name", "")).strip()
        return cfg

    @Slot(str, "QVariantMap", result="QVariantMap")
    def previewCommand(self, appid: str, values) -> dict:
        """Launch command preview for dialog (unsaved) state."""
        try:
            cfg = self._draft_cfg(appid, values)
            cmd, _env, warnings = launchermod.build_final_command(cfg, ["%command%"])
        except launchermod.RuntimeNotSetError:
            return {"command": "(Choose a Runtime to Preview)", "wrappers": "", "warnings": []}
        except Exception as e:  # never break the dialog on preview
            return {"command": f"(Preview Unavailable: {e})", "wrappers": "", "warnings": []}
        try:
            wrappers = launchermod.active_wrappers(cfg)
        except Exception:
            wrappers = []
        return {
            "command": shlex.join(cmd) if cmd else "(Empty Command)",
            "wrappers": " · ".join(wrappers),
            "warnings": warnings,
        }

    @Slot(str, "QVariantMap", result=str)
    def diffDefaults(self, appid: str, values) -> str:
        """Unified diff of dialog state vs Global Defaults ('' when same)."""
        try:
            return cfgmod.diff_vs_defaults(self._draft_cfg(appid, values))
        except Exception as e:
            return f"(Diff Unavailable: {e})"

    def _dep_draft(self, appid: str, values) -> object | None:
        """Config for the dialog (unsaved) state, or None on any failure."""
        try:
            return self._draft_cfg(appid, values)
        except Exception as e:
            log.warning("dependencyStatus failed: %s", e)
            return None

    @staticmethod
    def _dep_prefix_entry(cfg) -> dict:
        """Custom prefix line: no prefix, or the wrapper's own path check."""
        prefix = str(cfg.general.custom_prefix or "").strip()
        if not prefix:
            return {"key": "custom_prefix", "kind": "ok", "msg": "prefix-none"}
        parts = _split_args(prefix)
        if not parts:
            return {}
        return {"key": "custom_prefix", **_dep_binary(parts[0], True, "fail")}

    @staticmethod
    def _dep_path_entries(cfg) -> list[dict]:
        """custom-exe/pre-hook/post-hook lines; empty fields stay hidden."""
        rows: list[dict] = []
        for key, command in (
            ("custom_exe", cfg.general.custom_executable),
            ("pre_hook", cfg.pre_post.pre_command),
            ("post_hook", cfg.pre_post.post_command),
        ):
            parts = _split_args(str(command or "").strip())
            if not parts:
                continue
            first = parts[0]
            name = key.replace("_", "-")
            if key in ("pre_hook", "post_hook") and cfg.pre_post.run_in_shell:
                # The shell resolves builtins, variables and chains.
                rows.append({"key": key, "kind": "ok", "msg": "hook-ok", "args": [name, command]})
                continue
            expanded = os.path.expanduser(first)
            if os.path.exists(expanded) or shutil.which(first):
                rows.append({"key": key, "kind": "ok", "msg": "hook-ok", "args": [name, first]})
                continue
            entry = {"key": key, "kind": "warn", "msg": "hook-missing", "args": [name, first]}
            parent = os.path.dirname(expanded)
            if parent and os.path.isdir(parent):
                entry["link"] = parent
            rows.append(entry)
        return rows

    @staticmethod
    def _dep_tool_entries(cfg) -> list[dict]:
        """Tool lines in the widgets order, missing binaries included."""
        rows: list[dict] = []
        feral = bool(cfg.gamemode.feral_gamemode)
        cachy = bool(cfg.gamemode.cachyos_game_performance)
        if not cachy:  # the wheels are mutually exclusive: hide the sidelined one
            rows.append({"key": "gamemoderun", **_dep_binary("gamemoderun", feral)})
        if not feral:
            rows.append({"key": "game-performance", **_dep_binary("game-performance", cachy)})
        rows.append({"key": "gamescope", **_dep_binary("gamescope", bool(cfg.gamescope.enable))})
        rows.append({"key": "mangohud", **_dep_binary("mangohud", bool(cfg.mangohud.enable))})
        rows.append({"key": "rt-upscale", **_dep_binary("upscale", bool(cfg.rtupscale.enable))})
        rows.append({"key": "ludusavi", **GameListModel._ludusavi_status(cfg)})
        return rows

    @staticmethod
    def _ludusavi_status(cfg) -> dict:
        """Flatpak Ludusavi cannot see Wine/Proton prefixes: always warn."""
        exe = shutil.which("ludusavi")
        if exe and "flatpak" in exe:
            return {"kind": "note", "msg": "ludusavi-flatpak", "args": [exe]}
        return _dep_binary("ludusavi", bool(cfg.ludusavi.enable))

    def _dep_steam_entry(self, appid: str, check_steam: bool) -> dict | None:
        """Steam launch-options line (Steam ids only)."""
        if not steammod.is_steam_id(appid):
            return None
        status, options = self._steam_launch_options(appid, check_steam)
        if status == "ok":
            return self._steam_options_entry(options)
        if status == "missing":
            return {"key": "steam-options", "kind": "warn", "msg": "steam-missing"}
        return {"key": "steam-options", "kind": "ok", "msg": "steam-unknown"}

    @staticmethod
    def _steam_options_entry(options: str) -> dict:
        """Launch-options row, warning when Steam would run another build.

        Steam expands `tkarcade %command%` through PATH, so a system
        package built from another branch silently launches older code:
        name the binary and its version when it differs from this GUI.
        """
        from .. import __version__ as gui_version

        path, version = _path_tkarcade_version()
        if not path:
            return {"key": "steam-options", "kind": "warn", "msg": "steam-no-binary"}
        if version and version != gui_version:
            return {
                "key": "steam-options",
                "kind": "warn",
                "msg": "steam-stale",
                "args": [path, version, gui_version],
            }
        return {"key": "steam-options", "kind": "ok", "msg": "steam-ok", "args": [options]}

    @Slot(str, "QVariantMap", bool, result="QVariantList")
    def dependencyStatus(self, appid: str, values, check_steam: bool = False) -> list[dict]:
        """Widgets Dependency Status lines for the dialog (unsaved) state.

        Only the visible lines come back, in the widgets order: the
        caller packs them into two columns (the widgets reflows the same
        way). Every line is {key, kind, msg, args?}: the QML table
        (`GameSettings.statusText`) owns the wording and its translation,
        so lupdate never has to parse this module. `check_steam` gates
        the launch-options probe, which reads each Steam profile's
        localconfig.vdf: the dialog asks for it on open and on tool
        toggles, never on every keystroke.
        """
        cfg = self._dep_draft(appid, values)
        if cfg is None:
            return []
        rows: list[dict] = []
        prefix = self._dep_prefix_entry(cfg)
        if prefix:
            rows.append(prefix)
        rows.extend(self._dep_path_entries(cfg))
        rows.extend(self._dep_tool_entries(cfg))
        steam = self._dep_steam_entry(appid, check_steam)
        if steam is not None:
            rows.append(steam)
        return rows

    def _steam_launch_options(self, appid: str, check_steam: bool) -> tuple[str, str]:
        """(status, options) for the Steam launch options, cached per game.

        The probe reads and parses every profile's localconfig.vdf, so a
        forced check runs off the GUI thread and reports back through
        ``steamStatusReady``; the dialog re-renders with the cache. Tests
        (and headless runs) keep the synchronous path.
        """
        cached = self._steam_status.get(appid)
        if check_steam:
            if not os.environ.get("TKARCADE_NO_BG_FETCH"):
                self._request_steam_status(appid)
                return cached if cached is not None else ("unknown", "")
            return self._probe_steam_status(appid)
        if cached is not None:
            return cached
        if os.environ.get("TKARCADE_NO_BG_FETCH"):
            return self._probe_steam_status(appid)
        self._request_steam_status(appid)
        return "unknown", ""

    def _request_steam_status(self, appid: str) -> None:
        if appid in self._steam_status_busy:
            return
        self._steam_status_busy.add(appid)
        threading.Thread(target=self._steam_status_worker, args=(appid,), daemon=True).start()

    def _probe_steam_status(self, appid: str) -> tuple[str, str]:
        try:
            status, options = steammod.launch_options_status(appid)
        except Exception as e:
            log.warning("launch_options_status(%s) failed: %s", appid, e)
            status, options = "unknown", ""
        self._steam_status[appid] = (status, options)
        return status, options

    def _steam_status_worker(self, appid: str) -> None:
        self._probe_steam_status(appid)
        self._steam_status_busy.discard(appid)
        try:
            self.steamStatusReady.emit(appid)
        except Exception:
            pass

    @Slot(str, result="QVariantMap")
    @Slot(str, str, result="QVariantMap")
    def protonDBInfo(self, appid: str, target: str = "") -> dict:
        """Cached ProtonDB tier for the settings dialog ({} without a link).

        ``target`` is the unsaved Steam AppID field, so the badge follows
        the dialog before Save.
        """
        numeric = self._steam_target(appid, None, target)
        if not numeric:
            return {}
        try:
            data, _fresh = pdbmod.cached(appid, numeric)
        except Exception:
            data = None
        tier = str((data or {}).get("tier", "") or "").lower()
        bg, fg = pdbmod.TIER_STYLE.get(tier, ("", ""))
        return {"tier": tier.title(), "bg": bg, "fg": fg}

    @Slot(str, result=bool)
    @Slot(str, str, result=bool)
    def openProtonDB(self, appid: str, target: str = "") -> bool:
        """Open the ProtonDB page for a game with a Steam AppID."""
        try:
            numeric = self._steam_target(appid, None, target)
            if not numeric:
                return False
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            return bool(QDesktopServices.openUrl(QUrl(pdbmod.GAME_URL.format(appid=numeric))))
        except Exception as e:  # never crash the list on a browser failure
            log.warning("openProtonDB(%s) failed: %s", appid, e)
            return False

    @Slot(str, result=bool)
    def openLink(self, url: str) -> bool:
        """Open a game link in the default browser (http/https only)."""
        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            target = QUrl(str(url or "").strip())
            if target.scheme() not in ("http", "https"):
                return False
            return bool(QDesktopServices.openUrl(target))
        except Exception as e:  # never crash the dialog on a browser failure
            log.warning("openLink failed: %s", e)
            return False

    @Slot(str, result=str)
    def copyText(self, text: str) -> str:
        """Copy text to the clipboard; returns the status message."""
        from PySide6.QtGui import QGuiApplication

        try:
            clipboard = QGuiApplication.clipboard()
        except Exception:
            clipboard = None
        if clipboard is None:  # e.g. offscreen/minimal platform
            return "Clipboard Unavailable on This Platform."
        clipboard.setText(text)
        return f"Copied to Clipboard: {text}"

    @Slot(str, result=str)
    def installDir(self, appid: str) -> str:
        """Install folder: the Steam library dir or the local launch cwd."""
        if steammod.is_steam_id(appid):
            try:
                target = steammod.install_dir(appid)
            except Exception:
                target = None
            return str(target) if target is not None else ""
        try:
            return launchermod.local_run_cwd(appid, cfgmod.load(appid)) or ""
        except Exception:
            return ""

    @Slot(str, result=str)
    def prefixDir(self, appid: str) -> str:
        """Effective prefix: Steam's compatdata (or custom), or the local WINEPREFIX."""
        try:
            cfg = cfgmod.load(appid)
            target = cfgmod.prefix_target(appid, cfg)
        except Exception:
            return ""
        return os.fspath(target.container) if target is not None else ""

    @Slot(str, result="QVariantMap")
    def contextActions(self, appid: str) -> dict:
        """Menu actions that fit this game's origin and runtime."""
        is_steam = steammod.is_steam_id(appid)
        try:
            runtime = cfgmod.normalize_runtime(cfgmod.load(appid).runtime.type)
        except Exception:
            runtime = ""
        prefix = ""
        try:
            candidate = os.path.expanduser(self.prefixDir(appid))
        except Exception:
            candidate = ""
        if candidate and os.path.isdir(candidate):
            prefix = candidate
        if is_steam:
            prefix_applicable = runtime == "proton" or bool(prefix)
        else:
            prefix_applicable = runtime in ("wine", "umu")
        return {
            "is_steam": is_steam,
            "steam_appid": steammod.steam_appid(appid) if is_steam else "",
            "protondb_appid": self._steam_target(appid),
            "install": self.installDir(appid),
            "prefix": prefix,
            "prefix_applicable": prefix_applicable,
            "shader": self.shaderDir(appid) if is_steam else "",
            "shader_size": self.shaderSize(appid) if is_steam else "",
        }

    @Slot(str, result="QVariantMap")
    def runtimeOptions(self, appid: str) -> dict:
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

    @Slot(result=list)
    def protonVersionRows(self) -> list:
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

    @Slot(str, result=str)
    def setProtonDefault(self, name: str) -> str:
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

    @Slot(result=str)
    def openProtonManager(self) -> str:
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

    @staticmethod
    def _wine_version(path: str) -> str:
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

    @Slot(result=list)
    def wineVersionRows(self) -> list:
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
                "version": self._wine_version(path),
                "ok": bool(path),
                "default": not str(prefs.wine_default or "").strip(),
            }
        ]
        default = str(prefs.wine_default or "").strip().casefold()
        rows += [
            {
                "name": entry.name,
                "path": entry.path,
                "version": self._wine_version(entry.path) if entry.ok else "",
                "ok": entry.ok,
                "default": entry.name.casefold() == default,
            }
            for entry in runtimes.wine_versions(prefs.wine_versions)
        ]
        return rows

    @Slot(str, result=str)
    def addWineVersion(self, path: str) -> str:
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

    @Slot(str, result=str)
    def removeWineVersion(self, name: str) -> str:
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

    @Slot(str, str, result=str)
    def renameWineVersion(self, name: str, new_name: str) -> str:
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
        if any(
            n.casefold() == clean.casefold() and n.casefold() != old.casefold() for n, _ in pairs
        ):
            return f"{clean} Is Already in the List."
        prefs.wine_versions = cfgmod.format_wine_versions(
            [(clean, path) if n.casefold() == old.casefold() else (n, path) for n, path in pairs]
        )
        if str(prefs.wine_default or "").strip().casefold() == old.casefold():
            prefs.wine_default = clean
        cfgmod.save_preferences(prefs)
        self._rename_wine_in_games(old, clean)
        return ""

    @staticmethod
    def _rename_wine_in_games(old: str, new: str) -> None:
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

    @Slot(str, result=str)
    def setWineDefault(self, name: str) -> str:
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

    @staticmethod
    def _prefix_users(prefs: cfgmod.Preferences) -> dict[str, list[str]]:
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

    def _prefix_users_cached(self, prefs: cfgmod.Preferences) -> dict[str, list[str]]:
        """`_prefix_users` for the per-keystroke prefix hint, cached."""
        key = os.fspath(prefs.prefix_base)
        if self._prefix_users_cache is not None and self._prefix_users_cache[0] == key:
            return self._prefix_users_cache[1]
        usage = self._prefix_users(prefs)
        self._prefix_users_cache = (key, usage)
        return usage

    @Slot(str, str, str, str, bool, result="QVariantMap")
    def prefixNameState(
        self, appid: str, name: str, path: str = "", game_name: str = "", exact: bool = False
    ) -> dict:
        """Resolved prefix for the name and dir fields, plus sharing info.

        A Steam game's field is its compatdata dir itself (empty = Steam's
        default). A local prefix is always ``<base>/<stem>``: the stem is
        the explicit name, else the game name normalised, else the AppID.
        An imported exact prefix is taken as the WINEPREFIX itself.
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
        usage = self._prefix_users_cached(prefs)
        others = []
        if target is not None:
            others = [a for a in usage.get(os.fspath(target), []) if a != appid]
        names = self._all_names()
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

    @Slot(str, str, result="QVariantList")
    def prefixChoices(self, appid: str, base: str = "") -> list:
        """Existing Wine prefixes under the base, with the games using each.

        `base` is the game's own `[runtime] prefix` when set; the
        Preferences base is the fallback.
        """
        prefs = cfgmod.load_preferences()
        root = base.strip() or prefs.prefix_base
        usage = self._prefix_users(prefs)
        names = self._all_names()
        out = []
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

    @Slot(str, result="QVariantMap")
    def graphicsState(self, appid: str) -> dict:
        """Installed layers (marker) and the installed versions per layer."""
        self._kick_archive_sync()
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
                chosen
                if chosen in versions[kind]
                else (versions[kind][0] if versions[kind] else "")
            )
        return {
            "prefix": os.fspath(prefix) if prefix is not None else "",
            "installed": graphicsmod.installed(prefix) if prefix is not None else {},
            "available": available,
            "defaults": defaults,
            "versions": versions,
        }

    @Slot(str, result=str)
    def removeGraphics(self, appid: str) -> str:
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
        self.refresh()
        return warnings[0] if warnings else ""

    @Slot(result="QVariantMap")
    def runtimeArchiveDirs(self) -> dict:
        """Where downloads land and where dropped archives are picked up."""
        return {
            "managed": os.fspath(xdg.runtimes_dir()),
            "cache": os.fspath(xdg.archives_cache_dir()),
        }

    @Slot(str, result="QVariantList")
    def runtimeVersions(self, kind: str) -> list:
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

    @Slot(str, result=str)
    def graphicsSource(self, kind: str) -> str:
        """Stored source id for a layer (preset id or custom:owner/repo)."""
        try:
            prefs = cfgmod.load_preferences()
        except Exception:
            return "official"
        return str(prefs.dxvk_source if kind == "dxvk" else prefs.vkd3d_source)

    @Slot(str, str, str, result=str)
    def setGraphicsSource(self, kind: str, source: str, repo: str = "") -> str:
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

    @Slot(str, str, result=str)
    def setGraphicsDefault(self, kind: str, name: str) -> str:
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

    @Slot(str, result=list)
    def graphicsFolders(self, kind: str) -> list:
        """Extra version roots registered for a layer."""
        return cfgmod.external_dirs(kind)

    @Slot(str, str, result=str)
    def addGraphicsFolder(self, kind: str, path: str) -> str:
        """Register a directory holding versions TKArcade did not install."""
        return cfgmod.add_external_dir(kind, path)

    @Slot(str, str, result=str)
    def removeGraphicsFolder(self, kind: str, path: str) -> str:
        """Forget a registered root; the files stay where they are."""
        return cfgmod.remove_external_dir(kind, path)

    def _runtime_repo(self, kind: str) -> str:
        """GitHub owner/repo behind the layer's source picker ("" = official)."""
        try:
            prefs = cfgmod.load_preferences()
        except Exception:
            return ""
        source = prefs.dxvk_source if kind == "dxvk" else prefs.vkd3d_source
        return runtimes.graphics_repo(source)

    @Slot(str)
    def fetchRuntimeReleases(self, kind: str) -> None:
        """List installable releases for a layer off the GUI thread."""
        if kind not in runtimes.GRAPHICS_DLLS:
            self.runtimeReleases.emit(str(kind), [], "Unknown Runtime Layer.")
            return
        repo = self._runtime_repo(kind)
        threading.Thread(target=self._releases_worker, args=(kind, repo), daemon=True).start()

    def _releases_worker(self, kind: str, repo: str) -> None:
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
        self.runtimeReleases.emit(kind, rows, message)

    def _begin_archive(self, kind: str) -> bool:
        """Claim the per-layer install slot (False = one is already running)."""
        with self._archive_lock:
            if kind in self._archive_busy:
                return False
            self._archive_busy.add(kind)
        return True

    def _run_archive(self, kind: str, work) -> None:
        """Run one install worker off the GUI thread."""
        threading.Thread(target=self._archive_worker, args=(kind, work), daemon=True).start()

    def _archive_worker(self, kind: str, work) -> None:
        try:
            with self._archive_work_lock:
                message = work(lambda text: self.archiveProgress.emit(kind, text))
        except Exception as e:  # never kill the signal path on a helper bug
            message = f"{kind} download failed: {e}"
        with self._archive_lock:
            self._archive_busy.discard(kind)
        self.archiveFinished.emit(kind, message)
        if not message:
            self.archivesChanged.emit()

    @Slot(str)
    def downloadLatestGraphics(self, kind: str) -> None:
        """Download and install the latest release off the GUI thread."""
        if kind not in runtimes.GRAPHICS_DLLS:
            self.archiveFinished.emit(str(kind), "Unknown Runtime Layer.")
            return
        if not self._begin_archive(kind):
            return
        self.archiveProgress.emit(kind, "Checking the Latest Release…")
        repo = self._runtime_repo(kind)
        self._run_archive(
            kind, lambda say: archivesmod.download_latest(kind, progress=say, repo=repo)
        )

    @Slot(str, "QVariantMap")
    def installRuntimeRelease(self, kind: str, asset) -> None:
        """Install one release the manager listed."""
        if kind not in runtimes.GRAPHICS_DLLS:
            self.archiveFinished.emit(str(kind), "Unknown Runtime Layer.")
            return
        release = (
            {key: asset.get(key, "") for key in ("name", "url", "size", "digest", "tag")}
            if hasattr(asset, "get")
            else {}
        )
        if not str(release.get("url") or ""):
            self.archiveFinished.emit(str(kind), "Choose a Release First.")
            return
        if not self._begin_archive(kind):
            return
        repo = self._runtime_repo(kind)
        self._run_archive(
            kind,
            lambda say: archivesmod.download_release(kind, release, progress=say, repo=repo),
        )

    @Slot(str, str)
    def installRuntimeFromUrl(self, kind: str, url: str) -> None:
        """Install a layer from an archive URL the user pasted."""
        text = str(url or "").strip()
        if kind not in runtimes.GRAPHICS_DLLS:
            self.archiveFinished.emit(str(kind), "Unknown Runtime Layer.")
            return
        if not text:
            self.archiveFinished.emit(kind, "Enter an Archive URL First.")
            return
        if not self._begin_archive(kind):
            return
        self._run_archive(kind, lambda say: archivesmod.install_from_url(kind, text, progress=say))

    @Slot(str, str)
    def installRuntimeFromFile(self, kind: str, path: str) -> None:
        """Install a layer from an archive already on disk; no network."""
        text = str(path or "").strip()
        if kind not in runtimes.GRAPHICS_DLLS:
            self.archiveFinished.emit(str(kind), "Unknown Runtime Layer.")
            return
        if not text:
            self.archiveFinished.emit(kind, "Choose an Archive File First.")
            return
        archive = Path(text)
        if not archive.is_file():
            self.archiveFinished.emit(kind, f"Archive not found: {archive.name}")
            return
        if not archivesmod.supported(archive.name):
            self.archiveFinished.emit(kind, "Use a .tar.gz, .tar.zst or .zip archive.")
            return
        if not self._begin_archive(kind):
            return
        self.archiveProgress.emit(kind, f"Installing {archive.name}…")

        def work(_say) -> str:
            try:
                archivesmod.extract_archive(archive, kind)
            except archivesmod.ArchiveError as e:
                return str(e)
            return ""

        self._run_archive(kind, work)

    @Slot(str, str, result=str)
    def removeRuntimeVersion(self, kind: str, name: str) -> str:
        """Delete one managed version; "" on success, else a message."""
        message = archivesmod.remove_version(kind, name)
        if not message:
            log.info("runtime: removed %s/%s", kind, name)
            self.archivesChanged.emit()
        return message

    def _kick_archive_sync(self) -> None:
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
        with self._archive_lock:
            if self._archive_sync_running:
                return
            self._archive_sync_running = True
        threading.Thread(target=self._sync_archive_worker, daemon=True).start()

    def _sync_archive_worker(self) -> None:
        try:
            with self._archive_work_lock:
                changed = archivesmod.sync_archives(
                    progress=lambda text: log.info("runtime archives: %s", text)
                )
        except Exception as e:
            log.warning("runtime archive sync failed: %s", e)
            changed = []
        with self._archive_lock:
            self._archive_sync_running = False
        if changed:
            self.archivesChanged.emit()

    @Slot(str, result=str)
    def shaderDir(self, appid: str) -> str:
        """Shader cache path, or '' when unknown."""
        try:
            target = steammod.shader_dir(appid)
        except Exception:
            target = None
        return str(target) if target is not None else ""

    @Slot(str, result=str)
    def shaderSize(self, appid: str) -> str:
        """Cached shader-cache size; a miss walks it in the background.

        ``dir_size`` can touch thousands of files, so the context menu must
        never wait for it: the first call returns "" and the walk reports
        through ``shaderSizeReady``.
        """
        if appid in self._shader_sizes:
            return self._shader_sizes[appid]
        self._request_shader_size(appid)
        return ""

    def _request_shader_size(self, appid: str) -> None:
        if appid in self._shader_size_busy:
            return
        self._shader_size_busy.add(appid)
        threading.Thread(target=self._shader_size_worker, args=(appid,), daemon=True).start()

    def _shader_size_worker(self, appid: str) -> None:
        try:
            target = steammod.shader_dir(appid)
            size = steammod.format_size(steammod.dir_size(target)) if target else ""
        except Exception:
            size = ""
        self._shader_sizes[appid] = size
        self._shader_size_busy.discard(appid)
        try:
            self.shaderSizeReady.emit(appid, size)
        except Exception:
            pass

    @Slot(str, result=bool)
    def openPath(self, path: str) -> bool:
        """Open a folder with the desktop default app, with fallbacks."""
        import subprocess

        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        try:
            if QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
                return True
        except Exception as e:
            log.debug("openPath desktop open failed: %s", e)
        xdg_open = shutil.which("xdg-open")
        if xdg_open:
            try:
                subprocess.Popen([xdg_open, path])
                return True
            except Exception as e:
                log.warning("openPath(%s) failed: %s", path, e)
        return False

    @Slot(str, result=str)
    def clearShaderCache(self, appid: str) -> str:
        """Delete precompiled shaders (Steam rebuilds) in a worker.

        The size and the final message arrive as ``shaderCacheCleared``.
        """
        try:
            target = steammod.shader_dir(appid)
        except Exception:
            return ""
        if target is None:
            return ""
        threading.Thread(
            target=self._clear_shader_worker, args=(appid, str(target)), daemon=True
        ).start()
        return ""

    def _clear_shader_worker(self, appid: str, target: str) -> None:
        """Delete one shader cache off the GUI thread and report back."""
        try:
            size = steammod.format_size(steammod.dir_size(target))
            shutil.rmtree(target)
        except Exception as e:
            self.shaderCacheCleared.emit(appid, f"{appid}: {e}")
            return
        self._shader_sizes.pop(appid, None)
        self.shaderCacheCleared.emit(appid, f"Cleared {size} of Shader Cache.")

    @Slot(str, result=list)
    def validateGame(self, appid: str) -> list:
        """Validation issues for one game (same checks as --validate)."""
        from ..launcher import validate_game

        try:
            return list(validate_game(appid))
        except Exception as e:
            return [str(e)]

    @Slot(str, result="QVariantMap")
    def validateReport(self, appid: str) -> dict:
        """Validation report for the dialog: name + issues without the ID prefix.

        validate_game() prefixes every issue with the AppID for the CLI;
        the GUI shows the display name once in the title instead.
        """
        appid = str(appid)
        issues = self.validateGame(appid)
        prefix = f"{appid}: "
        return {
            "name": self._display_name(appid),
            "issues": [i.removeprefix(prefix) for i in issues],
        }

    @Slot(result="QVariantList")
    def validateAllReports(self) -> list:
        """Every configured game with issues, for the whole-library report."""
        reports = []
        for appid in cfgmod.list_appids():
            prefix = f"{appid}: "
            issues = [
                message.removeprefix(prefix) for _severity, message in self._issue_report(appid)
            ]
            if issues:
                reports.append({"id": appid, "name": self._display_name(appid), "issues": issues})
        return reports

    @Slot(str, result=int)
    def clearHistory(self, appid: str) -> int:
        """Delete session history for one game; returns sessions removed."""
        try:
            removed = histmod.clear_appid(xdg.log_file(), appid)
        except Exception as e:
            log.warning("clearHistory(%s) failed: %s", appid, e)
            return 0
        self.refresh()
        return int(removed)

    @Slot(result=bool)
    def clearAllHistory(self) -> bool:
        """Truncate the session log (bulk "Clear History..."); True on success."""
        try:
            xdg.log_file().write_text("", encoding="utf-8")
        except OSError as e:
            log.warning("clearAllHistory failed: %s", e)
            return False
        self.refresh()
        return True

    @Slot(list, result=list)
    def gameNames(self, appids: list) -> list:
        """Display names for AppIDs (dialog labels)."""
        names = self._all_names()
        return [names.get(str(a), str(a)) for a in appids]

    @Slot(result=list)
    def uninstalledGames(self) -> list:
        """Configured games whose install is gone (hamburger cleanup)."""
        from ..launcher import missing_install

        ids = []
        for appid in cfgmod.list_appids():
            try:
                if missing_install(appid):
                    ids.append(appid)
            except Exception:
                continue
        return ids

    @Slot(list, result=str)
    def removeGames(self, appids: list) -> str:
        """Delete configs; returns '' or joined errors. Refreshes the list."""
        errors = []
        self._removed_prefixes = {}
        self._removed_names = {}
        for appid in [str(a) for a in appids]:
            # Capture name and prefix while the config still exists.
            try:
                self._removed_names[appid] = self._display_name(appid)
            except Exception as e:
                log.debug("removed name capture(%s) failed: %s", appid, e)
            try:
                prefix = self._resolved_prefix(appid)
                if prefix is not None:
                    self._removed_prefixes[appid] = str(prefix)
            except Exception as e:
                log.warning("prefix capture(%s) failed: %s", appid, e)
            try:
                cfgmod.game_file(appid).unlink(missing_ok=True)
            except Exception as e:
                errors.append(f"{appid}: {e}")
            self._remove_all_shortcuts(appid)
        self.refresh()
        return "\n".join(errors)

    def _resolved_prefix(self, appid: str) -> Path | None:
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

    def _live_prefixes(self) -> set[str]:
        """Prefixes still referenced by configured games (shared = keep)."""
        out = set()
        for appid in cfgmod.list_appids():
            prefix = self._resolved_prefix(appid)
            if prefix is not None:
                out.add(str(prefix))
        return out

    def _leftover_row(self, appid, names, stats, live_prefixes) -> dict | None:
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
        try:
            artwork = len(artmod.cache_files(appid)) + sum(
                1
                for name in ("protondb", "steam-release", *metamod.cache_dirs())
                if (xdg.app_cache_dir() / name / f"{xdg.safe_stem(appid)}.json").is_file()
            )
        except Exception:
            artwork = 0
        prefix = self._removed_prefixes.get(appid, "")
        if not prefix:
            found = self._resolved_prefix(appid)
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
            "profiles": profiles,
            "prefix": prefix,
        }

    @staticmethod
    def _leftover_names() -> dict:
        try:
            return GameListModel._all_names()
        except Exception:
            return {}

    @staticmethod
    def _leftover_stats() -> dict:
        try:
            return histmod.summarize(histmod.parse_log(xdg.log_file()))
        except Exception:
            return {}

    def _leftover_candidates(self, stats: dict) -> set:
        candidates = set()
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
        for name in ("protondb", "steam-release", *metamod.cache_dirs()):
            try:
                candidates.update(p.stem for p in (xdg.app_cache_dir() / name).glob("*.json"))
            except OSError:
                pass
        return candidates

    def _leftover_rows(self, appids=None) -> list:
        """Cleanup rows for the given appids (None = every orphan)."""
        names = self._leftover_names()
        names.update(self._removed_names)
        stats = self._leftover_stats()
        live = set(cfgmod.list_appids())
        if appids is None:
            candidates = self._leftover_candidates(stats) - live
        else:
            candidates = [str(a) for a in appids]
        live_prefixes = self._live_prefixes()
        rows = []
        for appid in sorted(candidates):
            if appid in live:
                continue
            row = self._leftover_row(appid, names, stats, live_prefixes)
            if row is not None:
                rows.append(row)
        return rows

    @Slot(result=list)
    def orphanedLeftovers(self) -> list:
        """Profiles, logs and history of games with no live config."""
        try:
            return self._leftover_rows()
        except Exception as e:
            log.warning("orphanedLeftovers failed: %s", e)
            return []

    @Slot(list, result=list)
    def leftoverData(self, appids: list) -> list:
        """Cleanup rows for just-removed appids (prefix captured before)."""
        try:
            return self._leftover_rows(appids)
        except Exception as e:
            log.warning("leftoverData(%s) failed: %s", appids, e)
            return []

    @staticmethod
    def _clean_game_files(appid: str) -> bool:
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
        return touched

    @staticmethod
    def _clean_game_cache(appid: str) -> bool:
        """Delete cached artwork, ProtonDB, release-date and metadata entries."""
        touched = False
        try:
            if artmod.clear_cache(appid):
                touched = True
        except Exception as e:
            log.warning("cleanLeftovers(%s) artwork: %s", appid, e)
        for name in ("protondb", "steam-release", *metamod.cache_dirs()):
            try:
                cached = xdg.app_cache_dir() / name / f"{xdg.safe_stem(appid)}.json"
                if cached.is_file():
                    cached.unlink()
                    touched = True
            except Exception as e:
                log.warning("cleanLeftovers(%s) %s cache: %s", appid, name, e)
        return touched

    @staticmethod
    def _clean_game_leftovers(appid: str) -> bool:
        """Delete profiles, session log, Proton logs, history and cached art."""
        touched = GameListModel._clean_game_files(appid)
        if GameListModel._clean_game_cache(appid):
            touched = True
        try:
            if histmod.clear_appid(xdg.log_file(), appid):
                touched = True
        except Exception as e:
            log.warning("cleanLeftovers(%s) history: %s", appid, e)
        return touched

    def _owned_prefix_target(self, appid: str, live_prefixes: set[str]) -> str:
        """The removed game's prefix when it can be deleted, else ''."""
        prefix = self._removed_prefixes.pop(appid, "")
        if not prefix:
            found = self._resolved_prefix(appid)
            prefix = str(found) if found is not None else ""
        if not prefix or prefix in live_prefixes:
            return ""
        if not self._deletable_prefix(Path(prefix)):
            log.warning("cleanup: refusing to delete %s: not a Wine prefix", prefix)
            return ""
        return prefix

    @Slot(list, bool, result=int)
    def cleanLeftovers(self, appids: list, delete_prefixes: bool = False) -> int:
        """Delete profiles, logs, history and (optionally) the prefix.

        Prefixes go in a worker; when one is queued the call returns -1
        and ``leftoversCleaned`` reports the final game count.
        """
        live_prefixes = self._live_prefixes()
        touched: set[str] = set()
        prefixes: list[tuple[str, str]] = []
        for appid in [str(a) for a in appids]:
            if self._clean_game_leftovers(appid):
                touched.add(appid)
            if delete_prefixes:
                prefix = self._owned_prefix_target(appid, live_prefixes)
                if prefix:
                    prefixes.append((appid, prefix))
        self._removed_prefixes.clear()
        self._removed_names.clear()
        self.refresh()
        if not prefixes:
            return len(touched)
        threading.Thread(
            target=self._clean_prefixes_worker, args=(touched, prefixes), daemon=True
        ).start()
        return -1

    def _clean_prefixes_worker(self, touched: set[str], prefixes: list[tuple[str, str]]) -> None:
        """Delete queued prefixes off the GUI thread and report the count."""
        for appid, prefix in prefixes:
            try:
                shutil.rmtree(prefix)
            except Exception as e:
                log.warning("cleanLeftovers(%s) prefix: %s", appid, e)
                continue
            touched.add(appid)
        self.backgroundDone.emit()
        self.leftoversCleaned.emit(len(touched))

    #: (appid, final message) after a guarded prefix delete.
    prefixCleared = Signal(str, str)
    #: (appid, final message) after a shader-cache delete.
    shaderCacheCleared = Signal(str, str)
    #: (games) after a cleanup whose prefix deletes ran off-thread.
    leftoversCleaned = Signal(int)
    backgroundDone = Signal()
    #: (appid, status, provider) after Fetch Artwork: status is "ok",
    #: "choose" (a title search needs a pick), "no-key", "no-igdb-key",
    #: "no-id", "no-vndb-id", "no-match", "not-a-steam-app", "not-found",
    #: "blocked", "network" or "no-art"; provider is "steam", "sgdb",
    #: "igdb", "vndb" or "".
    artworkFetched = Signal(str, str, str)
    #: (appid, {"provider", "groups", "igdb_id", "vndb_id", "game_id"})
    #: when Fetch Artwork has candidates to show. Groups is
    #: {kind: [{"url", "thumb", "auto", "label", "note"}, ...]}; the
    #: first row of a kind is the automatic pick and nothing is
    #: downloaded yet.
    artworkGallery = Signal(str, "QVariantMap")
    #: (appid, igdb_id) when an explicit art action resolved the IGDB
    #: game; the open dialog writes the draft identity back.
    igdbResolved = Signal(str, str)
    #: (appid, vndb_id) when an explicit art action resolved the visual
    #: novel; the open dialog writes the draft identity back.
    vndbResolved = Signal(str, str)
    #: (appid, [{"id", "name", "provider"}, ...]) when a title search
    #: needs a choice; provider is "sgdb", "igdb" or "vndb".
    artworkChoices = Signal(str, "QVariantList")
    #: (appid, kind, error) after a stored artwork image, from a pasted
    #: URL or a picked file (`.exe` included); error is "", "network",
    #: "not-image", "no-icon", "too-large", "huge", "large" (stored with a
    #: warning) or "save".
    artworkStored = Signal(str, str, str)
    #: Summary line after Re-encode Existing Artwork.
    artworkReencoded = Signal(str)
    #: (appid, fields) after Download Metadata; fields is the empty map
    #: when the provider has no target or answered nothing.
    metadataFetched = Signal(str, "QVariantMap")
    #: (appid, rows) when a title search needs a pick: rows are
    #: [{"id": "v2002", "name": "STEINS;GATE (2009)"}, ...].
    metadataChoices = Signal(str, "QVariantList")
    #: (appid, target, rows) with a provider's release list for the picker:
    #: rows are [{"id": "r1234", "name": ..., "detail": ..., "langs": [...]}].
    metadataReleases = Signal(str, str, "QVariantList")

    @Slot()
    def fetchMissing(self) -> None:
        """Refresh stale ProtonDB tiers, release dates and missing artwork off-thread.

        Only explicit UI entry calls this (never refresh() itself), so
        headless tests stay offline. Emits backgroundDone -> refresh.
        """
        self._fetch_async()

    def _fetch_async(self, appids=None, enrich: bool = False) -> None:
        """Start the stale-data fetch off-thread: every game, or a subset.

        ``enrich`` also writes the store metadata of a Steam id; only the
        save path asks for it, never the startup pass.
        """
        if os.environ.get("TKARCADE_NO_BG_FETCH"):
            return
        threading.Thread(target=self._fetch_worker, args=(appids, enrich), daemon=True).start()

    def _fetch_worker(self, appids=None, enrich: bool = False) -> None:
        try:
            prefs = cfgmod.load_preferences()
            api_key = prefs.sgdb_api_key.strip()
            default = prefs.artwork_source
        except Exception:
            api_key, default = "", "steam"
        for appid in list(appids) if appids is not None else cfgmod.list_appids():
            self._fetch_game(str(appid), api_key, default, enrich)
        self._upgrade_weak_icons_once(api_key)
        self._convert_exe_icons()
        try:
            self.backgroundDone.emit()
        except Exception:
            pass

    def _fetch_game(self, appid: str, api_key: str, default: str, enrich: bool) -> None:
        """Refresh one game's stale tier, release date and art (worker only)."""
        if not steammod.is_steam_id(appid):
            target = self._steam_target(appid)
            if target:
                self._refresh_protondb(appid, target)
        provider = self._game_provider(appid, default)
        source = self._art_source(appid)
        target = source if source.isdigit() else steammod.steam_appid(appid)
        before = self._icon_stamp(target) if target else 0
        if source.isdigit():
            # The Artwork Source AppID is a plain Steam appid, never a
            # configured one: download it on its own.
            self._fetch_steam_art(source, api_key, provider)
        elif steammod.is_steam_id(appid):
            self._fetch_one(appid, api_key, provider, steammod.steam_appid(appid))
        else:
            # A local game without an AppID: its art comes from the name.
            names = self._name_queries(appid)
            if names:
                self._fetch_local(appid, names, api_key, provider)
        # Only a pass that downloaded the icon is worth the upgrade call:
        # the one-time pass already covered the icons cached before it.
        if target and self._icon_stamp(target) != before:
            self._upgrade_weak_icon(str(target), api_key)
        if enrich and steammod.is_steam_id(appid):
            self._enrich_steam(appid)

    def _enrich_steam(self, appid: str) -> None:
        """Write a just-added Steam game's store metadata (background).

        Fill-empty and the locks decide what lands; a failed fetch changes
        nothing, and the metadata cache keeps a re-add from asking twice.
        """
        try:
            data = metamod.download("steam", appid)
        except Exception as e:
            log.debug("steam metadata(%s) failed: %s", appid, e)
            return
        if not data:
            return
        try:
            cfg = cfgmod.load(appid)
        except Exception as e:
            log.debug("steam metadata(%s) load failed: %s", appid, e)
            return
        if not _fill_metadata(cfg, data):
            return
        try:
            cfgmod.save(cfg)
        except Exception as e:
            log.warning("steam metadata(%s) save failed: %s", appid, e)

    def _fetch_one(self, appid, api_key: str, provider: str, target: str) -> None:
        """Refresh ProtonDB, the release date (and art) for one Steam appid."""
        self._refresh_protondb(appid, target)
        try:
            if not cfgmod.load(appid).metadata.date.strip():
                _date, fresh = rdmod.cached(appid)
                if not fresh:
                    rdmod.refresh(appid)
        except Exception as e:
            log.debug("release-date refresh(%s) failed: %s", appid, e)
        self._fetch_steam_art(target, api_key, provider)

    def _refresh_protondb(self, appid, target: str) -> None:
        """Refresh one game's cached tier; failures leave the cache alone."""
        try:
            _data, fresh = pdbmod.cached(appid, target)
            if not fresh:
                pdbmod.refresh(appid, target)
        except Exception as e:
            log.debug("protondb refresh(%s) failed: %s", appid, e)

    @Slot(str, str, str, str)
    def fetchMetadata(
        self, appid: str, provider: str = "steam", target: str = "", release: str = ""
    ) -> None:
        """Download one provider's metadata off-thread for the dialog to fill."""
        if provider not in metamod.PROVIDERS:
            self.metadataFetched.emit(appid, {})
            return
        if os.environ.get("TKARCADE_NO_BG_FETCH"):
            # Headless runs stay offline; the window shows its empty state.
            self.metadataFetched.emit(appid, {})
            return
        if provider == "steam":
            target = self._steam_target(appid, None, target)
            if not target:
                self.metadataFetched.emit(appid, {})
                return
        threading.Thread(
            target=self._metadata_worker,
            args=(appid, provider, target, release),
            daemon=True,
        ).start()

    def _metadata_worker(self, appid: str, provider: str, target: str, release: str = "") -> None:
        """Use the fresh cache first; the provider call only when stale/missing."""
        try:
            data = metamod.download(provider, appid, target, release)
        except Exception:
            data = None
        self.metadataFetched.emit(appid, data or {})

    @Slot(str, str, str)
    def fetchReleases(self, appid: str, provider: str = "vndb", target: str = "") -> None:
        """List a provider's releases off-thread for the dialog picker."""
        if provider not in metamod.PROVIDERS or not str(target or "").strip():
            self.metadataReleases.emit(appid, target, [])
            return
        if os.environ.get("TKARCADE_NO_BG_FETCH"):
            self.metadataReleases.emit(appid, target, [])
            return
        threading.Thread(
            target=self._metadata_releases_worker, args=(appid, provider, target), daemon=True
        ).start()

    def _metadata_releases_worker(self, appid: str, provider: str, target: str) -> None:
        try:
            rows = metamod.releases(provider, target)
        except Exception:
            rows = []
        self.metadataReleases.emit(appid, target, rows)

    @Slot(str, str, str)
    def searchMetadata(self, appid: str, provider: str, title: str = "") -> None:
        """Search a provider by title off-thread; the dialog picks a candidate."""
        query = str(title or "").strip()
        if not query or provider not in metamod.PROVIDERS:
            self.metadataChoices.emit(appid, [])
            return
        if os.environ.get("TKARCADE_NO_BG_FETCH"):
            self.metadataChoices.emit(appid, [])
            return
        threading.Thread(
            target=self._metadata_search_worker, args=(appid, provider, query), daemon=True
        ).start()

    def _metadata_search_worker(self, appid: str, provider: str, query: str) -> None:
        try:
            rows = metamod.search(provider, query)
        except Exception:
            rows = []
        self.metadataChoices.emit(appid, rows)

    @Slot(result=bool)
    def igdbConfigured(self) -> bool:
        """Whether the IGDB provider has its Twitch client id and secret."""
        try:
            prefs = cfgmod.load_preferences()
        except Exception:
            return False
        return bool(prefs.igdb_client_id.strip() and prefs.igdb_client_secret.strip())

    #: Field labels for the batch list's summary, in the preview order.
    BATCH_FIELD_LABELS = {
        "description": "Description",
        "developer": "Developer",
        "publisher": "Publisher",
        "genre": "Genre",
        "series": "Series",
        "age_ratings": "Age Ratings",
        "date": "Release Date",
        "tags": "Tags",
    }

    #: (index) while a batch resolution runs: one row per selected game, in
    #: the selection order, read back with `batchMetadataRow()`. A map in a
    #: queued signal from a worker thread is dropped by Qt, so the row
    #: stays here and the signal carries only its index. The worker never
    #: saves.
    metadataBatchRow = Signal(int)
    #: (total) when resolution finished or stopped; "resolved" is counted
    #: by the UI from the row signals.
    metadataBatchFinished = Signal(int)

    @staticmethod
    def _stored_metadata_target(appid: str, cfg) -> tuple[str, str]:
        """Identity the batch downloads from: (provider, target), "" if none.

        The order is the one Search Data starts with: a visual novel, then
        IGDB, then Steam (a library id or a store link).
        """
        md = cfg.metadata
        vndb_id = cfgmod.normalize_vndb_id(md.vndb_id)
        if vndb_id:
            return "vndb", vndb_id
        igdb_id = cfgmod.normalize_igdb_id(md.igdb_id)
        if igdb_id:
            return "igdb", igdb_id
        if steammod.is_steam_id(appid):
            return "steam", steammod.steam_appid(appid)
        steam_appid = cfgmod.normalize_steam_appid(md.steam_appid)
        if steam_appid:
            return "steam", steam_appid
        return "", ""

    @staticmethod
    def _same_title(left: str, right: str, known_year: str = "") -> bool:
        """Whether a searched candidate is this game, not a sequel.

        Case, accents and punctuation are ignored. A provider label that
        adds a release year (``DOOM (1993)``) still counts when it matches
        the game's known year; with no known year, or a different one, it
        stays for the user. A subtitle or an edition suffix also stays.
        """

        def flat(text: str) -> str:
            decomposed = unicodedata.normalize("NFKD", str(text or ""))
            plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
            return " ".join(re.findall(r"[0-9a-z]+", plain.casefold()))

        wanted = flat(left)
        candidate = flat(right)
        if not wanted:
            return False
        if candidate == wanted:
            return True
        if not candidate.startswith(wanted + " "):
            return False
        match = re.match(r"\d{4}\b", candidate[len(wanted) :].strip())
        return bool(match and known_year and match.group(0) == known_year)

    @staticmethod
    def _known_year(cfg) -> str:
        """The release year the config states, in its date or its name."""
        date = str(cfg.metadata.date or "").strip()
        if re.match(r"\d{4}", date):
            return date[:4]
        match = re.search(r"\b(?:19|20)\d{2}\b", cfg.general.name)
        return match.group(0) if match else ""

    def _metadata_batch_row(self, appid: str, source: str) -> dict:
        """Resolve one selected game: stored identity first, else a search.

        Read-only: the proposal is filled on a second load of the config, so
        the list can show what Apply would write without touching disk. The
        search uses the config's own name, so no Steam library scan runs on
        this path.
        """
        row = {
            "id": appid,
            "provider": "",
            "target": "",
            "match": "",
            "searched": False,
            "exact": False,
            "fields": "",
            "state": "failed",
        }
        try:
            cfg = cfgmod.load(appid)
        except Exception as e:
            log.warning("metadata batch(%s) load failed: %s", appid, e)
            return row
        name = cfg.general.name.strip() or appid
        provider, target = self._stored_metadata_target(appid, cfg)
        if target:
            row["provider"] = provider
            row["target"] = target
        else:
            provider = source
            row["provider"] = provider
            try:
                candidates = metamod.search(provider, name)
            except Exception as e:
                log.debug("metadata batch(%s) search failed: %s", appid, e)
                candidates = []
            if not candidates:
                row["state"] = "no-match"
                return row
            row["searched"] = True
            row["target"] = str(candidates[0].get("id", ""))
            row["match"] = str(candidates[0].get("name", ""))
            row["exact"] = self._same_title(name, row["match"], self._known_year(cfg))
        release = cfg.metadata.vndb_release if provider == "vndb" and not row["searched"] else ""
        try:
            data = metamod.download(provider, appid, row["target"], release=release)
        except Exception as e:
            log.debug("metadata batch(%s) download failed: %s", appid, e)
            data = None
        if not data:
            row["state"] = "no-data"
            return row
        try:
            proposal = cfgmod.load(appid)
        except Exception:
            row["state"] = "failed"
            return row
        _fill_metadata(proposal, data)
        changed = [
            key
            for key in metamod.FIELDS
            if getattr(proposal.metadata, key) != getattr(cfg.metadata, key)
        ]
        row["fields"] = ", ".join(self.BATCH_FIELD_LABELS[key] for key in changed)
        row["state"] = "ok" if changed or row["searched"] else "empty"
        return row

    @Slot(list, str)
    def resolveMetadataBatch(self, appids, source: str = "vndb") -> None:
        """Resolve a library selection for the batch list off-thread.

        The worker reads configs and providers only: Apply writes.
        """
        ids = [str(a) for a in appids or []]
        provider = str(source or "").strip()
        if provider not in metamod.PROVIDERS:
            provider = "vndb"
        if not ids or os.environ.get("TKARCADE_NO_BG_FETCH"):
            self.metadataBatchFinished.emit(len(ids))
            return
        self._batch_cancel = False
        self._batch_gen += 1
        generation = self._batch_gen
        self._batch_rows = {}
        threading.Thread(
            target=self._metadata_batch_worker,
            args=(ids, provider, generation),
            daemon=True,
        ).start()

    def _metadata_batch_worker(self, ids: list[str], source: str, generation: int) -> None:
        for index, appid in enumerate(ids):
            if self._batch_cancel or generation != self._batch_gen:
                break
            row = self._metadata_batch_row(appid, source)
            if generation != self._batch_gen:
                break
            self._batch_rows[index] = row
            self.metadataBatchRow.emit(index)
        if generation == self._batch_gen:
            self.metadataBatchFinished.emit(len(ids))

    @Slot(int, result="QVariantMap")
    def batchMetadataRow(self, index: int) -> dict:
        """The resolved row the worker just emitted for `index`."""
        return self._batch_rows.get(int(index), {})

    @Slot()
    def cancelMetadataBatch(self) -> None:
        """Stop a running batch between games; resolved rows stay usable."""
        self._batch_cancel = True

    @staticmethod
    def _write_metadata_target(cfg, provider: str, target: str) -> bool:
        """Store the identity a checked search matched. False when unchanged."""
        md = cfg.metadata
        if provider == "steam":
            value = cfgmod.normalize_steam_appid(target)
            if not value or value == md.steam_appid:
                return False
            md.steam_appid = value
            return True
        if provider == "vndb":
            value = cfgmod.normalize_vndb_id(target)
            if not value or value == md.vndb_id:
                return False
            md.vndb_id = value
            md.vndb_release = ""
            return True
        if provider == "igdb":
            value = cfgmod.normalize_igdb_id(target)
            if not value or value == md.igdb_id:
                return False
            md.igdb_id = value
            return True
        return False

    @Slot(list, result=str)
    def applyMetadataBatch(self, rows) -> str:
        """Write the checked batch rows: fill-empty fields and searched ids.

        A lock still wins, the lists fill only when empty, and a save that
        fails leaves that game's config alone and counts as failed.
        """
        self._batch_cancel = True
        filled = skipped = failed = 0
        for entry in rows or []:
            if not isinstance(entry, dict):
                skipped += 1
                continue
            appid = str(entry.get("id", ""))
            provider = str(entry.get("provider", ""))
            target = str(entry.get("target", ""))
            if not appid or not target or provider not in metamod.PROVIDERS:
                skipped += 1
                continue
            try:
                cfg = cfgmod.load(appid)
                release = (
                    cfg.metadata.vndb_release
                    if provider == "vndb" and not entry.get("searched")
                    else ""
                )
                # The preview already fetched and cached this payload; read
                # it instead of hitting the provider on the GUI thread.
                data, _fresh = metamod.cached(provider, appid, target, release)
                if data is None:
                    data = metamod.download(provider, appid, target, release=release)
                changed = _fill_metadata(cfg, data) if data else False
                if entry.get("searched") and self._write_metadata_target(cfg, provider, target):
                    changed = True
                if not changed:
                    skipped += 1
                    continue
                cfgmod.save(cfg)
                filled += 1
            except Exception as e:
                log.warning("metadata batch(%s) apply failed: %s", appid, e)
                failed += 1
        self.refresh()
        if filled == 0 and failed == 0:
            return "Nothing to Fill."
        return f"Filled {filled} Game(s); {skipped} Skipped, {failed} Failed."

    def _fetch_steam_art(self, target: str, api_key: str, provider: str) -> None:
        """Download whatever art kinds are missing for one Steam AppID."""
        numeric = steammod.steam_appid(target)
        if not numeric:
            return
        try:
            art = artmod.fetch_best(numeric, provider, api_key)
            self._reencode_downloads(art.get("art"))
        except Exception as e:
            log.warning("artwork fetch(%s) failed: %s", target, e)

    def _fetch_local(self, appid: str, names, api_key: str, provider: str) -> None:
        """Download a local game's art by name (exact match only, no UI)."""
        try:
            art = artmod.fetch_best(appid, provider, api_key, names=tuple(names))
            self._reencode_downloads(art.get("art"))
        except Exception as e:
            log.warning("artwork name fetch(%s) failed: %s", appid, e)

    @Slot(result=list)
    def itchCandidates(self) -> list:
        """Installed itch.io games not configured yet, for Add Game."""
        from .. import itch as itchmod

        try:
            games, _hint = itchmod.list_games()
            configured = self._itch_configured()
        except Exception as e:
            log.warning("itchCandidates failed: %s", e)
            return []
        rows = []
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

    @Slot(result=str)
    def itchHint(self) -> str:
        """Why the itch.io candidate list is empty ('' for a usable list)."""
        from .. import itch as itchmod

        try:
            games, hint = itchmod.list_games()
        except Exception as e:
            log.warning("itchHint failed: %s", e)
            return "Could not read the itch.io library."
        if games:
            return ""
        return hint

    def _itch_configured(self) -> set[str]:
        """Store IDs already present in a config, whatever the ID origin."""
        found: set[str] = set()
        for appid in cfgmod.list_appids():
            try:
                cfg = cfgmod.load(appid)
            except Exception:
                continue
            if cfg.store.kind == "itch" and cfg.store.id:
                found.add(cfg.store.id)
        return found

    @Slot(str, result="QVariantMap")
    def itchDraft(self, store_id: str) -> dict:
        """Prefilled settings fields for one installed itch.io game."""
        from .. import itch as itchmod

        store_id = str(store_id or "").strip()
        games, _hint = itchmod.list_games()
        game = next((item for item in games if item.store_id == store_id), None)
        if game is None or game.problem:
            return {}
        cfg = cfgmod.load_defaults()
        appid = cfgmod.new_itch_id(game.slug)
        cfg.general.appid = appid
        cfg.general.name = game.name or game.source_name
        cfg.metadata.version = game.version
        cfg.metadata.tag = game.tag
        cfg.general.custom_executable = game.custom_executable
        cfg.general.launch_args = game.launch_args
        cfg.general.launch_cwd = game.working_dir
        cfg.runtime.type = game.runtime or "native"
        cfg.store.kind = "itch"
        cfg.store.id = game.store_id
        cfg.store.path = game.install_path
        cfg.store.target = game.target
        notes = ["Added from itch.io."] + list(game.notes)
        cfg.notes.text = " ".join(notes)
        fields = self._game_to_map(cfg, appid)
        fields["new_id"] = appid
        fields["store_kind"] = "itch"
        fields["store_id"] = game.store_id
        fields["store_path"] = game.install_path
        fields["store_target"] = game.target
        return fields

    @Slot(result=list)
    def scanCandidates(self) -> list:
        """Unconfigured Steam games as [appid, name] pairs."""
        try:
            configured = set(cfgmod.list_appids())
            cands = steammod.unconfigured_games(configured)
        except Exception:
            return []
        return [[str(a), str(n)] for a, n in cands]

    @Slot(result=list)
    def historySummary(self) -> list:
        """Per-game session aggregates (newest first), for the history view."""
        try:
            names = self._all_names()
            stats = histmod.summarize(histmod.parse_log(xdg.log_file()))
        except Exception:
            return []
        rows = sorted(stats.values(), key=lambda s: s.last, reverse=True)
        out = []
        for s in rows[:500]:
            try:
                cfg = cfgmod.load(s.appid)
            except Exception:
                cfg = None
            out.append(
                {
                    "appid": s.appid,
                    "name": names.get(s.appid, s.appid),
                    "last": s.last.replace("T", " "),
                    "installed": self._row_installed(s.appid, cfg),
                    "runs": s.runs,
                    "total": format_duration(s.total_dur),
                    "fails": s.fails,
                }
            )
        return out

    @Slot(result=str)
    def openLudusavi(self) -> str:
        """Launch Ludusavi; returns '' or the warning/status message."""
        import subprocess

        exe = shutil.which("ludusavi")
        if not exe:
            return "Ludusavi Was Not Found in PATH."
        if "/flatpak/" in exe or "flatpak" in exe:
            return (
                "Flatpak Ludusavi Detected: It May Not See Proton Prefixes. "
                "Prefer the Standalone Binary."
            )
        try:
            subprocess.Popen([exe])
        except Exception as e:
            return f"Could Not Open Ludusavi: {e}"
        return ""

    @Slot(result=str)
    def logsDir(self) -> str:
        """Per-game logs folder path (created on demand)."""
        try:
            d = xdg.games_log_dir()
            d.mkdir(parents=True, exist_ok=True)
            return str(d)
        except Exception:
            return ""

    @Slot(result=str)
    def aboutText(self) -> str:
        """About body: versions, licenses, file locations."""
        import platform

        try:
            from PySide6 import __version__ as pyside_version
            from PySide6.QtCore import qVersion

            qt_version = qVersion()
        except Exception:
            pyside_version, qt_version = "unknown", "unknown"
        try:
            from importlib.metadata import version as _version

            vdf_version, jeepney_version = _version("vdf"), _version("jeepney")
        except Exception:
            vdf_version, jeepney_version = "unknown", "unknown"
        from .. import __version__

        lines = [
            f"TKArcade {__version__}",
            "Steam, itch.io and Local Game Launch Wrapper. License: GPL-3.0-or-later.",
            "",
            f"Python {platform.python_version()} On {platform.system()}",
            f"PySide6 {pyside_version} (Qt {qt_version})",
            f"vdf {vdf_version} (MIT) · jeepney {jeepney_version} (MIT)",
            "",
            f"Config: {xdg.app_config_dir()}",
            f"Logs: {xdg.app_state_dir()}",
        ]
        return "\n".join(lines)

    @staticmethod
    def _file_signature(path: Path) -> tuple[int, int]:
        """(mtime_ns, size) of a file; (0, 0) when it is absent."""
        try:
            stat = path.stat()
        except OSError:
            return (0, 0)
        return (stat.st_mtime_ns, stat.st_size)

    def _issue_report(self, appid: str) -> list[tuple[str, str]]:
        # Validation reads the game's TOML and the preferences (layer
        # defaults, tool paths); a change in either invalidates the result.
        # A profile file edited on disk waits for Reload.
        key = (
            self._file_signature(cfgmod.game_file(appid)),
            self._file_signature(xdg.preferences_file()),
        )
        cached = self._issues_cache.get(appid)
        if cached is not None and cached[0] == key:
            return cached[1]
        from ..launcher import validate_issues

        try:
            report = list(validate_issues(appid))
        except Exception as e:
            report = [("error", str(e))]
        self._issues_cache[appid] = (key, report)
        return report

    def _issue_level(self, appid: str) -> str:
        levels = {severity for severity, _message in self._issue_report(appid)}
        if "error" in levels:
            return "error"
        return "warning" if "warning" in levels else ""

    def _issue_tip(self, appid: str) -> str:
        prefix = f"{appid}: "
        return "\n".join(
            f"{severity.capitalize()}: {message.removeprefix(prefix)}"
            for severity, message in self._issue_report(appid)
        )

    @Slot(str, result=list)
    def gameIssues(self, appid: str) -> list:
        """Cached validation issues (powers the issues-only filter)."""
        return [message for _severity, message in self._issue_report(appid)]

    @Slot(result="QVariantList")
    def ageRatingGroups(self) -> list:
        """Picker groups as [{name, ratings}], same source as the loader."""
        return [
            {
                "name": board,
                "ratings": list(ratings),
                "default": board in cfgmod.DEFAULT_AGE_RATING_BOARDS,
            }
            for board, ratings in sorted(cfgmod.AGE_RATING_GROUPS, key=lambda item: item[0].lower())
        ]

    @Slot(result=str)
    def symbolFontFamily(self) -> str:
        """First installed symbol font for the Unicode status glyphs."""
        global _SYMBOL_FONT_FAMILY
        if _SYMBOL_FONT_FAMILY is None:
            from PySide6.QtGui import QFontDatabase

            installed = set(QFontDatabase.families())
            _SYMBOL_FONT_FAMILY = next((name for name in SYMBOL_FONTS if name in installed), "")
        return _SYMBOL_FONT_FAMILY

    @Slot(result="QVariantMap")
    def loadPrefs(self) -> dict:
        """App preferences for the QML form."""
        try:
            prefs = cfgmod.load_preferences()
        except Exception:
            return {}
        return {
            "showPreview": bool(prefs.show_preview),
            "libraryBackdrop": bool(prefs.library_backdrop),
            "backgroundPreview": bool(prefs.background_preview),
            "backdropVisibility": int(prefs.backdrop_visibility),
            "backdropBold": bool(prefs.backdrop_bold),
            "libraryView": str(prefs.library_view),
            "listArt": str(prefs.list_art),
            "cardColumns": int(prefs.card_columns),
            "showDependencyStatus": bool(prefs.show_dependency_status),
            "trayEnable": bool(prefs.tray_enable),
            "trayIcon": str(prefs.tray_icon),
            "minimizeToTray": bool(prefs.minimize_to_tray),
            "closeToTray": bool(prefs.close_to_tray),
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
        }

    @Slot(str, str, int, result=bool)
    def saveLibraryView(self, view: str, list_art: str, columns: int) -> bool:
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

    @Slot("QVariantMap", result=bool)
    def savePrefs(self, values) -> bool:
        """Persist app preferences from the QML form."""
        try:
            prefs = cfgmod.load_preferences()
        except Exception:
            return False
        try:
            get = values.get if hasattr(values, "get") else lambda k, d=None: d
            prefs.show_preview = bool(get("showPreview", prefs.show_preview))
            prefs.library_backdrop = bool(get("libraryBackdrop", prefs.library_backdrop))
            prefs.background_preview = bool(get("backgroundPreview", prefs.background_preview))
            prefs.backdrop_visibility = cfgmod.clean_backdrop_visibility(
                get("backdropVisibility", prefs.backdrop_visibility)
            )
            prefs.backdrop_bold = bool(get("backdropBold", prefs.backdrop_bold))
            prefs.show_dependency_status = bool(
                get("showDependencyStatus", prefs.show_dependency_status)
            )
            prefs.tray_enable = bool(get("trayEnable", prefs.tray_enable))
            prefs.tray_icon = str(get("trayIcon", prefs.tray_icon))
            prefs.minimize_to_tray = bool(get("minimizeToTray", prefs.minimize_to_tray))
            prefs.close_to_tray = bool(get("closeToTray", prefs.close_to_tray))
            prefs.tray_quick_launch = bool(get("trayQuickLaunch", prefs.tray_quick_launch))
            prefs.tray_quick_count = max(
                1, min(10, int(get("trayQuickCount", prefs.tray_quick_count)))
            )
            prefs.sgdb_api_key = str(get("sgdbApiKey", prefs.sgdb_api_key))
            prefs.igdb_client_id = str(get("igdbClientId", prefs.igdb_client_id)).strip()
            prefs.igdb_client_secret = str(
                get("igdbClientSecret", prefs.igdb_client_secret)
            ).strip()
            pref_source = str(get("artworkSource", prefs.artwork_source)).strip()
            prefs.artwork_source = cfgmod.normalize_artwork_provider(pref_source) or "steam"
            prefs.artwork_format = cfgmod.normalize_artwork_format(
                get("artworkFormat", prefs.artwork_format)
            )
            prefs.artwork_quality = cfgmod.clean_artwork_quality(
                get("artworkQuality", prefs.artwork_quality)
            )
            prefs.hide_explicit_artwork = bool(
                get("hideExplicitArtwork", prefs.hide_explicit_artwork)
            )
            lang = str(get("language", prefs.language)).strip() or "system"
            prefs.language = lang
            prefs.prefix_base = str(get("prefixBase", prefs.prefix_base)).strip()
            prefs.wine_versions = cfgmod.clean_wine_versions(
                get("wineVersions", prefs.wine_versions)
            )
            prefs.wine_default = str(get("wineDefault", prefs.wine_default)).strip()
            prefs.proton_default = str(get("protonDefault", prefs.proton_default)).strip()
            prefs.dxvk_default = str(get("dxvkDefault", prefs.dxvk_default)).strip()
            prefs.vkd3d_default = str(get("vkd3dDefault", prefs.vkd3d_default)).strip()
            prefs.dxvk_source = str(get("dxvkSource", prefs.dxvk_source)).strip()
            prefs.vkd3d_source = str(get("vkd3dSource", prefs.vkd3d_source)).strip()
            prefs.download_mirror = cfgmod.clean_download_mirror(
                get("downloadMirror", prefs.download_mirror)
            )
            cfgmod.save_preferences(prefs)
        except Exception as e:
            log.warning("savePrefs failed: %s", e)
            return False
        refresher = self._tray_refresher
        if callable(refresher):
            try:
                self.setTrayActive(bool(refresher()))
            except Exception as e:
                log.warning("tray refresh failed: %s", e)
        return True

    @Slot(str, int, result=str)
    def artworkFormatDescription(self, choice: str, quality: int) -> str:
        """What the storage setting actually writes (AVIF, Quality 85…)."""
        return artio.describe(
            cfgmod.normalize_artwork_format(choice),
            cfgmod.clean_artwork_quality(quality),
        )

    @Slot(result=list)
    def audioSinks(self) -> list:
        """[[name, label]] output sinks for the audio picker."""
        from ..backends import audio as aubackend

        try:
            return [[n, desc or n] for n, desc in aubackend.list_sinks()]
        except Exception:
            return []

    @Slot(result=list)
    def languageOptions(self) -> list:
        """[[code, label]] languages for the prefs picker."""
        from . import i18n as i18nmod

        try:
            return [[code, label] for code, label in i18nmod.available_languages()]
        except Exception:
            return [["system", "System"], ["en", "English"]]

    @Slot(bool)
    def setTrayActive(self, active: bool) -> None:
        """Whether kirigami_app currently shows a tray icon."""
        self._tray_active = bool(active)

    @Slot(result=list)
    def trayRecentGames(self) -> list:
        """Recent launches for the tray menu as [appid, label] rows."""
        try:
            prefs = cfgmod.load_preferences()
        except Exception:
            return []
        if not prefs.tray_quick_launch:
            return []
        try:
            limit = max(0, int(prefs.tray_quick_count or 0))
        except (TypeError, ValueError):
            limit = 0
        out = []
        for row in (self.historySummary() or [])[:limit]:
            try:
                out.append([str(row["appid"]), f"{row['name']} ({row['total']})"])
            except (KeyError, TypeError):
                continue
        return out

    @Slot(result=bool)
    def trayDefaultsAvailable(self) -> bool:
        """Whether a Global Defaults entry was registered (tray menu)."""
        return "defaults" in self._tray_actions

    @Slot(str)
    def trayAction(self, name: str) -> None:
        """Run a tray entry: a registered action, or "play:<appid>"."""
        action = str(name or "")
        if action.startswith("play:"):
            self.play(action[len("play:") :])
            return
        handler = self._tray_actions.get(action)
        if handler is None:
            return
        try:
            handler()
        except Exception as e:
            log.warning("tray action %s failed: %s", action, e)

    @Slot(QObject)
    def watchQuitKeys(self, window) -> None:
        """Install the Ctrl+Q filter on a top-level window (best effort)."""
        try:
            if window is not None:
                window.installEventFilter(self._quit_filter)
        except Exception as e:
            log.warning("watchQuitKeys failed: %s", e)

    @Slot(QObject)
    def watchDialogKeys(self, window) -> None:
        """Ctrl+Q, Escape-to-cancel and Enter-to-accept on a dialog window.

        `watchQuitKeys` stays for the main window: Escape must never close
        the shell. This is for the separate dialog `Window`s, where Escape
        cancels like the widgets QDialog reject() and a close runs each
        dialog's own onClosing (settings, picker and pre-launch report
        their cancel outcome there). Enter is routed only while a popup of
        the window is open (the body's own Keys handler owns the rest).
        """
        try:
            if window is not None:
                window.installEventFilter(self._quit_filter)
                window.installEventFilter(self._dialog_key_filter)
        except Exception as e:
            log.warning("watchDialogKeys failed: %s", e)

    @Slot(QObject, list)
    def pressDefault(self, window, names) -> None:
        """Enter in a dialog: press the first visible, named button.

        The widgets QDialogs sent Enter to their default button. QML
        buttons ignore Enter, so each dialog body calls this from its
        `Keys.onReturnPressed` (a window `Shortcut` would steal the key
        from an editable TextArea, which has to keep it). `names` lists
        the dialog's default buttons in priority order; the first visible,
        enabled one fires — the settings window uses that to make
        Save & Launch the default in launch mode, while a combo page keeps
        Enter on its own Import.
        """
        try:
            for name in names or ():
                candidate = window.findChild(QObject, str(name))
                if candidate is None:
                    continue
                if candidate.property("visible") and candidate.property("enabled"):
                    QMetaObject.invokeMethod(candidate, "clicked")
                    return
        except Exception as e:
            log.warning("pressDefault failed: %s", e)

    @Slot(result=bool)
    def hideOnClose(self) -> bool:
        """Close-to-tray: hide instead of closing when a tray is up."""
        try:
            return bool(cfgmod.load_preferences().close_to_tray) and self._tray_active
        except Exception:
            return False

    @Slot(result=bool)
    def hideOnMinimize(self) -> bool:
        """Minimize-to-tray: hide when minimized while a tray is up."""
        try:
            return bool(cfgmod.load_preferences().minimize_to_tray) and self._tray_active
        except Exception:
            return False

    @Slot(result=str)
    def drawerMode(self) -> str:
        """Persisted Kirigami drawer mode (overlay|collapsible)."""
        try:
            return cfgmod.load_preferences().drawer_mode
        except Exception:
            return "collapsible"

    @Slot(str)
    def saveDrawerMode(self, mode: str) -> None:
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

    @Slot(result=bool)
    def drawerCollapsed(self) -> bool:
        """Persisted collapsible-drawer state (open by default is False)."""
        try:
            return bool(cfgmod.load_preferences().drawer_collapsed)
        except Exception:
            return True

    @Slot(bool)
    def saveDrawerCollapsed(self, collapsed: bool) -> None:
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

    @Slot(result=int)
    def drawerWidth(self) -> int:
        """Persisted sidebar width in grid units (0 = the built-in default)."""
        try:
            return cfgmod.clamp_drawer_width(cfgmod.load_preferences().drawer_width)
        except Exception:
            return 0

    @Slot(int)
    def saveDrawerWidth(self, units: int) -> None:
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

    def _repair_itch_target(self, appid: str, cfg) -> str:
        """Refresh a missing itch.io launch target from the app database.

        Only runs when the stored target is gone; a target that still
        exists is never overwritten. Returns an error message, '' when the
        existing target is usable or the repair succeeded.
        """
        if cfg.store.kind != "itch" or not cfg.store.id:
            return ""
        path = cfg.store.path
        target = cfg.store.target
        if path and target and os.path.isfile(os.path.join(path, target)):
            return ""
        from .. import itch as itchmod

        try:
            games, hint = itchmod.list_games()
        except Exception as e:
            log.warning("itch repair(%s) failed: %s", appid, e)
            return "Could not read the itch.io library."
        game = next((item for item in games if item.store_id == cfg.store.id), None)
        if game is None or game.problem:
            return "The itch.io Game Files Changed. Choose the New Executable in Game Settings."
        if not os.path.isfile(game.target_path):
            return "The itch.io Game Files Changed. Choose the New Executable in Game Settings."
        cfg.general.custom_executable = game.custom_executable
        cfg.general.launch_args = game.launch_args
        cfg.general.launch_cwd = game.working_dir
        if game.runtime:
            cfg.runtime.type = game.runtime
        cfg.store.path = game.install_path
        cfg.store.target = game.target
        try:
            cfgmod.save(cfg)
        except Exception as e:
            log.warning("itch repair(%s) save failed: %s", appid, e)
            return "Could Not Save the Updated itch.io Launch Target."
        return ""

    @Slot(str, result=bool)
    def play(self, appid: str) -> bool:
        """Play routing: Steam ids via the client, local ids direct."""
        kind = steammod.origin(appid)
        try:
            if kind == "steam":
                numeric = steammod.steam_appid(appid)
                if not numeric:
                    log.warning("play refused: not a Steam App ID: %s", appid)
                    self.launchReported.emit(False, kind, self._display_name(appid), "")
                    return False
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices

                launchermod.plant_menu_skip(appid)
                ok = bool(QDesktopServices.openUrl(QUrl(f"steam://rungameid/{numeric}")))
                if not ok:
                    launchermod.consume_menu_skip(appid)
                    self.launchReported.emit(False, kind, self._display_name(appid), "")
                return ok
            if kind == "itch":
                try:
                    cfg = cfgmod.load(appid)
                    error = self._repair_itch_target(appid, cfg)
                except Exception:
                    error = ""
                if error:
                    self.launchReported.emit(False, kind, self._display_name(appid), error)
                    return False
            launchermod.launch_local_detached(appid)
            # Steam handoffs report nothing: the client owns the launch.
            self.launchReported.emit(True, kind, self._display_name(appid), "")
            return True
        except Exception as e:  # never crash the list on a launch failure
            log.warning("play(%s) failed: %s", appid, e)
            self.launchReported.emit(False, kind, self._display_name(appid), str(e))
            return False

    def _display_name(self, appid: str) -> str:
        """Name for status messages: the loaded row, else the AppID."""
        for row in self._rows:
            if row[0] == appid:
                return str(row[1])
        return str(appid or "")


for _offset, (_attr, _role_name) in enumerate(GameListModel._ROLE_TABLE, start=1):
    setattr(GameListModel, _attr, Qt.ItemDataRole.UserRole + _offset)
GameListModel.ROLE_NAMES_BY_ID = {
    getattr(GameListModel, _attr): _role_name for _attr, _role_name in GameListModel._ROLE_TABLE
}
GameListModel.ROLE_NAMES = tuple(_role_name for _attr, _role_name in GameListModel._ROLE_TABLE)
del _offset, _attr, _role_name


class GameFilterModel(QSortFilterProxyModel):
    """Source + text filter over a GameListModel (drawer + search drive it).

    Also a real table model for QtQuick TableView: fixed logical columns
    [#, name, appid, played, tier, source] with order/visibility owned
    here (persisted to the same prefs keys). Custom roles stay
    row-based (column-independent), so delegates keep working.
    """

    sourceChanged = Signal()
    textChanged = Signal()
    issuesChanged = Signal()
    tagsChanged = Signal()
    tagMatchChanged = Signal()
    filteredCountChanged = Signal()
    sortChanged = Signal()

    TABLE_COLUMNS = (
        "#",
        "gameName",
        "gameId",
        "gamePlayed",
        "gameTier",
        "gameOrigin",
        "gameLastPlayed",
        "gamePlatform",
        "gameRuntime",
        "gameWine",
        "gameInstallDir",
        "gameReleaseDate",
        "gameInstalledAt",
        "gameTags",
    )
    COLUMN_TITLES = {
        "#": "#",
        "gameName": "Game",
        "gameId": "Game ID",
        "gamePlayed": "Played",
        "gameTier": "ProtonDB",
        "gameOrigin": "Origin",
        "gameLastPlayed": "Last Played",
        "gamePlatform": "Platform",
        "gameRuntime": "Runtime",
        "gameWine": "Wine",
        "gameInstallDir": "Install Dir",
        "gameReleaseDate": "Release Date",
        "gameInstalledAt": "Installed",
        "gameTags": "Tags",
    }

    #: Default view order: Release Date, Origin, Platform, Played, Last
    #: Played and Installed show after the game name; the rest hide.
    _DEFAULT_ORDER = (0, 1, 11, 5, 7, 3, 6, 12, 8, 9, 13, 4, 2, 10)
    _DEFAULT_HIDDEN = frozenset({2, 4, 8, 9, 10, 13})

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._source = "all"
        self._category = ""
        self._text = ""
        self._issues = False
        self._tags: list[str] = []
        prefs = cfgmod.load_preferences()
        self._tags = cfgmod.normalize_tags(prefs.tag_filter)
        self._tag_match_any = bool(prefs.tag_match_any)
        self._order, self._hidden = self._load_columns()
        self._widths = self._load_widths()
        saved_role = str(getattr(prefs, "sort_role", "gameName") or "gameName")
        self._sort_role = saved_role if saved_role in GameListModel.ROLE_NAMES else "gameName"
        self._sort_role_id = GameListModel.NameRole
        self._sort_descending = bool(getattr(prefs, "sort_descending", False))
        # QML cannot track rowCount(): a property with a notify signal lets
        # the empty state and the footer react to a filter change.
        for signal in (self.rowsInserted, self.rowsRemoved, self.modelReset, self.layoutChanged):
            signal.connect(self._emit_filtered_count)

    def _emit_filtered_count(self, *_args) -> None:
        self.filteredCountChanged.emit()

    def _filtered_count(self) -> int:
        return self.rowCount()

    @staticmethod
    def _load_columns() -> tuple[list[int], set[int]]:
        """Column order + hidden set from prefs (garbage means defaults).

        A layout one version back gains the new columns and keeps the
        user's order and widths; an older or invalid layout resets once
        to the current defaults.
        """
        prefs = cfgmod.load_preferences()
        total = len(GameFilterModel.TABLE_COLUMNS)
        try:
            version = int(prefs.column_layout_version or 0)
        except (TypeError, ValueError):
            version = 0
        try:
            order = [int(x) for x in prefs.column_order.split(",")]
        except Exception:
            order = []
        try:
            hidden = {int(x) for x in prefs.hidden_columns.split(",")}
        except Exception:
            hidden = set()
        if version >= cfgmod.COLUMN_LAYOUT_VERSION and sorted(order) == list(range(total)):
            return order, {h for h in hidden if 1 <= h < total}
        if version == cfgmod.COLUMN_LAYOUT_VERSION - 1 and sorted(order) == list(range(total - 1)):
            # One-time insert: the new column lands before ProtonDB, at
            # the position defaults use, hidden. Fitted widths survive
            # (keyed by logical).
            order.insert(order.index(4), total - 1)
            hidden = {h for h in hidden if 1 <= h < total - 1}
            hidden.add(total - 1)
        else:
            order = list(GameFilterModel._DEFAULT_ORDER)
            hidden = set(GameFilterModel._DEFAULT_HIDDEN)
        prefs.column_order = ",".join(map(str, order))
        prefs.hidden_columns = ",".join(map(str, sorted(hidden)))
        prefs.column_layout_version = cfgmod.COLUMN_LAYOUT_VERSION
        try:
            cfgmod.save_preferences(prefs)
        except OSError as e:
            log.debug("save column layout failed: %s", e)
        return order, hidden

    def _view_columns(self) -> list[int]:
        """Logical columns in view order (hidden stay mapped, QML widths them 0)."""
        return list(self._order)

    @staticmethod
    def _load_widths() -> dict[int, int]:
        """Fitted column widths from prefs (garbage means no overrides)."""
        try:
            raw = cfgmod.load_preferences().column_widths
        except Exception:
            return {}
        return cfgmod.parse_width_map(raw)

    def _save_columns(self) -> None:
        try:
            prefs = cfgmod.load_preferences()
        except Exception as e:
            log.debug("save columns: could not load preferences: %s", e)
            return
        prefs.column_order = ",".join(map(str, self._order))
        prefs.hidden_columns = ",".join(map(str, sorted(self._hidden)))
        prefs.column_widths = ",".join(f"{k}={v}" for k, v in sorted(self._widths.items()))
        prefs.column_layout_version = cfgmod.COLUMN_LAYOUT_VERSION
        try:
            cfgmod.save_preferences(prefs)
        except OSError as e:
            log.debug("save columns failed: %s", e)

    def columnCount(self, parent: QModelIndex | None = None) -> int:
        if parent is not None and parent.isValid():
            return 0
        return len(self.TABLE_COLUMNS)

    @Slot(int, result=int)
    def columnLogical(self, section: int) -> int:
        """Logical column at a view position (-1 when out of range)."""
        order = self._view_columns()
        return order[section] if 0 <= section < len(order) else -1

    @Slot(result=str)
    def columnOrderJson(self) -> str:
        """View column order as JSON (QML parses to a fresh JS array).

        A Property(list) would arrive as QVariantList, which lays out
        at zero width on Qt 6.11 — never feed Repeaters from Python.
        """
        import json

        return json.dumps(list(self._order))

    @Slot(result=str)
    def columnWidthsJson(self) -> str:
        """Fitted widths as JSON ({logical: px}); empty object by default.

        Fresh JS object per call (same QVariantList rule as the order).
        """
        import json

        return json.dumps({str(k): v for k, v in sorted(self._widths.items())})

    @Slot(int, result=int)
    def columnWidth(self, logical: int) -> int:
        """Fitted width for a logical column (0 means default sizing)."""
        try:
            return int(self._widths.get(int(logical), 0))
        except (TypeError, ValueError):
            return 0

    @Slot(int, int)
    def setColumnWidth(self, logical: int, width: int) -> None:
        """Store a width without saving (drag preview; save on release)."""
        try:
            logical, width = int(logical), int(width)
        except (TypeError, ValueError):
            return
        if not 1 <= logical <= 13 or not 20 <= width <= 2000:
            return
        if self._widths.get(logical) != width:
            self._widths[logical] = width
            self.widthsChanged.emit()

    @Slot()
    def saveColumnWidths(self) -> None:
        """Persist the current widths (drag release)."""
        self._save_columns()

    #: Fresh/reset default: fit every column, capped so one monster
    #: cell cannot eat the table.
    DEFAULT_FIT_MAX = 300

    def _measure_column(self, logical: int) -> int:
        """Content width (rows + title/glyph/icon), unclamped, 0 on error."""
        try:
            from PySide6.QtGui import QFontMetrics, QGuiApplication

            metrics = QFontMetrics(QGuiApplication.font())
        except Exception:
            return 0
        order = self._view_columns()
        try:
            section = order.index(int(logical))
        except ValueError:
            return 0
        widest = 0
        rows = self.rowCount()
        for row in range(rows):
            text = self.data(self.index(row, section))
            if text:
                widest = max(widest, metrics.horizontalAdvance(str(text)))
        title = self.COLUMN_TITLES.get(self.TABLE_COLUMNS[logical], "")
        if title:
            # Title plus the sort glyph room: a fitted sort column must
            # never print under its own triangle.
            glyph = metrics.horizontalAdvance("▲")
            widest = max(widest, metrics.horizontalAdvance(title) + glyph + 8)
        if logical == 1:
            # Game cells lead with a 32px icon plus row margins.
            widest += 48
        return widest + 24

    @Slot(int, result=int)
    def autofitColumn(self, logical: int) -> int:
        """Fit a column to its contents (header + every row), persist it.

        Measures the exact DisplayRole strings the delegates show, so no
        delegate instantiation (the view virtualizes rows). Returns the
        stored width.
        """
        try:
            logical = int(logical)
        except (TypeError, ValueError):
            return 0
        if not 0 <= logical <= 13:
            return 0
        measured = self._measure_column(logical)
        if not measured:
            return self.columnWidth(logical)
        width = min(1200, max(40, measured))
        self._widths[logical] = width
        self._save_columns()
        self.widthsChanged.emit()
        return width

    @Slot()
    def fitDefaults(self) -> None:
        """Fit visible content columns capped: fresh starts and resets."""
        for logical in range(1, 14):
            measured = self._measure_column(logical)
            if measured:
                self._widths[logical] = min(max(40, measured), self.DEFAULT_FIT_MAX)
        self._save_columns()
        self.widthsChanged.emit()

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        # Presentation permutation only: view column c shows logical
        # _order[c]; rows/filters/sorts stay base-mapped, so no
        # index/map overrides exist (hand-made indexes segfault).
        if not index.isValid():
            return None
        order = self._view_columns()
        if not (0 <= index.row() < self.rowCount() and 0 <= index.column() < len(order)):
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            logical = order[index.column()]
            if logical == 0:
                return str(index.row() + 1)
            model = self.sourceModel()
            sidx = super().mapToSource(index)
            if model is None or not sidx.isValid():
                return None
            roles = {
                1: GameListModel.NameRole,
                2: GameListModel.IdRole,
                3: GameListModel.PlayedRole,
                4: GameListModel.TierRole,
                5: GameListModel.OriginRole,
                6: GameListModel.LastPlayedRole,
                7: GameListModel.PlatformRole,
                8: GameListModel.RuntimeRole,
                9: GameListModel.WineRole,
                10: GameListModel.InstallDirRole,
                11: GameListModel.ReleaseDateRole,
                12: GameListModel.InstalledAtRole,
                13: GameListModel.TagsRole,
            }
            if logical == 13:
                # Tags display in their stored order, like the Details
                # row; the delegate joins the same role for its text.
                tags = model.data(sidx, GameListModel.TagsRole) or []
                return ", ".join(str(tag) for tag in tags)
            return str(model.data(sidx, roles[logical]) or "")
        return super().data(index, role)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = 0):
        if orientation == Qt.Orientation.Horizontal and role in (
            Qt.ItemDataRole.DisplayRole,
            0,
        ):
            order = self._view_columns()
            if 0 <= section < len(order):
                return self.COLUMN_TITLES[self.TABLE_COLUMNS[order[section]]]
        return None

    @Slot(int, int)
    def moveColumn(self, logical: int, direction: int) -> None:
        """Swap a logical column with its neighbour (-1 left, +1 right)."""
        order = list(self._order)
        if logical not in order:
            return
        pos, swap = order.index(logical), order.index(logical) + int(direction)
        if not 0 <= swap < len(order):
            return
        order[pos], order[swap] = order[swap], order[pos]
        self._order = order
        self._save_columns()
        self.layoutChanged.emit()
        self.columnsChanged.emit()

    @Slot()
    def resetColumns(self) -> None:
        """Default order and visibility, columns fitted capped."""
        self._order = list(self._DEFAULT_ORDER)
        self._hidden = set(self._DEFAULT_HIDDEN)
        self._widths = {}
        self._save_columns()
        self.layoutChanged.emit()
        self.columnsChanged.emit()
        self.fitDefaults()

    def _get_source(self) -> str:
        return self._source

    def _set_source(self, key: str) -> None:
        key = key if key in ("all", "steam", "local", "itch") else "all"
        if key != self._source:
            self._source = key
            self.invalidate()
            self.sourceChanged.emit()

    sourceKey = Property(str, _get_source, _set_source, notify=sourceChanged)
    filteredCount = Property(int, _filtered_count, notify=filteredCountChanged)

    def _get_category(self) -> str:
        return self._category

    def _set_category(self, key: str) -> None:
        key = str(key or "")
        if key != self._category:
            self._category = key
            self.invalidate()
            self.sourceChanged.emit()

    categoryKey = Property(str, _get_category, _set_category, notify=sourceChanged)

    def _get_text(self) -> str:
        return self._text

    def _set_text(self, query: str) -> None:
        query = query or ""
        if query != self._text:
            self._text = query
            self.invalidate()
            self.textChanged.emit()

    textQuery = Property(str, _get_text, _set_text, notify=textChanged)

    def _get_issues(self) -> bool:
        return self._issues

    def _set_issues(self, value: bool) -> None:
        value = bool(value)
        if value != self._issues:
            self._issues = value
            self.invalidate()
            self.issuesChanged.emit()

    issuesOnly = Property(bool, _get_issues, _set_issues, notify=issuesChanged)

    def _get_tags(self) -> list:
        return list(self._tags)

    def _set_tags(self, keys) -> None:
        if isinstance(keys, str):
            keys = [keys]
        tags = cfgmod.normalize_tags(list(keys or []))
        if tags != self._tags:
            self._tags = tags
            self.invalidate()
            self.tagsChanged.emit()
            self._save_tag_state()

    tagKeys = Property("QVariantList", _get_tags, _set_tags, notify=tagsChanged)

    def _get_tag_match_any(self) -> bool:
        return self._tag_match_any

    def _set_tag_match_any(self, value: bool) -> None:
        value = bool(value)
        if value != self._tag_match_any:
            self._tag_match_any = value
            self.invalidate()
            self.tagMatchChanged.emit()
            self._save_tag_state()

    tagMatchAny = Property(bool, _get_tag_match_any, _set_tag_match_any, notify=tagMatchChanged)

    def _save_tag_state(self) -> None:
        """Persist the selection and the match mode with the other prefs."""
        try:
            prefs = cfgmod.load_preferences()
            prefs.tag_filter = list(self._tags)
            prefs.tag_match_any = self._tag_match_any
            cfgmod.save_preferences(prefs)
        except OSError as e:
            log.debug("save tag state failed: %s", e)

    def setSourceModel(self, model):
        old = self.sourceModel()
        if old is not None:
            try:
                old.refreshed.disconnect(self._prune_tag_selection)
            except (RuntimeError, TypeError):
                pass
        super().setSourceModel(model)
        self.sortBy(self._sort_role, self._sort_descending)
        if model is not None:
            model.refreshed.connect(self._prune_tag_selection)

    @Slot()
    def _prune_tag_selection(self) -> None:
        """Drop selected names that left the store on a refresh."""
        model = self.sourceModel()
        if model is None or not self._tags:
            return
        known = {str(tag).lower() for tag in model.allTags()}
        kept = [tag for tag in self._tags if tag.lower() in known]
        if kept != self._tags:
            self._tags = kept
            self.invalidate()
            self.tagsChanged.emit()
            self._save_tag_state()

    columnsChanged = Signal()
    widthsChanged = Signal()

    _FLAG_COLUMNS = {
        "showAppId": 2,
        "showPlayed": 3,
        "showTier": 4,
        "showOrigin": 5,
        "showLastPlayed": 6,
        "showPlatform": 7,
        "showRuntime": 8,
        "showWine": 9,
        "showInstallDir": 10,
        "showReleaseDate": 11,
        "showInstalled": 12,
        "showTags": 13,
    }

    def _get_flag(self, name: str) -> bool:
        return self._FLAG_COLUMNS[name] not in self._hidden

    def _set_flag(self, name: str, value: bool) -> None:
        logical = self._FLAG_COLUMNS[name]
        value = bool(value)
        if (logical in self._hidden) == (not value):
            return
        if value:
            self._hidden.discard(logical)
        else:
            self._hidden.add(logical)
        self._save_columns()
        self.layoutChanged.emit()
        self.columnsChanged.emit()

    def _get_showAppId(self) -> bool:
        return self._get_flag("showAppId")

    def _set_showAppId(self, value: bool) -> None:
        self._set_flag("showAppId", value)

    def _get_showPlayed(self) -> bool:
        return self._get_flag("showPlayed")

    def _set_showPlayed(self, value: bool) -> None:
        self._set_flag("showPlayed", value)

    def _get_showTier(self) -> bool:
        return self._get_flag("showTier")

    def _set_showTier(self, value: bool) -> None:
        self._set_flag("showTier", value)

    def _get_showOrigin(self) -> bool:
        return self._get_flag("showOrigin")

    def _set_showOrigin(self, value: bool) -> None:
        self._set_flag("showOrigin", value)

    def _get_showLastPlayed(self) -> bool:
        return self._get_flag("showLastPlayed")

    def _set_showLastPlayed(self, value: bool) -> None:
        self._set_flag("showLastPlayed", value)

    def _get_showPlatform(self) -> bool:
        return self._get_flag("showPlatform")

    def _set_showPlatform(self, value: bool) -> None:
        self._set_flag("showPlatform", value)

    def _get_showRuntime(self) -> bool:
        return self._get_flag("showRuntime")

    def _set_showRuntime(self, value: bool) -> None:
        self._set_flag("showRuntime", value)

    def _get_showWine(self) -> bool:
        return self._get_flag("showWine")

    def _set_showWine(self, value: bool) -> None:
        self._set_flag("showWine", value)

    def _get_showInstallDir(self) -> bool:
        return self._get_flag("showInstallDir")

    def _set_showInstallDir(self, value: bool) -> None:
        self._set_flag("showInstallDir", value)

    def _get_showReleaseDate(self) -> bool:
        return self._get_flag("showReleaseDate")

    def _set_showReleaseDate(self, value: bool) -> None:
        self._set_flag("showReleaseDate", value)

    def _get_showInstalled(self) -> bool:
        return self._get_flag("showInstalled")

    def _set_showInstalled(self, value: bool) -> None:
        self._set_flag("showInstalled", value)

    def _get_showTags(self) -> bool:
        return self._get_flag("showTags")

    def _set_showTags(self, value: bool) -> None:
        self._set_flag("showTags", value)

    showAppId = Property(bool, _get_showAppId, _set_showAppId, notify=columnsChanged)
    showPlayed = Property(bool, _get_showPlayed, _set_showPlayed, notify=columnsChanged)
    showTier = Property(bool, _get_showTier, _set_showTier, notify=columnsChanged)
    showOrigin = Property(bool, _get_showOrigin, _set_showOrigin, notify=columnsChanged)
    showLastPlayed = Property(bool, _get_showLastPlayed, _set_showLastPlayed, notify=columnsChanged)
    showPlatform = Property(bool, _get_showPlatform, _set_showPlatform, notify=columnsChanged)
    showRuntime = Property(bool, _get_showRuntime, _set_showRuntime, notify=columnsChanged)
    showWine = Property(bool, _get_showWine, _set_showWine, notify=columnsChanged)
    showInstallDir = Property(bool, _get_showInstallDir, _set_showInstallDir, notify=columnsChanged)
    showReleaseDate = Property(
        bool, _get_showReleaseDate, _set_showReleaseDate, notify=columnsChanged
    )
    showInstalled = Property(bool, _get_showInstalled, _set_showInstalled, notify=columnsChanged)
    showTags = Property(bool, _get_showTags, _set_showTags, notify=columnsChanged)

    @Slot(int, result="QVariantMap")
    def rowData(self, row: int) -> dict:
        """Display roles for one proxy row (QML table delegates)."""
        model = self.sourceModel()
        if model is None or not 0 <= row < self.rowCount():
            return {}
        try:
            source_row = self.mapToSource(self.index(row, 0)).row()
        except Exception:
            return {}
        try:
            return dict(model.rowData(source_row))
        except Exception:
            return {}

    @Slot(int, result="QModelIndex")
    def proxyIndex(self, row: int):
        """Index for a proxy row (QML-callable; index() defaults misfire)."""
        if 0 <= row < self.rowCount():
            return self.index(row, 0)
        return QModelIndex()

    @Slot(str, result=int)
    def indexOf(self, appid: str) -> int:
        """Proxy row for an AppID (-1 when filtered out). Drives selection."""
        model = self.sourceModel()
        if model is None:
            return -1
        row = model.rowForId(appid)
        if row < 0:
            return -1
        mapped = self.mapFromSource(model.index(row, 0))
        return mapped.row() if mapped.isValid() else -1

    @Slot(int, result=str)
    def idAt(self, row: int) -> str:
        """AppID at a proxy row ('' out of range). Keeps highlight on keys."""
        if 0 <= row < self.rowCount():
            return str(self.data(self.index(row, 0), GameListModel.IdRole) or "")
        return ""

    @Slot(str, bool)
    def sortBy(self, roleName: str, descending: bool) -> None:
        """Sort by a role name (header clicks); numeric-aware."""
        self._sort_role = roleName if roleName in GameListModel.ROLE_NAMES else "gameName"
        model = self.sourceModel()
        ids = (
            {bytes(v).decode(): k for k, v in model.roleNames().items()}
            if model is not None
            else {}
        )
        self._sort_role_id = ids.get(self._sort_role, GameListModel.NameRole)
        self._sort_descending = bool(descending)
        self.sort(
            0,
            Qt.SortOrder.DescendingOrder if descending else Qt.SortOrder.AscendingOrder,
        )
        # sort() with the same column/order is a no-op when only the custom
        # role changes; invalidate so the new role actually reorders rows.
        self.invalidate()
        prefs = cfgmod.load_preferences()
        prefs.sort_role = self._sort_role
        prefs.sort_descending = self._sort_descending
        cfgmod.save_preferences(prefs)
        self.sortChanged.emit()

    def _get_sort_role(self) -> str:
        return self._sort_role

    def _get_sort_descending(self) -> bool:
        return self._sort_descending

    # QSortFilterProxyModel already owns a numeric `sortRole`; keep our
    # names out of its way for QML.
    librarySortRole = Property(str, _get_sort_role, notify=sortChanged)
    librarySortDescending = Property(bool, _get_sort_descending, notify=sortChanged)

    def lessThan(self, left: QModelIndex, right: QModelIndex) -> bool:
        model = self.sourceModel()
        if model is None:
            return False
        role = self._sort_role_id
        left_value = model.data(left, role)
        right_value = model.data(right, role)
        if role == GameListModel.TagsRole:
            # Sort by the visible list, not by the repr of a Python list.
            lang = ", ".join(str(tag) for tag in left_value or [])
            rang = ", ".join(str(tag) for tag in right_value or [])
        else:
            lang = str(left_value or "")
            rang = str(right_value or "")
        try:
            return float(lang) < float(rang)
        except (TypeError, ValueError):
            return lang.lower() < rang.lower()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        if model is None:
            return False
        index = model.index(source_row, 0, source_parent)
        appid = model.data(index, GameListModel.IdRole) or ""
        return (
            self._accepts_source(appid)
            and self._accepts_text(model, index, appid)
            and self._accepts_issues(model, appid)
            and self._accepts_category(model, index)
            and self._accepts_tags(model, index)
        )

    def _accepts_source(self, appid) -> bool:
        if self._source == "all":
            return True
        return steammod.origin(str(appid)) == self._source

    def _accepts_text(self, model, index, appid) -> bool:
        if not self._text:
            return True
        query = self._text.lower()
        name = str(model.data(index, GameListModel.NameRole) or "").lower()
        return query in name or query in str(appid).lower()

    def _accepts_issues(self, model, appid) -> bool:
        if not self._issues:
            return True
        try:
            return bool(model.gameIssues(str(appid)))
        except Exception:
            return False

    def _accepts_category(self, model, index) -> bool:
        if not self._category:
            return True
        cats = str(model.data(index, GameListModel.CategoryRole) or "")
        return self._category.lower() in [c.strip().lower() for c in cats.split(",")]

    def _accepts_tags(self, model, index) -> bool:
        """All selected tags (AND) or any of them (OR) must be on the game."""
        if not self._tags:
            return True
        raw = model.data(index, GameListModel.TagsRole) or []
        values = raw if isinstance(raw, (list, tuple)) else str(raw).split(",")
        have = {str(tag).strip().lower() for tag in values if str(tag).strip()}
        wanted = {tag.strip().lower() for tag in self._tags if tag.strip()}
        if self._tag_match_any:
            return bool(wanted & have)
        return wanted <= have

    @Slot(result="QVariantMap")
    def tagCountsForFilter(self) -> dict:
        """Per-tag counts as the current filters would show after checking it.

        Source, text, issues and category narrow every count. In AND mode
        a row counts for its tags only when it carries every selected tag;
        in Match Any mode checking a tag can only add rows, so the tag
        selection itself does not narrow the counts. Keys are lowercase so
        the caller matches whatever casing the store shows.
        """
        model = self.sourceModel()
        if model is None:
            return {}
        counts: dict[str, int] = {}
        wanted = {tag.strip().lower() for tag in self._tags if tag.strip()}
        for row in range(model.rowCount()):
            index = model.index(row, 0)
            appid = model.data(index, GameListModel.IdRole) or ""
            if not (
                self._accepts_source(appid)
                and self._accepts_text(model, index, appid)
                and self._accepts_issues(model, appid)
                and self._accepts_category(model, index)
            ):
                continue
            raw = model.data(index, GameListModel.TagsRole) or []
            values = raw if isinstance(raw, (list, tuple)) else str(raw).split(",")
            labels = [str(tag).strip() for tag in values if str(tag).strip()]
            if (
                not self._tag_match_any
                and wanted
                and not wanted <= {label.lower() for label in labels}
            ):
                continue
            for label in labels:
                key = label.lower()
                counts[key] = counts.get(key, 0) + 1
        return counts
