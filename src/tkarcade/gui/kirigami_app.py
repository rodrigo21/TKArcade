# pyright: strict
"""Kirigami GUI entry point (kirigami branch spike)."""

from __future__ import annotations

import logging
import os
import signal
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from collections.abc import Callable

    from PySide6.QtCore import QObject
    from PySide6.QtGui import QWindow
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtQml import QQmlApplicationEngine

    from .filter import GameFilterModel
    from .model import GameListModel

log = logging.getLogger("tkarcade.kirigami")


def qml_url(name: str = "main.qml") -> str:
    """File URL of a QML document (kept tiny for tests)."""
    from PySide6.QtCore import QUrl

    return QUrl.fromLocalFile(str(Path(__file__).parent / "qml" / name)).toString()


def _ensure_icon_theme() -> None:
    """Make theme icons resolvable when the session provides none.

    A remote Wayland session (waypipe) may run without a platform
    theme, leaving every toolbar glyph blank while the buttons stay
    clickable. Probe once: when nothing resolves, add the standard
    search path and fall back to a shipped theme name. A healthy
    desktop session probes true immediately and is left untouched.
    """
    from PySide6.QtGui import QIcon

    if QIcon.hasThemeIcon("media-playback-start"):
        return
    paths = QIcon.themeSearchPaths()
    if "/usr/share/icons" not in paths:
        QIcon.setThemeSearchPaths([*paths, "/usr/share/icons"])
    for name in ("breeze", "Adwaita", "hicolor"):
        QIcon.setThemeName(name)
        if QIcon.hasThemeIcon("media-playback-start"):
            return


def build_engine(
    name: str = "main.qml",
) -> tuple[QQmlApplicationEngine, GameListModel, GameFilterModel]:
    """A QML engine with the model context wired in, the document loaded.

    Shared by the shell and the standalone editor (gui/edit.py). Models
    are parented to the engine: QML takes no ownership, so an unparented
    Python model would die with its wrapper (GC) and read as null in the
    UI. Returns (engine, model, game_filter); the caller checks
    `engine.rootObjects()` for a load failure.
    """
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlApplicationEngine

    from .filter import GameFilterModel
    from .model import GameListModel

    _ensure_icon_theme()

    engine = QQmlApplicationEngine()
    model = GameListModel(engine)
    engine.rootContext().setContextProperty("gameModel", model)
    game_filter = GameFilterModel(engine)
    game_filter.setSourceModel(model)
    engine.rootContext().setContextProperty("gameFilter", game_filter)
    engine.rootContext().setContextProperty(
        "TKARCADE_DEBUG_CLICKS", os.environ.get("TKARCADE_DEBUG_CLICKS", "")
    )
    engine.rootContext().setContextProperty(
        "TKARCADE_DEBUG_GEOMETRY", os.environ.get("TKARCADE_DEBUG_GEOMETRY", "")
    )
    engine.load(QUrl(qml_url(name)))
    return engine, model, game_filter


DEFAULT_SIZE = (1280, 720)


def saved_size() -> tuple[int, int]:
    """Last window size, or the 1280x720 default (never raises)."""
    from .. import config as cfgmod

    try:
        raw = cfgmod.load_preferences().main_window_size or ""
        w, h = (int(x) for x in raw.split("x"))
        return max(640, w), max(480, h)
    except Exception:
        return DEFAULT_SIZE


def apply_window_geometry(win: QWindow) -> None:
    """1280x720 (or the saved size), maximized when last closed so."""
    from PySide6.QtCore import QTimer

    from .. import config as cfgmod

    width, height = saved_size()
    win.setProperty("width", width)
    win.setProperty("height", height)
    try:
        if cfgmod.load_preferences().main_window_maximized:
            win.showMaximized()
    except Exception:
        pass
    timer = QTimer(win)
    timer.setSingleShot(True)
    timer.setInterval(500)

    def _on_resize(_value: int) -> None:
        timer.start()

    timer.timeout.connect(lambda: save_window_geometry(win))
    win.widthChanged.connect(_on_resize)
    win.heightChanged.connect(_on_resize)


