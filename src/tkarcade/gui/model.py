# pyright: strict
# pyright: reportPrivateUsage=false
"""QML game list model: stdlib core underneath, QtCore only on top."""

from __future__ import annotations

import functools
import logging
import os
import re
import shlex
import shutil
import subprocess
import threading
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from PySide6.QtCore import (
    Property,
    QAbstractTableModel,
    QByteArray,
    QEvent,
    QMetaObject,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtQuick import QQuickItem

from .. import artwork as artmod
from .. import config as cfgmod
from .. import config_history, runtimes, xdg
from .. import history as histmod
from .. import launcher as launchermod
from .. import protondb as pdbmod
from .. import releasedate as rdmod
from .. import steam as steammod
from ..backends import network as net_backend
from ..backends.notify import format_duration
from . import artwork_io as artio
from . import (
    artwork_service,
    cleanup_service,
    collection_service,
    editor_service,
    import_service,
    launch_service,
    library_service,
    metadata_service,
    runtime_service,
    settings_service,
    status_service,
    store_service,
)

log = logging.getLogger("tkarcade.kirigami")


def _refresh_inputs() -> tuple[list[str], dict[str, cfgmod.GameConfig | None], dict[str, str]]:
    """AppIDs, loaded configs and display names for one refresh pass."""
    appids = cfgmod.list_appids()
    configs: dict[str, cfgmod.GameConfig | None] = {}
    for appid in appids:
        try:
            configs[appid] = cfgmod.load(appid)
        except Exception:
            configs[appid] = None
    names = {a: n for a, n in steammod.list_games()}
    for appid in appids:
        if steammod.is_steam_id(appid):
            continue
        gcfg = configs[appid]
        names[appid] = (gcfg.general.name.strip() if gcfg is not None else "") or appid
    return appids, configs, names


if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping


def _set_igdb_id(cfg: cfgmod.GameConfig, ident: str) -> bool:
    if cfg.metadata.igdb_id == ident:
        return False
    cfg.metadata.igdb_id = ident
    return True


def _set_vndb_id(cfg: cfgmod.GameConfig, ident: str) -> bool:
    if cfg.metadata.vndb_id == ident:
        return False
    cfg.metadata.vndb_id = ident
    cfg.metadata.vndb_release = ""
    return True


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
_symbol_font_family: str | None = None


# `tkarcade --version` of the binary Steam resolves from PATH, cached by
# path plus mtime: the launch-options row compares it with this build.
_PATH_VERSION_CACHE: dict[str, tuple[int, str]] = {}


def _path_tkarcade_version() -> tuple[str, str]:
    """(path, version) of the `tkarcade` on PATH, along with which Steam runs."""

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


def _played_cells(st: histmod.GameStats | None) -> tuple[str, int, str, str, int]:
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
    if st.last_exit:
        tip += f" · last failure code {st.last_exit}"
    return format_duration(st.total_dur), st.total_dur, tip, last[:16], last_secs


class _QuitFilter(QObject):
    """Ctrl+Q to quit for watched windows (never raises).

    Installed per top-level window (never application-wide: wrapping
    arbitrary QML watched objects aborts shiboken at startup).
    """

    def __init__(self, quit_fn: Callable[[], None] | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self._quit_fn = quit_fn

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        try:
            if (
                event is not None
                and event.type() == QEvent.Type.KeyPress
                and cast("Any", event).key() == Qt.Key.Key_Q
                and cast("Any", event).modifiers() & Qt.KeyboardModifier.ControlModifier
                and not cast("Any", event).isAutoRepeat()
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

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        try:
            if (
                event is not None
                and event.type() == QEvent.Type.KeyPress
                and not cast("Any", event).isAutoRepeat()
                and cast("Any", event).key() == Qt.Key.Key_Escape
            ):
                if watched is not None and _popup_open(watched):
                    # Let the popup take it; Qt closes the list itself.
                    return False
                cast("Any", watched).close()
                return True
        except Exception:
            pass
        return False


def _popup_open(window: QObject) -> bool:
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


def _issue_key(appid: str) -> tuple[tuple[int, int], tuple[int, int]]:
    """Cache signature of one report: game file + preferences file state."""
    return (
        GameListModel._file_signature(cfgmod.game_file(appid)),
        GameListModel._file_signature(xdg.preferences_file()),
    )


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
        ("HiddenRole", "gameHidden"),
        ("FavoriteRole", "gameFavorite"),
    )
    # Declared for the type checker; values generated below the class.
    IdRole: int
    NameRole: int
    OriginRole: int
    PlayedRole: int
    TierRole: int
    TierBgRole: int
    TierFgRole: int
    IconRole: int
    PlayedSecsRole: int
    PlayedTipRole: int
    LastPlayedRole: int
    LastSecsRole: int
    PlatformRole: int
    RuntimeRole: int
    WineRole: int
    InstallDirRole: int
    CategoryRole: int
    RunningRole: int
    CoverRole: int
    IssueLevelRole: int
    IssuesTipRole: int
    ReleaseDateRole: int
    InstalledAtRole: int
    StatusRole: int
    StatusBgRole: int
    StatusFgRole: int
    TagsRole: int
    BannerRole: int
    HiddenRole: int
    FavoriteRole: int
    ROLE_NAMES: tuple[str, ...]
    ROLE_NAMES_BY_ID: dict[int, str]
    # Role id -> row tuple index, and the rowData keys; both built once
    # below the class, after the role constants exist.
    _ROLE_COLUMNS: dict[int, int]
    _ROW_KEYS: tuple[str, ...]

    refreshed = Signal()
    hiddenGamesChanged = Signal()
    browseFinished = Signal(str)
    displayModesFinished = Signal(list)
    coverageFinished = Signal(str, str)
    #: (action, message) after a manual Ludusavi backup/restore ("" ok).
    savesActionFinished = Signal(str, str)
    #: (file count, total bytes, error) for the restore confirmation.
    savesRestorePreview = Signal(int, int, str)
    # Parsed `winetricks list-all` rows for the verb picker (verb,
    # description, category); [] when winetricks is missing.
    verbCatalogReady = Signal(list)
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
    libraryImportFinished = Signal(str, list)
    # Runtime archive work: download/extraction progress (kind, message),
    # the end of one download (kind, "" = installed) and the managed
    # versions changed. GUI-only; the launcher never imports that helper.
    archiveProgress = Signal(str, str)
    archiveFinished = Signal(str, str)
    archivesChanged = Signal()
    # Releases the manager can install (kind, rows, "" or an error message).
    runtimeReleases = Signal(str, list, str)
    # A background shader-cache walk finished (appid, human size).
    shaderSizeReady = Signal(str, str)
    # A background artwork/provider cache walk finished (bytes, bytes).
    cacheInfoReady = Signal(int, int, int)
    # A background Steam launch-options probe finished (appid).
    steamStatusReady = Signal(str)
    # Tarball export/import worker result (message for the user).
    exportFinished = Signal(str)
    importFinished = Signal(str)
    # Validation warming runs in chunks on the GUI thread, a few
    # reports per event-loop turn (see `_kick_issues_worker`).

    # How often the running records are re-read, and how long a
    # terminating launcher gets before its process group is SIGKILLed.
    RUNNING_POLL_MS = 2000
    TERMINATE_GRACE_MS = 10_000

    @Slot(str, result=int)
    def roleId(self, roleName: str) -> int:
        """Numeric role id for a game* role name (-1 when unknown)."""
        ids = {bytes(v.data()).decode(): k for k, v in self.roleNames().items()}
        return int(ids.get(roleName, -1))

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rows: list[tuple[object, ...]] = []
        # AppID -> source row, rebuilt with the rows: proxy selection and
        # highlight lookups no longer scan the table.
        self._row_by_id: dict[str, int] = {}
        # Validation results with the signatures they were computed from.
        self._issues_cache: dict[
            str, tuple[tuple[tuple[int, int], tuple[int, int]], list[tuple[str, str]]]
        ] = {}
        self._hidden_ids: list[str] = []
        self._favorite_ids: list[str] = []
        self._hidden_games_mode = self._load_hidden_mode()
        self._issues_busy = False
        self._warm_ids: list[str] = []
        # Names and prefix owners are rebuilt on refresh, then read from
        # the field editor on every keystroke.
        self._names_cache: dict[str, str] | None = None
        self._unconfigured_steam = 0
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
        self.tray_refresher: Callable[[], bool] | None = None
        self.tray_actions: dict[str, Callable[[], None]] = {}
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
        self._prefix_sizes: dict[str, str] = {}
        self._prefix_size_busy: set[str] = set()
        # Install-folder sizes: appid -> (resolved dir, metadata version, text).
        self._install_sizes: dict[str, tuple[str, str, str]] = {}
        self._install_size_busy: set[str] = set()
        self._prefix_overview: list[dict[str, object]] = []
        self._prefix_overview_busy = False
        self._folder_scan_busy = False
        # Artwork/provider cache totals, walked off the GUI thread.
        self._cache_info: dict[str, int] | None = None
        self._cache_info_busy = False
        # Live running records by AppID (the launcher owns the files).
        self._running: dict[str, dict[str, object]] = {}
        # Play pressed but the launcher record not written yet; the
        # guard in launch_service.play treats these as running too.
        self._starting: dict[str, float] = {}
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
        self._batch_rows: dict[int, dict[str, object]] = {}
        # Expired removed-game configs disappear on startup.
        try:
            cfgmod.purge_expired_trash()
        except Exception as e:
            log.debug("trash purge failed: %s", e)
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
        self._kill_record: dict[str, object] | None = None
        self._kill_timer = QTimer(self)
        self._kill_timer.setSingleShot(True)
        self._kill_timer.timeout.connect(self._force_kill)
        # Validation warming reschedules through a model-owned timer: a
        # static singleShot outlives a destroyed wrapper and crashes the
        # Python 3.12 CI when it fires into the deleted model.
        self._warm_timer = QTimer(self)
        self._warm_timer.setSingleShot(True)
        self._warm_timer.timeout.connect(self._warm_issues_step)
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

    @Slot(str, result=int)
    def rowForId(self, appid: str) -> int:
        """Source row of an AppID (-1 when it is not in the model)."""
        return self._row_by_id.get(str(appid), -1)

    def _count_steam(self) -> int:
        return sum(1 for row in self._rows if steammod.is_steam_id(str(row[0])))

    def _count_local(self) -> int:
        return sum(1 for row in self._rows if steammod.origin(str(row[0])) == "local")

    def _count_itch(self) -> int:
        return sum(1 for row in self._rows if steammod.origin(str(row[0])) == "itch")

    def _count_favorites(self) -> int:
        return sum(1 for appid in self._favorite_ids if self._is_app_visible(str(appid)))

    def _count_steam_detected(self) -> int:
        return self._steam_detected

    def _count_unconfigured_steam(self) -> int:
        return self._unconfigured_steam

    totalCount = Property(int, _count_total, notify=refreshed)
    steamCount = Property(int, _count_steam, notify=refreshed)
    localCount = Property(int, _count_local, notify=refreshed)
    itchCount = Property(int, _count_itch, notify=refreshed)
    favoriteCount = Property(int, _count_favorites, notify=refreshed)
    steamDetectedCount = Property(int, _count_steam_detected, notify=refreshed)
    unconfiguredSteamCount = Property(int, _count_unconfigured_steam, notify=refreshed)

    def _has_tags(self) -> bool:
        return store_service.has_tags(self)

    hasTags = Property(bool, _has_tags, notify=refreshed)

    @staticmethod
    def _load_hidden_mode() -> str:
        try:
            mode = str(cfgmod.load_preferences().hidden_games_mode or "hide")
        except Exception:
            return "hide"
        return mode if mode in ("hide", "separate", "only") else "hide"

    def _get_hidden_games_mode(self) -> str:
        return self._hidden_games_mode

    def _set_hidden_games_mode(self, mode: str) -> None:
        value = str(mode or "hide")
        if value not in ("hide", "separate", "only"):
            value = "hide"
        if value == self._hidden_games_mode:
            return
        self._hidden_games_mode = value
        try:
            prefs = cfgmod.load_preferences()
            prefs.hidden_games_mode = value
            cfgmod.save_preferences(prefs)
        except Exception as e:
            log.warning("save hidden mode failed: %s", e)
        self.hiddenGamesChanged.emit()
        self.refresh()

    hiddenGamesMode = Property(
        str, _get_hidden_games_mode, _set_hidden_games_mode, notify=hiddenGamesChanged
    )

    def _get_hidden_ids(self) -> list[str]:
        return list(self._hidden_ids)

    hiddenIds = Property(list, _get_hidden_ids, notify=refreshed)

    def _get_favorite_ids(self) -> list[str]:
        return list(self._favorite_ids)

    favoriteIds = Property(list, _get_favorite_ids, notify=refreshed)

    def _is_app_visible(self, appid: str) -> bool:
        mode = self._hidden_games_mode
        if mode == "separate":
            return True
        hidden = str(appid) in self._hidden_ids
        return hidden if mode == "only" else not hidden

    @Slot("QVariantList", bool, result=str)
    def setHiddenGames(self, appids: Iterable[str], hidden: bool) -> str:
        return library_service.set_games_hidden(self, appids, hidden)

    @Slot(list, bool, result=str)
    def setFavorites(self, appids: Iterable[str], favorite: bool) -> str:
        return library_service.set_favorites(self, appids, favorite)

    def roleNames(self) -> dict[int, QByteArray]:
        # game-prefixed: bare Qt6 delegate properties must never collide
        # with the delegate item's own properties (name/source do).
        return {
            role: QByteArray(name.encode()) for role, name in GameListModel.ROLE_NAMES_BY_ID.items()
        }

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex | None = None) -> int:
        return 0 if (parent is not None and parent.isValid()) else len(self._rows)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex | None = None) -> int:
        # Fixed logical columns (proxy permutes/hides them for the view).
        return 0 if (parent is not None and parent.isValid()) else 14

    def index(
        self, row: int, column: int, parent: QModelIndex | QPersistentModelIndex | None = None
    ):
        # Table models own their indexes (unlike proxy mapping, this is safe).
        if parent is not None and parent.isValid():
            return QModelIndex()
        if 0 <= row < len(self._rows) and 0 <= column < 14:
            return self.createIndex(row, column)
        return QModelIndex()

    def data(
        self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole
    ):
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        row = self._rows[index.row()]
        if role == GameListModel.RunningRole:
            return self.isRunning(str(row[0]))
        if role == GameListModel.IssueLevelRole:
            return self._issue_level(str(row[0]))
        if role == GameListModel.IssuesTipRole:
            return self._issue_tip(str(row[0]))
        column = GameListModel._ROLE_COLUMNS.get(role)
        return row[column] if column is not None else None

    @Slot(int, result="QVariantMap")
    def rowData(self, row: int) -> dict[str, object]:
        """Display roles for one source row (feeds the proxy rowData)."""
        if not 0 <= row < len(self._rows):
            return {}
        data: dict[str, object] = dict(zip(GameListModel._ROW_KEYS, self._rows[row], strict=True))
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

    def _sync_hidden_mode(self) -> None:
        mode = self._load_hidden_mode()
        if mode != self._hidden_games_mode:
            self._hidden_games_mode = mode
            self.hiddenGamesChanged.emit()

    def _collect_hidden_ids(
        self, appids: list[str], configs: dict[str, cfgmod.GameConfig | None]
    ) -> list[str]:
        out: list[str] = []
        for appid in appids:
            gcfg = configs.get(appid)
            if gcfg is not None and gcfg.general.hidden:
                out.append(appid)
        return out

    def _collect_favorite_ids(
        self, appids: list[str], configs: dict[str, cfgmod.GameConfig | None]
    ) -> list[str]:
        out: list[str] = []
        for appid in appids:
            gcfg = configs.get(appid)
            if gcfg is not None and gcfg.general.favorite:
                out.append(appid)
        return out

    @Slot()
    def refresh(self) -> None:
        """Reload rows from disk (Steam names first, local names merged)."""
        if self._closing:
            return
        self._sync_hidden_mode()
        # Captured before parsing: a line appended mid-read changes the
        # signature again and the next poll refreshes.
        self._log_sig = self._log_signature()
        self._names_cache = None
        self._prefix_users_cache = None
        appids, configs, names = _refresh_inputs()
        steam_games = steammod.list_games()
        self._steam_detected = len(steam_games)
        configured_ids = set(appids)
        self._unconfigured_steam = sum(
            1 for appid, _name in steam_games if appid not in configured_ids
        )
        self._names_cache = names
        self._hidden_ids = self._collect_hidden_ids(appids, configs)
        self._favorite_ids = self._collect_favorite_ids(appids, configs)
        hidden_set = set(self._hidden_ids)
        if self._hidden_games_mode == "hide":
            appids = [appid for appid in appids if appid not in hidden_set]
        elif self._hidden_games_mode == "only":
            appids = [appid for appid in appids if appid in hidden_set]
        try:
            stats = histmod.summarize(histmod.parse_log(xdg.log_file()))
        except Exception:
            stats = {}
        per_game: list[list[str]] = []
        per_game_tags: list[list[str]] = []
        rows = [
            self._row(appid, names, stats, per_game, per_game_tags, configs) for appid in appids
        ]
        rows.sort(key=lambda r: str(r[1]).lower())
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
        self._kick_issues_worker()

    @Slot()
    def reload(self) -> None:
        """Reload rows and drop the Steam games cache first (the Reload action)."""
        steammod.clear_games_cache()
        # Explicit reload: forget every validation result, including one
        # whose inputs (a tool, a profile file) changed behind our back.
        self._issues_cache.clear()
        self.refresh()

    def _load_running(self) -> dict[str, dict[str, object]]:
        return launch_service.load_running(self)

    def __del__(self) -> None:
        """Stop the polling timers before Python frees the C++ wrapper.

        `destroyed` can run after the wrapper is already going away, and
        PySide6 6.12 crashes intermittently when a still-running child
        QTimer is discarded with the Python model (seen on Python 3.12 CI).
        """
        try:
            self._closing = True
            self._running_timer.stop()
            self._kill_timer.stop()
            self._warm_timer.stop()
        except Exception:
            pass

    def _stop_timers(self) -> None:
        return launch_service.stop_timers(self)

    def _refresh_running(self) -> None:
        return launch_service.refresh_running(self)

    @staticmethod
    def _log_signature() -> tuple[int, int] | None:
        """(mtime_ns, size) of the global log; None when it is absent."""
        try:
            st = xdg.log_file().stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def _poll_history(self) -> None:
        return launch_service.poll_history(self)

    def _running_ids(self) -> list[str]:
        return launch_service.running_ids(self)

    def _running_names(self) -> list[str]:
        return sorted((self._display_name(appid) for appid in self._running), key=str.lower)

    @Slot(result=str)
    def appVersion(self) -> str:
        from .. import __version__

        return __version__

    runningIds = Property(list, _running_ids, notify=runningChanged)
    runningNames = Property(list, _running_names, notify=runningChanged)

    @Slot(str, result=bool)
    def isRunning(self, appid: str) -> bool:
        return launch_service.is_running(self, appid)

    @Slot(str, result=bool)
    def terminate(self, appid: str) -> bool:
        return launch_service.terminate(self, appid)

    def _force_kill(self) -> None:
        return launch_service.force_kill(self)

    def _row(
        self,
        appid: str,
        names: dict[str, str],
        stats: dict[str, histmod.GameStats],
        per_game: list[list[str]] | None = None,
        per_game_tags: list[list[str]] | None = None,
        configs: Mapping[str, cfgmod.GameConfig | None] | None = None,
    ) -> tuple[object, ...]:
        """One table row for an AppID (column order mirrors `rowData`).

        `per_game` collects this game's categories for the sidebar summary,
        and `per_game_tags` its tags for the global store, so neither needs
        a second read of the config. `configs` reuses the refresh pass's
        already-loaded map.
        """
        played, played_secs, played_tip, last_played, last_secs = _played_cells(stats.get(appid))
        if configs is not None and appid in configs:
            gcfg = configs[appid]
        else:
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
            bool(gcfg.general.hidden) if gcfg is not None else False,
            bool(gcfg.general.favorite) if gcfg is not None else False,
        )

    @staticmethod
    def _steam_target(appid: str, gcfg: cfgmod.GameConfig | None = None, draft: str = "") -> str:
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
        return cfgmod.normalize_steam_appid(gcfg.metadata.steam_appid)

    @staticmethod
    def _art_source(appid: str, draft: str = "", gcfg: cfgmod.GameConfig | None = None) -> str:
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
    def _row_cover(appid: str, gcfg: cfgmod.GameConfig | None) -> Path | None:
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
    def _row_banner(appid: str, gcfg: cfgmod.GameConfig | None) -> Path | None:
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
    def _row_icon(appid: str, gcfg: cfgmod.GameConfig | None) -> Path | None:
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
    def _local_exe(appid: str, gcfg: cfgmod.GameConfig | None = None) -> str:
        """Executable whose embedded icon fills a local game's icon slot."""
        if not str(appid).startswith("local-"):
            return ""
        try:
            cfg = gcfg if gcfg is not None else cfgmod.load(str(appid))
        except Exception:
            return ""
        return (cfg.general.custom_executable or "").strip()

    @staticmethod
    def _row_wine(
        appid: str, gcfg: cfgmod.GameConfig | None, is_steam: bool, with_version: bool = False
    ) -> str:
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
        if gcfg is None:
            return "—"
        tool = (gcfg.runtime.tool or "").strip()
        if not tool or gcfg.runtime.type == cfgmod.RuntimeType.NATIVE:
            return "—"
        if gcfg.runtime.type == cfgmod.RuntimeType.UMU:
            return Path(tool.rstrip("/")).name or tool
        return tool

    @staticmethod
    def _row_release_date(appid: str, gcfg: cfgmod.GameConfig | None, is_steam: bool) -> str:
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
    def _row_installed(appid: str, gcfg: cfgmod.GameConfig | None) -> str:
        """First-save timestamp, falling back to the config file's birth time."""
        stamp = gcfg.general.installed_at if gcfg is not None else ""
        if not stamp:
            try:
                stamp = cfgmod.installed_stamp(cfgmod.game_file(appid))
            except Exception:
                stamp = ""
        return stamp.replace("T", " ")[:16] if stamp else "—"

    @staticmethod
    def _row_install_dir(appid: str, gcfg: cfgmod.GameConfig | None) -> str:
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
        return editor_service.suggest_game_name(self, path)

    @Slot(str, str, result=str)
    def addLocal(self, name: str, exe: str) -> str:
        return editor_service.add_local(self, name, exe)

    @Slot()
    def browseExecutable(self) -> None:
        return editor_service.browse_executable(self)

    @Slot(str)
    def browseExecutableAt(self, start_dir: str) -> None:
        return editor_service.browse_executable_at(self, start_dir)

    @Slot(str, str)
    def pickDir(self, title: str, accept_label: str) -> None:
        return editor_service.pick_dir(self, title, accept_label)

    @Slot(str, str)
    def pickPath(self, title: str, accept_label: str) -> None:
        return editor_service.pick_path(self, title, accept_label)

    @Slot(str, str, str)
    def pickSavePath(self, title: str, accept_label: str, filename: str) -> None:
        return editor_service.pick_save_path(self, title, accept_label, filename)

    @staticmethod
    def _game_to_map(cfg: cfgmod.GameConfig, appid: str, warning: str = "") -> dict[str, object]:
        return library_service.game_to_map(cfg, appid, warning)

    @Slot(str, result="QVariantMap")
    def loadGame(self, appid: str) -> dict[str, object]:
        return editor_service.load_game(self, appid)

    @Slot(result="QVariantMap")
    def loadDefaults(self) -> dict[str, object]:
        return library_service.load_defaults(self)

    @Slot(str, result="QVariantMap")
    def factoryGame(self, appid: str) -> dict[str, object]:
        return library_service.factory_game(self, appid)

    @Slot(str, result="QVariantMap")
    def templateGame(self, appid: str) -> dict[str, object]:
        return library_service.template_game(self, appid)

    @Slot(str, str, result=bool)
    def needsNewerApp(self, appid: str, _profile: str) -> bool:
        return editor_service.needs_newer_app(self, appid, _profile)

    @Slot(str, result=bool)
    def metadataDateValid(self, value: str) -> bool:
        return editor_service.metadata_date_valid(self, value)

    @Slot(str, str, result="QVariantMap")
    def renameGameId(self, old: str, new: str) -> dict[str, object]:
        return library_service.rename_game_id(self, old, new)

    @Slot(str, "QVariantMap", result=str)
    def saveGame(self, appid: str, values: Mapping[str, object] | None) -> str:
        return library_service.save_game(self, appid, values)

    def _follow_name_id(self, appid: str, cfg: cfgmod.GameConfig, old_name: str) -> str:
        return editor_service.follow_name_id(self, appid, cfg, old_name)

    def _fetch_on_save(self, appid: str, needed: bool) -> None:
        return artwork_service.fetch_on_save(self, appid, needed)

    @staticmethod
    def _load_or_new(appid: str) -> cfgmod.GameConfig | None:
        return editor_service.load_or_new(appid)

    @staticmethod
    def _apply_map(
        cfg: cfgmod.GameConfig, data: dict[str, object], previous_name: str = ""
    ) -> None:
        return editor_service.apply_map(cfg, data, previous_name)

    @Slot(result=bool)
    def networkIsolationAvailable(self) -> bool:
        """True when the launcher can build an unprivileged network namespace."""
        return net_backend.available()

    @Slot("QVariantMap", result=bool)
    def saveDefaults(self, values: Mapping[str, object] | None) -> bool:
        return library_service.save_defaults(self, values)

    @Slot(result=list)
    def globalProfiles(self) -> list[str]:
        return settings_service.global_profiles(self)

    @Slot(str, result="QVariantMap")
    def loadProfileEditor(self, name: str) -> dict[str, object]:
        return settings_service.load_profile_editor(self, name)

    @Slot(str, "QVariantMap", result=bool)
    def saveProfileEditor(self, name: str, values: Mapping[str, object] | None) -> bool:
        return settings_service.save_profile_editor(self, name, values)

    @Slot(str, result=bool)
    def globalProfileExists(self, name: str) -> bool:
        return settings_service.global_profile_exists(self, name)

    @Slot(str, result=str)
    def gameProfile(self, appid: str) -> str:
        return settings_service.game_profile(self, appid)

    @Slot(str, str, result="QVariantList")
    def profileDiff(self, appid: str, profile: str) -> list[dict[str, object]]:
        return settings_service.profile_diff(self, appid, profile)

    @Slot(list, result=bool)
    def appidsAllSteam(self, appids: Iterable[str] | None) -> bool:
        ids = [str(a) for a in appids or []]
        return bool(ids) and all(steammod.is_steam_id(a) for a in ids)

    @Slot(list, result=list)
    def profileGroupFields(self, groups: Iterable[str]) -> list[str]:
        return settings_service.profile_group_fields(self, groups)

    @Slot(list, str, list, result=str)
    def applyProfileToGames(
        self, appids: Iterable[str] | None, profile: str, keys: Iterable[str] | None
    ) -> str:
        return settings_service.apply_profile_to_games(self, appids, profile, keys)

    @Slot(str, str, result=bool)
    def renameGlobalProfile(self, old: str, new: str) -> bool:
        return settings_service.rename_global_profile(self, old, new)

    @Slot(str, result=bool)
    def deleteGlobalProfile(self, name: str) -> bool:
        return settings_service.delete_global_profile(self, name)

    @Slot(result="QVariantList")
    def collectionRows(self) -> list[dict[str, object]]:
        """Collection choices for the import dialog (source plus imported)."""
        return collection_service.collection_rows()

    @Slot(result="QVariantList")
    def importedCollections(self) -> list[dict[str, object]]:
        """Imported collections shown as filters in the Views popover."""
        return collection_service.imported_collections()

    @Slot(list, result=str)
    def importCollections(self, keys: Iterable[str] | None) -> str:
        return collection_service.import_collections(self, keys)

    @Slot(str, result=str)
    def refreshCollection(self, key: str) -> str:
        return collection_service.refresh_collection(self, key)

    @Slot(result=bool)
    def syncImportedCollections(self) -> bool:
        changed = collection_service.sync_imported_collections()
        if changed:
            self.refresh()
        return changed

    @Slot(str, result=str)
    def removeCollection(self, key: str) -> str:
        return collection_service.remove_collection(self, key)

    @Slot(result="QVariantList")
    def savedViews(self) -> list[dict[str, object]]:
        """Smart views for the Views popover and manager."""
        try:
            return [
                {
                    "name": view.name,
                    "origin": view.origin,
                    "category": view.category,
                    "collection": view.collection,
                    "tags": list(view.tags),
                    "tag_match_any": view.tag_match_any,
                    "issues": view.issues,
                    "status": view.status,
                    "runtime": view.runtime,
                    "history": view.history,
                    "favorites": view.favorites,
                }
                for view in cfgmod.load_saved_views()
            ]
        except Exception as e:
            log.warning("savedViews failed: %s", e)
            return []

    @Slot(str, "QVariantMap", result=bool)
    def saveView(self, name: str, values: Mapping[str, object] | None) -> bool:
        try:
            raw = values or {}
            tags_raw = raw.get("tags", [])
            if isinstance(tags_raw, (list, tuple)):
                tag_values = cast("list[object] | tuple[object, ...]", tags_raw)
                tags = [str(tag) for tag in tag_values]
            else:
                tags = [] if tags_raw in (None, "") else [str(tags_raw)]
            view = cfgmod.clean_saved_view(
                cfgmod.SavedView(
                    name=name,
                    origin=str(raw.get("origin", "all")),
                    category=str(raw.get("category", "")),
                    collection=str(raw.get("collection", "")),
                    tags=tags,
                    tag_match_any=bool(raw.get("tag_match_any", False)),
                    issues=bool(raw.get("issues", False)),
                    status=str(raw.get("status", "")),
                    runtime=str(raw.get("runtime", "")),
                    history=bool(raw.get("history", False)),
                    favorites=bool(raw.get("favorites", False)),
                )
            )
            views = cfgmod.load_saved_views()
            for index, existing in enumerate(views):
                if existing.name.casefold() == view.name.casefold():
                    views[index] = view
                    break
            else:
                views.append(view)
            cfgmod.save_saved_views(views)
            return True
        except Exception as e:
            log.warning("saveView(%s) failed: %s", name, e)
            return False

    @Slot(str, result=bool)
    def deleteView(self, name: str) -> bool:
        wanted = str(name or "").strip().casefold()
        try:
            views = cfgmod.load_saved_views()
            kept = [view for view in views if view.name.casefold() != wanted]
            if len(kept) == len(views):
                return False
            cfgmod.save_saved_views(kept)
            return True
        except Exception as e:
            log.warning("deleteView(%s) failed: %s", name, e)
            return False

    @Slot(str, str, result=bool)
    def renameView(self, old: str, new: str) -> bool:
        old_key = str(old or "").strip().casefold()
        try:
            views = cfgmod.load_saved_views()
            index = next(
                (i for i, view in enumerate(views) if view.name.casefold() == old_key),
                -1,
            )
            if index < 0:
                return False
            current = views[index]
            renamed = cfgmod.clean_saved_view(
                cfgmod.SavedView(
                    name=new,
                    origin=current.origin,
                    category=current.category,
                    tags=list(current.tags),
                    tag_match_any=current.tag_match_any,
                    issues=current.issues,
                    status=current.status,
                    runtime=current.runtime,
                    history=current.history,
                    favorites=current.favorites,
                )
            )
            new_key = renamed.name.casefold()
            if any(i != index and view.name.casefold() == new_key for i, view in enumerate(views)):
                return False
            views[index] = renamed
            cfgmod.save_saved_views(views)
            return True
        except Exception as e:
            log.warning("renameView(%s -> %s) failed: %s", old, new, e)
            return False

    @Slot(str, result=list)
    def cloneTargets(self, exclude: str) -> list[list[str]]:
        return library_service.clone_targets(self, exclude)

    @Slot(result=list)
    def pickableGames(self) -> list[list[str]]:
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
    def playStats(self, appid: str) -> dict[str, object]:
        return status_service.play_stats(self, appid)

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
    def allCategories(self) -> list[str]:
        return store_service.all_categories(self)

    @Slot(result="QVariantMap")
    def categoryIcons(self) -> dict[str, str]:
        return store_service.category_icons(self)

    @Slot(result=list)
    def allTags(self) -> list[str]:
        return store_service.all_tags(self)

    @Slot(result="QVariantMap")
    def tagCounts(self) -> dict[str, int]:
        return store_service.tag_counts(self)

    @Slot(result="QVariantMap")
    def tagColors(self) -> dict[str, str]:
        return store_service.tag_colors(self)

    @Slot(str, str, result=str)
    def setTagColor(self, name: str, color: str) -> str:
        return store_service.set_tag_color(self, name, color)

    @Slot(str, str, result=str)
    def renameTag(self, oldName: str, newName: str) -> str:
        return store_service.rename_tag(self, oldName, newName)

    @Slot(str, result=str)
    def deleteTag(self, name: str) -> str:
        return store_service.delete_tag(self, name)

    @Slot(result=str)
    def pruneTags(self) -> str:
        return store_service.prune_tags(self)

    def _reload_categories(self, per_game: list[list[str]]) -> None:
        return store_service.reload_categories(self, per_game)

    def _reload_tags(self, per_game: list[list[str]]) -> None:
        return store_service.reload_tags(self, per_game)

    @Slot(list, list, result=str)
    def applyCategories(self, appids: Iterable[str] | None, rows: Iterable[object] | None) -> str:
        return store_service.apply_categories(self, appids, rows)

    @Slot(list, list, result=str)
    def applyTags(self, appids: Iterable[str] | None, rows: Iterable[object] | None) -> str:
        return store_service.apply_tags(self, appids, rows)

    @Slot(list, result="QVariantMap")
    def tagPresence(self, appids: Iterable[str] | None) -> dict[str, int]:
        return store_service.tag_presence(self, appids)

    @Slot(list, result="QVariantMap")
    def categoryPresence(self, appids: Iterable[str] | None) -> dict[str, int]:
        return store_service.category_presence(self, appids)

    @Slot(result="QVariantMap")
    def categoryCounts(self) -> dict[str, int]:
        return store_service.category_counts(self)

    @Slot(str, result="QVariantList")
    def categoryGameRows(self, name: str) -> list[dict[str, object]]:
        return store_service.category_game_rows(self, name)

    @Slot(str, list, result=str)
    def setCategoryGames(self, name: str, appids: Iterable[str] | None) -> str:
        return store_service.set_category_games(self, name, appids)

    @Slot(str, str)
    def setCategoryIcon(self, name: str, icon: str) -> None:
        return store_service.set_category_icon(self, name, icon)

    @Slot(str, str, result=str)
    def renameCategory(self, oldName: str, newName: str) -> str:
        return store_service.rename_category(self, oldName, newName)

    @Slot(str, result=str)
    def deleteCategory(self, name: str) -> str:
        return store_service.delete_category(self, name)

    @Slot(str, str, str, result=str)
    def storeArtwork(self, appid: str, kind: str, src: str) -> str:
        return artwork_service.store_artwork(self, appid, kind, src)

    @Slot(str, str, str, result=str)
    def storeArtworkUrl(self, appid: str, kind: str, url: str) -> str:
        return artwork_service.store_artwork_url(self, appid, kind, url)

    @Slot()
    def reencodeArtwork(self) -> None:
        return artwork_service.reencode_artwork(self)

    def _upgrade_weak_icon(self, target: str, api_key: str) -> None:
        return artwork_service.upgrade_weak_icon(self, target, api_key)

    def _upgrade_weak_icons_once(self, api_key: str) -> None:
        return artwork_service.upgrade_weak_icons_once(self, api_key)

    @Slot(str, str, result=bool)
    def clearArtwork(self, appid: str, kind: str) -> bool:
        return artwork_service.clear_artwork(self, appid, kind)

    @Slot(result=list)
    def wineTools(self) -> list[list[str]]:
        return runtime_service.wine_tools(self)

    @Slot(result=bool)
    def steamRunning(self) -> bool:
        """Whether a Steam process is alive (mapping writes need it idle)."""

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
        return runtime_service.apply_wine_version(self, appid, tool)

    @Slot(list, result=str)
    def runtimeBulkKind(self, appids: Iterable[str]) -> str:
        return runtime_service.runtime_bulk_kind(self, appids)

    @Slot(list, str, str, str, result=str)
    def applyRuntimeToGames(
        self, appids: Iterable[str], runtime_type: str, tool: str = "", steam_runtime: str = ""
    ) -> str:
        return runtime_service.apply_runtime_bulk(self, appids, runtime_type, tool, steam_runtime)

    @Slot(str, result=str)
    def steamLaunchOptions(self, appid: str) -> str:
        try:
            return steammod.raw_launch_options(appid)
        except Exception:
            return ""

    @Slot(str, result=str)
    def installSteamLaunchOptions(self, appid: str) -> str:
        if self.steamRunning():
            return "Quit Steam First: It Rewrites localconfig.vdf on Exit."
        try:
            ok, detail = steammod.set_launch_options(appid, steammod.TKARCADE_LAUNCH_OPTIONS)
        except Exception as e:
            log.warning("installSteamLaunchOptions(%s) failed: %s", appid, e)
            return f"Could Not Update Steam Launch Options: {e}"
        if not ok:
            return detail
        self._steam_status.pop(appid, None)
        self.refresh()
        return f"Steam Launch Options Set. Backup: {detail}"

    @Slot(str, result=str)
    def removeSteamLaunchOptions(self, appid: str) -> str:
        if self.steamRunning():
            return "Quit Steam First: It Rewrites localconfig.vdf on Exit."
        try:
            status, _options = steammod.launch_options_status(appid)
        except Exception as e:
            log.warning("removeSteamLaunchOptions(%s) probe failed: %s", appid, e)
            return "Could Not Read Steam Launch Options."
        if status != "ok":
            return "Steam Launch Options Lack tkarcade; Nothing Removed."
        try:
            ok, detail = steammod.set_launch_options(
                appid, "", only_value=steammod.TKARCADE_LAUNCH_OPTIONS
            )
        except Exception as e:
            log.warning("removeSteamLaunchOptions(%s) failed: %s", appid, e)
            return f"Could Not Update Steam Launch Options: {e}"
        if not ok:
            return detail
        self._steam_status.pop(appid, None)
        self.refresh()
        return f"Steam Launch Options Removed. Backup: {detail}"

    @Slot(str, str, result=str)
    def ensurePrefix(self, appid: str, target: str = "") -> str:
        return runtime_service.ensure_prefix(self, appid, target)

    @Slot(str, result=str)
    def clearCustomPrefix(self, appid: str) -> str:
        return runtime_service.clear_custom_prefix(self, appid)

    @staticmethod
    def _steam_proton(cfg: cfgmod.GameConfig) -> runtimes.ProtonInstall | None:
        """The Proton install a Steam game launches with (None = unresolved).

        An explicit ``[runtime] tool`` wins; otherwise Steam's own compat
        mapping for the AppID decides, so the answer matches the launch.
        """
        from .. import proton as protonmod

        tool = cfg.runtime.tool.strip() or protonmod.compat_tool_name(cfg.general.appid) or ""
        if not tool:
            return None
        return runtimes.find_proton(tool)

    def _wine_env(self, cfg: cfgmod.GameConfig) -> tuple[Path, str, runtimes.ProtonInstall | None]:
        return runtime_service.wine_env(self, cfg)

    @Slot(str, result="QVariantMap")
    def steamRuntimeState(self, name: str) -> dict[str, object]:
        return runtime_service.steam_runtime_state(self, name)

    @Slot(str, str, result="QVariantMap")
    def installedVerbs(self, appid: str, verbs: str = "") -> dict[str, object]:
        return runtime_service.installed_verbs(self, appid, verbs)

    @Slot(str, result=str)
    def openWinetricksGui(self, appid: str) -> str:
        return runtime_service.open_winetricks_gui(self, appid)

    @Slot()
    def requestVerbCatalog(self) -> None:
        return runtime_service.request_verb_catalog(self)

    @Slot(str, str, result=str)
    def artworkPath(self, appid: str, kind: str) -> str:
        return artwork_service.artwork_path(self, appid, kind)

    @Slot(str, str, str, result=str)
    def effectiveArtwork(self, appid: str, kind: str, source: str = "") -> str:
        return artwork_service.effective_artwork(self, appid, kind, source)

    @Slot(str, str, str, result=str)
    def artworkPreview(self, appid: str, kind: str, source: str = "") -> str:
        return artwork_service.artwork_preview(self, appid, kind, source)

    @Slot(str, str, str, result=str)
    def artworkOrigin(self, appid: str, kind: str, source: str = "") -> str:
        return artwork_service.artwork_origin(self, appid, kind, source)

    @Slot(str, str, result=str)
    def artworkProvider(self, appid: str, source: str = "") -> str:
        return artwork_service.artwork_provider(self, appid, source)

    @Slot(str, str, result="QVariantMap")
    def artworkPanel(self, appid: str, source: str = "") -> dict[str, str]:
        return artwork_service.artwork_panel(self, appid, source)

    @Slot(str, str, result=str)
    def artworkStatus(self, appid: str, source: str = "") -> str:
        return artwork_service.artwork_status(self, appid, source)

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
        return artwork_service.clear_fetched_artwork(self, appid, source)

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
            cfgmod.update(str(appid), functools.partial(_set_igdb_id, ident=ident))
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
            cfgmod.update(str(appid), functools.partial(_set_vndb_id, ident=ident))
        except Exception as e:
            log.warning("store vndb id(%s) failed: %s", appid, e)
        return ident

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
        return artwork_service.fetch_artwork(
            self, appid, provider, source, igdb_id, vndb_id, game_id
        )

    @Slot(str, str, str, str, str, str, "QVariantList", result=str)
    def downloadArtworkChoices(
        self,
        appid: str,
        provider: str = "",
        source: str = "",
        igdb_id: str = "",
        vndb_id: str = "",
        game_id: str = "",
        picks: Iterable[object] | None = None,
    ) -> str:
        return artwork_service.download_artwork_choices(
            self, appid, provider, source, igdb_id, vndb_id, game_id, picks
        )

    @Slot(str, str, bool, result=str)
    def cloneGameTo(self, src: str, dest: str, force: bool) -> str:
        return library_service.clone_game_to(self, src, dest, force)

    @Slot(list, result=str)
    def resetGames(self, appids: Iterable[str] | None) -> str:
        return library_service.reset_games(self, appids)

    @Slot(list, result=str)
    def envToText(self, rows: Iterable[object] | None) -> str:
        """KEY=value lines for the bulk editor."""
        lines: list[str] = []
        for raw_row in rows or []:
            if isinstance(raw_row, dict):
                row = cast("dict[str, object]", raw_row)
                if str(row.get("key", "")).strip():
                    lines.append(f"{str(row['key']).strip()}={row.get('value', '')}")
        return "\n".join(lines)

    @Slot(str, result="QVariantList")
    def textToEnv(self, text: str) -> list[dict[str, str]]:
        """Parse bulk-edit text into [{key, value}] rows."""
        out: list[dict[str, str]] = []
        for line in (text or "").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            if key:
                out.append({"key": key, "value": value})
        return out

    @Slot(result=list)
    def envPresetLabels(self) -> list[str]:
        return runtime_service.env_preset_labels(self)

    @Slot(str, result=str)
    def envPresetName(self, label: str) -> str:
        return runtime_service.env_preset_name(self, label)

    def _proton_flavor(self, appid: str) -> tuple[bool, str]:
        return runtime_service.proton_flavor(self, appid)

    @Slot(str, str, result=str)
    def envPresetMismatch(self, name: str, appid: str) -> str:
        return runtime_service.env_preset_mismatch(self, name, appid)

    @Slot("QVariantList", str, result="QVariantMap")
    def applyEnvPreset(self, rows: Iterable[object] | None, name: str) -> dict[str, object]:
        return runtime_service.apply_env_preset(self, rows, name)

    @Slot(str, result=bool)
    def toolAvailable(self, binary: str) -> bool:
        return runtime_service.tool_available(self, binary)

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
    def exportSelectedTarball(self, path: str, include_artwork: bool, appids: Iterable[str]) -> str:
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

    @Slot(str, bool, result=str)
    def startExportTarball(self, path: str, include_artwork: bool = False) -> str:
        return import_service.start_export(self, path, include_artwork)

    @Slot(str, bool, "QVariantList", result=str)
    def startExportSelectedTarball(
        self, path: str, include_artwork: bool, appids: Iterable[str]
    ) -> str:
        return import_service.start_export(self, path, include_artwork, appids)

    @Slot(str, result=str)
    def importTarball(self, path: str) -> str:
        return import_service.import_tarball(self, path)

    @Slot(str, result=str)
    def startImportTarball(self, path: str) -> str:
        return import_service.start_import(self, path)

    @Slot()
    def restartApp(self) -> None:
        """Relaunch the GUI after the single-instance server releases the name."""
        from PySide6.QtCore import QCoreApplication, QProcess

        args = launchermod.app_command("--gui")
        command = f"sleep 1; exec {shlex.join(args)}"
        log.info("restarting the GUI")
        try:
            result = QProcess.startDetached("/bin/sh", ["-c", command])
            started = result[0] if type(result) is tuple else bool(result)
        except Exception as e:
            log.warning("restart failed: %s", e)
            started = False
        if not started:
            log.warning("restart failed: could not start the new process")
            return
        QCoreApplication.quit()

    @Slot(result=list)
    def stlCandidates(self) -> list[list[str]]:
        return import_service.stl_candidates(self)

    @Slot(list, result=str)
    def importStl(self, appids: Iterable[str]) -> str:
        return import_service.import_stl(self, appids)

    @Slot(result=str)
    def importPredecessor(self) -> str:
        return import_service.import_predecessor(self)

    @Slot(str, result="QVariantMap")
    def libraryCandidates(self, source: str) -> dict[str, object]:
        return import_service.library_candidates(self, source)

    def _library_candidates_data(self, source: str) -> dict[str, object]:
        return import_service.library_candidates_data(self, source)

    @Slot(str)
    def startLibraryCandidates(self, source: str) -> None:
        return import_service.start_library_candidates(self, source)

    @Slot(str, list, result=str)
    def importLibrary(self, source: str, keys: Iterable[str]) -> str:
        return import_service.import_library(self, source, list(keys))

    @Slot(str, list, str, list, result=str)
    def importLibraryProfile(
        self, source: str, keys: Iterable[str], profile: str, groups: Iterable[str]
    ) -> str:
        return settings_service.import_library_profile(self, source, keys, profile, groups)

    @Slot(str, list)
    def startLibraryImport(self, source: str, keys: Iterable[str]) -> None:
        return import_service.start_library_import(self, source, list(keys))

    @Slot(str, list, str, list)
    def startLibraryImportProfile(
        self, source: str, keys: Iterable[str], profile: str, groups: Iterable[str]
    ) -> None:
        return settings_service.start_library_import_profile(self, source, keys, profile, groups)

    def _library_import_worker(
        self, source: str, keys: list[str], profile: str = "", groups: Iterable[str] = ()
    ) -> None:
        return import_service.library_import_worker(self, source, keys, profile, groups)

    @staticmethod
    def _import_profile(profile: str) -> tuple[cfgmod.GameConfig | None, str]:
        return settings_service.import_profile(profile)

    def _library_import_report(
        self, source: str, keys: list[str], profile: str = "", groups: Iterable[str] = ()
    ) -> tuple[str, list[str]]:
        return import_service.library_import_report(self, source, keys, profile, groups)

    @Slot(str, str)
    def refreshDisplayModes(self, provider: str, output: str) -> None:
        return status_service.refresh_display_modes(self, provider, output)

    @Slot(str, str, result=bool)
    def displayModesMatch(self, a: str, b: str) -> bool:
        return status_service.display_modes_match(self, a, b)

    @Slot(result=list)
    def gamescopePresets(self) -> list[str]:
        return runtime_service.gamescope_presets(self)

    @Slot(str, result=str)
    def gamescopePreset(self, name: str) -> str:
        return runtime_service.gamescope_preset(self, name)

    @Slot(result=list)
    def mangohudConfigs(self) -> list[str]:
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
        return cleanup_service.desktop_dir(self)

    @Slot(str, bool, bool, result=str)
    def createShortcut(self, appid: str, in_menu: bool, on_desktop: bool) -> str:
        return cleanup_service.create_shortcut(self, appid, in_menu, on_desktop)

    @Slot("QVariantList", result="QVariantList")
    def localGameIds(self, appids: Iterable[str]) -> list[str]:
        """Selected IDs that are local games (shortcut targets)."""
        return [
            str(appid)
            for appid in appids
            if str(appid or "").strip() and not steammod.is_steam_id(str(appid))
        ]

    @Slot("QVariantList", bool, bool, result=str)
    def createShortcuts(self, appids: Iterable[str], in_menu: bool, on_desktop: bool) -> str:
        return cleanup_service.create_shortcuts(self, appids, in_menu, on_desktop)

    @Slot("QVariantList", bool, bool, result=str)
    def removeShortcuts(self, appids: Iterable[str], in_menu: bool, on_desktop: bool) -> str:
        return cleanup_service.remove_shortcuts(self, appids, in_menu, on_desktop)

    @Slot(str, result="QVariantMap")
    def shortcutState(self, appid: str) -> dict[str, object]:
        return cleanup_service.shortcut_state(self, appid)

    @Slot("QVariantList", result="QVariantMap")
    def shortcutStateMany(self, appids: Iterable[str]) -> dict[str, object]:
        return cleanup_service.shortcut_state_many(self, appids)

    @Slot(str, bool, bool, result=str)
    def removeShortcut(self, appid: str, in_menu: bool, on_desktop: bool) -> str:
        return cleanup_service.remove_shortcut(self, appid, in_menu, on_desktop)

    def _migrate_shortcuts(self, old: str, new: str, state: dict[str, object]) -> None:
        return cleanup_service.migrate_shortcuts(self, old, new, state)

    def _refresh_shortcut_names(self, appid: str) -> None:
        return cleanup_service.refresh_shortcut_names(self, appid)

    def _remove_all_shortcuts(self, appid: str) -> None:
        return cleanup_service.remove_all_shortcuts(self, appid)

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

    @staticmethod
    def _saves_name(appid: str, name_override: str, game_name: str) -> str:
        """Ludusavi's name lookup input: override, else the game/Steam name."""
        from ..backends import ludusavi as lumod

        if not game_name and not steammod.is_steam_id(appid):
            try:
                game_name = cfgmod.load(appid).general.name
            except Exception:
                game_name = ""
        return lumod.effective_name(appid, name_override, game_name)

    def _coverage_worker(self, appid: str, name_override: str, game_name: str = "") -> None:
        from ..backends import ludusavi as lumod

        try:
            status, detail = lumod.check_coverage(
                appid, self._saves_name(appid, name_override, game_name)
            )
        except Exception as e:  # backends must never break the dialog
            status, detail = "unavailable", str(e)
        self.coverageFinished.emit(status, detail)

    @Slot(str, str, str)
    def backupSaves(self, appid: str, name_override: str = "", game_name: str = "") -> None:
        """Run a manual Ludusavi backup off the GUI thread."""
        threading.Thread(
            target=self._saves_worker,
            args=("backup", appid, name_override, game_name),
            daemon=True,
        ).start()

    @Slot(str, str, str)
    def restoreSaves(self, appid: str, name_override: str = "", game_name: str = "") -> None:
        """Run a manual Ludusavi restore off the GUI thread."""
        threading.Thread(
            target=self._saves_worker,
            args=("restore", appid, name_override, game_name),
            daemon=True,
        ).start()

    @Slot(str, str, str)
    def previewRestoreSaves(self, appid: str, name_override: str = "", game_name: str = "") -> None:
        """Preview what a restore would touch, then emit savesRestorePreview."""
        threading.Thread(
            target=self._restore_preview_worker,
            args=(appid, name_override, game_name),
            daemon=True,
        ).start()

    def _saves_worker(self, action: str, appid: str, name_override: str, game_name: str) -> None:
        from ..backends import ludusavi as lumod

        try:
            name = self._saves_name(appid, name_override, game_name)
            if action == "backup":
                message = lumod.backup_game(appid, name)
            else:
                message = lumod.restore_game(appid, name)
        except Exception as e:
            message = str(e)
        self.savesActionFinished.emit(action, message)

    def _restore_preview_worker(self, appid: str, name_override: str, game_name: str) -> None:
        from ..backends import ludusavi as lumod

        try:
            count, total, error = lumod.restore_preview(
                appid, self._saves_name(appid, name_override, game_name)
            )
        except Exception as e:
            count, total, error = 0, 0, str(e)
        self.savesRestorePreview.emit(count, total, error)

    @Slot(list, result=str)
    def iconName(self, candidates: Iterable[str] | None) -> str:
        """First candidate the icon theme ships (theme-relative icons)."""
        from PySide6.QtGui import QIcon

        try:
            for name in candidates or []:
                if name and QIcon.hasThemeIcon(str(name)):
                    return str(name)
        except Exception:
            pass
        try:
            return str((list(candidates) if candidates else [""])[0])
        except Exception:
            return ""

    def _draft_cfg(self, appid: str, values: Mapping[str, object] | None) -> cfgmod.GameConfig:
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
    def previewCommand(self, appid: str, values: Mapping[str, object] | None) -> dict[str, object]:
        """Launch command preview for dialog (unsaved) state."""
        try:
            cfg = self._draft_cfg(appid, values)
            cmd, _env, warnings = launchermod.build_final_command(cfg, ["%command%"], prepare=False)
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
    def diffDefaults(self, appid: str, values: Mapping[str, object] | None) -> str:
        return library_service.diff_defaults(self, appid, values)

    @staticmethod
    def _dep_prefix_entry(cfg: cfgmod.GameConfig) -> dict[str, object]:
        return runtime_service.dep_prefix_entry(cfg)

    @staticmethod
    def _dep_path_entries(cfg: cfgmod.GameConfig) -> list[dict[str, object]]:
        return status_service.dep_path_entries(cfg)

    @staticmethod
    def _dep_tool_entries(cfg: cfgmod.GameConfig) -> list[dict[str, object]]:
        return runtime_service.dep_tool_entries(cfg)

    @staticmethod
    def _steam_options_entry(options: str) -> dict[str, object]:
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
    def dependencyStatus(
        self, appid: str, values: Mapping[str, object] | None, check_steam: bool = False
    ) -> list[dict[str, object]]:
        return status_service.dependency_status(self, appid, values, check_steam)

    @Slot(str, result="QVariantMap")
    @Slot(str, str, result="QVariantMap")
    def protonDBInfo(self, appid: str, target: str = "") -> dict[str, object]:
        return status_service.proton_db_info(self, appid, target)

    @Slot(str, result=bool)
    @Slot(str, str, result=bool)
    def openProtonDB(self, appid: str, target: str = "") -> bool:
        return status_service.open_proton_db(self, appid, target)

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
        return "Copied to Clipboard."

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
        return runtime_service.prefix_dir(self, appid)

    @Slot(str, result="QVariantMap")
    def contextActions(self, appid: str) -> dict[str, object]:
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
    def runtimeOptions(self, appid: str) -> dict[str, object]:
        return runtime_service.runtime_options(self, appid)

    @Slot(result=list)
    def protonVersionRows(self) -> list[dict[str, object]]:
        return runtime_service.proton_version_rows(self)

    @Slot(str, result=str)
    def setProtonDefault(self, name: str) -> str:
        return runtime_service.set_proton_default(self, name)

    @Slot(result=str)
    def openProtonManager(self) -> str:
        return runtime_service.open_proton_manager(self)

    @Slot(result=list)
    def wineVersionRows(self) -> list[dict[str, object]]:
        return runtime_service.wine_version_rows(self)

    @Slot(str, result=str)
    def addWineVersion(self, path: str) -> str:
        return runtime_service.add_wine_version(self, path)

    @Slot(str, result=str)
    def removeWineVersion(self, name: str) -> str:
        return runtime_service.remove_wine_version(self, name)

    @Slot(str, str, result=str)
    def renameWineVersion(self, name: str, new_name: str) -> str:
        return runtime_service.rename_wine_version(self, name, new_name)

    @Slot(str, result=str)
    def setWineDefault(self, name: str) -> str:
        return runtime_service.set_wine_default(self, name)

    @staticmethod
    def _prefix_users(prefs: cfgmod.Preferences) -> dict[str, list[str]]:
        return runtime_service.prefix_users(prefs)

    @Slot(str, str, str, str, bool, result="QVariantMap")
    def prefixNameState(
        self, appid: str, name: str, path: str = "", game_name: str = "", exact: bool = False
    ) -> dict[str, object]:
        return runtime_service.prefix_name_state(self, appid, name, path, game_name, exact)

    @Slot(str, str, result="QVariantList")
    def prefixChoices(self, appid: str, base: str = "") -> list[dict[str, object]]:
        return runtime_service.prefix_choices(self, appid, base)

    @Slot(str, result="QVariantMap")
    def graphicsState(self, appid: str) -> dict[str, object]:
        return runtime_service.graphics_state(self, appid)

    @Slot(str, result=str)
    def removeGraphics(self, appid: str) -> str:
        return runtime_service.remove_graphics(self, appid)

    @Slot(result="QVariantMap")
    def runtimeArchiveDirs(self) -> dict[str, str]:
        return runtime_service.runtime_archive_dirs(self)

    @Slot(str, result="QVariantList")
    def runtimeVersions(self, kind: str) -> list[dict[str, object]]:
        return runtime_service.runtime_versions(self, kind)

    @Slot(str, result=str)
    def graphicsSource(self, kind: str) -> str:
        return runtime_service.graphics_source(self, kind)

    @Slot(str, str, str, result=str)
    def setGraphicsSource(self, kind: str, source: str, repo: str = "") -> str:
        return runtime_service.set_graphics_source(self, kind, source, repo)

    @Slot(str, str, result=str)
    def setGraphicsDefault(self, kind: str, name: str) -> str:
        return runtime_service.set_graphics_default(self, kind, name)

    @Slot(str, result=list)
    def graphicsFolders(self, kind: str) -> list[str]:
        return runtime_service.graphics_folders(self, kind)

    @Slot(str, str, result=str)
    def addGraphicsFolder(self, kind: str, path: str) -> str:
        return runtime_service.add_graphics_folder(self, kind, path)

    @Slot(str, str, result=str)
    def removeGraphicsFolder(self, kind: str, path: str) -> str:
        return runtime_service.remove_graphics_folder(self, kind, path)

    @Slot(str)
    def fetchRuntimeReleases(self, kind: str) -> None:
        return runtime_service.fetch_runtime_releases(self, kind)

    @Slot(str)
    def downloadLatestGraphics(self, kind: str) -> None:
        return runtime_service.download_latest_graphics(self, kind)

    @Slot(str, "QVariantMap")
    def installRuntimeRelease(self, kind: str, asset: object) -> None:
        return runtime_service.install_runtime_release(self, kind, asset)

    @Slot(str, str)
    def installRuntimeFromUrl(self, kind: str, url: str) -> None:
        return runtime_service.install_runtime_from_url(self, kind, url)

    @Slot(str, str)
    def installRuntimeFromFile(self, kind: str, path: str) -> None:
        return runtime_service.install_runtime_from_file(self, kind, path)

    @Slot(str, str, result=str)
    def removeRuntimeVersion(self, kind: str, name: str) -> str:
        return runtime_service.remove_runtime_version(self, kind, name)

    @Slot(str, result=str)
    def shaderDir(self, appid: str) -> str:
        return status_service.shader_dir(self, appid)

    @Slot(str, bool, result=str)
    def prefixSize(self, appid: str, refresh: bool = False) -> str:
        return status_service.prefix_size(self, appid, refresh)

    @Slot(str, bool, result=str)
    def installSize(self, appid: str, refresh: bool = False) -> str:
        return status_service.install_size(self, appid, refresh)

    @Slot(result="QVariantList")
    def prefixOverview(self) -> list[dict[str, object]]:
        """Last known managed prefixes; every call re-walks in background."""
        if not self._prefix_overview_busy:
            self._prefix_overview_busy = True
            threading.Thread(target=self._prefix_overview_worker, daemon=True).start()
        return list(self._prefix_overview)

    def _prefix_overview_worker(self) -> None:
        try:
            rows = status_service.prefix_overview(self)
        except Exception as e:
            log.warning("prefixOverview failed: %s", e)
            rows = []
        self._prefix_overview = rows
        self._prefix_overview_busy = False
        try:
            self.prefixOverviewReady.emit(rows)
        except Exception:
            pass

    @Slot(str, result=str)
    def shaderSize(self, appid: str) -> str:
        return status_service.shader_size(self, appid)

    @Slot(str, result=bool)
    def openPath(self, path: str) -> bool:
        """Open a folder with the desktop default app, with fallbacks."""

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
        return status_service.clear_shader_cache(self, appid)

    @Slot(str, result=list)
    def validateGame(self, appid: str) -> list[str]:
        """Validation issues for one game (same checks as --validate)."""
        from ..launcher import validate_game

        try:
            return list(validate_game(appid))
        except Exception as e:
            return [str(e)]

    @Slot(str, result="QVariantMap")
    def validateReport(self, appid: str) -> dict[str, object]:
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

    @Slot(str, result="QVariantList")
    def paletteSearch(self, query: str) -> list[dict[str, object]]:
        """Command palette entries: action ids first, then matching games."""
        actions = (
            "preferences",
            "add",
            "import",
            "validateAll",
            "reload",
            "viewList",
            "viewCards",
            "infoPanel",
            "copyLaunch",
            "copyDiagnostics",
            "openLogs",
            "advancedFilters",
            "saveFilter",
            "manageViews",
            "importCollections",
        )
        out: list[dict[str, object]] = [
            {"kind": "action", "id": action, "label": "", "detail": ""} for action in actions
        ]
        try:
            out.extend(
                {"kind": "action", "id": f"view:{view.name}", "label": "", "detail": ""}
                for view in cfgmod.load_saved_views()
            )
        except Exception as e:
            log.debug("palette saved views failed: %s", e)
        try:
            out.extend(
                {
                    "kind": "action",
                    "id": f"collection:{item.key}",
                    "label": "",
                    "detail": "",
                }
                for item in cfgmod.load_imported_collections()
            )
        except Exception as e:
            log.debug("palette collections failed: %s", e)
        from .filter import parse_query, query_matches

        text = str(query or "").strip()
        parsed_query = parse_query(text)
        games = 0
        for row_index, row in enumerate(self._rows):
            appid = str(row[0])
            name = str(row[1] or appid)
            if text:
                item_index = self.index(row_index, 0)
                if not query_matches(
                    parsed_query,
                    appid,
                    lambda role, idx=item_index: self.data(idx, role),
                ):
                    continue
            out.append({"kind": "game", "id": appid, "label": name, "detail": appid})
            games += 1
            if games >= 30:
                break
        return out

    @Slot(str, result=str)
    def diagnosticsText(self, appid: str = "") -> str:
        """Clipboard-friendly report: app, system, tools, logs and validate."""
        import platform
        import sys

        from .. import __version__

        appid = str(appid or "").strip()
        desktop = " ".join(
            p
            for p in (
                os.environ.get("XDG_CURRENT_DESKTOP", ""),
                os.environ.get("DESKTOP_SESSION", ""),
            )
            if p
        )
        lines = [
            f"TKArcade {__version__}",
            f"OS: {platform.platform()}",
            f"Python: {sys.version.split()[0]}",
            f"Desktop: {desktop or 'unknown'} ({os.environ.get('XDG_SESSION_TYPE', '?')})",
        ]
        tools = (
            "ludusavi",
            "gamescope",
            "mangohud",
            "gamemoderun",
            "protontricks",
            "umu-run",
            "wine",
            "steam",
        )
        lines.append(
            "Tools: " + ", ".join(f"{t}={'ok' if shutil.which(t) else 'missing'}" for t in tools)
        )
        if appid:
            lines.append(f"Game: {appid} ({self._display_name(appid)})")
            try:
                report = self.validateReport(appid)
                issues = [str(i) for i in cast("list[object]", report.get("issues") or [])]
                lines.append("Validate: " + ("; ".join(issues) if issues else "ok"))
            except Exception as e:
                lines.append(f"Validate: failed to build ({e})")
            try:
                text = xdg.game_log_file(appid).read_text(encoding="utf-8", errors="replace")
                tail = text.splitlines()[-15:]
                lines.append(f"Game log ({len(tail)} last lines):")
                lines.extend(tail)
            except OSError:
                lines.append("Game log: not found")
        try:
            text = xdg.log_file().read_text(encoding="utf-8", errors="replace")
            tail = text.splitlines()[-20:]
            lines.append(f"Launcher log ({len(tail)} last lines):")
            lines.extend(tail)
        except OSError:
            lines.append("Launcher log: not found")
        return "\n".join(lines)

    @Slot(str, result="QVariantMap")
    def launchPreview(self, appid: str) -> dict[str, object]:
        """Final command/env/warnings for the Preview Launch dialog."""
        try:
            return launchermod.preview_launch(appid)
        except Exception as e:
            log.warning("launchPreview(%s) failed: %s", appid, e)
            return {
                "appid": appid,
                "name": "",
                "code": 1,
                "final": "",
                "env": {},
                "warnings": [str(e)],
            }

    @Slot(result="QVariantList")
    def validateAllReports(self) -> list[dict[str, object]]:
        """Every configured game with issues, for the whole-library report."""
        reports: list[dict[str, object]] = []
        for appid in cfgmod.list_appids():
            if not self._is_app_visible(appid):
                continue
            prefix = f"{appid}: "
            issues = [
                message.removeprefix(prefix) for _severity, message in self._issue_report(appid)
            ]
            if issues:
                reports.append({"id": appid, "name": self._display_name(appid), "issues": issues})
        return reports

    @Slot(str, result=int)
    def clearHistory(self, appid: str) -> int:
        return status_service.clear_history(self, appid)

    @Slot(result=bool)
    def clearAllHistory(self) -> bool:
        return status_service.clear_all_history(self)

    @Slot(list, result=list)
    def gameNames(self, appids: Iterable[str]) -> list[str]:
        """Display names for AppIDs (dialog labels)."""
        names = self._all_names()
        return [names.get(str(a), str(a)) for a in appids]

    @Slot(result=list)
    def uninstalledGames(self) -> list[str]:
        """Configured games whose install is gone (hamburger cleanup)."""
        from ..launcher import missing_install

        ids: list[str] = []
        for appid in cfgmod.list_appids():
            if not self._is_app_visible(appid):
                continue
            try:
                if missing_install(appid):
                    ids.append(appid)
            except Exception:
                continue
        return ids

    @Slot(list, result=str)
    def removeGames(self, appids: Iterable[str]) -> str:
        return library_service.remove_games(self, appids)

    def _resolved_prefix(self, appid: str) -> Path | None:
        return runtime_service.resolved_prefix(self, appid)

    def _live_prefixes(self) -> set[str]:
        return runtime_service.live_prefixes(self)

    @Slot(result=list)
    def orphanedLeftovers(self) -> list[dict[str, object]]:
        return cleanup_service.orphaned_leftovers(self)

    @Slot(list, result=list)
    def leftoverData(self, appids: Iterable[str]) -> list[dict[str, object]]:
        return cleanup_service.leftover_data(self, appids)

    def _owned_prefix_target(self, appid: str, live_prefixes: set[str]) -> str:
        return runtime_service.owned_prefix_target(self, appid, live_prefixes)

    @Slot(list, bool, result=int)
    def cleanLeftovers(self, appids: Iterable[str], delete_prefixes: bool = False) -> int:
        return cleanup_service.clean_leftovers(self, appids, delete_prefixes)

    @Slot(result=list)
    def trashedGames(self) -> list[dict[str, object]]:
        try:
            return cfgmod.trashed_games()
        except Exception as e:
            log.warning("trashedGames failed: %s", e)
            return []

    @Slot(list, "QVariantMap", result=str)
    def bulkEdit(self, appids: Iterable[str], values: Mapping[str, object] | None) -> str:
        return library_service.bulk_edit(self, appids, values)

    @Slot(str, result=str)
    def restoreTrashedGame(self, file: str) -> str:
        try:
            msg = cfgmod.restore_trashed_game(file)
        except Exception as e:
            log.warning("restoreTrashedGame(%s) failed: %s", file, e)
            msg = "Could Not Restore the Game."
        if msg == "":
            self.refresh()
        return msg

    @Slot(str, result="QVariantList")
    def configHistory(self, appid: str) -> list[dict[str, object]]:
        try:
            return config_history.list_versions(appid)
        except Exception as e:
            log.warning("configHistory(%s) failed: %s", appid, e)
            return []

    @Slot(str, str, result=str)
    def configHistoryDiff(self, appid: str, name: str) -> str:
        try:
            return config_history.diff_version(appid, name)
        except Exception as e:
            log.warning("configHistoryDiff(%s) failed: %s", appid, e)
            return ""

    @Slot(str, str, result=str)
    def restoreConfigVersion(self, appid: str, name: str) -> str:
        try:
            msg = config_history.restore(appid, name)
        except Exception as e:
            log.warning("restoreConfigVersion(%s) failed: %s", appid, e)
            msg = "Could Not Restore the Version."
        if msg == "":
            self.refresh()
            self.configRestored.emit(appid)
        return msg

    @Slot(result=int)
    def emptyTrash(self) -> int:
        try:
            return cfgmod.empty_trash()
        except Exception as e:
            log.warning("emptyTrash failed: %s", e)
            return 0

    @Slot(result="QVariantMap")
    def importBackupInfo(self) -> dict[str, object]:
        try:
            count, total = cfgmod.import_backup_info()
        except Exception:
            count, total = 0, 0
        return {"count": count, "bytes": total}

    @Slot(result="QVariantMap")
    def cacheInfo(self) -> dict[str, int]:
        return cleanup_service.cache_info(self)

    @Slot(result=int)
    def clearImportBackups(self) -> int:
        try:
            return cfgmod.clear_import_backups()
        except Exception as e:
            log.warning("clearImportBackups failed: %s", e)
            return 0

    prefixCleared = Signal(str, str)
    #: Rows for the Prefixes dialog after the background walk.
    prefixOverviewReady = Signal(list)
    #: (rows, hint) after a folder scan worker completes.
    folderScanReady = Signal(list, str)
    #: (appid) after a stored config version was restored over the live file.
    configRestored = Signal(str)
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
    artworkGallery = Signal(str, dict)
    #: (appid, igdb_id) when an explicit art action resolved the IGDB
    #: game; the open dialog writes the draft identity back.
    igdbResolved = Signal(str, str)
    #: (appid, vndb_id) when an explicit art action resolved the visual
    #: novel; the open dialog writes the draft identity back.
    vndbResolved = Signal(str, str)
    #: (appid, [{"id", "name", "provider"}, ...]) when a title search
    #: needs a choice; provider is "sgdb", "igdb" or "vndb".
    artworkChoices = Signal(str, list)
    #: (appid, kind, error) after a stored artwork image, from a pasted
    #: URL or a picked file (`.exe` included); error is "", "network",
    #: "not-image", "no-icon", "too-large", "huge", "large" (stored with a
    #: warning) or "save".
    artworkStored = Signal(str, str, str)
    #: Summary line after Re-encode Existing Artwork.
    artworkReencoded = Signal(str)
    #: (appid, fields) after Download Metadata; fields is the empty map
    #: when the provider has no target or answered nothing.
    metadataFetched = Signal(str, dict)
    #: (appid, rows) when a title search needs a pick: rows are
    #: [{"id": "v2002", "name": "STEINS;GATE (2009)"}, ...].
    metadataChoices = Signal(str, list)
    #: (appid, target, rows) with a provider's release list for the picker:
    #: rows are [{"id": "r1234", "name": ..., "detail": ..., "langs": [...]}].
    metadataReleases = Signal(str, str, list)

    def _clean_prefixes_worker(self, touched: set[str], prefixes: list[tuple[str, str]]) -> None:
        return runtime_service.clean_prefixes_worker(self, touched, prefixes)

    @Slot()
    def fetchMissing(self) -> None:
        return artwork_service.fetch_missing(self)

    def _fetch_async(self, appids: Iterable[str] | None = None, enrich: bool = False) -> None:
        return artwork_service.fetch_async(self, appids, enrich)

    def _fetch_worker(self, appids: Iterable[str] | None = None, enrich: bool = False) -> None:
        return artwork_service.fetch_worker(self, appids, enrich)

    def _fetch_game(self, appid: str, api_key: str, default: str, enrich: bool) -> None:
        return artwork_service.fetch_game(self, appid, api_key, default, enrich)

    def _refresh_protondb(self, appid: str, target: str) -> None:
        return status_service.refresh_protondb(self, appid, target)

    @Slot(str, str, str, str)
    def fetchMetadata(
        self, appid: str, provider: str = "steam", target: str = "", release: str = ""
    ) -> None:
        metadata_service.fetch_metadata(self, appid, provider, target, release)

    @Slot(str, str, str)
    def fetchReleases(self, appid: str, provider: str = "vndb", target: str = "") -> None:
        metadata_service.fetch_releases(self, appid, provider, target)

    @Slot(str, str, str)
    def searchMetadata(self, appid: str, provider: str, title: str = "") -> None:
        metadata_service.search_metadata(self, appid, provider, title)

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
    def _known_year(cfg: cfgmod.GameConfig) -> str:
        """The release year the config states, in its date or its name."""
        date = str(cfg.metadata.date or "").strip()
        if re.match(r"\d{4}", date):
            return date[:4]
        match = re.search(r"\b(?:19|20)\d{2}\b", cfg.general.name)
        return match.group(0) if match else ""

    @Slot(list, str)
    def resolveMetadataBatch(self, appids: Iterable[str] | None, source: str = "vndb") -> None:
        metadata_service.resolve_metadata_batch(self, appids, source)

    @Slot(int, result="QVariantMap")
    def batchMetadataRow(self, index: int) -> dict[str, object]:
        return metadata_service.batch_metadata_row(self, index)

    @Slot()
    def cancelMetadataBatch(self) -> None:
        """Stop a running batch between games; resolved rows stay usable."""
        self._batch_cancel = True

    @Slot(list, result=str)
    def applyMetadataBatch(self, rows: Iterable[object] | None) -> str:
        return metadata_service.apply_metadata_batch(self, rows)

    def _metadata_worker(self, appid: str, provider: str, target: str, release: str = "") -> None:
        metadata_service.metadata_worker(self, appid, provider, target, release)

    def _metadata_releases_worker(self, appid: str, provider: str, target: str) -> None:
        metadata_service.metadata_releases_worker(self, appid, provider, target)

    def _metadata_search_worker(self, appid: str, provider: str, query: str) -> None:
        metadata_service.metadata_search_worker(self, appid, provider, query)

    def _metadata_batch_row(self, appid: str, source: str) -> dict[str, object]:
        return metadata_service.metadata_batch_row(self, appid, source)

    def _metadata_batch_worker(self, ids: list[str], source: str, generation: int) -> None:
        metadata_service.metadata_batch_worker(self, ids, source, generation)

    @Slot(result=list)
    def itchCandidates(self) -> list[dict[str, object]]:
        return import_service.itch_candidates(self)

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
    def itchDraft(self, store_id: str) -> dict[str, object]:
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
    def scanCandidates(self) -> list[list[str]]:
        return import_service.scan_candidates(self)

    @Slot(list, result=str)
    def addSteamGames(self, appids: Iterable[str]) -> str:
        return library_service.add_steam_games(self, appids)

    @Slot(str, int, list, result=str)
    def scanFolder(self, folder: str, depth: int = 2, kinds: Iterable[str] | None = None) -> str:
        """Start a folder scan off the GUI thread; '' or an error message."""
        path = str(folder or "").strip()
        if not path:
            return "Choose a Folder First."
        if not os.path.isdir(os.path.expanduser(path)):
            return "Folder Not Found."
        wanted = tuple(
            str(kind) for kind in (kinds if kinds is not None else ("native", "windows"))
        )
        if not wanted:
            return "Choose at Least One Game Type."
        if self._folder_scan_busy:
            return "A Scan Is Already Running."
        self._folder_scan_busy = True
        threading.Thread(
            target=self._folder_scan_worker,
            args=(path, int(depth), wanted),
            daemon=True,
        ).start()
        return ""

    def _folder_scan_worker(
        self, folder: str, depth: int, kinds: Iterable[str] | None = None
    ) -> None:
        from .. import folder_scan as scanmod

        rows: list[dict[str, object]] = []
        hint = ""
        try:
            try:
                browser = cfgmod.load_preferences().web_browser.strip()
            except Exception:
                browser = ""
            rows = scanmod.scan_folder(folder, depth, browser, kinds)
            if not rows:
                hint = "No Games Found in This Folder."
            elif len(rows) >= scanmod.MAX_CANDIDATES:
                hint = f"Showing the First {scanmod.MAX_CANDIDATES} Games."
        except Exception as e:
            log.warning("scanFolder(%s) failed: %s", folder, e)
            hint = "Could Not Scan the Folder."
            rows = []
        self._folder_scan_busy = False
        try:
            self.folderScanReady.emit(rows, hint)
        except Exception:
            pass

    @Slot(list, str, result=str)
    def addScannedGames(self, rows: Iterable[Mapping[str, object]], profile: str = "") -> str:
        return library_service.add_scanned_games(self, rows, profile)

    @Slot(str, result="QVariantMap")
    def newLocalDraft(self, profile: str = "") -> dict[str, object]:
        return library_service.new_local_draft(self, profile)

    @Slot(result=list)
    def historySummary(self) -> list[dict[str, object]]:
        return status_service.history_summary(self)

    @Slot(result=str)
    def openLudusavi(self) -> str:
        """Launch Ludusavi; returns '' or the warning/status message."""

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

    def _kick_issues_worker(self) -> None:
        """Warm the validation cache in chunks after a refresh.

        Validation probes tools and files per game. Computing a few
        reports per event-loop turn keeps the window responsive while
        warming every row, instead of the delegates and the issues
        filter paying for all of them in one paint. Chunking on this
        thread, not a worker thread, keeps every Qt call on the thread
        that owns the model — and in-process model churn (tests) never
        leaves a stray thread validating against a later fixture.
        """
        if self._closing or self._issues_busy or not self._rows:
            return
        warm: list[str] = []
        for row in self._rows:
            appid = str(row[0])
            cached = self._issues_cache.get(appid)
            if cached is None or cached[0] != _issue_key(appid):
                warm.append(appid)
        if not warm:
            return
        self._issues_busy = True
        self._warm_ids = warm
        self._warm_timer.start(0)

    def _warm_issues_step(self) -> None:
        """Compute the next few validation reports, then reschedule."""
        if self._closing:
            self._issues_busy = False
            self._warm_ids = []
            return
        chunk, self._warm_ids = self._warm_ids[:5], self._warm_ids[5:]
        for appid in chunk:
            self._issue_report(appid)
        if self._warm_ids:
            self._warm_timer.start(0)
            return
        self._issues_busy = False
        if self._rows:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self._rows) - 1, self.columnCount() - 1),
                [GameListModel.IssueLevelRole, GameListModel.IssuesTipRole],
            )
            self.refreshed.emit()

    def _issue_report(self, appid: str, wait: bool = True) -> list[tuple[str, str]]:
        # Validation reads the game's TOML and the preferences (layer
        # defaults, tool paths); a change in either invalidates the result.
        # A profile file edited on disk waits for Reload. With wait=False
        # a cold miss kicks the chunked warming and reads as no issues
        # until it lands, so paints and the filter never block on probes.
        key = _issue_key(appid)
        cached = self._issues_cache.get(appid)
        if cached is not None and cached[0] == key:
            return cached[1]
        if not wait:
            self._kick_issues_worker()
            return []
        from ..launcher import validate_issues

        try:
            report = list(validate_issues(appid))
        except Exception as e:
            report = [("error", str(e))]
        self._issues_cache[appid] = (key, report)
        return report

    def cached_issue_report(self, appid: str) -> list[tuple[str, str]]:
        """Cache-only validation report for the filter proxy (never blocks)."""
        return self._issue_report(appid, wait=False)

    def _issue_level(self, appid: str) -> str:
        levels = {severity for severity, _message in self._issue_report(appid, wait=False)}
        if "error" in levels:
            return "error"
        return "warning" if "warning" in levels else ""

    def _issue_tip(self, appid: str) -> str:
        prefix = f"{appid}: "
        return "\n".join(
            f"{severity.capitalize()}: {message.removeprefix(prefix)}"
            for severity, message in self._issue_report(appid, wait=False)
        )

    @Slot(str, result=list)
    def gameIssues(self, appid: str) -> list[str]:
        """Validation issues for one game (sync on a cold cache)."""
        return [message for _severity, message in self._issue_report(appid)]

    @Slot(result="QVariantList")
    def ageRatingGroups(self) -> list[dict[str, object]]:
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
        global _symbol_font_family
        if _symbol_font_family is None:
            from PySide6.QtGui import QFontDatabase

            installed = set(QFontDatabase.families())
            _symbol_font_family = next((name for name in SYMBOL_FONTS if name in installed), "")
        return _symbol_font_family

    @Slot(result="QVariantMap")
    def loadPrefs(self) -> dict[str, object]:
        return settings_service.load_prefs(self)

    @Slot(str, str, int, result=bool)
    def saveLibraryView(self, view: str, list_art: str, columns: int) -> bool:
        return settings_service.save_library_view(self, view, list_art, columns)

    @Slot("QVariantMap", result=bool)
    def savePrefs(self, values: Mapping[str, object] | None) -> bool:
        return settings_service.save_prefs(self, values)

    @Slot(str, int, result=str)
    def artworkFormatDescription(self, choice: str, quality: int) -> str:
        return artwork_service.artwork_format_description(self, choice, quality)

    @Slot(result=list)
    def audioSinks(self) -> list[list[str]]:
        """[[name, label]] output sinks for the audio picker."""
        from ..backends import audio as aubackend

        try:
            return [[n, desc or n] for n, desc in aubackend.list_sinks()]
        except Exception:
            return []

    @Slot(result=list)
    def languageOptions(self) -> list[list[str]]:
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
    def trayRecentGames(self) -> list[list[str]]:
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
        out: list[list[str]] = []
        for row in (self.historySummary() or [])[:limit]:
            try:
                out.append([str(row["appid"]), f"{row['name']} ({row['total']})"])
            except (KeyError, TypeError):
                continue
        return out

    @Slot(result=bool)
    def trayDefaultsAvailable(self) -> bool:
        """Whether a Global Defaults entry was registered (tray menu)."""
        return "defaults" in self.tray_actions

    @Slot(str)
    def trayAction(self, name: str) -> None:
        """Run a tray entry: a registered action, or "play:<appid>"."""
        action = str(name or "")
        if action.startswith("play:"):
            self.play(action[len("play:") :])
            return
        handler = self.tray_actions.get(action)
        if handler is None:
            return
        try:
            handler()
        except Exception as e:
            log.warning("tray action %s failed: %s", action, e)

    @Slot(QObject)
    def watchQuitKeys(self, window: QObject) -> None:
        """Install the Ctrl+Q filter on a top-level window (best effort)."""
        try:
            window.installEventFilter(self._quit_filter)
        except Exception as e:
            log.warning("watchQuitKeys failed: %s", e)

    @Slot(QObject)
    def watchDialogKeys(self, window: QObject) -> None:
        """Ctrl+Q, Escape-to-cancel and Enter-to-accept on a dialog window.

        `watchQuitKeys` stays for the main window: Escape must never close
        the shell. This is for the separate dialog `Window`s, where Escape
        cancels like the widgets QDialog reject() and a close runs each
        dialog's own onClosing (settings, picker and pre-launch report
        their cancel outcome there). Enter is routed only while a popup of
        the window is open (the body's own Keys handler owns the rest).
        """
        try:
            window.installEventFilter(self._quit_filter)
            window.installEventFilter(self._dialog_key_filter)
        except Exception as e:
            log.warning("watchDialogKeys failed: %s", e)

    @Slot(QObject, list)
    def pressDefault(self, window: QObject, names: Iterable[str] | None) -> None:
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

    @Slot(result=bool)
    def hideOnGameStart(self) -> bool:
        """Close-to-tray on game start: hide while a tracked game runs."""
        try:
            return bool(cfgmod.load_preferences().close_to_tray_on_game_start) and self._tray_active
        except Exception:
            return False

    @Slot(result=str)
    def drawerMode(self) -> str:
        return settings_service.drawer_mode(self)

    @Slot(str)
    def saveDrawerMode(self, mode: str) -> None:
        return settings_service.save_drawer_mode(self, mode)

    @Slot(result=bool)
    def drawerCollapsed(self) -> bool:
        return settings_service.drawer_collapsed(self)

    @Slot(bool)
    def saveDrawerCollapsed(self, collapsed: bool) -> None:
        return settings_service.save_drawer_collapsed(self, collapsed)

    @Slot(result=int)
    def drawerWidth(self) -> int:
        return settings_service.drawer_width(self)

    @Slot(int)
    def saveDrawerWidth(self, units: int) -> None:
        return settings_service.save_drawer_width(self, units)

    def _repair_itch_target(self, appid: str, cfg: cfgmod.GameConfig) -> str:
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
            games, _hint = itchmod.list_games()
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
        return launch_service.play(self, appid)

    def _display_name(self, appid: str) -> str:
        """Name for status messages: the loaded row, else the AppID."""
        for row in self._rows:
            if row[0] == appid:
                return str(row[1])
        return str(appid or "")


def _install_roles() -> tuple[dict[int, str], tuple[str, ...]]:
    by_id: dict[int, str] = {}
    for offset, (attr, role_name) in enumerate(GameListModel._ROLE_TABLE, start=1):
        value = Qt.ItemDataRole.UserRole + offset
        setattr(GameListModel, attr, value)
        by_id[value] = role_name
    return by_id, tuple(name for _attr, name in GameListModel._ROLE_TABLE)


GameListModel.ROLE_NAMES_BY_ID, GameListModel.ROLE_NAMES = _install_roles()

# Row-tuple layout: every role except the three computed ones, in table
# order. Built once here so `data()` never rebuilds the mapping per call.
GameListModel._ROW_KEYS = tuple(
    name
    for attr, name in GameListModel._ROLE_TABLE
    if attr not in ("RunningRole", "IssueLevelRole", "IssuesTipRole")
)
GameListModel._ROLE_COLUMNS = {
    getattr(GameListModel, attr): index
    for index, (attr, _name) in enumerate(
        entry
        for entry in GameListModel._ROLE_TABLE
        if entry[0] not in ("RunningRole", "IssueLevelRole", "IssuesTipRole")
    )
}