def save_window_geometry(win: QWindow) -> None:
    """Persist size/maximized state (best effort, never raises)."""
    from PySide6.QtGui import QWindow

    from .. import config as cfgmod

    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return
    try:
        maximized = win.visibility() == QWindow.Visibility.Maximized
    except Exception:
        maximized = False
    prefs.main_window_maximized = maximized
    if not maximized:
        try:
            width, height = int(win.property("width")), int(win.property("height"))
        except Exception:
            return
        prefs.main_window_size = f"{max(640, width)}x{max(480, height)}"
    try:
        cfgmod.save_preferences(prefs)
    except OSError as e:
        log.debug("save window geometry failed: %s", e)


def single_instance(name: str | None = None) -> QLocalServer | None:
    """Ensure a single GUI instance. Returns the server, or None in followers.

    A follower pings the primary (which shows its window) and the caller
    exits 0. Stale sockets left behind by a crash are cleaned up. QtNetwork,
    so no new dependency; the socket name carries the uid so two users
    never fight over the same one. The shell can be hidden in the tray, so
    the ping means "come back", not just "raise".
    """
    from PySide6.QtNetwork import QLocalServer, QLocalSocket

    name = name or f"tkarcade-gui-{getattr(os, 'getuid', lambda: 0)()}"
    server = QLocalServer()
    if server.listen(name):
        return server
    sock = QLocalSocket()
    sock.connectToServer(name)
    if sock.waitForConnected(1000):
        sock.write(b"show")
        sock.waitForBytesWritten(1000)
        sock.disconnectFromServer()
        return None
    # Nobody listening: stale socket left by a crash.
    QLocalServer.removeServer(name)
    server = QLocalServer()
    if server.listen(name):
        return server
    raise RuntimeError(
        f"cannot listen on the single-instance socket {name!r}: {server.errorString()}"
    )


def show_requested(server: QLocalServer, window: QWindow) -> None:
    """Drain show requests from follower instances and raise the window."""
    from PySide6.QtCore import Qt

    while server.hasPendingConnections():
        sock = cast("QLocalSocket | None", server.nextPendingConnection())
        if sock is None:
            continue
        if sock.waitForReadyRead(500):
            sock.readAll()
        sock.disconnectFromServer()
    if window.windowState() & Qt.WindowState.WindowMinimized:
        window.setWindowState(window.windowState() & ~Qt.WindowState.WindowMinimized)
    window.setVisible(True)
    window.raise_()
    window.requestActivate()


def verbose_requested(argv: list[str] | None = None) -> bool:
    """Debug logging switch, so portal: lines show up when diagnosing."""
    return "--verbose" in (argv if argv is not None else sys.argv) or bool(
        os.environ.get("TKARCADE_VERBOSE")
    )


def _debug_geometry() -> None:
    """Print the themed icon inventory when TKARCADE_DEBUG_GEOMETRY=1."""
    if os.environ.get("TKARCADE_DEBUG_GEOMETRY") != "1":
        return
    from PySide6.QtGui import QIcon

    names = [
        "view-list-details",
        "view-list-icons",
        "view-grid",
        "view-column",
        "table",
        "overflow-menu",
        "sidebar-collapse-left",
        "media-playback-start",
        "list-add",
        "document-edit",
        "edit-delete",
        "input-gamepad",
        "go-down",
        "go-up",
    ]
    print("TKARCADE_ICONS theme=" + QIcon.themeName(), flush=True)
    for name in names:
        icon = QIcon.fromTheme(name)
        sizes = sorted({s.width() for s in icon.availableSizes()})
        pixnull = icon.pixmap(22, 22).isNull()
        print(
            "TKARCADE_ICONS "
            + name
            + "="
            + ("ok" if QIcon.hasThemeIcon(name) else "MISSING")
            + " sizes="
            + ",".join(map(str, sizes))
            + " nullpix="
            + str(pixnull),
            flush=True,
        )


def _tray_action(
    log: logging.Logger, name: str, action: Callable[[], object]
) -> Callable[[], None]:
    """Wrap a tray callback so a failure only logs and never takes the shell down."""

    def run() -> None:
        try:
            action()
        except Exception as e:
            log.warning("tray %s failed: %s", name, e)

    return run


def _tray_callbacks(root: QWindow, log: logging.Logger) -> dict[str, Callable[[], None]]:
    """Callbacks the native tray menu entries trigger (gui/tray.py)."""
    from PySide6.QtCore import QObject

    def toggle_visible() -> None:
        root.setVisible(not root.isVisible())
        if root.isVisible():
            root.requestActivate()

    def open_prefs() -> None:
        dlg = cast("Any", root.findChild(QObject, "prefsDialog"))
        dlg.load()
        dlg.open()

    def open_about() -> None:
        cast("Any", root.findChild(QObject, "aboutDialog")).open()

    def open_defaults() -> None:
        # Same path as the hamburger entry: sets the transient parent so the
        # editor is centered on the main window.
        cast("Any", root.findChild(QObject, "gamesPage")).openDefaultsSettings()

    return {
        "toggle": _tray_action(log, "toggle", toggle_visible),
        "prefs": _tray_action(log, "prefs", open_prefs),
        "about": _tray_action(log, "about", open_about),
        "defaults": open_defaults,
    }


def watch_game_start_hide(root: QWindow, model: GameListModel, log: logging.Logger) -> None:
    """Hide the shell to the tray while a tracked game runs, then restore it.

    Uses the running records, so it covers local, itch and Steam games
    launched through the TKArcade wrapper. A game already running when the
    GUI maps, a window the user hid already, and a window brought back from
    the tray during the game are all left alone.
    """
    previous = {str(appid) for appid in cast("list[object]", model.runningIds or [])}
    hidden_by_game = False

    def on_visible_changed(visible: bool) -> None:
        nonlocal hidden_by_game
        if visible and hidden_by_game:
            hidden_by_game = False

    def on_running_changed() -> None:
        nonlocal hidden_by_game
        try:
            current = {str(appid) for appid in cast("list[object]", model.runningIds or [])}
            started = bool(current - previous)
            previous.clear()
            previous.update(current)
            if current and started and root.isVisible() and model.hideOnGameStart():
                hidden_by_game = True
                root.setVisible(False)
            elif not current and hidden_by_game:
                hidden_by_game = False
                if not root.isVisible():
                    root.setVisible(True)
                    root.raise_()
                    root.requestActivate()
        except Exception as e:
            log.warning("game start tray hide failed: %s", e)

    try:
        model.runningChanged.connect(on_running_changed)
        root.visibleChanged.connect(on_visible_changed)
    except Exception as e:
        log.warning("game start tray hide unavailable: %s", e)


def parse_open_request(spec: str) -> tuple[str, str]:
    """Split a `TKARCADE_OPEN` value into (surface, argument).

    `settings:730` and `artwork:730` carry an AppID; `prefs`, `about`,
    `defaults`, `add` and `category` take none. A bare `settings` or
    `artwork` means "whatever is selected", which is what a display
    check usually wants.
    """
    surface, _, arg = spec.partition(":")
    return surface.strip().lower(), arg.strip()


def _child(root: QObject, name: str) -> Any:
    """A QML object by `objectName`, looked up the way the tray does it."""
    from PySide6.QtCore import QObject

    return root.findChild(QObject, name)


def _open_settings(root: QObject, appid: str) -> None:
    page = _child(root, "gamesPage")
    if appid:
        page.openGameSettings(appid)
    else:
        # No AppID given: whatever the table has selected, like the menu.
        page.openSettingsForSelection()


def _open_artwork(root: QObject, appid: str) -> None:
    _open_settings(root, appid)
    # The art controls live in the Search Data window now: open it on its
    # Artwork tab instead of a settings tab that no longer exists.
    _child(root, "gameSettings").openSearchDataArtwork()


def _open_prefs(root: QObject) -> None:
    dlg = _child(root, "prefsDialog")
    dlg.load()
    dlg.open()


def _surface_handlers(root: QObject) -> dict[str, Callable[[str], object]]:
    """One callable per `TKARCADE_OPEN` surface, mirroring the menu paths."""
    return {
        "settings": lambda arg: _open_settings(root, arg),
        "artwork": lambda arg: _open_artwork(root, arg),
        "add": lambda _arg: _child(root, "addGameDialog").open(),
        "category": lambda _arg: _child(root, "sourceDrawer").setProperty("collapsed", False),
        "defaults": lambda _arg: _child(root, "gamesPage").openDefaultsSettings(),
        "prefs": lambda _arg: _open_prefs(root),
        "about": lambda _arg: _child(root, "aboutDialog").open(),
    }


def open_surface(root: QObject, log: logging.Logger, spec: str) -> bool:
    """Open the dialog named by a `TKARCADE_OPEN` value.

    Diagnostic only (docs/runbooks/real-display-checks.md): it saves hunting
    through the menus on a real display. A bad name or a failure while
    opening logs and returns False, so the shell still comes up.
    """
    surface, arg = parse_open_request(spec)
    handlers = _surface_handlers(root)
    handler = handlers.get(surface)
    if handler is None:
        log.warning(
            "TKARCADE_OPEN=%s: unknown surface (want one of %s)",
            spec,
            ", ".join(sorted(handlers)),
        )
        return False
    try:
        handler(arg)
    except Exception as e:  # a broken check must never stop the launch
        log.warning("TKARCADE_OPEN=%s failed: %s", spec, e)
        return False
    return True


def schedule_open_surface(root: QObject, log: logging.Logger, spec: str) -> None:
    """Open the requested surface once the event loop has mapped the shell."""
    from PySide6.QtCore import QTimer

    QTimer.singleShot(0, lambda: open_surface(root, log, spec))


def main(argv: list[str] | None = None) -> int:
    """Run the Kirigami application (list, add and launch local games)."""
    import logging

    from PySide6.QtWidgets import QApplication

    log = logging.getLogger("tkarcade.kirigami")
    if verbose_requested(argv):
        logging.basicConfig(level=logging.DEBUG)
    if not os.environ.get("QT_QUICK_CONTROLS_STYLE"):
        os.environ["QT_QUICK_CONTROLS_STYLE"] = "org.kde.desktop"
    # A QApplication, not a QGuiApplication: on Plasma the platform theme
    # supplies the tray icon through KStatusNotifierItem, whose constructor
    # creates a QMenu -- a QWidget -- so QSystemTrayIcon.show() aborts the
    # process ("Cannot create a QWidget without QApplication") under a
    # QGuiApplication. Measured on Plasma 6/Wayland; see docs/QML-NOTES.md.
    # The UI stays QML: tests/test_no_widgets.py still bans every widget
    # class from the tree but this application object.
    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("TKArcade")
    app.setOrganizationName("TKArcade")
    # Wayland's app id must match packaging/tkarcade.desktop, or Plasma's
    # task manager shows the generic Wayland icon for this window.
    app.setDesktopFileName("tkarcade")
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    # The interface language comes from the preferences (the picker in
    # Preferences), not from LANG, and the catalog has to be installed
    # before the engine loads: every qsTr() in the QML, and the Python-side
    # tray strings, resolve at creation time. Without this the shipped
    # pt_BR catalog was only ever used by the standalone editor.
    from .i18n import install_translations, preferred_language

    language = install_translations(app, preferred_language())
    if language:
        log.debug("interface language: %s", language)
    # Before the UI: a follower has nothing to build, it just wakes the
    # primary (which may be sitting in the tray) and exits 0.
    try:
        server = single_instance()
    except RuntimeError as e:
        log.error("%s", e)
        print(f"tkarcade: {e}", file=sys.stderr)
        return 1
    if server is None:
        log.info("another instance is already running; asked it to show itself")
        return 0
    _debug_geometry()
    from .. import itch as itchmod

    migrated = itchmod.migrate_old_ids()
    if migrated:
        log.info("migrated itch.io IDs: %s", migrated)
    engine, model, _game_filter = build_engine("main.qml")
    if not engine.rootObjects():
        print("tkarcade: could not load the Kirigami interface", file=sys.stderr)
        return 1
    root = cast("QWindow", engine.rootObjects()[0])
    model.watchQuitKeys(root)
    server.newConnection.connect(lambda: show_requested(server, root))

    # The tray context menu is a native QMenu (gui/tray.py): these are the
    # callbacks its entries trigger.
    actions = _tray_callbacks(root, log)
    # Same as Ctrl+Q: quits without going through onClosing, so
    # Close-to-tray can never swallow the tray quit.
    actions["quit"] = app.quit
    model.tray_actions = actions

    from .tray import TrayController

    tray = TrayController(model)
    model.tray_refresher = tray.apply
    model.setTrayActive(tray.apply())
    watch_game_start_hide(root, model, log)
    apply_window_geometry(root)
    open_request = os.environ.get("TKARCADE_OPEN", "").strip()
    if open_request:
        schedule_open_surface(root, log, open_request)
    return app.exec()
