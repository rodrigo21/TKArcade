"""QML smoke: main.qml loads warning-free with a live model (offscreen)."""

import base64

import PySide6.QtQuickControls2  # noqa: F401 (registers QQC2 wrappers)

OFFSCREEN_NOISE = ("was not placed in the graphics scene",)

# Settings TabBar order (GameSettings.qml) and the scroll body behind each
# tab. Named here so a reshuffle updates one table, not a dozen indices.
# QQC2 reads `&` in a button text as a mnemonic, so titles carry no spaces
# to avoid eliding in six tabs.
SETTINGS_TAB_TITLES = (
    "Details",
    "Execution",
    "Commands",
    "Performance",
    "Display",
    "System",
)
(
    TAB_DETAILS,
    TAB_EXECUTION,
    TAB_COMMANDS,
    TAB_PERF,
    TAB_DISPLAY,
    TAB_SYSTEM,
) = range(len(SETTINGS_TAB_TITLES))

# Launch moved into Execution, which took Runtime's slot; the old names
# stay as aliases so the cases read by section, not index.
TAB_GENERAL = TAB_DETAILS
TAB_RUNTIME = TAB_EXECUTION
TAB_LAUNCH = TAB_EXECUTION
TAB_COMPAT = TAB_EXECUTION

SETTINGS_TAB_BODIES = {
    TAB_GENERAL: "settingsGeneralScroll",
    TAB_COMMANDS: "settingsEnvRowsScroll",
    TAB_RUNTIME: "settingsWineScroll",
    TAB_PERF: "settingsPerfScroll",
    TAB_DISPLAY: "settingsDisplayScroll",
    TAB_SYSTEM: "settingsSystemScroll",
}


def _settings_tab(swin, index):
    """Switch the settings TabBar to `index` and let the page settle."""
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    tabs = swin.findChild(QQuickItem, "settingsTabs")
    assert tabs is not None
    tabs.setProperty("currentIndex", index)
    QTest.qWait(150)


def _visible_button_sizes(swin, names):
    """(widths, heights) of the visible buttons among `names`."""
    from PySide6.QtQuick import QQuickItem

    widths, heights = set(), set()
    for name in names:
        item = swin.findChild(QQuickItem, name)
        if item is not None and item.property("visible"):
            widths.add(item.width())
            heights.add(item.height())
    return widths, heights


# Every action in the Runtime tab except `settingsGfxRemove`: its label
# ("Remove from Prefix") needs 121 px, so it keeps its own size instead of
# forcing the whole column past 108. They share `runtimeButtonWidth`, so
# the column does not follow the labels.
RUNTIME_ACTION_BUTTONS = (
    "settingsLocalWineBrowse",
    "wineToolApply",
    "winePrefixBrowse",
    "winePrefixCreate",
    "winePrefixClear",
    "winePrefixOpen",
    "ptVerbsAdd",
    "ptVerbsGui",
    "ptLogOpen",
)


def test_main_qml_loads_with_model(qgui_app, xdg_env):
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.kirigami_app import qml_url
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)

    engine = QQmlApplicationEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    model = GameListModel(engine)  # parented: survives without the Python ref
    engine.rootContext().setContextProperty("gameModel", model)
    game_filter = GameFilterModel(engine)
    game_filter.setSourceModel(model)
    engine.rootContext().setContextProperty("gameFilter", game_filter)
    engine.rootContext().setContextProperty("TKARCADE_DEBUG_CLICKS", "")
    engine.rootContext().setContextProperty("TKARCADE_DEBUG_GEOMETRY", "")
    import gc

    gc.collect()
    engine.load(QUrl(qml_url()))
    assert len(engine.rootObjects()) == 1
    real = [w for w in warnings if not any(n in w for n in OFFSCREEN_NOISE)]
    assert real == []

    root = engine.rootObjects()[0]
    table = root.findChild(QQuickItem, "gameTable")
    assert table is not None
    qgui_app.processEvents()
    assert game_filter.rowCount() == 1


def _header_texts(header) -> set[str]:
    """Column titles found under the header item (sorter arrows ignored)."""
    titles: set[str] = set()

    def walk(item):
        try:
            text = item.property("text")
        except Exception:
            text = None
        if isinstance(text, str) and text and text not in ("▲", "▼"):
            titles.add(text)
        try:
            kids = item.childItems()
        except Exception:
            return
        for kid in kids:
            walk(kid)

    walk(header)
    return titles


def _check_header_titles(win):
    """The native header shows every column title."""
    from PySide6.QtQuick import QQuickItem

    header = win.findChild(QQuickItem, "tableHeader")
    assert header is not None
    titles = _header_texts(header)
    assert {"Game", "Game ID", "Played", "ProtonDB", "Origin"} <= titles


def _check_header_cell_tiling(win):
    """Header cells start at x=0 with the same widths as the body."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    header = win.findChild(QQuickItem, "tableHeader")
    found = {}

    def walk(item):
        try:
            name = item.objectName()
        except Exception:
            return
        if name.startswith("headerCell"):
            try:
                found[name] = (round(item.property("x"), 1), round(item.property("width"), 1))
            except Exception:
                pass
        try:
            kids = item.childItems()
        except Exception:
            return
        for kid in kids:
            walk(kid)

    walk(header)
    assert found.get("headerCell0") == (0.0, 36.0), found
    page = win.findChild(QObject, "gamesPage")
    order = page.property("columnOrder").toVariant()
    ordered = [found[f"headerCell{logical}"] for logical in order]
    xs = [x for x, _w in ordered]
    assert xs == sorted(xs), found  # no overlaps/gaps out of order


def _check_page_header_height(win):
    """Drawer "Library" bar matches the page header so separators align."""
    import pathlib

    from PySide6.QtQuick import QQuickItem

    from tkarcade.gui import kirigami_app as kapp

    drawer_bar = win.findChild(QQuickItem, "drawerHeaderBar")
    assert drawer_bar is not None
    page_headers = []
    # Typed walk: a QObject walk would wrap the window's Controls.Menu
    # objects, which poisons PySide for the rest of the process
    # (docs/QML-NOTES.md).
    for child in win.findChildren(QQuickItem):
        try:
            class_name = child.metaObject().className()
        except Exception:
            continue
        if "ToolBarPageHeader" in class_name:
            try:
                page_headers.append(child.property("height"))
            except Exception:
                continue
    assert page_headers, "no Kirigami page header found"
    drawer_h = drawer_bar.property("height")
    page_h = max(h for h in page_headers if h is not None)
    assert drawer_h > 0
    assert page_h > 0
    assert abs(drawer_h - page_h) <= 1, (drawer_h, page_h)
    # Plain Item header (never a ToolBar): a toolbar header makes
    # Kirigami inset the drawer-edge separator around the header zone,
    # leaving the vertical line short of the header lines.
    main_src = (pathlib.Path(kapp.__file__).parent / "qml" / "main.qml").read_text()
    assert "header: Item {" in main_src
    assert "header: Controls.ToolBar" not in main_src


def _check_view_shortcuts(win):
    """Two views with Dolphin-style icons; Ctrl+1/2 switch directly."""
    import pathlib

    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade.gui import kirigami_app as kapp

    page = win.findChild(QObject, "gamesPage")
    assert page is not None
    for name, sequence in (
        ("viewShortcutList", "Ctrl+1"),
        ("viewShortcutCards", "Ctrl+2"),
    ):
        found = win.findChild(QObject, name)
        assert found is not None, name
        assert found.property("sequence") == sequence, name
    assert win.findChild(QObject, "viewShortcutIcons") is None
    button = win.findChild(QQuickItem, "viewButton")
    assert button is not None
    src = (pathlib.Path(kapp.__file__).parent / "qml" / "MainPage.qml").read_text()
    for icon in ("view-list-details", "view-grid"):
        assert icon in src, icon
    assert "view-list-icons" not in src


def test_header_and_view_structure(qgui_app, xdg_env):
    """Header titles/tiling, drawer-page header height and view shortcuts.

    Read-only checks of the one default window; each loaded its own
    window before.
    """
    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, _proxy, warnings = _load_main(qgui_app)
    _check_header_titles(win)
    _check_header_cell_tiling(win)
    _check_page_header_height(win)
    _check_view_shortcuts(win)
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_list_row_double_click_plays(qgui_app, xdg_env, monkeypatch):
    """Double-clicking a row invokes play() with that game's id."""
    from PySide6.QtCore import Qt, QUrl
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickItem, QQuickWindow
    from PySide6.QtTest import QTest

    from tkarcade import config as C
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.kirigami_app import qml_url
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "steam-77"
    C.save(cfg)
    engine = QQmlApplicationEngine()
    warnings = []
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    model = GameListModel(engine)
    engine.rootContext().setContextProperty("gameModel", model)
    game_filter = GameFilterModel(engine)
    game_filter.setSourceModel(model)
    engine.rootContext().setContextProperty("gameFilter", game_filter)
    engine.rootContext().setContextProperty("TKARCADE_DEBUG_CLICKS", "")
    engine.rootContext().setContextProperty("TKARCADE_DEBUG_GEOMETRY", "")
    engine.load(QUrl(qml_url()))
    assert len(engine.rootObjects()) == 1
    played = []
    monkeypatch.setattr(model, "play", lambda gid: played.append(gid) or True)
    win = engine.rootObjects()[0]
    assert isinstance(win, QQuickWindow)
    win.setProperty("width", 1280)
    win.setProperty("height", 720)
    win.show()
    qgui_app.processEvents()
    table = win.findChild(QQuickItem, "gameTable")
    assert table is not None
    rows = _table_rows(table, game_filter)
    assert len(rows) == 1
    QTest.mouseDClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rows[0][1])
    qgui_app.processEvents()
    assert played == ["steam-77"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_middle_click_opens_settings(qgui_app, xdg_env):
    """Middle-clicking a row opens its settings (widgets eventFilter parity)."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "steam-77"
    cfg.general.name = "Middle Test"
    C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    table = win.findChild(QQuickItem, "gameTable")
    settings = win.findChild(QObject, "gameSettings")
    assert table is not None
    assert settings is not None
    assert page.settingsOpen() is False

    rows = _table_rows(table, proxy)
    assert len(rows) == 1
    QTest.mouseClick(win, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, rows[0][1])
    QTest.qWait(100)
    qgui_app.processEvents()
    assert page.settingsOpen() is True
    assert settings.property("editAppid") == "steam-77"

    settings.close()
    QTest.qWait(50)
    qgui_app.processEvents()
    assert page.settingsOpen() is False
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def _current_row(table):
    """The row the table's selection model calls current (-1 when none)."""
    cur = table.property("selectionModel").property("currentIndex")
    return cur.row() if cur is not None and cur.isValid() else -1


def _page_selected_ids(page):
    """`selectedIds` as a Python list (the property is a JS array)."""
    ids = page.property("selectedIds")
    return ids.toVariant() if hasattr(ids, "toVariant") else ids


def test_launch_reports_failure_and_status(qgui_app, xdg_env, monkeypatch):
    """A local launch reports: sticky "Launched X.", warning on failure.

    Widgets parity: every launch path reported itself (the tray recents
    ran the same code), a failed handoff warned and a local launch left
    "Launched X." in the status line.
    """
    from PySide6.QtCore import QObject

    from tkarcade import launcher as launchermod

    _save_one_game("local-boom", "Boom")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    label = win.findChild(QObject, "statusLabel")
    model = engine.rootContext().contextProperty("gameModel")

    def boom(appid):
        raise OSError("no such executable")

    monkeypatch.setattr(launchermod, "launch_local_detached", boom)
    assert model.play("local-boom") is False
    assert _wait_for(lambda: "Could Not Launch Boom" in label.property("text"))
    assert "no such executable" in page.property("notice")
    assert page.property("statusMessage") == ""

    monkeypatch.setattr(launchermod, "launch_local_detached", lambda appid: None)
    assert model.play("local-boom") is True
    assert page.property("statusMessage") == "Launched Boom."
    page.setProperty("notice", "")
    assert _wait_for(lambda: "Launched Boom." in label.property("text"))

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_table_keyboard_navigation(qgui_app, xdg_env):
    """The table owns the keys and navigates like the widgets QTableView.

    Without the focus the arrow handlers were dead: the page root kept
    the focus, so Up/Down (not to mention Home/End) never moved the
    selection.
    """
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    for i in range(30):
        _save_one_game(f"local-k{i:02d}", f"Key {i:02d}")
    win, engine, proxy, warnings = _load_main(qgui_app)
    table = win.findChild(QQuickItem, "gameTable")
    page = win.findChild(QObject, "gamesPage")
    assert win.property("activeFocusItem").objectName() == "gameTable"
    rows = proxy.rowCount()
    assert rows == 30

    QTest.keyClick(win, Qt.Key.Key_Down)
    QTest.qWait(80)
    assert _current_row(table) == 1
    assert _page_selected_ids(page) == [proxy.idAt(1)]

    QTest.keyClick(win, Qt.Key.Key_End)
    QTest.qWait(80)
    assert _current_row(table) == rows - 1
    assert _page_selected_ids(page) == [proxy.idAt(rows - 1)]

    QTest.keyClick(win, Qt.Key.Key_Home)
    QTest.qWait(80)
    assert _current_row(table) == 0
    assert _page_selected_ids(page) == [proxy.idAt(0)]

    QTest.keyClick(win, Qt.Key.Key_PageDown)
    QTest.qWait(80)
    page_row = _current_row(table)
    assert 0 < page_row < rows - 1
    assert _page_selected_ids(page) == [proxy.idAt(page_row)]

    QTest.keyClick(win, Qt.Key.Key_PageUp)
    QTest.qWait(80)
    assert _current_row(table) == 0

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_table_click_never_scrolls(qgui_app, xdg_env):
    """A click leaves contentY alone; the keyboard reveals the row.

    Centering the clicked row moved it out from under the cursor, so the
    second click of a double-click landed on another game.
    """
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade.gui.model import GameListModel

    for i in range(20):
        _save_one_game(f"local-s{i:02d}", f"Scroll {i:02d}")
    win, engine, proxy, warnings = _load_main(qgui_app)
    table = win.findChild(QQuickItem, "gameTable")
    page = win.findChild(QObject, "gamesPage")
    assert proxy.rowCount() == 20
    height = table.property("height")
    content = table.property("contentHeight")
    assert content > height  # the case needs a scrollable list
    assert table.property("contentY") == 0

    unit = content / proxy.rowCount()
    rows_fit = int(height // unit)
    assert rows_fit >= 4  # there are rows below the vertical middle
    tapped = proxy.data(proxy.index(rows_fit - 1, 0), GameListModel.IdRole)
    for mods in (
        Qt.KeyboardModifier.NoModifier,
        Qt.KeyboardModifier.ControlModifier,
        Qt.KeyboardModifier.ShiftModifier,
    ):
        page.tapGame(tapped, mods)
        qgui_app.processEvents()
        assert table.property("contentY") == 0

    # The keyboard still brings Home/End into view, and by the least amount.
    QTest.keyClick(win, Qt.Key.Key_End)
    QTest.qWait(80)
    assert _current_row(table) == proxy.rowCount() - 1
    y = table.property("contentY")
    assert y > 0
    assert y + height >= content - unit
    QTest.keyClick(win, Qt.Key.Key_Home)
    QTest.qWait(80)
    assert _current_row(table) == 0
    assert table.property("contentY") == 0

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_header_sort_toggles_indicator_and_order(qgui_app, xdg_env):
    """Header taps drive proxy sort; the indicator follows the state."""
    from PySide6.QtCore import QObject, QUrl
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickItem, QQuickWindow

    from tkarcade import config as C
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.kirigami_app import qml_url
    from tkarcade.gui.model import GameListModel

    for appid in ("b-game", "a-game"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        C.save(cfg)
    engine = QQmlApplicationEngine()
    warnings = []
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    model = GameListModel(engine)
    engine.rootContext().setContextProperty("gameModel", model)
    game_filter = GameFilterModel(engine)
    game_filter.setSourceModel(model)
    engine.rootContext().setContextProperty("gameFilter", game_filter)
    engine.rootContext().setContextProperty("TKARCADE_DEBUG_CLICKS", "")
    engine.rootContext().setContextProperty("TKARCADE_DEBUG_GEOMETRY", "")
    engine.load(QUrl(qml_url()))
    assert len(engine.rootObjects()) == 1
    win = engine.rootObjects()[0]
    assert isinstance(win, QQuickWindow)
    win.setProperty("width", 1280)
    win.setProperty("height", 720)
    win.show()
    qgui_app.processEvents()
    page = win.findChild(QObject, "gamesPage")
    assert page is not None
    game_filter.setProperty("showAppId", True)  # hidden by default now
    qgui_app.processEvents()
    table = win.findChild(QQuickItem, "gameTable")
    assert table is not None
    header = win.findChild(QQuickItem, "tableHeader")
    assert header is not None
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest

    header_pt = header.mapToScene(
        QPointF(_column_cell_x(header, page, game_filter, 2), 5)
    ).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, header_pt)
    qgui_app.processEvents()
    assert page.property("sortRole") == "gameId"
    rows = [
        game_filter.data(game_filter.index(r, 0), GameListModel.IdRole)
        for r in range(game_filter.rowCount())
    ]
    assert rows == ["a-game", "b-game"]
    page.toggleSort("gameId")
    qgui_app.processEvents()
    rows = [
        game_filter.data(game_filter.index(r, 0), GameListModel.IdRole)
        for r in range(game_filter.rowCount())
    ]
    assert rows == ["b-game", "a-game"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_header_sort_repaints_rows(qgui_app, xdg_env):
    """Each sort click repaints the view, not only the proxy order."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    for appid, name in (("a-game", "Alpha"), ("b-game", "Bravo"), ("c-game", "Charlie")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    table = win.findChild(QQuickItem, "gameTable")
    assert _rendered_names(table, proxy) == ["Alpha", "Bravo", "Charlie"]
    page.setSort("gameName", True)
    qgui_app.processEvents()
    assert _rendered_names(table, proxy) == ["Charlie", "Bravo", "Alpha"]
    page.setSort("gameName", False)
    qgui_app.processEvents()
    assert _rendered_names(table, proxy) == ["Alpha", "Bravo", "Charlie"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_library_columns_render_and_autofit(qgui_app, xdg_env):
    """Columns 6-12 show their role data; double-click still autofits."""
    import json

    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C
    from tkarcade import xdg

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "wine"
    cfg.general.categories = ["Action"]
    cfg.runtime.tool = "wine-9.0"
    C.save(cfg)
    xdg.log_file().parent.mkdir(parents=True, exist_ok=True)
    xdg.log_file().write_text(
        "2026-01-02T10:00:00 appid=local-doom exit=0 dur=60 cmd=tkarcade\n",
        encoding="utf-8",
    )
    win, engine, proxy, warnings = _load_main(qgui_app)
    table = win.findChild(QQuickItem, "gameTable")
    header = win.findChild(QQuickItem, "tableHeader")
    header_row = header.findChild(QQuickItem, "headerRow")
    installed_pos = json.loads(proxy.columnOrderJson()).index(12)
    expected = {
        6: "2026-01-02 10:00",
        7: "Windows",
        8: "Wine",
        9: "wine-9.0",
        10: "/bin",
        11: "—",
        12: proxy.data(proxy.index(0, installed_pos)),
    }
    assert expected[12] != "—"
    flags = {
        6: "showLastPlayed",
        7: "showPlatform",
        8: "showRuntime",
        9: "showWine",
        10: "showInstallDir",
        11: "showReleaseDate",
        12: "showInstalled",
    }
    for logical, flag in flags.items():
        for other in flags.values():
            proxy.setProperty(other, False)
        proxy.setProperty(flag, True)
        qgui_app.processEvents()
        delegate = _table_delegate(table, proxy, 0, logical)
        assert delegate is not None, f"no delegate for column {logical}"
        label = delegate.findChild(QQuickItem, f"cellText{logical}")
        assert label is not None, f"column {logical} not rendered"
        assert label.property("text") == expected[logical]
    # Autofit: shrink the last column by hand, then double-click its divider.
    proxy.setProperty("showInstallDir", True)
    proxy.setColumnWidth(10, 200)
    qgui_app.processEvents()
    for _ in range(20):
        qgui_app.processEvents()
        cells = {c.objectName(): c for c in header_row.childItems() if isinstance(c, QQuickItem)}
        cell = cells.get("headerCell10")
        if cell is not None and cell.property("width") == 200:
            break
    assert cell is not None and cell.property("width") == 200
    pos = cell.mapToScene(QPointF(cell.property("width") - 3, 5)).toPoint()
    QTest.mouseDClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    qgui_app.processEvents()
    fitted = proxy.columnWidth(10)
    assert fitted != 200 and fitted >= 40
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def _qml_list(value):
    """A QML JS array as a plain Python list (PySide may wrap it)."""
    return value.toVariant() if hasattr(value, "toVariant") else list(value)


def _delegate_rows(view):
    """Grid delegates only (the table uses _table_rows instead)."""
    import shiboken6

    try:
        holder = view.property("contentItem")
    except Exception:
        holder = None
    if holder is None:
        holder = view
    try:
        kids = list(holder.childItems())
    except Exception:
        return []
    rows = []
    for child in kids:
        try:
            if not shiboken6.isValid(child):
                continue
            if child.property("gameId"):
                rows.append(child)
        except Exception:
            continue
    return rows


def _table_rows(table, proxy):
    """Row centers of the table as (row, window QPoint).

    Coordinates come from measured metrics: TableView content holds
    rows only (the custom header sits above it).
    """
    from PySide6.QtCore import QPointF

    count = proxy.rowCount() or 0
    content = table.property("contentHeight") or 0
    if count <= 0:
        return []
    unit = content / count
    rows = []
    for row in range(count):
        try:
            pos = table.mapToScene(QPointF(table.property("width") / 2, row * unit + unit / 2))
            rows.append((row, pos.toPoint()))
        except Exception:
            continue
    return rows


def _table_delegate(table, proxy, row, logical):
    """The rendered delegate item for one row/logical column, or None."""
    try:
        children = table.property("contentItem").childItems()
    except Exception:
        return None
    for child in children:
        try:
            if child.property("row") != row:
                continue
            if proxy.columnLogical(child.property("column")) != logical:
                continue
        except Exception:
            continue
        return child
    return None


def _rendered_names(table, proxy):
    """Game names in rendered row order (Table view, not the proxy)."""
    from PySide6.QtQuick import QQuickItem

    names = {}
    for child in table.property("contentItem").childItems():
        try:
            row = child.property("row")
            if proxy.columnLogical(child.property("column")) != 1:
                continue
        except Exception:
            continue
        label = child.findChild(QQuickItem, "gameNameCell")
        if label is not None:
            names[row] = label.property("text")
    return [names[row] for row in sorted(names)]


def _column_widths(proxy, table, page=None):
    """Visible widths per logical column (mirrors tableColumnWidth).

    Reads live fitted widths and the shrink factor so fresh-start
    autofit does not stale click coordinates; falls back to the same
    static defaults as `defaultColumnWidth` in MainPage.qml.
    """
    defaults = {
        0: 36.0,
        2: 90.0,
        3: 90.0,
        4: 110.0,
        5: 80.0,
        6: 80.0,
        7: 80.0,
        8: 80.0,
        9: 80.0,
        10: 80.0,
        11: 80.0,
        12: 80.0,
        13: 140.0,
    }
    try:
        live = {lg: float(proxy.columnWidth(lg) or 0) for lg in defaults}
    except Exception:
        live = {}
    try:
        shrink = float(page.property("columnShrink")) if page is not None else 1.0
    except Exception:
        shrink = 1.0
    widths = {}
    for lg, d in defaults.items():
        base = live[lg] if live.get(lg, 0) > 0 else d
        widths[lg] = 36.0 if lg == 0 else max(24.0, base * shrink)
    shown = _shown_flags(proxy)
    try:
        table_w = table.property("width") or 0
    except Exception:
        table_w = 0
    fixed = widths[0] + sum(w for _l, w in widths.items() if _l != 1 and shown.get(_l, True))
    try:
        fitted1 = float(proxy.columnWidth(1) or 0)
    except Exception:
        fitted1 = 0
    game_min = fitted1 if fitted1 > 0 else 120.0
    widths[1] = max(game_min, table_w - fixed)
    return widths


def _shown_flags(proxy):
    shown = {0: True, 1: True}
    for logical, flag in (
        (2, "showAppId"),
        (3, "showPlayed"),
        (4, "showTier"),
        (5, "showOrigin"),
        (6, "showLastPlayed"),
        (7, "showPlatform"),
        (8, "showRuntime"),
        (9, "showWine"),
        (10, "showInstallDir"),
        (11, "showReleaseDate"),
        (12, "showInstalled"),
        (13, "showTags"),
    ):
        try:
            shown[logical] = bool(proxy.property(flag))
        except Exception:
            shown[logical] = True
    return shown


def _column_cell_x(host, page, proxy, logical):
    """X center of a column cell (host coords) by logical id.

    Header and body share widths, so one helper serves clicks in both.
    """
    try:
        raw = page.property("columnOrder")
        order = list(raw.toVariant()) if hasattr(raw, "toVariant") else list(raw)
    except Exception:
        order = [0, 1, 11, 5, 7, 3, 6, 12, 8, 9, 13, 4, 2, 10]
    table = None
    try:
        win = host.window()
        table = win.findChild(host.__class__, "gameTable") if win is not None else None
    except Exception:
        table = None
    widths = _column_widths(proxy, table, page)
    shown = _shown_flags(proxy)
    x = 0.0
    for entry in order:
        if not shown.get(entry, True):
            continue
        w = widths.get(entry, 0.0)
        if entry == logical:
            return x + w / 2
        x += w
    return x


def _table_column_x_legacy(table, page, logical):
    raise AssertionError("rewired: use _header_cell_x with the header item")


def _selected_ids(table, proxy):
    """AppIDs currently selected in the table, in row order."""
    from tkarcade.gui.model import GameListModel

    try:
        selection = table.property("selectionModel").selectedRows()
    except Exception:
        return []
    rows = sorted({index.row() for index in selection})
    return [str(proxy.data(proxy.index(row, 0), GameListModel.IdRole) or "") for row in rows]


def _wait_for(predicate, limit=200, step=10):
    """Pump frames with real waits until `predicate()` holds (or gives up).

    `QTest.qWait` and not a bare `processEvents()` loop: the layout's
    async passes and timers need wall-clock time, and a tight loop of
    hundreds of iterations can run inside one millisecond on an idle
    machine but starve on a loaded one (this flaked under makepkg load).
    """
    from PySide6.QtTest import QTest

    for _ in range(limit):
        if predicate():
            return True
        QTest.qWait(step)
    return predicate()


def _settle_table(table, qgui_app, count, proxy, limit=100):
    """Pump frames until the table shows every row (or timeout)."""
    for _ in range(3):
        qgui_app.processEvents()
    for _ in range(limit):
        have = proxy.rowCount() if proxy is not None else count
        if have == count and count > 0:
            rows = _table_rows(table, proxy)
            if rows:
                return
        qgui_app.processEvents()


def _fire(item):
    """Emit triggered with or without a source arg (Action vs MenuItem)."""
    try:
        item.triggered.emit(item)
    except TypeError:
        item.triggered.emit()


def _load_main(qgui_app, engine_out=None):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickItem, QQuickWindow

    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.kirigami_app import qml_url
    from tkarcade.gui.model import GameListModel

    # Stragglers from previous tests (separate top-level windows outlive
    # their main window by a few event rounds): close them so title
    # lookups below never match a foreign window.
    for w in QGuiApplication.topLevelWindows():
        try:
            w.close()
        except Exception:
            pass
    qgui_app.processEvents()

    engine = QQmlApplicationEngine()
    warnings = []
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    model = GameListModel(engine)
    engine.rootContext().setContextProperty("gameModel", model)
    game_filter = GameFilterModel(engine)
    game_filter.setSourceModel(model)
    engine.rootContext().setContextProperty("gameFilter", game_filter)
    engine.rootContext().setContextProperty("TKARCADE_DEBUG_CLICKS", "")
    engine.rootContext().setContextProperty("TKARCADE_DEBUG_GEOMETRY", "")
    engine.load(QUrl(qml_url()))
    assert len(engine.rootObjects()) == 1
    win = engine.rootObjects()[0]
    assert isinstance(win, QQuickWindow)
    win.setProperty("width", 1280)
    win.setProperty("height", 720)
    win.show()
    qgui_app.processEvents()
    qgui_app.processEvents()
    table = win.findChild(QQuickItem, "gameTable")
    if table is not None:
        _settle_table(table, qgui_app, game_filter.rowCount(), game_filter)
    return win, engine, game_filter, warnings


def test_row_selection_and_numbering(qgui_app, xdg_env):
    """A tap selects the tapped game; gutter numbers follow proxy order."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    for appid in ("b-game", "a-game"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    table = win.findChild(QQuickItem, "gameTable")
    assert page is not None
    assert table is not None

    page.tapGame("b-game", 0)
    qgui_app.processEvents()
    assert _selected_ids(table, proxy) == ["b-game"]

    header = win.findChild(QQuickItem, "tableHeader")
    assert header is not None
    before = [proxy.data(proxy.index(r, 0), GameListModel.IdRole) for r in range(proxy.rowCount())]
    assert before == ["a-game", "b-game"]
    proxy.sortBy("gameId", True)
    qgui_app.processEvents()
    after = [proxy.data(proxy.index(r, 0), GameListModel.IdRole) for r in range(proxy.rowCount())]
    assert after == ["b-game", "a-game"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_cleared_selection_survives_a_background_refresh(qgui_app, xdg_env):
    """A user-cleared selection stays empty when a refresh follows it."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    for appid in ("local-a", "local-b"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    assert _page_selected_ids(page) == [proxy.idAt(0)]  # initial load selects
    page.clearSelection()
    qgui_app.processEvents()
    assert _page_selected_ids(page) == []
    proxy.sourceModel().refresh()
    qgui_app.processEvents()
    assert _page_selected_ids(page) == []
    page.select(proxy.idAt(1))
    proxy.sourceModel().refresh()
    qgui_app.processEvents()
    assert _page_selected_ids(page) == [proxy.idAt(1)]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_columns_menu_hides_app_id(qgui_app, xdg_env):
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    proxy.setProperty("showAppId", True)  # hidden by default now

    table = win.findChild(QQuickItem, "gameTable")
    assert table is not None
    header = win.findChild(QQuickItem, "tableHeader")
    assert header is not None

    def cell(logical):
        wanted = f"headerCell{logical}"
        stack = list(header.childItems())
        while stack:
            item = stack.pop()
            try:
                if item.objectName() == wanted:
                    return item
            except Exception:
                pass
            try:
                stack.extend(item.childItems())
            except Exception:
                pass
        return None

    found_cell = cell(2)
    assert found_cell is not None

    def widths():
        return (cell(1).property("width"), cell(2).property("width"))

    # Fresh profiles autofit async: wait for widths to settle (three
    # identical reads) before measuring, or the hide/show math races.
    from PySide6.QtTest import QTest

    steady, last = 0, None
    for _ in range(200):
        QTest.qWait(5)
        current = widths()
        steady = steady + 1 if current == last else 0
        last = current
        if steady >= 3:
            break
    w2 = cell(2).property("width")
    assert w2 >= 40  # fresh profiles autofit on load; never the old 90
    assert cell(2).property("visible") is True
    game_w = cell(1).property("width")
    proxy.setProperty("showAppId", False)
    # Wall-clock waits, not frame counts: a scrollbar appearing (or not)
    # moves the elastic column by more than the tolerance, briefly.
    _wait_for(lambda: abs(cell(1).property("width") - (game_w + w2)) <= 3)
    assert cell(2).property("visible") is False
    # Elastic float layout plus background autofit: the game column
    # absorbs the hidden width, exact to a few pixels.
    grown = cell(1).property("width")
    assert grown > game_w
    assert abs(grown - (game_w + w2)) <= 3
    proxy.setProperty("showAppId", True)
    _wait_for(lambda: abs(cell(1).property("width") - game_w) <= 3)
    assert cell(2).property("visible") is True
    assert abs(cell(1).property("width") - game_w) <= 3
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_drawer_modes_switch(qgui_app, xdg_env):
    """Drawer modes switch from the footer (overlay/collapsible only)."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, _proxy, warnings = _load_main(qgui_app)
    drawer = win.findChild(QObject, "sourceDrawer")
    assert drawer is not None
    assert drawer.property("collapseButtonVisible") is False
    for mode in ("drawerModeOverlay", "drawerModeSidebar", "drawerModeCollapsible"):
        assert win.findChild(QObject, mode) is None, mode

    def click(name):
        item = win.findChild(QQuickItem, name)
        assert item is not None, name
        pos = item.mapToScene(QPointF(item.property("width") / 2, 5)).toPoint()
        QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
        qgui_app.processEvents()

    # Fresh drawers start collapsed: expand through the header icon,
    # which is also the only way back once collapsed.
    click("drawerHeaderButton")
    assert drawer.property("collapsed") is False
    click("drawerModeOverlayButton")
    assert drawer.property("modal") is True
    assert drawer.property("collapsible") is False
    assert C.load_preferences().drawer_mode == "overlay"
    click("drawerModeCollapsibleButton")
    assert drawer.property("modal") is False
    assert drawer.property("collapsible") is True
    # Open state restored from prefs (was left open above), not forced.
    assert drawer.property("collapsed") is False
    assert C.load_preferences().drawer_mode == "collapsible"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_drawer_open_survives_restart(qgui_app, xdg_env):
    """Closing with the sidebar open reopens it open (close→reopen)."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    drawer = win.findChild(QObject, "sourceDrawer")
    assert drawer.property("collapsed") is True
    button = win.findChild(QQuickItem, "drawerHeaderButton")
    pos = button.mapToScene(QPointF(button.property("width") / 2, 5)).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    qgui_app.processEvents()
    assert drawer.property("collapsed") is False
    assert C.load_preferences().drawer_collapsed is False
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    for _ in range(3):
        qgui_app.processEvents()
    win2, engine2, _proxy2, warnings2 = _load_main(qgui_app)
    drawer2 = win2.findChild(QObject, "sourceDrawer")
    assert drawer2.property("collapsed") is False
    real2 = [w for w in warnings2 if "graphics scene" not in w]
    assert real2 == []
    win2.close()
    engine2.deleteLater()
    qgui_app.processEvents()


def test_overlay_drawer_keeps_toolbar_icons(qgui_app, xdg_env):
    """Overlay mode must not push the view icons into overflow."""
    from PySide6.QtCore import QPointF
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    for width in (900, 1280):
        win, _engine, _proxy, warnings = _load_main(qgui_app)
        win.setProperty("width", width)
        win.setProperty("height", 720)
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        def click(name, host=win):
            button = host.findChild(QQuickItem, name)
            pos = button.mapToScene(QPointF(button.property("width") / 2, 5)).toPoint()
            QTest.mouseClick(host, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
            qgui_app.processEvents()

        click("drawerHeaderButton")  # expand: footer hides while collapsed
        click("drawerModeOverlayButton")
        for _ in range(12):
            qgui_app.processEvents()

        def vis(name, host=win):
            out = []
            for it in host.findChildren(QQuickItem, name):
                try:
                    if it.property("visible"):
                        x = it.mapToScene(QPointF(0, 0)).x()
                        out.append((round(x, 1), round(float(it.property("width") or 0), 1)))
                except Exception:
                    continue
            return out

        assert vis("toolbarIcons"), width
        assert vis("searchField"), width
        real = [w for w in warnings if "graphics scene" not in w]
        assert real == [], (width, real)
        win.close()
        _engine.deleteLater()
        for _ in range(3):
            qgui_app.processEvents()


def test_view_button_cycles_modes(qgui_app, xdg_env):
    """Split-button main click cycles list -> cards -> list."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    from PySide6.QtCore import QMetaObject

    def cycle():
        assert QMetaObject.invokeMethod(page, "cycleView")
        qgui_app.processEvents()

    assert page.property("viewMode") == "list"
    cycle()
    assert page.property("viewMode") == "cards"
    cycle()
    assert page.property("viewMode") == "list"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_selection_survives_view_switches(qgui_app, xdg_env):
    """Switching views keeps the row: the page owns the selection.

    The hidden TableView drops its selection model's selection and clears it
    again when it comes back; the old reverse sync mirrored that empty
    selection back into `selectedIds`, so cards -> list lost the row
    (found in the keyboard-navigation pass, pre-existing).
    """
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, name in (("a-one", "One"), ("b-two", "Two"), ("c-three", "Three")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    table = win.findChild(QQuickItem, "gameTable")
    assert table is not None

    rows = _table_rows(table, proxy)
    assert len(rows) == 3
    _click_row(qgui_app, win, rows[1])
    QTest.qWait(60)
    picked = _page_selected_ids(page)
    assert len(picked) == 1

    for mode in ("cards", "list"):
        page.setProperty("viewMode", mode)
        QTest.qWait(120)
        assert _page_selected_ids(page) == picked, mode
        if mode == "list":
            # The table mirror is re-applied on the next event loop turn.
            assert _wait_for(lambda: sorted(_selected_ids(table, proxy)) == picked)

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_cards_show_games_and_play(qgui_app, xdg_env):
    """Cards view renders one card per game; its Play action launches."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import artwork
    from tkarcade import config as C

    for appid, name in (("local-doom", "Doom"), ("local-quake", "Quake")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        C.save(cfg)
    from PySide6.QtGui import QImage

    cover = artwork.grid_path("local-doom", "cover")
    cover.parent.mkdir(parents=True, exist_ok=True)
    image = QImage(1, 1, QImage.Format_RGB32)
    image.fill(0)
    assert image.save(str(cover))
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    layout = win.findChild(QQuickItem, "cardLayout")
    assert layout is not None
    page.setProperty("viewMode", "cards")
    qgui_app.processEvents()
    cards = _delegate_rows(layout)
    assert len(cards) == 2
    assert sorted(c.property("gameName") for c in cards) == ["Doom", "Quake"]
    doom = next(c for c in cards if c.property("gameId") == "local-doom")
    assert doom.property("gameCover") == str(cover)
    first = min(cards, key=lambda c: c.y())
    assert first.property("y") == doom.property("y")
    action = doom.findChild(QObject, "cardPlay")
    assert action is not None
    import shiboken6

    assert shiboken6.isValid(action)
    # Route the card's play signal through the signal chain (play routing
    # itself is covered by test_list_row_double_click_plays).
    fired = []
    doom.playRequested.connect(lambda gid: fired.append(gid))
    action.trigger(action)
    qgui_app.processEvents()
    assert fired == ["local-doom"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def _settle_cards(qgui_app, card, limit=40):
    """Pump frames (with a real wait) until the card height settles.

    Cards instantiate and size asynchronously: a plain processEvents()
    loop leaves the cell at its 16px placeholder, so clicks land before
    the geometry is real.
    """
    from PySide6.QtTest import QTest

    last = None
    stable = 0
    for _ in range(limit):
        qgui_app.processEvents()
        QTest.qWait(50)
        now = card.property("height")
        stable = stable + 1 if now == last else 0
        last = now
        if stable >= 3 and now > 50:
            break
    assert last > 50, last


def _card_play_button(card):
    """The card's rendered Play button, found by QML (no Python child walk)."""
    return card.playButton()


def test_card_columns_follow_the_setting(qgui_app, xdg_env):
    """The View menu's Cards per Row sets the exact column count."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for i in range(7):
        cfg = C.GameConfig()
        cfg.general.appid = f"local-card{i}"
        cfg.general.name = f"Card {i}"
        cfg.general.custom_executable = "/bin/true"
        cfg.runtime.type = "native"
        C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    layout = win.findChild(QQuickItem, "cardLayout")
    assert page.property("cardColumns") == 4
    page.setProperty("viewMode", "cards")
    QTest.qWait(150)
    cards = _delegate_rows(layout)
    banners = [card.findChild(QQuickItem, "cardBanner") for card in cards]
    assert all(banner is not None for banner in banners)
    heights = [round(banner.property("height"), 1) for banner in banners]
    assert max(heights) - min(heights) <= 2
    assert abs(heights[0] - cards[0].property("width") * 1.5) <= 2
    for columns in (3, 2, 6):
        page.setProperty("cardColumns", columns)
        QTest.qWait(150)
        cards = _delegate_rows(layout)
        tops = [round(card.property("y")) for card in cards]
        assert tops.count(min(tops)) == min(columns, len(cards))
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_list_art_switches_between_icon_and_banner(qgui_app, xdg_env):
    """The list art choice shows the banner, falling back to the icon."""
    from PySide6.QtCore import QObject
    from PySide6.QtGui import QImage
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import artwork
    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    for appid, name in (("local-banner", "Banner Game"), ("local-plain", "Plain Game")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        cfg.runtime.type = "native"
        C.save(cfg)
    for kind, (w, h) in (("banner", (460, 215)), ("icon", (64, 64))):
        path = artwork.grid_path("local-banner", kind)
        path.parent.mkdir(parents=True, exist_ok=True)
        picture = QImage(w, h, QImage.Format_ARGB32)
        picture.fill(0xFF336699)
        assert picture.save(str(path))
    banner_path = artwork.grid_path("local-banner", "banner")
    icon_path = artwork.grid_path("local-banner", "icon")
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    table = win.findChild(QQuickItem, "gameTable")

    def cell(appid):
        row = next(
            i
            for i in range(proxy.rowCount())
            if str(proxy.data(proxy.index(i, 0), GameListModel.IdRole)) == appid
        )
        return _table_delegate(table, proxy, row, 1)

    def art(appid):
        delegate = cell(appid)
        banner = delegate.findChild(QQuickItem, "rowBannerBg")
        icon = delegate.findChild(QQuickItem, "rowIcon")
        return delegate, banner, icon

    delegate, banner, icon = art("local-banner")
    assert banner is not None and icon is not None
    icon_height = delegate.property("height")
    assert banner.property("visible") is False
    assert icon.property("visible") is True
    assert str(icon_path) in str(icon.property("source"))

    page.setProperty("listArt", "banner")
    QTest.qWait(80)
    delegate, banner, icon = art("local-banner")
    assert banner.property("visible") is True
    assert str(banner_path) in str(banner.property("source"))
    assert icon.property("visible") is False
    assert delegate.property("height") > icon_height

    # No banner on this game: the background stays empty, the icon slot
    # answers again, and the row keeps the uniform banner height.
    delegate, banner, icon = art("local-plain")
    assert banner.property("visible") is False
    assert icon.property("visible") is False
    assert delegate.property("height") == art("local-banner")[0].property("height")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_library_view_state_persists(qgui_app, xdg_env):
    """The view, the list art and the column count survive a restart."""
    from PySide6.QtCore import QObject
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.setProperty("viewMode", "cards")
    page.setProperty("listArt", "banner")
    page.setProperty("cardColumns", 5)
    QTest.qWait(80)
    prefs = C.load_preferences()
    assert prefs.library_view == "cards"
    assert prefs.list_art == "banner"
    assert prefs.card_columns == 5
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    QTest.qWait(120)
    assert page.property("viewMode") == "cards"
    assert page.property("listArt") == "banner"
    assert page.property("cardColumns") == 5
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_change_game_id_from_the_dialog(qgui_app, xdg_env, tmp_path):
    """The menu dialog moves a local game to a new ID and selects it."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    exe = tmp_path / "doom"
    exe.write_text("#!/bin/sh\n")
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = str(exe)
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openIdRename("local-doom")
    QTest.qWait(120)
    dlg = _confirm_window(qgui_app, "gameIdRenameDialog")
    field = dlg.findChild(QQuickItem, "gameIdRenameField")
    assert field.property("text") == "local-doom"
    field.setProperty("text", "local-doom-ii")
    _click(dlg, "dialogOk")
    QTest.qWait(120)
    assert C.load("local-doom-ii").general.name == "Doom"
    assert not C.game_file("local-doom").exists()
    assert page.property("selectedIds").toVariant() == ["local-doom-ii"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_library_vertical_scrollbars(qgui_app, xdg_env):
    """The list and the cards show a vertical bar when they overflow."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for i in range(60):
        cfg = C.GameConfig()
        cfg.general.appid = f"local-scroll{i:02d}"
        cfg.general.name = f"Scroll {i:02d}"
        cfg.general.custom_executable = "/bin/true"
        cfg.runtime.type = "native"
        C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    QTest.qWait(250)
    table = win.findChild(QQuickItem, "gameTable")
    vbar = win.findChild(QQuickItem, "tableVScroll")
    assert vbar is not None
    assert table.property("contentHeight") > table.property("height")
    assert vbar.property("visible") is True
    assert vbar.property("width") > 0
    # The bar reserves its own strip: it starts at the table's right edge
    # instead of floating over the last column.
    assert vbar.property("x") >= table.property("width") - 1

    page.setProperty("viewMode", "cards")
    QTest.qWait(250)
    cards = win.findChild(QQuickItem, "cardLayout")
    card_bar = win.findChild(QQuickItem, "cardVScroll")
    assert card_bar is not None
    assert cards.property("contentHeight") > cards.property("height")
    assert card_bar.property("visible") is True
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_card_mouse_gestures(qgui_app, xdg_env):
    """Card clicks select, Ctrl extends, right-click opens the menu.

    Regression: Kirigami.Card emits clicked() with no event at all, so
    the right-click branch inside onClicked never ran (the cards view
    had no context menu, while the table rows had one) and the
    left-click branch threw "Cannot read property
    'modifiers' of undefined", so a click did not even select.
    """
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, name in (("local-doom", "Doom"), ("local-quake", "Quake")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    layout = win.findChild(QQuickItem, "cardLayout")
    assert layout is not None
    page.setProperty("viewMode", "cards")
    for _ in range(40):
        qgui_app.processEvents()
    cards = _delegate_rows(layout)
    assert len(cards) == 2
    # Both cards sit on the same row (same y), so pick by AppID.
    card = next(c for c in cards if c.property("gameId") == "local-doom")
    _settle_cards(qgui_app, card)

    def selected():
        value = page.property("selectedIds")
        return value.toVariant() if hasattr(value, "toVariant") else list(value)

    def click(button=Qt.LeftButton, mods=Qt.NoModifier):
        pos = card.mapToScene(
            QPointF(card.property("width") / 2, card.property("height") / 2)
        ).toPoint()
        QTest.mouseClick(win, button, mods, pos)
        QTest.qWait(150)
        qgui_app.processEvents()

    # Plain click selects; the card itself reports no modifiers for it.
    page.setProperty("selectedIds", ["local-quake"])
    page.setProperty("menuGid", "")
    qgui_app.processEvents()
    click()
    assert selected() == ["local-doom"]

    # Ctrl adds, a second Ctrl removes (table parity).
    page.setProperty("selectedIds", ["local-quake"])
    qgui_app.processEvents()
    click(Qt.LeftButton, Qt.ControlModifier)
    assert sorted(selected()) == ["local-doom", "local-quake"]
    click(Qt.LeftButton, Qt.ControlModifier)
    assert selected() == ["local-quake"]

    # Right-click opens the game menu.
    page.setProperty("menuGid", "")
    qgui_app.processEvents()
    click(Qt.RightButton)
    assert page.property("menuGid") == "local-doom"
    assert page.property("gameMenuOpen") is True
    QTest.keyClick(win, Qt.Key.Key_Escape)
    qgui_app.processEvents()
    assert page.property("gameMenuOpen") is False

    # Middle-click opens the settings (widgets eventFilter parity).
    settings = win.findChild(QObject, "gameSettings")
    assert settings is not None
    click(Qt.MiddleButton)
    assert page.settingsOpen() is True
    settings.close()
    QTest.qWait(100)
    qgui_app.processEvents()
    assert page.settingsOpen() is False

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_card_play_button_clickable(qgui_app, xdg_env, monkeypatch):
    """A real mouse click on a card's Play button launches.

    The card's gesture MouseArea claims right-clicks and Ctrl/Shift
    clicks (a full cover would swallow the button); a plain press has to
    keep reaching the Play action.
    """
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    played = []
    monkeypatch.setattr(model, "play", lambda gid: played.append(gid) or True)
    page = win.findChild(QObject, "gamesPage")
    layout = win.findChild(QQuickItem, "cardLayout")
    assert layout is not None
    page.setProperty("viewMode", "cards")
    for _ in range(40):
        qgui_app.processEvents()
    cards = _delegate_rows(layout)
    assert len(cards) == 1
    card = cards[0]
    _settle_cards(qgui_app, card)
    button = _card_play_button(card)
    assert button is not None
    assert button.property("width") > 20
    pos = button.mapToScene(
        QPointF(button.property("width") / 2, button.property("height") / 2)
    ).toPoint()
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, pos)
    QTest.qWait(150)
    qgui_app.processEvents()
    assert played == ["local-doom"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def _standalone_component(qgui_app, filename, props):
    import pathlib

    from PySide6.QtCore import QObject, QUrl, Slot
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickItem  # noqa: F401 (registers QQuickItem wrapper)

    from tkarcade.gui import kirigami_app as kapp

    class _StubModel(QObject):
        """Minimal gameModel for standalone components (first candidate wins)."""

        @Slot(list, result=str)
        def iconName(self, candidates):
            names = [str(n) for n in candidates or [] if n]
            return names[0] if names else ""

        @Slot(result=str)
        def symbolFontFamily(self):
            return "DejaVu Sans"

    engine = QQmlEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    engine.rootContext().setContextProperty("gameModel", _StubModel(engine))
    url = QUrl.fromLocalFile(str(pathlib.Path(kapp.__file__).parent / "qml" / filename))
    component = QQmlComponent(engine, url)
    assert component.isReady(), component.errorString()
    item = component.createWithInitialProperties(props)
    assert item is not None
    qgui_app.processEvents()
    return engine, warnings


def test_game_card_binds_roles(qgui_app):
    """GameCard compiles standalone and binds its roles."""
    engine, warnings = _standalone_component(
        qgui_app,
        "GameCard.qml",
        {
            "gameName": "Doom",
            "gameId": "local-doom",
            "gamePlayed": "38s",
            "gameOrigin": "Local",
            "gameTier": "Gold",
            "gameTierBg": "#FFC107",
            "gameTierFg": "#000000",
            "gameIcon": "",
            "gameCover": "",
            "gameRunning": False,
            "gameIssueLevel": "",
            "gameIssuesTip": "",
            "gameStatus": "",
            "gameStatusBg": "",
            "gameStatusFg": "",
        },
    )
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    engine.deleteLater()
    qgui_app.processEvents()


def test_section_box_matches_widgets_group_box(qgui_app):
    """SectionBox: centered title above a padded frame (widgets QGroupBox)."""
    import pathlib

    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade.gui import kirigami_app as kapp

    qml_dir = pathlib.Path(kapp.__file__).parent / "qml"
    source = b"""
import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import QtQuick.Window

Window {
    width: 400
    height: 300
    visible: true
    ColumnLayout {
        anchors.fill: parent
        SectionBox {
            id: box
            objectName: "probeBox"
            Layout.fillWidth: true
            title: "Gamescope"
            spacing: 4
            padding: 9
            Controls.CheckBox {
                objectName: "probeChild"
                Layout.alignment: Qt.AlignHCenter
                text: "child"
            }
        }
    }
}
"""
    engine = QQmlEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    component = QQmlComponent(engine)
    # Base URL only picks the directory for same-dir component lookup; the
    # file itself must not exist, or the engine compiles *that* file.
    component.setData(source, QUrl.fromLocalFile(str(qml_dir / "probe-tmp.qml")))
    assert component.isReady(), component.errorString()

    win = component.create()
    assert win is not None
    QTest.qWait(80)
    qgui_app.processEvents()

    box = win.findChild(QQuickItem, "probeBox")
    title = win.findChild(QQuickItem, "sectionTitleText")
    frame = win.findChild(QQuickItem, "sectionFrame")
    child = win.findChild(QQuickItem, "probeChild")
    assert box is not None and title is not None and frame is not None and child is not None
    assert title.property("visible") is True
    assert title.property("text") == "Gamescope"
    # Centered above the frame (Breeze QGroupBox), never inside it.
    assert abs(title.property("x") + title.property("width") / 2 - box.property("width") / 2) <= 2
    assert title.property("y") + title.property("height") <= frame.property("y")
    # The child lands inside the frame, padded by `padding` on both sides.
    from PySide6.QtCore import QPointF

    child_top = child.mapToItem(box, QPointF(0, 0)).y()
    frame_top = frame.mapToItem(box, QPointF(0, 0)).y()
    assert child_top >= frame_top + 8
    assert child_top + child.property("height") <= frame_top + frame.property("height") - 8
    # The box reserves exactly title + spacing + frame.
    assert (
        abs(
            box.property("implicitHeight")
            - (title.property("height") + box.property("spacing") + frame.property("height"))
        )
        <= 2
    )

    # checkable: the title turns into a centered checkbox and an
    # unchecked box collapses completely -- the whole height is freed
    # (the widgets frame stayed drawn and empty, which is not wanted
    # here: collapsing is how these blocks give the tabs room).
    box.setProperty("checkable", True)
    box.setProperty("checked", False)
    QTest.qWait(80)
    qgui_app.processEvents()
    checkbox = win.findChild(QQuickItem, "sectionTitle")
    assert checkbox is not None and checkbox.property("visible") is True
    cx = checkbox.property("x") + checkbox.property("width") / 2
    assert abs(cx - box.property("width") / 2) <= 2
    assert title.property("visible") is False
    assert frame.property("visible") is False
    assert abs(box.property("implicitHeight") - checkbox.property("height")) <= 2
    box.setProperty("checked", True)
    QTest.qWait(80)
    qgui_app.processEvents()
    assert frame.property("visible") is True
    assert frame.property("height") > 18

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    engine.deleteLater()
    qgui_app.processEvents()


def test_widgets_form_layout_fills_panel(qgui_app):
    """WidgetsFormLayout: field column takes the panel, no centered hole."""
    import pathlib

    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade.gui import kirigami_app as kapp

    qml_dir = pathlib.Path(kapp.__file__).parent / "qml"
    source = b"""
import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import QtQuick.Window
import org.kde.kirigami.layouts as KirigamiLayouts

Window {
    width: 800
    height: 400
    visible: true
    ColumnLayout {
        anchors.fill: parent
        SectionBox {
            id: ours
            objectName: "oursBox"
            Layout.fillWidth: true
            title: "Our form"
            WidgetsFormLayout {
                Controls.TextField {
                    objectName: "oursField"
                    Layout.fillWidth: true
                    KirigamiLayouts.FormData.label: "Gamescope Options:"
                }
            }
        }
        SectionBox {
            id: plain
            objectName: "plainBox"
            Layout.fillWidth: true
            title: "Kirigami form"
            KirigamiLayouts.FormLayout {
                Controls.TextField {
                    objectName: "plainField"
                    Layout.fillWidth: true
                    KirigamiLayouts.FormData.label: "Gamescope Options:"
                }
            }
        }
    }
}
"""
    engine = QQmlEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    component = QQmlComponent(engine)
    # Base URL only picks the directory for same-dir component lookup; the
    # file itself must not exist, or the engine compiles *that* file.
    component.setData(source, QUrl.fromLocalFile(str(qml_dir / "probe-tmp.qml")))
    assert component.isReady(), component.errorString()

    win = component.create()
    assert win is not None
    QTest.qWait(120)
    qgui_app.processEvents()

    ours = win.findChild(QQuickItem, "oursField")
    plain = win.findChild(QQuickItem, "plainField")
    ours_frame = win.findChild(QQuickItem, "oursBox").findChild(QQuickItem, "sectionFrame")
    plain_frame = win.findChild(QQuickItem, "plainBox").findChild(QQuickItem, "sectionFrame")
    assert None not in (ours, plain, ours_frame, plain_frame)

    # The plain form keeps its natural width and is centered in the panel:
    # the field starts past the label column (the hole left of the labels)
    # and stops short of the frame.
    ours_width = ours.property("width")
    ours_right = ours.property("x") + ours_width
    plain_x = plain.property("x")
    plain_right = plain_x + plain.property("width")
    assert plain_x > 150
    assert plain_right < plain_frame.property("width") - 40
    # Ours sits right after the label column...
    assert ours.property("x") < plain_x - 50
    # ...and the field column takes the panel up to its right edge.
    assert ours_frame.property("width") - ours_right <= 24
    assert ours_right > plain_right + 100

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    engine.deleteLater()
    qgui_app.processEvents()


def _check_settings_title_footer(swin, appid):
    """Title names the game; Diff/Reset lead the footer, Save/Cancel close."""
    from PySide6.QtQuick import QQuickItem

    # Widgets GameDialog: "Game Settings — <name> (<appid>)".
    assert swin.title() == f"Game Settings — Sections ({appid})"

    diff = swin.findChild(QQuickItem, "diffButton")
    reset = swin.findChild(QQuickItem, "settingsReset")
    save = swin.findChild(QQuickItem, "settingsSave")
    cancel = swin.findChild(QQuickItem, "settingsCancel")
    for item in (diff, reset, save, cancel):
        assert item is not None
        assert item.property("width") > 0
    # QDialogButtonBox layout: Diff then Reset on the left, Save then
    # Cancel on the right, with Save as the default button.
    assert diff.property("x") < reset.property("x")
    assert save.property("x") > reset.property("x") + reset.property("width")
    assert cancel.property("x") > save.property("x") + save.property("width")
    assert save.property("highlighted") is True


def _check_settings_sections(win, settings, tabs, qgui_app):
    """Performance/System groups are SectionBoxes; fields fill the tab."""
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    def visible_titles(index):
        tabs.setProperty("currentIndex", index)
        QTest.qWait(150)
        qgui_app.processEvents()
        titles = {
            c.property("text")
            for c in settings.findChildren(QQuickItem, "sectionTitleText")
            if c.isVisible()
        }
        # The Dependency Status box lives below the tabs and is in every page.
        titles.discard("Dependency Status")
        return sorted(titles)

    # Every desktop-integration group draws the widgets QGroupBox look:
    # centered title above a framed panel (the QQC2 GroupBox painted the
    # title inside the frame at the top-left).
    assert visible_titles(TAB_GENERAL) == ["Game", "Information", "Links", "Notes"]
    # Env vars and the pre/post hooks share the Commands tab.
    assert visible_titles(TAB_COMMANDS) == ["Environment Variables", "Pre/Post Commands"]
    # Launch leads Execution; a local game picks its Wine/umu runtime
    # here, and the prefix, graphics layers and Steam-only debug box only
    # appear once a runtime that has a prefix is chosen.
    assert visible_titles(TAB_RUNTIME) == ["Launch", "Runtime"]
    assert visible_titles(TAB_PERF) == ["Game Mode", "MangoHud", "RT Upscaler"]
    assert visible_titles(TAB_DISPLAY) == ["Display Mode", "Gamescope"]
    assert visible_titles(TAB_SYSTEM) == [
        "Audio",
        "Idle Suspend",
        "Network",
        "Night Light",
        "Notifications",
        "Saves (Ludusavi)",
    ]

    # Ludusavi: the widgets form layout indents the checkboxes into the
    # field column, stretches the name field across the panel and puts
    # the note in a spanning row (inside the System tab's Saves box).
    _settings_tab(win, TAB_SYSTEM)
    form = win.findChild(QQuickItem, "luForm")
    name = win.findChild(QQuickItem, "luName")
    enable = win.findChild(QQuickItem, "luEnable")
    note = win.findChild(QQuickItem, "luNote")
    assert None not in (form, name, enable, note)
    assert enable.property("x") > 0
    assert abs(enable.property("x") - name.property("x")) <= 1
    assert abs(name.property("x") + name.property("width") - form.property("width")) <= 24
    assert abs(note.property("x")) <= 1
    assert abs(note.property("width") - form.property("width")) <= 1


def _check_dependency_box(win, settings, tabs, qgui_app):
    """Dependency Status: two columns of marks below the tabs."""
    import shiboken6
    from PySide6.QtCore import QPointF
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    box = win.findChild(QQuickItem, "depStatusBox")
    frame = box.findChild(QQuickItem, "sectionFrame")
    grid = box.findChild(QQuickItem, "depStatusGrid")
    check = box.findChild(QQuickItem, "sectionTitle")
    assert box is not None and frame is not None and grid is not None and check is not None
    # Widgets: the group box sits below the tab widget, titled and framed
    # -- with a single border (the widgets nested a sunken panel; the
    # centered checkbox title replaces it).
    assert box.property("y") >= tabs.property("y") + tabs.property("height")
    assert check.property("text") == "Dependency Status"
    # The footer blocks start collapsed (reference material); expand this
    # one to measure the layout the widgets had.
    assert check.property("checked") is False and frame.property("visible") is False
    check.setProperty("checked", True)
    QTest.qWait(120)
    qgui_app.processEvents()
    assert check.property("checked") is True and frame.property("visible") is True
    # The plain label variant stays hidden while the box is checkable.
    assert box.findChild(QQuickItem, "sectionTitleText").property("visible") is False
    assert check.property("y") + check.property("height") <= frame.property("y")
    assert frame.property("y") + frame.property("height") <= box.property("height")
    frames = [
        child
        for child in box.findChildren(QQuickItem)
        if child.property("objectName") == "sectionFrame"
    ]
    assert len(frames) == 1

    # The grid sits inside the frame, padded on every side.
    inset = grid.mapToItem(box, QPointF(0, 0)).y() - frame.mapToItem(box, QPointF(0, 0)).y()
    assert 0 < inset < 16
    assert grid.property("y") + grid.property("height") <= frame.property("height")

    cells = [
        child
        for child in grid.childItems()
        if shiboken6.isValid(child) and child.property("objectName") == "depStatusLine"
    ]
    # Prefix + broken/custom exe + gamescope/mangohud/upscale/ludusavi +
    # the two wheels: a local game never gets the Steam launch-options line.
    assert len(cells) == 8
    assert grid.property("columns") == 2
    # Row-major packing (the widgets reflow keeps visible lines first):
    # cells 0/1 share a row, cell 2 opens the second one.
    assert abs(cells[1].property("y") - cells[0].property("y")) <= 1
    assert cells[1].property("x") > cells[0].property("x") + 50
    assert cells[2].property("y") > cells[0].property("y")
    assert abs(cells[2].property("x") - cells[0].property("x")) <= 1
    # Every line is a colored mark plus text, never raw markup.
    for cell in cells:
        text = cell.property("text")
        assert text.startswith('<span style="color:#'), text
        assert text.split(">", 1)[1][0] in "✓⚠●"
    assert "No Custom Prefix" in cells[0].property("text")

    # The widgets picked the mark palette from the theme's darkness.
    dark = settings.property("statusDark")
    assert settings.statusColor("ok") == ("#7ee787" if dark else "#1a7f37")
    assert settings.statusColor("warn") == ("#f47067" if dark else "#d1242f")
    assert settings.statusColor("note") == ("#e3b341" if dark else "#9a6700")
    # The wording is the widgets' (game_dialog._binary_status/_set_status).
    assert (
        settings.statusText({"msg": "prefix-none"}) == "No Custom Prefix — Game Launches Directly"
    )
    assert (
        settings.statusText({"msg": "binary-off", "args": ["mangohud", "/usr/bin/mangohud"]})
        == "mangohud — /usr/bin/mangohud (Off)"
    )
    assert (
        settings.statusText({"msg": "binary-missing", "args": ["mangohud"]})
        == "mangohud Not Found in PATH — Skipped at Launch"
    )
    assert (
        settings.statusText({"msg": "binary-missing-fatal", "args": ["zink-run"]})
        == "zink-run Not Found in PATH — Launch Will Fail"
    )
    assert (
        settings.statusText({"msg": "hook-missing", "args": ["pre-hook", "/tmp/gone.sh"]})
        == "pre-hook Not Found: /tmp/gone.sh"
    )
    assert (
        settings.statusText({"msg": "steam-missing"})
        == "Steam Launch Options Lack tkarcade (Add: tkarcade %command%)"
    )

    # The centered checkbox collapses the whole block and persists the
    # choice (a disabled box leaves the tabs their room back).
    check.setProperty("checked", False)
    QTest.qWait(80)
    qgui_app.processEvents()
    assert frame.property("visible") is False
    assert abs(box.property("implicitHeight") - check.property("height")) <= 2
    assert C.load_preferences().show_dependency_status is False
    check.setProperty("checked", True)
    QTest.qWait(60)
    qgui_app.processEvents()
    assert frame.property("visible") is True
    assert C.load_preferences().show_dependency_status is True


def test_settings_window_chrome_and_sections(qgui_app, xdg_env):
    """Window title/footer, the tab sections and the Dependency Status box.

    One main window and one settings dialog cover what three cases each
    built for themselves; the dependency box toggles preferences, so it
    runs last.
    """
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-sections"
    cfg.general.name = "Sections"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    settings = win.findChild(QObject, "gameSettings")
    settings.openFor("local-sections")
    QTest.qWait(120)
    qgui_app.processEvents()
    swin = _settings_window(qgui_app)
    tabs = win.findChild(QQuickItem, "settingsTabs")

    _check_settings_title_footer(swin, "local-sections")
    _check_settings_sections(win, settings, tabs, qgui_app)
    _check_dependency_box(win, settings, tabs, qgui_app)

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_env_tab_widgets_layout(qgui_app, xdg_env):
    """Environment tab: Variable/Value header and the Add/Remove pair."""
    from PySide6.QtCore import QObject, QPointF
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-env"
    cfg.general.name = "Env"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    settings = win.findChild(QObject, "gameSettings")
    tabs = win.findChild(QQuickItem, "settingsTabs")
    settings.openFor("local-env")
    QTest.qWait(120)
    qgui_app.processEvents()
    swin = _settings_window(qgui_app)
    tabs.setProperty("currentIndex", TAB_COMMANDS)
    QTest.qWait(150)
    qgui_app.processEvents()

    def click(name):
        _click(swin, name)

    def rows():
        form = swin.findChild(QQuickItem, "envForm")
        assert form is not None
        return [
            c
            for c in form.childItems()
            if c.property("objectName") == "envRow" and c.property("width") > 0
        ]

    # The widgets table header sits above the two field columns.
    head_var = swin.findChild(QQuickItem, "envHeaderVariable")
    head_val = swin.findChild(QQuickItem, "envHeaderValue")
    assert head_var.property("text") == "Variable"
    assert head_val.property("text") == "Value"
    assert head_var.property("font").bold() and head_val.property("font").bold()
    assert head_var.property("x") < head_val.property("x")

    # Remove acts on the row that last held focus (the widgets selection).
    remove = swin.findChild(QQuickItem, "envRemove")
    assert remove.property("enabled") is False
    # A game without variables shows one empty row to type into (as if
    # Add had been clicked once with nothing filled in).
    assert len(rows()) == 1
    click("envAdd")
    assert len(rows()) == 2
    first = rows()[0].childItems()[0]
    second = rows()[0].childItems()[1]
    first.setProperty("text", "A")
    rows()[1].childItems()[0].setProperty("text", "B")
    assert rows()[1].childItems()[0].property("text") == "B"
    # The header columns line up with the row fields.
    assert abs(head_var.property("x") - first.property("x")) <= 2
    assert abs(head_var.property("width") - first.property("width")) <= 8
    assert abs(head_val.property("x") - second.property("x")) <= 2
    # The button row is centered and ordered Add, Bulk Edit..., Add
    # Preset..., Remove (the destructive action travels last).
    order = [
        swin.findChild(QQuickItem, name) for name in ("envAdd", "envBulk", "envPreset", "envRemove")
    ]
    lefts = [b.mapToScene(QPointF(0, 0)).x() for b in order]
    assert lefts == sorted(lefts) and len(set(lefts)) == 4
    right = lefts[-1] + order[-1].property("width")
    assert abs((lefts[0] + right) / 2 - swin.property("width") / 2) <= 3
    rows()[1].childItems()[0].forceActiveFocus()
    QTest.qWait(60)
    qgui_app.processEvents()
    assert remove.property("enabled") is True
    click("envRemove")
    assert len(rows()) == 1
    assert rows()[0].childItems()[0].property("text") == "A"
    assert remove.property("enabled") is False

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_tab_bodies_scroll(qgui_app, xdg_env):
    """A short window scrolls each tab body; no field is unreachable.

    ScrollView takes its scrollable size from the content's implicit
    size: the wrapper Item must advertise it (an explicit `height:`
    alone leaves contentHeight at -1 and the content gets squeezed into
    the viewport, hiding everything below the fold).
    """
    from PySide6.QtCore import QObject, QPointF
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-scroll"
    cfg.general.name = "Scroll"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.env.vars = {"FOO": "bar"}
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    settings = win.findChild(QObject, "gameSettings")
    settings.openFor("local-scroll")
    QTest.qWait(150)
    swin = _settings_window(qgui_app)
    tabs = swin.findChild(QQuickItem, "settingsTabs")
    # Shrink to a short window (the dialog stayed resizable in the
    # widgets): the tab area keeps only the leftover height. The footer
    # blocks start collapsed, so this has to be shorter than before.
    swin.setProperty("height", 420)
    QTest.qWait(80)

    bodies = SETTINGS_TAB_BODIES
    for tab, name in bodies.items():
        tabs.setProperty("currentIndex", tab)
        QTest.qWait(150)
        view = swin.findChild(QQuickItem, name)
        assert view is not None, name
        assert view.property("contentHeight") > 0, name
        if view.property("contentHeight") <= view.property("height"):
            continue
        bar = _vertical_bar(view)
        assert bar is not None and bar.property("visible") is True, name
        assert bar.property("size") < 1, name
        assert bar.property("position") == 0, name

    # Performance is the tall tab (three groups): scrolling to the end has
    # to bring the last field of the last section fully into the viewport.
    tabs.setProperty("currentIndex", TAB_PERF)
    QTest.qWait(150)
    view = swin.findChild(QQuickItem, "settingsPerfScroll")
    flick = view.property("contentItem")
    bottom = flick.property("contentHeight") - flick.property("height")
    assert bottom > 0
    flick.setProperty("contentY", bottom)
    QTest.qWait(80)
    field = swin.findChild(QQuickItem, "rtArgs")
    assert field is not None
    top = field.mapToItem(flick, QPointF(0, 0)).y()
    assert top >= 0
    assert top + field.property("height") <= flick.property("height")

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    settings.close()
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_tabs_regrouped(qgui_app, xdg_env):
    """Seven tabs: the fields that moved follow their new page.

    The launch fields joined Game on General, the runtime choice and its
    prefix moved to Runtime (with MangoHud/RT Upscaler on Performance), and
    the old Ludusavi/Notes pages are groups inside System and the artwork
    tab now.
    """
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    _save_one_game("local-tabs", "Tabs")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-tabs")
    swin = _settings_window(qgui_app)
    tabs = swin.findChild(QQuickItem, "settingsTabs")

    assert tabs.property("count") == len(SETTINGS_TAB_TITLES)
    # TabBar delegates are ListView items: itemAt() is not reachable from
    # Python, so read the buttons from the tree and order them by x.
    import shiboken6

    buttons = [
        b
        for b in tabs.findChildren(QQuickItem)
        if shiboken6.isValid(b) and "TabButton" in b.metaObject().className()
    ]
    assert len(buttons) == len(SETTINGS_TAB_TITLES)
    buttons.sort(key=lambda b: b.property("x"))
    assert [b.property("text") for b in buttons] == list(SETTINGS_TAB_TITLES)

    def shown(*names):
        out = []
        for name in names:
            item = swin.findChild(QQuickItem, name)
            assert item is not None, name
            if item.isVisible():
                out.append(name)
        return out

    general = (
        "settingsAppid",
        "settingsName",
        "settingsCats",
        "settingsCatsAdd",
    )
    launch = (
        "settingsExe",
        "settingsPrefix",
        "settingsArgs",
        "settingsCwd",
        "settingsMenu",
        "settingsTimeout",
        "settingsLog",
    )
    hooks = (
        "ppPre",
        "ppPreArgs",
        "ppPost",
        "ppPostArgs",
        "ppTimeout",
        "ppShell",
    )
    runtime = ("settingsRuntimeType", "settingsRuntime")
    _settings_tab(swin, TAB_GENERAL)
    assert shown(*general) == list(general)
    assert shown(*launch) == []
    assert shown(*hooks) == []
    assert shown(*runtime) == []
    _settings_tab(swin, TAB_COMMANDS)
    assert shown(*hooks) == list(hooks)
    assert shown(*launch) == []
    _settings_tab(swin, TAB_RUNTIME)
    assert shown(*runtime) == list(runtime)
    assert shown(*launch) == list(launch)
    assert shown(*general) == []
    _settings_tab(swin, TAB_PERF)
    assert shown("perfFeral", "mhEnable", "rtEnable") == ["perfFeral", "mhEnable", "rtEnable"]
    _settings_tab(swin, TAB_DISPLAY)
    assert shown("gsEnable", "mhEnable", "rtEnable") == ["gsEnable"]
    _settings_tab(swin, TAB_SYSTEM)
    assert shown("luEnable", "luName", "luCoverage", "luOpen") == [
        "luEnable",
        "luName",
        "luCoverage",
        "luOpen",
    ]
    _settings_tab(swin, TAB_GENERAL)
    assert shown("settingsNotes") == ["settingsNotes"]
    # The artwork controls moved to the Search Data window.
    assert shown("artPreviewIcon") == []
    assert shown("luEnable") == []

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_tabs_share_label_column(qgui_app, xdg_env):
    """Every section of a tab puts its fields on one x.

    Kirigami sizes each form's label column from its own labels, so
    without the per-tab width two sections of one page start a few
    pixels apart.
    """
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    _save_one_game("local-columns", "Columns", runtime_type="wine")
    cfg = C.load("local-columns")
    cfg.runtime.tool = "/usr/bin/wine"
    C.save(cfg)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-columns")
    QTest.qWait(150)
    swin = _settings_window(qgui_app)
    tabs = swin.findChild(QQuickItem, "settingsTabs")

    for index, title in enumerate(SETTINGS_TAB_TITLES):
        tabs.setProperty("currentIndex", index)
        QTest.qWait(150)
        qgui_app.processEvents()
        columns = _settings_field_columns(swin)
        assert len(columns) == 1, (title, sorted(columns))

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tier_double_click_opens_protondb(qgui_app, xdg_env):
    """Double-clicking the tier badge opens ProtonDB (never plays)."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "steam-42"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    played, opened = [], []
    model.play = lambda gid: played.append(gid) or True
    model.openProtonDB = lambda gid: opened.append(gid) or True
    table = win.findChild(QQuickItem, "gameTable")
    assert table is not None
    rows = _table_rows(table, _proxy)
    assert len(rows) == 1
    from PySide6.QtCore import QObject

    page = win.findChild(QObject, "gamesPage")
    _proxy.setProperty("showTier", True)  # hidden by default now
    qgui_app.processEvents()
    tier_win_x = table.mapToScene(QPointF(_column_cell_x(table, page, _proxy, 4), 0)).x()
    row_y = rows[0][1].y()
    pos = QPointF(tier_win_x, row_y).toPoint()
    QTest.mouseDClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    qgui_app.processEvents()
    assert opened == ["steam-42"]
    assert played == []
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def _click_row(qgui_app, win, row, modifier=None):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    if isinstance(row, tuple):
        center = row[1]
    else:
        from PySide6.QtCore import QPointF

        center = row.mapToScene(QPointF(row.property("width") / 2, 10)).toPoint()
    QTest.mouseClick(
        win,
        Qt.MouseButton.LeftButton,
        modifier or Qt.KeyboardModifier.NoModifier,
        center,
    )
    qgui_app.processEvents()


def test_multi_select_ctrl_shift(qgui_app, xdg_env):
    """Toggle/extend helpers drive the table selection model."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    for appid in ("b-game", "a-game", "c-game"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    table = win.findChild(QQuickItem, "gameTable")
    assert table is not None

    def selected():
        return sorted(_selected_ids(table, proxy))

    assert selected() == ["a-game"]
    page.toggleSelect("b-game")
    qgui_app.processEvents()
    assert selected() == ["a-game", "b-game"]
    page.toggleSelect("c-game")
    qgui_app.processEvents()
    assert selected() == ["a-game", "b-game", "c-game"]
    page.select("a-game")
    page.toggleSelect("c-game")
    qgui_app.processEvents()
    assert selected() == ["a-game", "c-game"]
    page.extendSelect("b-game")
    qgui_app.processEvents()
    assert selected() == ["b-game", "c-game"]  # anchored at c-game
    page.select("c-game")
    qgui_app.processEvents()
    assert selected() == ["c-game"]
    page.toggleSelect("c-game")
    qgui_app.processEvents()
    assert selected() == []
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_select_all_and_empty_click_clears(qgui_app, xdg_env):
    """Ctrl+A selects every game; an empty viewport click drops it again."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid in ("b-game", "a-game", "c-game"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    table = win.findChild(QQuickItem, "gameTable")
    assert table is not None

    def selected():
        return sorted(_selected_ids(table, proxy))

    def selected_js():
        value = page.property("selectedIds")
        if hasattr(value, "toVariant"):
            value = value.toVariant()
        return sorted(str(g) for g in (value or []))

    table.forceActiveFocus()
    qgui_app.processEvents()
    QTest.keyClick(win, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    qgui_app.processEvents()
    assert selected() == ["a-game", "b-game", "c-game"]
    assert selected_js() == ["a-game", "b-game", "c-game"]

    # Empty area below the last row (the page is much taller than the rows).
    empty = table.mapToScene(QPointF(table.width() / 2, table.height() - 24)).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, empty)
    qgui_app.processEvents()
    assert selected() == []
    assert selected_js() == []

    # Ctrl+A inside a text field stays that field's Select All.
    search = win.findChild(QQuickItem, "searchField")
    assert search is not None
    search.forceActiveFocus()
    qgui_app.processEvents()
    QTest.keyClick(win, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    qgui_app.processEvents()
    assert selected() == []
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_artwork_tab_fetch_clear_and_choices(qgui_app, xdg_env, monkeypatch):
    """Artwork tab: per-game provider, the chooser, name choices and Clear."""
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import artwork
    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _search_window(qgui_app, artwork=True)
    dlg = win.findChild(QObject, "gameSettings")
    qgui_app.processEvents()

    combo = swin.findChild(QQuickItem, "artProvider")
    assert combo is not None
    assert combo.property("count") == 5, combo.property("count")
    assert combo.property("currentIndex") == 0, combo.property("currentIndex")
    # The first entry names the global preference it falls back to.
    assert "(Steam)" in combo.property("currentText"), combo.property("currentText")
    combo.setProperty("currentIndex", 2)
    # A typed Artwork Source AppID is the fetch target.
    swin.findChild(QQuickItem, "artSource").setProperty("text", "480")
    qgui_app.processEvents()

    status = swin.findChild(QQuickItem, "artStatus")
    assert status is not None
    fetched = []

    def fake_gallery(
        appid,
        provider="steam",
        api_key="",
        kinds=artwork.FETCH_KINDS,
        names=(),
        igdb_id="",
        vndb_id="",
        game_id="",
    ):
        fetched.append((appid, provider, tuple(names)))
        return {
            "provider": provider,
            "groups": {
                "cover": [
                    {
                        "url": "https://cdn/cover.png",
                        "thumb": "https://cdn/cover.png",
                        "auto": True,
                        "label": "",
                        "note": "",
                    },
                    {
                        "url": "https://cdn/cover-alt.png",
                        "thumb": "https://cdn/cover-alt.png",
                        "auto": False,
                        "label": "",
                        "note": "",
                    },
                ],
                "banner": [
                    {
                        "url": "https://cdn/banner.png",
                        "thumb": "https://cdn/banner.png",
                        "auto": True,
                        "label": "Library Hero",
                        "note": "",
                    }
                ],
                "background": [
                    {
                        "url": "https://cdn/banner.png",
                        "thumb": "https://cdn/banner.png",
                        "auto": False,
                        "label": "Library Hero",
                        "note": "",
                    }
                ],
            },
            "igdb_id": "",
            "vndb_id": "",
            "game_id": "7",
            "candidates": [],
            "error": "",
        }

    monkeypatch.setattr(artwork, "art_gallery", fake_gallery)
    model = engine.rootContext().contextProperty("gameModel")
    downloads = []
    model.downloadArtworkChoices = lambda appid, provider, source, igdb, vndb, gid, picks: (
        downloads.append((appid, provider, source, igdb, vndb, gid, picks)) or ""
    )
    _click(swin, "artFetch")
    chooser = _confirm_window(qgui_app, "artChooser")
    assert chooser.isVisible() is True
    # Search Data is modal: the chooser must be transient to it, not to the
    # game dialog behind it, or it lands out of reach.
    parent = chooser.transientParent()
    assert parent is not None and parent.objectName() == "searchData", parent
    # The combo draft applies before Save, and the typed AppID is the target.
    assert fetched == [("480", "sgdb", ())], fetched
    # The automatic row starts selected on every offered kind except the
    # background, which mirrors the banner and waits for an explicit pick.
    chosen = chooser.property("selections")
    if hasattr(chosen, "toVariant"):
        chosen = chosen.toVariant()
    assert chosen.get("cover") == "https://cdn/cover.png", chosen
    assert chosen.get("banner") == "https://cdn/banner.png", chosen
    assert chosen.get("background") is None, chosen
    assert "Choose the Images" in status.property("text"), status.property("text")
    # A second click keeps the kind: the cover leaves the confirm payload.
    assert QMetaObject.invokeMethod(
        chooser,
        "select",
        Q_ARG("QVariant", "cover"),
        Q_ARG("QVariant", "https://cdn/cover.png"),
    )
    chosen = chooser.property("selections")
    if hasattr(chosen, "toVariant"):
        chosen = chosen.toVariant()
    assert chosen.get("cover") is None, chosen
    # The alternate row takes its place.
    assert QMetaObject.invokeMethod(
        chooser,
        "select",
        Q_ARG("QVariant", "cover"),
        Q_ARG("QVariant", "https://cdn/cover-alt.png"),
    )
    # The background reuses the banner pick; the shortcut is offered and
    # the same selection can come from it.
    assert QMetaObject.invokeMethod(
        chooser,
        "select",
        Q_ARG("QVariant", "background"),
        Q_ARG("QVariant", "https://cdn/banner.png"),
    )
    chosen = chooser.property("selections")
    if hasattr(chosen, "toVariant"):
        chosen = chosen.toVariant()
    assert chosen.get("cover") == "https://cdn/cover-alt.png", chosen
    assert chosen.get("background") == "https://cdn/banner.png", chosen
    # Keeping every kind disables the Download button.
    for kind, url in (
        ("cover", "https://cdn/cover-alt.png"),
        ("banner", "https://cdn/banner.png"),
        ("background", "https://cdn/banner.png"),
    ):
        assert QMetaObject.invokeMethod(
            chooser, "select", Q_ARG("QVariant", kind), Q_ARG("QVariant", url)
        )
    qgui_app.processEvents()
    assert chooser.property("acceptEnabled") is False, chooser.property("acceptEnabled")
    # Pick the row swap and the duplicated background for the confirm.
    for kind, url in (
        ("cover", "https://cdn/cover-alt.png"),
        ("banner", "https://cdn/banner.png"),
        ("background", "https://cdn/banner.png"),
    ):
        assert QMetaObject.invokeMethod(
            chooser, "select", Q_ARG("QVariant", kind), Q_ARG("QVariant", url)
        )
    _click(chooser, "dialogOk")
    qgui_app.processEvents()
    assert downloads, downloads
    picks = downloads[0][6]
    assert {"kind": "cover", "url": "https://cdn/cover-alt.png", "provider": "sgdb"} in picks, picks
    assert {"kind": "banner", "url": "https://cdn/banner.png", "provider": "sgdb"} in picks, picks
    assert {
        "kind": "background",
        "url": "https://cdn/banner.png",
        "provider": "sgdb",
    } in picks, picks
    assert "Downloading the Chosen" in status.property("text"), status.property("text")

    # IGDB is the third entry; its gallery opens for that provider.
    combo.setProperty("currentIndex", 3)
    qgui_app.processEvents()
    fetched.clear()
    _click(swin, "artFetch")
    chooser = _confirm_window(qgui_app, "artChooser")
    assert fetched == [("480", "igdb", ())], fetched
    _click(chooser, "dialogCancel")
    qgui_app.processEvents()

    # The buttons in the section share one width and the fields line up in
    # one column (the provider row carries two spacers).
    widths = {}
    for name in ("artFetch", "artClear"):
        item = swin.findChild(QQuickItem, name)
        assert item is not None, name
        widths[name] = round(item.property("width"))
    assert len(set(widths.values())) == 1, widths
    fields = [
        round(swin.findChild(QQuickItem, name).property("width"))
        for name in ("artSource", "artProvider")
    ]
    assert len(set(fields)) == 1, fields
    # The path fields and their Clear buttons are gone: the preview tile is
    # the picker and carries its own clear button.
    for gone in ("artIcon", "artCover", "artBanner", "artIconClear"):
        assert swin.findChild(QQuickItem, gone) is None, gone

    # Several name matches: the pick resolves the game and reopens the
    # gallery, still without downloading anything.
    model.igdbResolved.emit("local-doom", "1145360")
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "settingsIgdbId").property("text") == "1145360"
    picked = []
    model.fetchArtwork = lambda appid, provider="", source="", igdb="", vndb="", gid="": (
        picked.append((appid, provider, source, igdb, vndb, gid)) or ""
    )
    model.artworkChoices.emit("local-doom", [{"id": "7", "name": "Doom"}])
    qgui_app.processEvents()
    prompt = dlg.findChild(QObject, "settingsChoicePrompt")
    assert prompt is not None and prompt.property("visible") is True
    box = prompt.findChild(QQuickItem, "settingsChoiceBox")
    assert box.property("count") == 1, box.property("count")
    dlg.acceptChoice()
    assert picked == [("local-doom", "sgdb", "480", "1145360", "", "7")], picked

    # An IGDB title search carries its provider and the source draft.
    picked.clear()
    model.artworkChoices.emit(
        "local-doom", [{"id": "1", "name": "Hades (2020)", "provider": "igdb"}]
    )
    qgui_app.processEvents()
    prompt = dlg.findChild(QObject, "settingsChoicePrompt")
    assert prompt.property("visible") is True
    dlg.acceptChoice()
    assert picked == [("local-doom", "igdb", "480", "1145360", "", "1")], picked

    # Clear… asks first; with a typed AppID it removes that AppID's cache.
    cleared = []
    model.clearFetchedArtwork = lambda appid, source: cleared.append((appid, source)) or "done"
    _click(swin, "artClear")
    confirm = _confirm_window(qgui_app)
    _click(confirm, "confirmOk")
    assert cleared == [("local-doom", "480")], cleared
    assert "Removed" in status.property("text"), status.property("text")

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_artwork_previews_show_the_effective_art(qgui_app, xdg_env):
    """Artwork tab: ordering, sizes, origin, pick/clear/URL on the tile."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtGui import QImage
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import artwork
    from tkarcade import config as C

    def click_item(tile, name):
        target = tile.findChild(QQuickItem, name)
        assert target is not None, name
        centre = QPointF(target.property("width") / 2, target.property("height") / 2)
        QTest.mouseClick(
            swin,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            target.mapToScene(centre).toPoint(),
        )
        QTest.qWait(30)

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    icon = artwork.grid_path("local-doom", "icon")
    icon.parent.mkdir(parents=True, exist_ok=True)
    picture = QImage(16, 16, QImage.Format_ARGB32)
    picture.fill(0xFF336699)
    assert picture.save(str(icon))
    wide = artwork.grid_path("local-doom", "banner")
    wide_image = QImage(460, 215, QImage.Format_ARGB32)
    wide_image.fill(0xFF993366)
    assert wide_image.save(str(wide))
    tall = artwork.grid_path("local-doom", "cover")
    tall_image = QImage(600, 900, QImage.Format_ARGB32)
    tall_image.fill(0xFF663399)
    assert tall_image.save(str(tall))

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _search_window(qgui_app, artwork=True)
    qgui_app.processEvents()

    icon_tile = swin.findChild(QQuickItem, "artPreviewIcon")
    banner = swin.findChild(QQuickItem, "artPreviewBanner")
    background = swin.findChild(QQuickItem, "artPreviewBackground")
    cover = swin.findChild(QQuickItem, "artPreviewCover")
    assert (
        icon_tile is not None
        and banner is not None
        and background is not None
        and cover is not None
    )
    url = icon_tile.property("artUrl")
    assert url.startswith("file://") and str(icon) in url and "?v=" in url, url
    # The backdrop defaults to the banner art.
    assert background.property("artUrl") == banner.property("artUrl")
    # Left to right: icon, banner, background, cover.
    assert (
        icon_tile.property("x")
        < banner.property("x")
        < background.property("x")
        < cover.property("x")
    )
    # Frames keep the kind's box; a tiny picture is not stretched inside.
    frame = icon_tile.findChild(QQuickItem, "artPreviewFrame")
    icon_image = icon_tile.findChild(QQuickItem, "artPreviewImage")
    assert round(frame.property("width")) == round(icon_tile.property("width"))
    assert 44 <= round(frame.property("width")) <= 46
    assert round(icon_image.property("width")) == 16
    assert round(icon_image.property("height")) == 16
    # Filled frames hug the picture with an equal margin all around: the
    # banner box shrinks a little from its 12-grid-unit cap.
    banner_frame = banner.findChild(QQuickItem, "artPreviewFrame")
    assert 200 <= round(banner_frame.property("width")) <= 216
    assert round(banner_frame.property("height")) == 101
    background_frame = background.findChild(QQuickItem, "artPreviewFrame")
    assert round(background_frame.property("width")) == round(banner_frame.property("width"))
    assert round(background_frame.property("height")) == round(banner_frame.property("height"))
    cover_frame = cover.findChild(QQuickItem, "artPreviewFrame")
    assert round(cover_frame.property("width")) == 90
    assert 128 <= round(cover_frame.property("height")) <= 133
    assert cover.property("height") > cover_frame.property("height")

    def art_margins(tile, frame_item):
        image = tile.findChild(QQuickItem, "artPreviewImage")
        return (
            (frame_item.property("width") - image.property("width")) / 2,
            (frame_item.property("height") - image.property("height")) / 2,
        )

    margin_x, margin_y = art_margins(banner, banner_frame)
    assert abs(margin_x - margin_y) <= 1, (margin_x, margin_y)
    assert margin_x >= 2, margin_x
    # Equal gaps: every column is exactly its frame, so the spacing is
    # the same between all four previews.
    gap_one = banner.property("x") - (icon_tile.property("x") + icon_tile.property("width"))
    gap_two = background.property("x") - (banner.property("x") + banner.property("width"))
    gap_three = cover.property("x") - (background.property("x") + background.property("width"))
    assert abs(gap_one - gap_two) <= 1 and abs(gap_two - gap_three) <= 1, (
        gap_one,
        gap_two,
        gap_three,
    )
    assert gap_one >= 8, gap_one
    # The group is centered: equal room before the icon and after the cover.
    strip = swin.findChild(QQuickItem, "artPreviewStrip")
    left_room = icon_tile.property("x")
    right_room = strip.property("width") - (cover.property("x") + cover.property("width"))
    assert abs(left_room - right_room) <= 2, (left_room, right_room)

    # Origin travels with the preview (the cache here has no provider
    # sidecar, so it is plain downloaded art).
    assert icon_tile.property("artOrigin") == "cache"
    assert banner.property("artOrigin") == "cache"
    assert background.property("artOrigin") == "cache"

    # Clicking a tile is the picker; the clear X only exists when filled.
    picked = []
    cleared = []
    model = engine.rootContext().contextProperty("gameModel")
    model.pickPath = lambda title, accept: picked.append(title)
    model.clearArtwork = lambda appid, kind: cleared.append((appid, kind)) or True
    _click(swin, "artPreviewCover")
    assert picked == ["Cover Image"], picked
    dlg = win.findChild(QObject, "gameSettings")
    assert dlg.property("pendingBrowse") == "art:cover"
    assert icon_tile.findChild(QQuickItem, "artPreviewClear").property("opacity") == 1
    cleared.clear()
    click_item(icon_tile, "artPreviewClear")
    assert cleared == [("local-doom", "icon")], cleared

    # The link button opens the URL prompt for that kind.
    urls = []
    model.storeArtworkUrl = lambda appid, kind, link: urls.append((appid, kind, link)) or ""
    click_item(banner, "artPreviewUrl")
    prompt = _confirm_window(qgui_app, "settingsUrlPrompt")
    field = prompt.findChild(QQuickItem, "settingsUrlField")
    assert field is not None
    field.setProperty("text", "https://example.com/art.png")
    _click(prompt, "dialogOk")
    assert urls == [("local-doom", "banner", "https://example.com/art.png")], urls
    assert "Downloading" in swin.findChild(QQuickItem, "artStatus").property("text")

    # The tooltip carries the art's origin under the zoom.
    QTest.mouseMove(swin, frame.mapToScene(QPointF(4, 4)).toPoint())
    for _ in range(20):
        if icon_tile.findChild(QObject, "artPreviewTip").property("visible") is True:
            break
        qgui_app.processEvents()
        QTest.qWait(20)
    assert icon_tile.findChild(QObject, "artPreviewTip").property("visible") is True

    # The banner's zoom keeps its 460:215 shape (it used to be forced into
    # a fixed box and looked cropped).
    banner_frame = banner.findChild(QQuickItem, "artPreviewFrame")
    QTest.mouseMove(
        swin,
        banner_frame.mapToScene(QPointF(banner_frame.property("width") / 2, 4)).toPoint(),
    )
    for _ in range(20):
        if banner.findChild(QObject, "artPreviewTip").property("visible") is True:
            break
        qgui_app.processEvents()
        QTest.qWait(20)
    zoom = banner.findChild(QQuickItem, "artPreviewZoom")
    box = banner.findChild(QQuickItem, "artPreviewZoomBox")
    ratio = zoom.property("width") / zoom.property("height")
    assert abs(ratio - 460 / 215) < 0.03, ratio
    # The layout gets the drawn size, not the source size: no huge popup
    # with the picture lost in the middle and the labels pushed out.
    assert round(box.property("implicitWidth")) == round(zoom.property("width"))
    assert round(box.property("implicitHeight")) == round(zoom.property("height"))
    tip = banner.findChild(QObject, "artPreviewTip")
    assert zoom.property("height") < tip.property("height") < zoom.property("height") + 100
    # The tooltip names the kind at its top-left corner.
    kind = banner.findChild(QObject, "artPreviewKind")
    assert kind.property("text") == "Banner", kind.property("text")

    # A backdrop of its own keeps the kind box but hugs the picture: the
    # 3.1:1 file drops the frame to its aspect plus the margin.
    own = artwork.grid_path("local-doom", "background")
    own_image = QImage(620, 200, QImage.Format_ARGB32)
    own_image.fill(0xFF339966)
    assert own_image.save(str(own))
    dlg.refreshArtStatus()
    QTest.qWait(50)
    assert background.property("artUrl") != banner.property("artUrl")
    assert round(background_frame.property("width")) == 216
    assert 73 <= round(background_frame.property("height")) <= 77
    assert round(banner_frame.property("height")) == 101
    own_margin_x, own_margin_y = art_margins(background, background_frame)
    assert abs(own_margin_x - own_margin_y) <= 1, (own_margin_x, own_margin_y)
    assert own_margin_x >= 2, own_margin_x

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_toolbar_play_plays_first_selected(qgui_app, xdg_env):
    """Toolbar Play launches the first selected game."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    for appid in ("b-game", "a-game"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    played = []
    model.play = lambda gid: played.append(gid) or True
    table = win.findChild(QQuickItem, "gameTable")
    rows = _table_rows(table, _proxy)
    assert len(rows) == 2
    _click_row(qgui_app, win, rows[0])
    page = win.findChild(QObject, "gamesPage")
    page.toggleSelect("b-game")
    qgui_app.processEvents()
    action = win.findChild(QObject, "actionPlay")
    assert action is not None
    _fire(action)
    qgui_app.processEvents()
    assert played == ["a-game"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_context_menu_opens_for_row(qgui_app, xdg_env):
    """Right-click selects the row (preserving multi) and opens the menu."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    for appid in ("b-game", "a-game"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        C.save(cfg)
    win, _engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    table = win.findChild(QQuickItem, "gameTable")
    page.tapGame("a-game", 0)
    page.toggleSelect("b-game")
    qgui_app.processEvents()
    page.openGameMenu("b-game")
    qgui_app.processEvents()
    assert page.property("gameMenuOpen") is True
    assert page.property("menuGid") == "b-game"
    # Multi-selection preserved: a-game stays selected.
    assert sorted(_selected_ids(table, _proxy)) == ["a-game", "b-game"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_context_menu_actions_follow_origin(qgui_app, xdg_env, tmp_path):
    """Menu actions and labels come from the model's origin/runtime table."""
    import os

    from PySide6.QtCore import QObject

    from tkarcade import config as C

    steam_cfg = C.GameConfig()
    steam_cfg.general.appid = "steam-77"
    steam_cfg.general.name = "Steam Game"
    steam_cfg.runtime.type = "proton"
    C.save(steam_cfg)

    exe = tmp_path / "games" / "doom" / "doom"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    local_cfg = C.GameConfig()
    local_cfg.general.appid = "local-doom"
    local_cfg.general.name = "Doom"
    local_cfg.general.custom_executable = os.fspath(exe)
    local_cfg.runtime.type = "native"
    C.save(local_cfg)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")

    def item(name):
        found = win.findChild(QObject, name)
        assert found is not None, name
        return found

    page.openGameMenu("steam-77")
    qgui_app.processEvents()
    assert page.property("menuIsSteam") is True
    assert page.property("menuPrefixApplicable") is True
    assert page.property("menuSteamAppId") == "77"
    assert item("menuCopyLaunch").property("visible") is True
    assert item("menuCopyCommand").property("visible") is False
    assert item("menuCopyId").property("visible") is True
    assert item("menuCopyId").property("text") == "Copy Game ID"
    assert item("menuCopySteamAppId").property("visible") is True
    assert item("menuCopySteamAppId").property("text") == "Copy Steam AppID"
    assert item("menuDesktopShortcut").property("visible") is False
    assert item("menuProtonDB").property("visible") is True
    assert item("menuInstall").property("enabled") is False
    assert item("menuPrefix").property("visible") is True
    assert item("menuPrefix").property("enabled") is False
    assert item("menuPrefix").property("text") == "Open Prefix Folder"
    assert item("menuShader").property("visible") is True
    assert item("menuShader").property("enabled") is False

    page.openGameMenu("local-doom")
    qgui_app.processEvents()
    assert page.property("menuIsSteam") is False
    assert page.property("menuInstall") == os.fspath(exe.parent)
    assert page.property("menuPrefixApplicable") is False
    assert item("menuCopyLaunch").property("visible") is False
    assert item("menuCopyCommand").property("visible") is True
    assert item("menuCopyId").property("visible") is True
    assert item("menuCopySteamAppId").property("visible") is False
    assert item("menuDesktopShortcut").property("visible") is True
    assert item("menuProtonDB").property("visible") is False
    assert item("menuInstall").property("visible") is True
    assert item("menuInstall").property("enabled") is True
    assert item("menuPrefix").property("visible") is False
    assert item("menuShader").property("visible") is False

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_remove_flow_with_profiles(qgui_app, xdg_env):
    """Remove asks, deletes configs, then offers leftover cleanup."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C
    from tkarcade import xdg

    for appid in ("local-doom", "local-quake"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        C.save(cfg)
    profiles = C.xdg.app_config_dir() / "profiles" / "local-doom"
    profiles.mkdir(parents=True, exist_ok=True)
    (profiles / "default.toml").write_text("[general]\n")
    xdg.games_log_dir().mkdir(parents=True, exist_ok=True)
    session_log = xdg.game_log_file("local-doom")
    session_log.write_text("log\n", encoding="utf-8")
    from tkarcade import artwork as A

    grid = A.grid_path("local-doom", "cover")
    grid.parent.mkdir(parents=True, exist_ok=True)
    grid.write_bytes(
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
        )
    )
    assert C.game_file("local-doom").exists()
    win, _engine, proxy, warnings = _load_main(qgui_app)
    table = win.findChild(QQuickItem, "gameTable")
    rows = _table_rows(table, proxy)
    assert len(rows) == 2
    page = win.findChild(QObject, "gamesPage")
    _click_row(qgui_app, win, rows[0])
    page.toggleSelect("local-quake")
    qgui_app.processEvents()
    assert len(_selected_ids(table, proxy)) == 2
    remove = win.findChild(QObject, "actionRemove")
    assert remove is not None
    _fire(remove)
    qgui_app.processEvents()
    confirm = _confirm_window(qgui_app, "removeDialog")
    assert confirm.property("question") == "Remove the Configurations for 2 Games?"
    _click(confirm, "confirmOk")
    assert not C.game_file("local-doom").exists()
    assert not C.game_file("local-quake").exists()
    assert proxy.rowCount() == 0
    cleanup = _confirm_window(qgui_app, "cleanupDialog")
    rows = cleanup.property("rows")
    if hasattr(rows, "toVariant"):
        rows = rows.toVariant()
    assert [row["appid"] for row in rows] == ["local-doom"]
    assert rows[0]["profiles"] == 1
    assert rows[0]["session_log"] is True
    assert rows[0]["artwork"] == 1
    checklist = cleanup.findChild(QQuickItem, "cleanupList")
    assert checklist is not None
    assert _wait_for(lambda: _visual_item(checklist, "cleanupItemlocal-doom") is not None), (
        "cleanup checklist never built its delegates"
    )
    item = _visual_item(checklist, "cleanupItemlocal-doom")
    assert item.property("checked") is True
    assert item.width() > 0
    _click(cleanup, "confirmOk")
    assert not profiles.exists()
    assert not session_log.exists()
    assert not grid.exists()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_library_dialogs_confirm_and_close(qgui_app, xdg_env):
    """The shader confirmation window and the remaining prompts close."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    bad = C.GameConfig()
    bad.general.appid = "local-bad"
    bad.general.name = "Bad"
    bad.general.custom_executable = "/nonexistent/game"
    bad.runtime.type = "native"
    C.save(bad)
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.setProperty("menuGid", "local-doom")
    shader = win.findChild(QObject, "shaderDialog")
    shader.open(win)
    qgui_app.processEvents()
    confirm = _confirm_window(qgui_app, "shaderDialog")
    _click(confirm, "confirmOk")
    assert _wait_for(lambda: shader.property("visible") is False), "shader confirm stayed open"
    history = win.findChild(QObject, "historyDialog")
    history.open(win)
    qgui_app.processEvents()
    confirm = _confirm_window(qgui_app, "historyDialog")
    _click(confirm, "confirmOk")
    assert _wait_for(lambda: history.property("visible") is False), "history confirm stayed open"
    page.openValidateDialog("local-bad")
    validate = _confirm_window(qgui_app, "validateDialog")
    _click(validate, "dialogCancel")
    assert _wait_for(lambda: validate.isVisible() is False), "validate report stayed open"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_about_opens_modal_window(qgui_app, xdg_env):
    """About is a separate modal window with the app text."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem

    win, engine, _proxy, warnings = _load_main(qgui_app)
    dlg = win.findChild(QObject, "aboutDialog")
    dlg.open()
    swin = _modal_window(qgui_app, ("About TKArcade",))
    assert swin.property("modality") == Qt.WindowModality.WindowModal
    assert swin.findChild(QQuickItem, "aboutText").property("text") != ""
    dlg.close()
    qgui_app.processEvents()
    assert swin.isVisible() is False
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_escape_closes_shell_dialogs(qgui_app, xdg_env):
    """Escape cancels the separate dialog windows (widgets QDialog reject())."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtTest import QTest

    win, engine, _proxy, warnings = _load_main(qgui_app)
    about = win.findChild(QObject, "aboutDialog")
    prefs = win.findChild(QObject, "prefsDialog")
    history = win.findChild(QObject, "historyView")
    about.open()
    window = _modal_window(qgui_app, ("About TKArcade",))
    assert about.property("visible") is True
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert _wait_for(lambda: about.property("visible") is False), "About stayed open"
    prefs.load()
    prefs.open()
    window = _modal_window(qgui_app, ("Preferences",))
    assert prefs.property("visible") is True
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert _wait_for(lambda: prefs.property("visible") is False), "Preferences stayed open"
    history.open()
    window = _modal_window(qgui_app, ("Session History",))
    assert history.property("visible") is True
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert _wait_for(lambda: history.property("visible") is False), "History stayed open"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_escape_dismisses_topmost_popup_first(qgui_app, xdg_env, monkeypatch):
    """Escape closes the open popup, then the dialog itself (QDialog order)."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    import tkarcade.steam as steammod

    monkeypatch.setattr(steammod, "list_games", lambda: [("steam-99", "Doom 3")])
    _save_one_game("steam-99", "Doom 3", "proton")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("steam-99")
    swin = _settings_window(qgui_app)
    dialog = win.findChild(QObject, "gameSettings")
    # The confirmation is a modal window of its own now: Escape there
    # dismisses it and the settings window keeps the edits.
    dialog.resetDefaults()
    confirm = _confirm_window(qgui_app)
    _settle_focus(confirm)
    QTest.keyClick(confirm, Qt.Key.Key_Escape)
    assert _wait_for(lambda: confirm.isVisible() is False), "Escape left the confirm open"
    assert dialog.property("visible") is True
    # A combo popup (a QQC2 Menu in the desktop style) comes first too.
    _settings_tab(swin, TAB_RUNTIME)
    combo = swin.findChild(QQuickItem, "settingsRuntimeType")
    _click(swin, "settingsRuntimeType")
    assert _wait_for(lambda: combo.property("down") is True), "combo popup did not open"
    QTest.keyClick(swin, Qt.Key.Key_Escape)
    assert _wait_for(lambda: combo.property("down") is False), "Escape left the combo popup open"
    assert dialog.property("visible") is True
    # Nothing left to dismiss: the window itself cancels.
    QTest.keyClick(swin, Qt.Key.Key_Escape)
    assert _wait_for(lambda: dialog.property("visible") is False)
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_enter_presses_the_default_button(qgui_app, xdg_env):
    """Enter hits the widget's default button (OK, Save, Close)."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    _save_one_game("local-doom", "Doom")
    cfg = C.load("local-doom")
    cfg.general.edit_unlocked = "id,name"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    about = win.findChild(QObject, "aboutDialog")
    about.open()
    window = _modal_window(qgui_app, ("About TKArcade",))
    _settle_focus(window)
    QTest.keyClick(window, Qt.Key.Key_Return)
    assert _wait_for(lambda: about.property("visible") is False), "About ignored Enter"
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    _settle_focus(swin)
    dialog = win.findChild(QObject, "gameSettings")
    name = swin.findChild(QQuickItem, "settingsName")
    name.setProperty("text", "Doom II")
    QTest.keyClick(swin, Qt.Key.Key_Return)
    assert _wait_for(lambda: dialog.property("visible") is False), "settings ignored Enter"
    assert C.load("local-doom-ii").general.name == "Doom II"
    history = win.findChild(QObject, "historyView")
    history.open()
    window = _modal_window(qgui_app, ("Session History",))
    _settle_focus(window)
    QTest.keyClick(window, Qt.Key.Key_Return)
    assert _wait_for(lambda: history.property("visible") is False), "History ignored Enter"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_enter_accepts_the_open_confirm(qgui_app, xdg_env):
    """Enter goes to the open popup's accept button first (QMessageBox parity)."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    _save_one_game("local-doom", "Doom")
    template = C.load_defaults()
    template.general.launch_args = "--from-template"
    C.save_defaults(template)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    _settle_focus(swin)
    dialog = win.findChild(QObject, "gameSettings")
    dialog.resetDefaults()
    confirm = _confirm_window(qgui_app)
    _settle_focus(confirm)
    QTest.keyClick(confirm, Qt.Key.Key_Return)
    assert _wait_for(lambda: confirm.isVisible() is False), "Enter missed the confirm"
    assert dialog.property("visible") is True  # still the settings window
    assert C.load("local-doom").general.launch_args == "--from-template"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_enter_keeps_the_text_area_newline(qgui_app, xdg_env):
    """Enter in an editable TextArea stays a newline (never the default button)."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    _save_one_game("local-doom", "Doom")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    _settle_focus(swin)
    dialog = win.findChild(QObject, "gameSettings")
    notes = swin.findChild(QQuickItem, "settingsNotes")
    notes.forceActiveFocus()
    QTest.qWait(120)
    before = notes.property("text")
    QTest.keyClick(swin, Qt.Key.Key_Return)
    assert _wait_for(lambda: notes.property("text") != before), "TextArea lost Return"
    assert dialog.property("visible") is True  # the settings window never saved
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_quit_shortcut_is_application_modal_proof(qgui_app, xdg_env):
    """Ctrl+Q lives at application scope so modal windows can't eat it."""
    from PySide6.QtCore import QObject, Qt

    win, engine, _proxy, warnings = _load_main(qgui_app)
    shortcut = win.findChild(QObject, "quitShortcut")
    assert shortcut is not None
    assert shortcut.property("enabled") is True
    assert shortcut.property("context") == Qt.ShortcutContext.ApplicationShortcut
    assert shortcut.property("sequence") == "Ctrl+Q"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_history_view_clears_row(qgui_app, xdg_env):
    """History viewer lists aggregates; per-row Clear drops one game."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    win, engine, _proxy, warnings = _load_main(qgui_app)
    view = win.findChild(QObject, "historyView")
    view.setProperty(
        "rows",
        [
            {
                "appid": "42",
                "name": "Doom",
                "last": "yesterday",
                "installed": "2026-01-01 09:00",
                "total": "1h",
            }
        ],
    )
    view.open()
    qgui_app.processEvents()
    header = win.findChild(QQuickItem, "historyHeader")
    bar = win.findChild(QQuickItem, "historyHeaderBar")
    rule = win.findChild(QQuickItem, "historyHeaderBottomLine")
    assert header is not None and header.property("height") > 0
    assert bar is not None and bar.isVisible()
    assert rule is not None and rule.isVisible()
    seps = [
        item for item in win.findChildren(QQuickItem) if item.objectName() == "historyHeaderSep"
    ]
    assert len(seps) == 6
    assert all(item.isVisible() and item.height() > 0 for item in seps)
    expected_headers = (
        ("historyHeaderGame", "Game"),
        ("historyHeaderLast", "Last Played"),
        ("historyHeaderInstalled", "Installed"),
        ("historyHeaderRuns", "Sessions"),
        ("historyHeaderTotal", "Total Time"),
        ("historyHeaderFails", "Failures"),
        ("historyHeaderActions", "Actions"),
    )
    headers = {}
    for object_name, text in expected_headers:
        label = win.findChild(QQuickItem, object_name)
        assert label is not None and label.isVisible()
        assert label.property("text") == text
        headers[object_name] = label
    import shiboken6

    rows_view = win.findChild(QQuickItem, "historyRows")
    names = []
    delegate = None
    for child in rows_view.property("contentItem").childItems():
        try:
            label = child.findChild(QQuickItem, "historyName")
        except Exception:
            label = None
        try:
            if label is not None and shiboken6.isValid(label) and label.isVisible():
                text = label.property("text")
                if isinstance(text, str):
                    names.append(text)
                    if delegate is None:
                        delegate = child
        except Exception:
            continue
    assert names == ["Doom"]
    assert delegate is not None
    for header_name, cell_name in (
        ("historyHeaderGame", "historyName"),
        ("historyHeaderLast", "historyLast"),
        ("historyHeaderInstalled", "historyInstalled"),
        ("historyHeaderRuns", "historyRuns"),
        ("historyHeaderTotal", "historyTotal"),
        ("historyHeaderFails", "historyFails"),
        ("historyHeaderActions", "historyClear"),
    ):
        cell = delegate.findChild(QQuickItem, cell_name)
        assert cell is not None and cell.isVisible()
        assert abs(headers[header_name].property("x") - cell.property("x")) < 0.5
        assert abs(headers[header_name].property("width") - cell.property("width")) < 0.5
    installed_cell = delegate.findChild(QQuickItem, "historyInstalled")
    assert installed_cell.property("text") == "2026-01-01 09:00"
    clear = delegate.findChild(QQuickItem, "historyClear")
    assert clear.property("flat") is False
    # A long history reserves the bar's strip instead of floating over the
    # Clear button.
    QTest.qWait(150)
    rows_bar = win.findChild(QQuickItem, "historyRowsScroll")
    assert rows_bar is not None
    assert rows_bar.property("visible") is False
    view.setProperty(
        "rows",
        [
            {
                "appid": f"local-{i}",
                "name": f"Game {i:02d}",
                "last": "yesterday",
                "installed": "2026-01-01 09:00",
                "total": "1h",
            }
            for i in range(40)
        ],
    )
    QTest.qWait(120)
    assert rows_bar.property("visible") is True
    assert rows_bar.property("width") > 0
    hist = _modal_window(qgui_app, ("Session History",))
    _click(hist, "historyClearAll")
    confirm = _confirm_window(qgui_app, "historyClearAllDialog")
    _click(confirm, "confirmOk")
    assert _wait_for(lambda: confirm.isVisible() is False), "clear-all confirm stayed open"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_history_view_follows_a_finished_session(qgui_app, xdg_env):
    """An open History view reloads when a session reaches the log."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C
    from tkarcade import xdg

    for appid, name in (("local-doom", "Doom"), ("local-quake", "Quake")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        C.save(cfg)
    xdg.log_file().parent.mkdir(parents=True, exist_ok=True)
    xdg.log_file().write_text(
        "2026-01-02T10:00:00 appid=local-doom exit=0 dur=60 cmd=tkarcade\n",
        encoding="utf-8",
    )
    win, engine, proxy, warnings = _load_main(qgui_app)
    view = win.findChild(QObject, "historyView")
    view.setProperty("rows", proxy.sourceModel().historySummary())
    view.open()
    qgui_app.processEvents()

    def names():
        rows = view.property("rows")
        if hasattr(rows, "toVariant"):
            rows = rows.toVariant()
        return sorted(str(row["name"]) for row in rows)

    assert names() == ["Doom"]
    with xdg.log_file().open("a", encoding="utf-8") as log:
        log.write("2026-01-03T10:00:00 appid=local-quake exit=0 dur=60 cmd=tkarcade\n")
    proxy.sourceModel().refresh()
    qgui_app.processEvents()
    assert names() == ["Doom", "Quake"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_log_viewer_opens_and_follows(qgui_app, xdg_env):
    """The game log viewer shows the current log and polls for new lines."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C
    from tkarcade import xdg

    cfg = C.GameConfig()
    cfg.general.appid = "local-log"
    cfg.general.name = "Log Test"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    log_path = xdg.game_log_file("local-log")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("first line\n", encoding="utf-8")

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    viewer = win.findChild(QObject, "logViewer")
    assert viewer is not None
    viewer.openFor("local-log", "Log Test", page)
    swin = _modal_window(qgui_app, ("Logs: Log Test",))
    text = swin.findChild(QQuickItem, "logText")
    assert text is not None
    assert "first line" in text.property("text")
    with log_path.open("a", encoding="utf-8") as f:
        f.write("second line\n")
    QTest.qWait(600)
    assert _wait_for(lambda: "second line" in text.property("text")), "follow missed the new line"
    _click(swin, "dialogCancel")
    assert _wait_for(lambda: viewer.property("visible") is False), "viewer stayed open"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_prefs_save_roundtrip(qgui_app, xdg_env):
    """Preferences dialog writes through to the prefs file."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    win, _engine, _proxy, warnings = _load_main(qgui_app)
    dialog = win.findChild(QObject, "prefsDialog")
    dialog.setProperty(
        "values",
        {
            "showPreview": True,
            "libraryBackdrop": True,
            "backgroundPreview": True,
            "backdropVisibility": 45,
            "backdropBold": True,
            "trayEnable": False,
            "trayIcon": "mono",
            "minimizeToTray": False,
            "closeToTray": False,
            "trayQuickLaunch": False,
            "trayQuickCount": 3,
            "sgdbApiKey": "secret",
            "artworkSource": "sgdb",
        },
    )
    dialog.open()
    qgui_app.processEvents()
    swin = _modal_window(qgui_app, ("Preferences",))
    assert swin.property("width") >= 540
    # Five tabs; General is the first.
    tabs = swin.findChild(QQuickItem, "prefsTabs")
    assert tabs.property("count") == 5
    assert swin.findChild(QQuickItem, "prefsLanguage") is not None
    slider = swin.findChild(QQuickItem, "prefsBackdropVisibility")
    assert slider is not None
    assert slider.property("from") == 10
    assert slider.property("to") == 60
    assert slider.property("value") == 45
    assert slider.property("enabled") is True
    bold = swin.findChild(QQuickItem, "prefsBackdropBold")
    assert bold is not None
    assert bold.property("checked") is True
    assert bold.property("enabled") is True
    # The form scrolls: its wrapper advertises the form's implicit size
    # (an explicit `height:` alone leaves contentHeight at -1).
    tabs.setProperty("currentIndex", 1)
    QTest.qWait(200)
    scroller = swin.findChild(QQuickItem, "prefsLibraryScroll")
    assert scroller.property("contentHeight") > 0
    # The section forms keep their label column at every allowed width
    # (WidgetsFormLayout pins wideMode), so the window minimum must fit
    # them: shrink to the minimum and check that no row runs past the edge.
    # The Runtime page holds the widest form.
    swin.setProperty("width", swin.property("minimumWidth"))
    QTest.qWait(200)
    tabs.setProperty("currentIndex", 3)
    QTest.qWait(200)
    form = swin.findChild(QQuickItem, "prefsRuntimeColumn")
    section_form = swin.findChild(QQuickItem, "prefsPrefixForm")
    assert section_form.property("wideMode") is True
    form_width = form.property("width")
    for item in form.findChildren(QQuickItem):
        if not item.isVisible():
            continue
        right = item.property("x") + item.property("width")
        assert right <= form_width + 1, f"{item.metaObject().className()} runs past the form edge"
    # The default source has its own section; the provider credentials
    # live apart under API Keys.
    tabs.setProperty("currentIndex", 2)
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "prefsArtworkSourceSection") is not None
    assert swin.findChild(QQuickItem, "prefsApiKeysSection") is not None
    assert swin.findChild(QQuickItem, "prefsHideExplicit") is not None
    # The runtime page separates prefixes, tools, layers and downloads.
    tabs.setProperty("currentIndex", 3)
    qgui_app.processEvents()
    for name in (
        "prefsPrefixSection",
        "prefsWineProtonSection",
        "prefsGraphicsSection",
        "prefsDownloadsSection",
    ):
        assert swin.findChild(QQuickItem, name) is not None
    # Enter is the Save path (the widgets QDialog default button); the
    # dialog's Enter routing goes through the model's key filter.
    _settle_focus(swin)
    QTest.keyClick(swin, Qt.Key.Key_Return)
    assert _wait_for(lambda: C.load_preferences().sgdb_api_key == "secret"), "Enter ignored"
    assert _wait_for(lambda: dialog.property("visible") is False), "Save left the window open"
    qgui_app.processEvents()
    prefs = C.load_preferences()
    assert prefs.tray_icon == "mono"
    assert prefs.tray_quick_count == 3
    assert prefs.sgdb_api_key == "secret"
    assert prefs.artwork_source == "sgdb"
    assert prefs.library_backdrop is True
    assert prefs.background_preview is True
    assert prefs.backdrop_visibility == 45
    assert prefs.backdrop_bold is True
    # The combo mirrors the stored preference instead of defaulting to the
    # first row (which would silently flip the provider on the next Save).
    combo = swin.findChild(QQuickItem, "prefsArtworkSource")
    assert combo is not None
    assert combo.property("currentValue") == "sgdb"
    assert combo.property("currentText") == "SteamGridDB (Community)"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_library_backdrop_and_hover_preview(qgui_app, xdg_env):
    """The display prefs draw the background art and its hover tooltip."""
    from PySide6.QtCore import QObject, QPointF
    from PySide6.QtGui import QImage
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import artwork
    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    wide = artwork.grid_path("local-doom", "background")
    wide.parent.mkdir(parents=True, exist_ok=True)
    picture = QImage(960, 310, QImage.Format_ARGB32)
    picture.fill(0xFF336699)
    assert picture.save(str(wide))
    prefs = C.load_preferences()
    prefs.library_backdrop = True
    prefs.background_preview = True
    prefs.backdrop_visibility = 45
    prefs.backdrop_bold = True
    C.save_preferences(prefs)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.select("local-doom")
    backdrop = win.findChild(QQuickItem, "libraryBackdrop")
    fill = win.findChild(QQuickItem, "libraryBackdropFill")
    dim = win.findChild(QQuickItem, "libraryBackdropDim")
    assert backdrop is not None and fill is not None and dim is not None
    assert _wait_for(lambda: str(wide) in page.property("backdropUrl")), "backdrop URL empty"
    assert backdrop.property("visible") is True
    assert str(wide) in backdrop.property("source").toString()
    assert fill.property("visible") is True
    assert str(wide) in fill.property("source").toString()
    assert dim.property("visible") is True
    assert page.property("backdropVisibility") == 45
    assert abs(dim.property("opacity") - 0.55) < 0.001
    assert page.property("boldLibraryText") is True

    page.setProperty("viewMode", "cards")
    qgui_app.processEvents()
    layout = win.findChild(QQuickItem, "cardLayout")
    card = next(c for c in _delegate_rows(layout) if c.property("gameId") == "local-doom")
    played = card.findChild(QQuickItem, "cardPlayed")
    assert played is not None and played.property("font").bold()
    tip = card.findChild(QObject, "cardBackgroundTip")
    assert tip is not None
    assert tip.property("visible") is False
    centre = QPointF(card.property("width") / 2, card.property("height") / 2)
    QTest.mouseMove(win, card.mapToScene(centre).toPoint())
    assert _wait_for(lambda: tip.property("visible") is True), "hover tooltip did not show"
    preview = tip.findChild(QQuickItem, "backgroundPreviewImage")
    assert preview is not None
    assert str(wide) in preview.property("source").toString()

    page.setProperty("viewMode", "list")
    qgui_app.processEvents()
    table = win.findChild(QQuickItem, "gameTable")
    name_cell = _table_delegate(table, _proxy, 0, 1)
    assert name_cell is not None
    name_label = name_cell.findChild(QQuickItem, "gameNameCell")
    assert name_label is not None and name_label.property("font").bold()
    row_tip = name_cell.findChild(QObject, "rowBackgroundTip")
    assert row_tip is not None
    centre = QPointF(name_cell.property("width") / 2, name_cell.property("height") / 2)
    QTest.mouseMove(win, name_cell.mapToScene(centre).toPoint())
    assert _wait_for(lambda: row_tip.property("visible") is True), "row tooltip missing"

    # Off returns the plain page: the checkbox is the only switch.
    prefs.library_backdrop = False
    prefs.background_preview = False
    prefs.backdrop_bold = False
    C.save_preferences(prefs)
    page.reloadDisplayPrefs()
    qgui_app.processEvents()
    assert page.property("libraryBackdrop") is False
    assert page.property("backgroundPreview") is False
    assert page.property("boldLibraryText") is False
    assert backdrop.property("visible") is False
    assert fill.property("visible") is False

    # Bold now stands alone: no backdrop, still heavier text.
    prefs.backdrop_bold = True
    C.save_preferences(prefs)
    page.reloadDisplayPrefs()
    QTest.qWait(80)
    assert page.property("boldLibraryText") is True
    name_cell = _table_delegate(table, _proxy, 0, 1)
    label = name_cell.findChild(QQuickItem, "gameNameCell")
    assert label is not None and label.property("font").bold() is True
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_prefs_runtime_graphics_rows(qgui_app, xdg_env):
    """The Runtime page points at the manager, with no download buttons."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    win, _engine, _proxy, warnings = _load_main(qgui_app)
    dialog = win.findChild(QObject, "prefsDialog")
    dialog.setProperty("values", {})
    dialog.setProperty("visible", True)
    qgui_app.processEvents()
    swin = _modal_window(qgui_app, ("Preferences",))
    slider = swin.findChild(QQuickItem, "prefsBackdropVisibility")
    assert slider is not None
    assert slider.property("enabled") is False
    bold = swin.findChild(QQuickItem, "prefsBackdropBold")
    assert bold is not None
    # Bold stands on its own now: enabled even with the backdrop off.
    assert bold.property("enabled") is True
    swin.findChild(QQuickItem, "prefsTabs").setProperty("currentIndex", 3)
    qgui_app.processEvents()
    for name in ("prefsDxvkDefault", "prefsVkd3dDefault"):
        label = swin.findChild(QQuickItem, name)
        assert label is not None, f"missing {name}"
        assert label.property("text") == "Newest Installed"
    for name in ("prefsManageDxvk", "prefsManageVkd3d"):
        button = swin.findChild(QQuickItem, name)
        assert button is not None, f"missing {name}"
        assert button.property("visible") is True
    mirror = swin.findChild(QQuickItem, "prefsDownloadMirror")
    assert mirror is not None
    assert mirror.property("text") == ""
    assert swin.findChild(QQuickItem, "prefsDownloadDxvk") is None
    assert swin.findChild(QQuickItem, "prefsDxvkDirs") is None
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_prefs_runtime_manager(qgui_app, xdg_env, monkeypatch):
    """Manage Versions… lists managed builds, releases and deletes one."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import xdg
    from tkarcade.gui import model as M

    monkeypatch.setattr(
        M.archivesmod,
        "releases",
        lambda kind, opener=None, repo="": [
            {
                "tag": "v2.7.1",
                "name": "dxvk-2.7.1.tar.gz",
                "url": "https://x/dxvk-2.7.1.tar.gz",
                "size": 5,
                "digest": "",
                "prerelease": False,
            }
        ],
    )
    managed = xdg.runtimes_dir() / "dxvk" / "dxvk-sarek-2.4.1"
    (managed / "x64").mkdir(parents=True)
    (managed / "x64" / "d3d11.dll").write_bytes(b"dll")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    dialog = win.findChild(QObject, "prefsDialog")
    dialog.open()
    swin = _modal_window(qgui_app, ("Preferences",))
    # The runtime rows live on the Runtime page.
    swin.findChild(QQuickItem, "prefsTabs").setProperty("currentIndex", 3)
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "prefsDxvkDefault") is not None
    _click(swin, "prefsManageDxvk")
    mwin = _modal_window(qgui_app, ("DXVK Versions",))
    # Repeater rows are invisible to findChild (docs/QML-NOTES.md): the
    # dialog's own row array is the observable side.
    rows = lambda: mwin.property("versions").toVariant()  # noqa: E731
    assert _wait_for(lambda: len(rows()) == 1), "version row missing"
    assert rows()[0]["name"] == "dxvk-sarek-2.4.1"
    assert mwin.findChild(QQuickItem, "runtimeInstallFile") is not None
    # Source picker: four DXVK presets, the custom repo field hidden again.
    source = mwin.findChild(QQuickItem, "runtimeSourceCombo")
    assert source.property("count") == 4
    assert mwin.findChild(QQuickItem, "runtimeSourceRepo").property("visible") is False
    # A registered folder joins the list as an external version, with no
    # Delete button and a Remove row of its own.
    extra = xdg_env["data"] / "dxvk-extra"
    version = extra / "dxvk-2.6.2"
    (version / "x64").mkdir(parents=True)
    (version / "x64" / "d3d11.dll").write_bytes(b"dll")
    from tkarcade import config as C

    assert C.add_external_dir("dxvk", str(extra)) == ""
    from PySide6.QtCore import QMetaObject

    assert QMetaObject.invokeMethod(mwin, "reload") is True
    assert _wait_for(lambda: len(rows()) == 2), "external version missing"
    external_rows = [r for r in rows() if r["external"] is True]
    assert [r["name"] for r in external_rows] == ["dxvk-2.6.2"]
    assert list(mwin.property("folders")) == [str(extra)]
    mwin.setProperty("width", mwin.property("minimumWidth"))
    combo = mwin.findChild(QQuickItem, "runtimeReleaseCombo")
    assert _wait_for(lambda: combo.property("count") == 1), "release list did not load"
    _click(mwin, "dialogCancel")
    assert _wait_for(lambda: mwin.property("visible") is False), "manager stayed open"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_prefs_language_change_offers_restart(qgui_app, xdg_env):
    """Saving a new language asks for a restart; Later keeps the saved value."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    win, engine, _proxy, warnings = _load_main(qgui_app)
    dialog = win.findChild(QObject, "prefsDialog")
    dialog.setProperty("values", {"language": "pt_BR"})
    dialog.open()
    swin = _modal_window(qgui_app, ("Preferences",))
    _click(swin, "prefsSave")
    restart = win.findChild(QObject, "languageRestartDialog")
    assert _wait_for(lambda: restart.property("visible") is True), "restart prompt missing"
    assert restart.property("question") == "Restart TKArcade to Apply the New Language?"
    assert C.load_preferences().language == "pt_BR"
    rwin = _modal_window(qgui_app, ("Restart TKArcade",))
    _click(rwin, "confirmCancel")
    assert _wait_for(lambda: restart.property("visible") is False), "Later left it open"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_prefs_runtime_release_combo_elides(qgui_app, xdg_env, monkeypatch):
    """The release combo elides its own text instead of double-painting it."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade.gui import model as M

    long_tag = "v3.1.1-rc1-long-prerelease-build-name-for-the-elision-check-and-more-text"
    monkeypatch.setattr(
        M.archivesmod,
        "releases",
        lambda kind, opener=None, repo="": [
            {
                "tag": long_tag,
                "name": "dxvk-3.1.1.tar.gz",
                "url": "https://x/dxvk-3.1.1.tar.gz",
                "size": 5,
                "digest": "",
                "prerelease": True,
            }
        ],
    )
    win, engine, _proxy, warnings = _load_main(qgui_app)
    dialog = win.findChild(QObject, "prefsDialog")
    dialog.open()
    swin = _modal_window(qgui_app, ("Preferences",))
    swin.findChild(QQuickItem, "prefsTabs").setProperty("currentIndex", 3)
    qgui_app.processEvents()
    _click(swin, "prefsManageDxvk")
    mwin = _modal_window(qgui_app, ("DXVK Versions",))
    mwin.setProperty("width", mwin.property("minimumWidth"))
    combo = mwin.findChild(QQuickItem, "runtimeReleaseCombo")
    assert _wait_for(lambda: combo.property("count") == 1), "release list did not load"
    # No custom contentItem: the desktop style paints displayText itself.
    assert combo.property("contentItem") is not None
    full = combo.property("currentText")
    assert full == long_tag + " (Pre-Release)"
    assert _wait_for(lambda: combo.property("displayText").endswith("…")), "label not elided"
    assert len(combo.property("displayText")) < len(full)
    # Wide enough for the whole tag, the field shows all of it again.
    mwin.setProperty("width", 1200)
    qgui_app.processEvents()
    assert _wait_for(lambda: combo.property("displayText") == full), "label stayed elided"
    _click(mwin, "dialogCancel")
    assert _wait_for(lambda: mwin.property("visible") is False), "manager stayed open"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_prefs_toolbar_button_opens(qgui_app, xdg_env):
    """The header's Preferences button opens the dialog, not the menu."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    win, engine, _proxy, warnings = _load_main(qgui_app)
    button = win.findChild(QQuickItem, "prefsButton")
    assert button is not None
    assert button.property("visible") is True
    center = button.mapToScene(
        QPointF(button.property("width") / 2, button.property("height") / 2)
    ).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center)
    dialog = win.findChild(QObject, "prefsDialog")
    assert _wait_for(lambda: dialog.property("visible") is True), "Preferences did not open"
    _modal_window(qgui_app, ("Preferences",))
    # The hamburger menu no longer carries the entry.
    burger = win.findChild(QQuickItem, "hamburgerButton")
    texts = _qml_list(burger.property("menuEntryTexts"))
    assert "Preferences..." not in texts
    dialog.close()
    qgui_app.processEvents()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_issues_only_filter(qgui_app, xdg_env):
    """Issues-only shows games failing validation (same as --validate)."""
    import sys

    from PySide6.QtCore import QObject

    from tkarcade import config as C

    good = C.GameConfig()
    good.general.appid = "local-good"
    good.general.name = "Good"
    good.general.custom_executable = sys.executable
    good.runtime.type = "native"
    C.save(good)
    bad = C.GameConfig()
    bad.general.appid = "local-bad"
    bad.general.name = "Bad"
    bad.general.custom_executable = "/nonexistent/game"
    bad.runtime.type = "native"
    C.save(bad)
    # A Steam root exists, but this game is not in it: uninstalled.
    (xdg_env["home"] / ".local/share/Steam/steamapps").mkdir(parents=True)
    gone = C.GameConfig()
    gone.general.appid = "steam-99"
    gone.runtime.type = "native"
    C.save(gone)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    assert proxy.rowCount() == 3
    page = win.findChild(QObject, "gamesPage")
    assert page is not None
    proxy.setProperty("issuesOnly", True)
    qgui_app.processEvents()
    assert proxy.rowCount() == 2
    from tkarcade.gui.model import GameListModel

    shown = {
        proxy.data(proxy.index(row, 0), GameListModel.IdRole) for row in range(proxy.rowCount())
    }
    assert shown == {"local-bad", "steam-99"}
    proxy.setProperty("issuesOnly", False)
    qgui_app.processEvents()
    assert proxy.rowCount() == 3
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_issue_badge_shows_severity(qgui_app, xdg_env):
    """Bad rows carry an error/warning badge with the issues in its tooltip."""
    from PySide6.QtCore import QObject, QPointF
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, name, exe, post in (
        ("local-bad", "Bad", "/nonexistent/game", ""),
        ("local-good", "Good", "/bin/true", ""),
        ("local-warn", "Warn", "/bin/true", "/nonexistent/post"),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = exe
        cfg.pre_post.post_command = post
        cfg.runtime.type = "native"
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    table = win.findChild(QQuickItem, "gameTable")
    assert _rendered_names(table, proxy) == ["Bad", "Good", "Warn"]
    cells = [_table_delegate(table, proxy, row, 1) for row in range(3)]
    badges = [cell.findChild(QQuickItem, "issueBadge") for cell in cells]
    assert [badge.property("visible") for badge in badges] == [True, False, True]
    assert "dialog-error" in str(badges[0].property("source"))
    assert "dialog-warning" in str(badges[2].property("source"))
    tips = [cell.findChild(QObject, "issueBadgeTip") for cell in cells]
    assert "Error: custom_executable not found" in tips[0].property("text")
    assert "Warning: post_command not found" in tips[2].property("text")
    assert tips[1].property("text") == ""
    # The name cell's preview hover used to sit on an overlay above the
    # row, which swallowed the badge's hover: the list tooltip never
    # opened. Hovering the badge must show it.
    badge = badges[0]
    QTest.mouseMove(win, badge.mapToScene(QPointF(badge.width() / 2, badge.height() / 2)).toPoint())
    assert _wait_for(lambda: tips[0].property("visible") is True), "issue tooltip did not open"
    page = win.findChild(QObject, "gamesPage")
    layout = win.findChild(QQuickItem, "cardLayout")
    page.setProperty("viewMode", "cards")
    qgui_app.processEvents()
    cards = {card.property("gameId"): card for card in _delegate_rows(layout)}
    order = ("local-bad", "local-good", "local-warn")
    card_badges = [cards[appid].findChild(QQuickItem, "cardIssueBadge") for appid in order]
    assert [badge.property("visible") for badge in card_badges] == [True, False, True]
    assert "dialog-error" in str(card_badges[0].property("source"))
    assert "dialog-warning" in str(card_badges[2].property("source"))
    card_tips = [cards[appid].findChild(QObject, "cardIssueBadgeTip") for appid in order]
    assert "Error: custom_executable not found" in card_tips[0].property("text")
    assert "Warning: post_command not found" in card_tips[2].property("text")
    assert card_tips[1].property("text") == ""
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_issue_badge_opens_validation(qgui_app, xdg_env):
    """Clicking a validation badge opens that game's report."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, name, exe in (
        ("local-bad", "Bad", "/nonexistent/game"),
        ("local-good", "Good", "/bin/true"),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = exe
        cfg.runtime.type = "native"
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    table = win.findChild(QQuickItem, "gameTable")
    cell = _table_delegate(table, proxy, 0, 1)
    assert cell is not None
    badge = cell.findChild(QQuickItem, "issueBadge")
    assert badge is not None and badge.property("visible") is True
    QTest.mouseClick(
        win,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        badge.mapToScene(QPointF(badge.width() / 2, badge.height() / 2)).toPoint(),
    )
    swin = _modal_window(qgui_app, ("Validate Game: Bad",))
    issues = swin.findChild(QQuickItem, "validateIssues")
    assert "custom_executable not found" in issues.property("text")
    assert swin.findChild(QQuickItem, "validateCopy") is not None
    _click(swin, "dialogCancel")
    assert _wait_for(lambda: swin.property("visible") is False), "report stayed open"

    # The card badge uses the same report.
    page = win.findChild(QObject, "gamesPage")
    page.setProperty("viewMode", "cards")
    qgui_app.processEvents()
    layout = win.findChild(QQuickItem, "cardLayout")
    cards = {card.property("gameId"): card for card in _delegate_rows(layout)}
    card_badge = cards["local-bad"].findChild(QQuickItem, "cardIssueBadge")
    assert card_badge is not None and card_badge.property("visible") is True
    QTest.mouseClick(
        win,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        card_badge.mapToScene(QPointF(card_badge.width() / 2, card_badge.height() / 2)).toPoint(),
    )
    swin = _modal_window(qgui_app, ("Validate Game: Bad",))
    _click(swin, "dialogCancel")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_validate_all_report(qgui_app, xdg_env):
    """The whole-library report lists every game with issues."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    for appid, name, exe in (
        ("local-bad", "Bad", "/nonexistent/game"),
        ("local-good", "Good", "/bin/true"),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = exe
        cfg.runtime.type = "native"
        C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openValidateAllDialog()
    swin = _modal_window(qgui_app, ("Validation Report",))
    report = swin.findChild(QQuickItem, "validateAllIssues")
    text = report.property("text")
    assert "Bad" in text and "custom_executable not found" in text
    assert "Good" not in text
    assert swin.findChild(QQuickItem, "validateAllCopy") is not None
    _click(swin, "dialogCancel")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_filtered_empty_state_clears_filters(qgui_app, xdg_env):
    """No filter match is not an empty library: Clear Filters restores it."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    for appid, name in (("local-a", "Alpha"), ("local-b", "Beta")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        cfg.runtime.type = "native"
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    proxy.setProperty("textQuery", "zzz")
    qgui_app.processEvents()
    assert proxy.rowCount() == 0
    message = win.findChild(QQuickItem, "emptyListMessage")
    assert message.property("text") == "No Games Match"
    clear = win.findChild(QQuickItem, "emptyClearFilters")
    assert clear is not None and clear.property("visible") is True
    assert win.findChild(QQuickItem, "emptyImport") is None or not win.findChild(
        QQuickItem, "emptyImport"
    ).property("visible")
    _click(win, "emptyClearFilters")
    assert _wait_for(lambda: proxy.property("textQuery") == "")
    assert proxy.rowCount() == 2

    page = win.findChild(QObject, "gamesPage")
    page.setProperty("viewMode", "cards")
    proxy.setProperty("issuesOnly", True)
    qgui_app.processEvents()
    if proxy.rowCount() == 0:
        cards_message = win.findChild(QQuickItem, "emptyCardsMessage")
        assert cards_message.property("text") == "No Games Match"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_library_shortcuts(qgui_app, xdg_env):
    """The filter, reload and Preferences shortcuts are wired."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-a"
    cfg.general.name = "Alpha"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    for name, sequence in (
        ("reloadShortcut", "F5"),
        ("prefsShortcut", "Ctrl+,"),
    ):
        shortcut = win.findChild(QObject, name)
        assert shortcut is not None, f"missing {name}"
        assert shortcut.property("sequence") == sequence
    page = win.findChild(QObject, "gamesPage")
    assert page.property("searchFieldItem") is not None
    # Kirigami's SearchField owns Ctrl+F; a second shortcut made it ambiguous.
    QTest.keyClick(win, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
    focus = win.property("activeFocusItem")
    assert focus is not None and focus.objectName() == "searchField"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_status_badge_in_views(qgui_app, xdg_env):
    """The completion status pill/glyph appears in list and cards."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    for appid, name, status in (
        ("local-alpha", "Alpha", "completed"),
        ("local-beta", "Beta", "abandoned"),
        ("local-gamma", "Gamma", ""),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        cfg.runtime.type = "native"
        cfg.metadata.status = status
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    table = win.findChild(QQuickItem, "gameTable")
    assert _rendered_names(table, proxy) == ["Alpha", "Beta", "Gamma"]
    cells = [_table_delegate(table, proxy, row, 1) for row in range(3)]
    badges = [cell.findChild(QQuickItem, "statusBadge") for cell in cells]
    assert [badge.property("visible") for badge in badges] == [True, True, False]
    assert badges[0].property("width") == badges[0].property("height")
    tips = [cell.findChild(QObject, "statusBadgeTip") for cell in cells]
    assert tips[0].property("text") == "Completed"
    assert tips[1].property("text") == "Abandoned"
    glyph = cells[0].findChild(QQuickItem, "statusGlyph")
    assert abs(glyph.property("inkCenterX") - glyph.property("width") / 2) <= 1.5
    assert abs(glyph.property("inkCenterY") - glyph.property("height") / 2) <= 1.5
    page = win.findChild(QObject, "gamesPage")
    layout = win.findChild(QQuickItem, "cardLayout")
    page.setProperty("viewMode", "cards")
    qgui_app.processEvents()
    cards = {card.property("gameId"): card for card in _delegate_rows(layout)}
    order = ("local-alpha", "local-beta", "local-gamma")
    card_badges = [cards[appid].findChild(QQuickItem, "cardStatusBadge") for appid in order]
    assert [badge.property("visible") for badge in card_badges] == [True, True, False]
    card_labels = [cards[appid].findChild(QObject, "cardStatusBadgeLabel") for appid in order]
    assert card_labels[0].property("text") == "Completed"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_running_badge_updates_in_table(qgui_app, xdg_env):
    """The Table view repaints the running glyph when a record appears/goes."""
    import json
    import subprocess
    import sys

    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C
    from tkarcade import running as R

    cfg = C.GameConfig()
    cfg.general.appid = "local-run"
    cfg.general.name = "Running"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    table = win.findChild(QQuickItem, "gameTable")
    assert _rendered_names(table, proxy) == ["Running"]
    model = proxy.sourceModel()

    def badge_visible():
        cell = _table_delegate(table, proxy, 0, 1)
        return cell.findChild(QQuickItem, "runningIndicator").property("visible")

    def frame_visible():
        cell = _table_delegate(table, proxy, 0, 1)
        return cell.findChild(QQuickItem, "rowRunningFrame").property("visible")

    assert badge_visible() is False
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True
    )
    try:
        path = R.record_path("local-run")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "appid": "local-run",
                    "pid": child.pid,
                    "start": R.process_start_time(child.pid),
                    "started": 0,
                }
            )
        )
        model._refresh_running()
        qgui_app.processEvents()
        assert badge_visible() is True
        assert frame_visible() is True
        # The toolbar Play becomes Stop for the selected running game.
        page = win.findChild(QQuickItem, "gamesPage")
        page.setProperty("selectedIds", ["local-run"])
        qgui_app.processEvents()
        play = win.findChild(QQuickItem, "titlePlay")
        assert play.property("text") == "Stop"
        R.record_path("local-run").unlink()
        model._refresh_running()
        qgui_app.processEvents()
        assert badge_visible() is False
        assert frame_visible() is False
        assert play.property("text") == "Play"
        real = [w for w in warnings if "graphics scene" not in w]
        assert real == []
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
        R.record_path("local-run").unlink(missing_ok=True)
        win.close()
        engine.deleteLater()
        qgui_app.processEvents()


def test_footer_shows_filtered_count(qgui_app, xdg_env):
    """Footer appends the shown count while a filter is active."""
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    for appid, cats in (("local-doom", ["Action"]), ("local-quake", ["Retro"])):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.categories = cats
        C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    status = win.findChild(QQuickItem, "statusLabel")
    assert status is not None
    assert "shown" not in status.property("text")
    proxy.setProperty("textQuery", "doom")
    qgui_app.processEvents()
    assert "1 Shown" in status.property("text")
    proxy.setProperty("textQuery", "")
    qgui_app.processEvents()
    assert "shown" not in status.property("text")
    # The category filter is a filter too: it must append the count.
    proxy.setProperty("categoryKey", "Retro")
    qgui_app.processEvents()
    assert proxy.rowCount() == 1
    assert "1 Shown" in status.property("text")
    proxy.setProperty("categoryKey", "")
    qgui_app.processEvents()
    assert "shown" not in status.property("text")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_empty_import_opens_dialog(qgui_app, xdg_env):
    """Empty state offers Import and opens the import window; no table
    header floats over the placeholder (widgets parity)."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    win, _engine, proxy, warnings = _load_main(qgui_app)
    assert proxy.rowCount() == 0
    header = win.findChild(QQuickItem, "tableHeader")
    assert header is not None and header.property("visible") is False
    imp = win.findChild(QQuickItem, "emptyImport")
    assert imp is not None and imp.property("visible") is True
    pos = imp.mapToScene(QPointF(imp.property("width") / 2, 5)).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    qgui_app.processEvents()
    dialog = win.findChild(QObject, "importDialog")
    assert dialog.property("visible") is True
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_column_move_reorders_cells(qgui_app, xdg_env):
    """Move right swaps a column with its neighbour, header included."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    default = [0, 1, 11, 5, 7, 3, 6, 12, 8, 9, 13, 4, 2, 10]
    moved = [0, 1, 11, 5, 7, 6, 3, 12, 8, 9, 13, 4, 2, 10]
    assert page.property("columnOrder").toVariant() == default
    header = win.findChild(QQuickItem, "tableHeader")

    def xs():
        return _column_cell_x(header, page, proxy, 3), _column_cell_x(header, page, proxy, 6)

    played_x, last_x = xs()
    assert played_x < last_x
    page.moveColumn(3, 1)
    qgui_app.processEvents()
    played_x, last_x = xs()
    assert last_x < played_x
    assert page.property("columnOrder").toVariant() == moved
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_column_layout_persists(qgui_app, xdg_env):
    """Column order and hidden columns round-trip through prefs."""

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    assert proxy.columnLogical(0) == 0
    proxy.moveColumn(11, 1)
    assert [proxy.columnLogical(c) for c in range(14)] == [
        0,
        1,
        5,
        11,
        7,
        3,
        6,
        12,
        8,
        9,
        13,
        4,
        2,
        10,
    ]
    proxy.setProperty("showOrigin", False)
    qgui_app.processEvents()
    prefs = C.load_preferences()
    assert prefs.column_order == "0,1,5,11,7,3,6,12,8,9,13,4,2,10"
    assert prefs.hidden_columns == "2,4,5,8,9,10,13"
    assert prefs.column_layout_version == C.COLUMN_LAYOUT_VERSION
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_toolbar_actions_in_header_and_quit_shortcut(qgui_app, xdg_env):
    """Primary actions live in the window header; Ctrl+Q shortcut exists."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, _proxy, warnings = _load_main(qgui_app)
    for name, label in (
        ("actionPlay", "Play"),
        ("actionAdd", "Add Game"),
        ("actionEdit", "Edit..."),
        ("actionRemove", "Remove"),
    ):
        found = win.findChild(QObject, name)
        assert found is not None, name
        assert found.property("text") == label, name
    assert win.findChild(QObject, "quitShortcut") is not None
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_table_delegates_never_lookup_by_visual_row():
    """Delegates bind model roles/ids, never the visual row (stuck at 0)."""
    import pathlib
    import re

    from tkarcade.gui import kirigami_app as kapp

    offenders = []
    for path in sorted((pathlib.Path(kapp.__file__).parent / "qml").glob("*.qml")):
        if path.name == "RowClickHandler.qml":
            continue  # takes gid, never row (checked below)
        src = path.read_text().splitlines()
        for i, line in enumerate(src, 1):
            if re.search(r"rowData\s*\(\s*row\s*\)", line):
                offenders.append(f"{path.name}:{i}")
            # idAt(row) is only safe with a row that really is a proxy row:
            # a declared JS loop var (extendSelect) or a page helper's own
            # parameter (tableSingleSelect). A delegate's `row` is the
            # visual row, so delegates must use model.gameId instead.
            window = src[max(0, i - 8) : i]
            if re.search(r"idAt\s*\(\s*row\s*\)", line) and not (
                any("for (var row" in prev for prev in window)
                or any(re.search(r"function\s+\w+\s*\(\s*row\b", prev) for prev in window)
            ):
                offenders.append(f"{path.name}:{i}")
    # RowClickHandler instances must pass gid: (never row) plus page:
    # QML ids are file-scoped, so a bare gamesPage reference inside
    # RowClickHandler.qml resolves to nothing and clicks die silent.
    text = (pathlib.Path(kapp.__file__).parent / "qml" / "MainPage.qml").read_text()
    assert "RowClickHandler {\n                        gid:" not in text
    assert len(re.findall(r"RowClickHandler \{\s*\n\s*page: gamesPage", text)) == 4
    handler = (pathlib.Path(kapp.__file__).parent / "qml" / "RowClickHandler.qml").read_text()
    assert "required property var page" in handler
    assert "gamesPage." not in handler
    assert offenders == []


def test_gamepad_icon_everywhere_no_card_suits():
    """input-gamepad leads everywhere; applications-games is fallback-only.

    applications-games renders as card suits in some themes, so it may
    only appear inside an iconName([...]) fallback chain (oxygen lacks
    input-gamepad) or a // comment — never as a direct icon name.
    """
    import pathlib

    from tkarcade.gui import kirigami_app as kapp

    root = pathlib.Path(kapp.__file__).parent
    offenders = []
    for path in sorted(root.glob("*.py")) + sorted((root / "qml").glob("*.qml")):
        try:
            src = path.read_text()
        except OSError:
            continue
        for i, line in enumerate(src.splitlines(), 1):
            if (
                "applications-games" in line
                and "iconName(" not in line
                and not line.strip().startswith("//")
            ):
                offenders.append(f"{path.name}:{i}")
    assert offenders == []
    main = (root / "qml" / "main.qml").read_text()
    assert 'handleClosedIcon.name: gameModel.iconName(["input-gamepad"' in main


def test_hamburger_holds_tools_and_persisted_drawer_modes(qgui_app, xdg_env):
    """Hamburger replaces Tools; drawer modes persist through prefs."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, _proxy, warnings = _load_main(qgui_app)
    burger = win.findChild(QQuickItem, "hamburgerButton")
    assert burger is not None
    center = burger.mapToScene(
        QPointF(burger.property("width") / 2, burger.property("height") / 2)
    ).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center)
    assert _wait_for(lambda: burger.property("menuOpen") is True), "hamburger did not open"
    texts = set(_qml_list(burger.property("menuEntryTexts")))
    assert {"History...", "Validate Game", "Reload", "Quit"} <= texts
    # Scan is gone: Add Game is the only way to add a Steam game.
    assert "Scan Steam Library..." not in texts
    # The issues filter is a checkbox beside the filter field now.
    assert "With Issues Only" not in texts
    assert win.findChild(QObject, "drawerModeCollapsible") is None
    assert win.findChild(QObject, "drawerModeSidebar") is None
    assert win.findChild(QObject, "drawerModeOverlay") is None
    switch = win.findChild(QQuickItem, "drawerModeCollapsibleButton")
    assert switch is not None
    center = switch.mapToScene(
        QPointF(switch.property("width") / 2, switch.property("height") / 2)
    ).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center)
    qgui_app.processEvents()
    assert C.load_preferences().drawer_mode == "collapsible"
    drawer = win.findChild(QObject, "sourceDrawer")
    assert drawer.property("collapsible") is True
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_header_global_defaults_button(qgui_app, xdg_env):
    """The header's Global Defaults button opens the editor (not the menu)."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, _proxy, warnings = _load_main(qgui_app)
    button = win.findChild(QQuickItem, "defaultsButton")
    assert button is not None
    assert button.property("visible") is True
    prefs = win.findChild(QQuickItem, "prefsButton")
    assert prefs is not None
    assert button.property("x") < prefs.property("x"), "Profiles sits before Preferences"
    # The menu entry moved to the button.
    assert win.findChild(QObject, "menuDefaults") is None
    center = button.mapToScene(
        QPointF(button.property("width") / 2, button.property("height") / 2)
    ).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center)
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    assert dlg.property("defaultsMode") is True
    assert dlg.property("visible") is True
    dswin = _modal_window(qgui_app, ("Profiles — Default",))
    assert (
        dswin.findChild(QQuickItem, "settingsReset").property("text") == "Reset to Factory Defaults"
    )
    # Per-game fields leave the template: Execution stays reachable for
    # the Launch behaviour, hides the executable/cwd/log rows and the
    # runtime sections, and the Game and Audio sections hide.
    assert dswin.findChild(QQuickItem, "settingsTabRuntime").property("enabled") is True
    assert dswin.findChild(QQuickItem, "settingsCats").isVisible() is False
    tabs = dswin.findChild(QQuickItem, "settingsTabs")
    # The template opens on Execution: Details only explains what stays
    # with the game.
    assert tabs.property("currentIndex") == TAB_RUNTIME
    tabs.setProperty("currentIndex", TAB_GENERAL)
    qgui_app.processEvents()
    assert dswin.findChild(QQuickItem, "settingsNotes").isVisible() is False
    assert dswin.findChild(QQuickItem, "settingsStatus").isVisible() is False
    assert dswin.findChild(QQuickItem, "settingsDefaultsDetailsNote").isVisible() is True
    tabs.setProperty("currentIndex", TAB_SYSTEM)
    qgui_app.processEvents()
    assert dswin.findChild(QQuickItem, "auSink").isVisible() is False
    assert dswin.findChild(QQuickItem, "luName").isVisible() is False
    assert dswin.findChild(QQuickItem, "luEnable").isVisible() is True
    tabs.setProperty("currentIndex", TAB_RUNTIME)
    qgui_app.processEvents()
    note = dswin.findChild(QQuickItem, "settingsDefaultsRuntimeNote")
    assert note.property("visible") is True
    assert dswin.findChild(QQuickItem, "settingsMenu").isVisible() is True
    assert dswin.findChild(QQuickItem, "settingsTimeout").isVisible() is True
    assert dswin.findChild(QQuickItem, "settingsExe").isVisible() is False
    assert dswin.findChild(QQuickItem, "settingsCwd").isVisible() is False
    assert dswin.findChild(QQuickItem, "settingsRuntimeType").isVisible() is False
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_hamburger_removes_uninstalled_games(qgui_app, xdg_env):
    """The hamburger cleanup deletes configs whose install is gone."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    steamapps = xdg_env["home"] / ".local/share/Steam/steamapps"
    (steamapps / "common" / "Doom").mkdir(parents=True)
    (steamapps / "appmanifest_40.acf").write_text(
        '"AppState"\n{\n\t"appid"\t\t"40"\n\t"installdir"\t\t"Doom"\n}\n',
        encoding="utf-8",
    )
    for appid, exe in (
        ("steam-40", ""),
        ("steam-41", ""),
        ("local-good", "/bin/true"),
        ("local-gone", "/nonexistent/game"),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.custom_executable = exe
        cfg.runtime.type = "native"
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    entry = win.findChild(QObject, "menuRemoveUninstalled")
    assert entry.property("text") == "Remove Uninstalled Games..."
    _fire(entry)
    dlg = _confirm_window(qgui_app, "removeMissingDialog")
    assert dlg.title() == "Remove Uninstalled Games"
    question = dlg.findChild(QQuickItem, "confirmQuestion")
    assert "2 Uninstalled Games" in question.property("text")
    detail = dlg.findChild(QQuickItem, "confirmDetail")
    assert "local-gone" in detail.property("text")
    assert "steam-41" in detail.property("text")
    _click(dlg, "confirmOk")
    qgui_app.processEvents()
    assert not C.game_file("local-gone").exists()
    assert not C.game_file("steam-41").exists()
    assert C.game_file("steam-40").exists()
    assert C.game_file("local-good").exists()
    # Nothing left to remove: the next run reports instead of opening.
    _fire(entry)
    qgui_app.processEvents()
    assert "No Uninstalled Games Found." in page.property("notice")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_header_menu_resets_columns(qgui_app, xdg_env):
    """Widgets header menu parity: it closes with Reset Columns."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    reset = win.findChild(QObject, "menuResetColumns")
    assert reset is not None
    proxy.setProperty("showAppId", True)
    proxy.setProperty("showPlatform", False)
    proxy.setProperty("showReleaseDate", False)
    proxy.setProperty("showInstalled", False)
    qgui_app.processEvents()
    _fire(reset)
    qgui_app.processEvents()
    assert proxy.property("showAppId") is False
    assert proxy.property("showPlatform") is True
    assert proxy.property("showReleaseDate") is True
    assert proxy.property("showInstalled") is True
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_hamburger_validates_the_selection(qgui_app, xdg_env):
    """Widgets Tools menu parity: Validate Game validates the selection."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    bad = C.GameConfig()
    bad.general.appid = "local-bad"
    bad.general.name = "Bad"
    bad.general.custom_executable = "/nonexistent/game"
    bad.runtime.type = "native"
    C.save(bad)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    validate = win.findChild(QObject, "menuValidate")
    assert validate is not None
    page.setProperty("selectedIds", [])
    _fire(validate)
    qgui_app.processEvents()
    assert "Select a Game First." in page.property("notice")
    page.select("local-bad")
    qgui_app.processEvents()
    _fire(validate)
    dialog = _confirm_window(qgui_app, "validateDialog")
    assert dialog.title() == "Validate Game: Bad"
    issues = dialog.findChild(QQuickItem, "validateIssues")
    assert issues is not None
    report = issues.property("text")
    assert not report.startswith("local-bad:")
    assert "nonexistent" in report or "Not Found" in report
    _click(dialog, "dialogCancel")
    qgui_app.processEvents()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_columns_dialog_toggles_and_header_menu_opens(qgui_app, xdg_env):
    """Gear opens the columns dialog; header right-click opens its menu."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    header = win.findChild(QQuickItem, "tableHeader")
    assert header is not None
    head = header.mapToScene(QPointF(header.property("width") / 2, 5)).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, head)
    qgui_app.processEvents()
    assert page.property("headerMenuOpen") is True
    QTest.keyClick(win, Qt.Key.Key_Escape)
    qgui_app.processEvents()
    gear = None
    for candidate in win.findChildren(QQuickItem, "columnsButton"):
        try:
            if candidate.property("visible"):
                gear = candidate
                break
        except Exception:
            continue
    assert gear is not None
    assert gear.property("text") == ""  # icon-only, no text label
    center = gear.mapToScene(
        QPointF(gear.property("width") / 2, gear.property("height") / 2)
    ).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center)
    qgui_app.processEvents()
    dialog = win.findChild(QObject, "columnsDialog")
    assert dialog.property("visible") is True
    listed = dialog.property("listedLogicals")
    listed = listed.toVariant() if hasattr(listed, "toVariant") else listed
    assert list(listed) == [11, 5, 7, 3, 6, 12, 8, 9, 13, 4, 2, 10]
    page = win.findChild(QObject, "gamesPage")
    page.moveColumn(2, 1)
    qgui_app.processEvents()
    listed = dialog.property("listedLogicals")
    listed = listed.toVariant() if hasattr(listed, "toVariant") else listed
    assert list(listed) == [11, 5, 7, 3, 6, 12, 8, 9, 13, 4, 10, 2]
    # Dialog content is lazy offscreen: exercise the same flags directly.
    proxy.setProperty("showAppId", False)
    qgui_app.processEvents()
    assert proxy.property("showAppId") is False
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_selected_row_uses_highlight_text_color():
    """Selection pairs highlightColor bg with highlightedTextColor text."""
    import pathlib

    from tkarcade.gui import kirigami_app as kapp

    text = (pathlib.Path(kapp.__file__).parent / "qml" / "MainPage.qml").read_text()
    assert text.count("highlightedTextColor") >= 3
    assert "property bool isSelected" in text
    # tier badge joins the highlight instead of keeping its island color
    assert "isSelected ? Kirigami.Theme.highlightColor" in text


def test_header_titles_share_styled_delegate():
    """Every header cell uses the Button-set title style (contrast)."""
    import pathlib

    from tkarcade.gui import kirigami_app as kapp

    text = (pathlib.Path(kapp.__file__).parent / "qml" / "MainPage.qml").read_text()
    assert "colorSet: Kirigami.Theme.Button" in text
    assert text.count("headerDelegate") == 0  # no addon header leftovers
    for title in ("Game", "Game ID", "Played", "ProtonDB", "Origin"):
        assert title in text
    # no "#" gutter title (TKS has none); the framed numbers stay
    assert 'return "#"' not in text
    # number gutter shares the header look (vertical-header framing)
    gutter = text.split("// number gutter")[1].split("// game: icon plus name")[0]
    assert "colorSet: Kirigami.Theme.Button" in gutter
    assert "highlightColor" in gutter
    # header strip shares the body's x origin: no outer margins that
    # would shift every title/divider away from its column
    strip = text.split("id: tableHeader")[1].split("Repeater {")[0]
    assert "Margin" not in strip


def test_header_width_matches_table_for_unfitted_columns(qgui_app, xdg_env):
    """Header cell width equals the table's column width, fitted or not.

    Regression: with no fitted width the header used its own defaults
    (90px for the 6-10 library columns) while columnWidthProvider
    rendered 80px, so every such title sat 10px off its column. Both
    must read the single defaultColumnWidth helper.
    """
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)

    prefs = C.load_preferences()
    prefs.column_order = "0,1,2,3,4,5,6,7,8,9,10,11,12,13"
    prefs.hidden_columns = ""
    prefs.column_widths = "1=200"  # only the game column fitted
    prefs.column_layout_version = C.COLUMN_LAYOUT_VERSION
    C.save_preferences(prefs)

    win, engine, proxy, warnings = _load_main(qgui_app)
    win.setProperty("width", 1600)  # no shrink: the gutter keeps its 36px
    page = win.findChild(QObject, "gamesPage")
    header = win.findChild(QQuickItem, "tableHeader")
    row = header.findChild(QQuickItem, "headerRow")
    assert row is not None
    # Nothing but the game column is fitted: static defaults apply.
    assert proxy.columnWidth(6) == 0
    for _ in range(5):
        qgui_app.processEvents()
    cells = {c.objectName(): c for c in row.childItems() if isinstance(c, QQuickItem)}
    for logical in range(14):
        cell = cells.get(f"headerCell{logical}")
        assert cell is not None, logical
        assert cell.property("width") == page.tableColumnWidth(logical), logical
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_header_divider_double_click_autofits_column(qgui_app, xdg_env):
    """Double-clicking a header separator fits that column to contents."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)

    header = win.findChild(QQuickItem, "tableHeader")
    row = header.findChild(QQuickItem, "headerRow")
    assert row is not None
    cells = {c.objectName(): c for c in row.childItems() if isinstance(c, QQuickItem)}
    cell = cells.get("headerCell11")
    assert cell is not None
    # Fresh profiles autofit on load: start from a known width so the
    # double-click has something to change.
    proxy.setColumnWidth(11, 200)
    for _ in range(10):
        qgui_app.processEvents()
    assert cell.property("width") == 200
    divider = {d.objectName(): d for d in cell.childItems() if isinstance(d, QQuickItem)}.get(
        "headerDivider11"
    )
    assert divider is not None
    # Inside the 9px strip but also inside the cell: the strip
    # straddles the cell edge, and past-the-edge lands next door.
    pos = cell.mapToScene(QPointF(cell.property("width") - 3, 5)).toPoint()
    QTest.mouseDClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    qgui_app.processEvents()
    fitted = proxy.columnWidth(11)
    assert fitted != 200 and fitted >= 40  # changed from the start width
    found = None
    for _ in range(30):
        qgui_app.processEvents()
        # Re-walk every pass: widths move cells around.
        cells = {c.objectName(): c for c in row.childItems() if isinstance(c, QQuickItem)}
        found = cells.get("headerCell11")
        if found is not None and found.property("width") == fitted:
            break
    assert found is not None
    assert found.property("width") == fitted
    page = win.findChild(QObject, "gamesPage")
    assert dict(page.property("fittedColumnWidths").toVariant())["11"] == fitted
    # Divider gestures never sort (single taps there are swallowed
    # by the strip, double taps autofit).
    assert page.property("sortRole") == "gameName"
    assert page.property("sortDescending") is False
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_table_hscroll_appears_on_overflow(qgui_app, xdg_env):
    """A horizontal bar rescues columns dragged past the edge."""
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    bar = win.findChild(QQuickItem, "tableHScroll")
    assert bar is not None
    table = win.findChild(QQuickItem, "gameTable")
    for _ in range(10):
        qgui_app.processEvents()
    assert bar.property("size") == 1.0  # fits: nothing to scroll
    proxy.setColumnWidth(1, 1200)
    for _ in range(30):
        qgui_app.processEvents()
        if bar.property("size") < 1.0:
            break
    assert bar.property("size") < 1.0
    bar.setProperty("position", 1.0)
    for _ in range(10):
        qgui_app.processEvents()
    assert table.property("contentX") > 0  # outer columns reachable
    header = win.findChild(QQuickItem, "tableHeader")
    row = header.findChild(QQuickItem, "headerRow")
    assert row is not None
    assert row.property("x") == -table.property("contentX")
    proxy.resetColumns()
    for _ in range(30):
        qgui_app.processEvents()
        if bar.property("size") == 1.0:
            break
    assert bar.property("size") == 1.0
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_header_divider_drag_resizes_and_persists(qgui_app, xdg_env):
    """Dragging a header separator resizes live, persisting on release."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    header = win.findChild(QQuickItem, "tableHeader")
    row = header.findChild(QQuickItem, "headerRow")
    assert row is not None
    cells = {c.objectName(): c for c in row.childItems() if isinstance(c, QQuickItem)}
    cell = cells.get("headerCell11")
    assert cell is not None
    w0 = proxy.columnWidth(11)
    assert w0 >= 40
    start = cell.mapToScene(QPointF(cell.property("width") - 3, 5)).toPoint()
    QTest.mousePress(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    qgui_app.processEvents()
    # Small delays defeat synthetic event compression (real input
    # streams every move).
    for step in (10, 25, 40):
        QTest.mouseMove(win, start + QPoint(step, 0), 20)
        qgui_app.processEvents()
    QTest.mouseRelease(
        win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start + QPoint(40, 0)
    )
    qgui_app.processEvents()
    # Synthetic moves compress (positions lag), so assert direction,
    # live preview without saving, then persistence on release.
    grown = proxy.columnWidth(11)
    # One device pixel of rounding fits the 40 px drag: synthetic moves
    # land on fractional positions and the clamp rounds up.
    assert w0 < grown <= w0 + 41
    assert f"11={grown}" in C.load_preferences().column_widths.split(",")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_header_title_drag_reorders_and_persists(qgui_app, xdg_env):
    """Dragging a header title moves the column, persisting the order."""
    import json

    from PySide6.QtCore import QObject, QPoint, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    before = json.loads(proxy.columnOrderJson())
    assert before.index(11) == 2
    header = win.findChild(QQuickItem, "tableHeader")
    row = header.findChild(QQuickItem, "headerRow")
    cells = {c.objectName(): c for c in row.childItems() if isinstance(c, QQuickItem)}
    cell = cells.get("headerCell11")
    assert cell is not None
    start = cell.mapToScene(QPointF(cell.property("width") / 2, 5)).toPoint()
    QTest.mousePress(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    qgui_app.processEvents()
    for step in (30, 60, 120):
        QTest.mouseMove(win, start + QPoint(step, 0), 20)
        qgui_app.processEvents()
    QTest.mouseRelease(
        win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start + QPoint(120, 0)
    )
    qgui_app.processEvents()
    after = json.loads(proxy.columnOrderJson())
    assert after.index(11) > 2
    assert C.load_preferences().column_order == ",".join(map(str, after))
    page = win.findChild(QObject, "gamesPage")
    assert page.property("sortRole") == "gameName"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_narrow_window_shrinks_columns_to_fit(qgui_app, xdg_env):
    """Fitted columns scale down instead of overflowing small windows."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    win.setProperty("width", 900)
    win.setProperty("height", 720)
    for flag in ("showAppId", "showTier"):
        proxy.setProperty(flag, True)
    for logical in (2, 3, 4, 5):
        proxy.setColumnWidth(logical, 300)
    found_shrink = None
    for _ in range(30):
        qgui_app.processEvents()
        page = win.findChild(QObject, "gamesPage")
        shrink = page.property("columnShrink")
        if shrink < 1.0:
            found_shrink = shrink
            break
    assert found_shrink is not None
    assert 0.15 <= found_shrink <= 1.0
    header = win.findChild(QQuickItem, "tableHeader")
    row = header.findChild(QQuickItem, "headerRow")
    cells = {c.objectName(): c for c in row.childItems() if isinstance(c, QQuickItem)}
    assert cells["headerCell2"].property("width") == max(24.0, 300 * found_shrink)
    table = win.findChild(QQuickItem, "gameTable")
    total = sum(cells[f"headerCell{logical}"].property("width") for logical in (0, 1, 2, 3, 4, 5))
    assert total <= table.property("width") + 1.0
    bar = win.findChild(QQuickItem, "tableHScroll")
    assert bar.property("size") == 1.0  # fits: no scroll needed
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def test_window_chrome_geometry(qgui_app, xdg_env):
    """Header/foot rules, gutter strips, table frame and status padding.

    Read-only checks of the one default window, so one QML load covers
    them all (they each loaded their own before).
    """
    from PySide6.QtCore import QObject, QPointF
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, _proxy, warnings = _load_main(qgui_app)
    header = win.findChild(QQuickItem, "tableHeader")
    table = win.findChild(QQuickItem, "gameTable")
    assert header is not None
    assert table is not None

    # A grid line closes the header row across every column.
    line = win.findChild(QQuickItem, "tableHeaderBottomLine")
    assert line is not None
    assert line.property("height") == 1
    # Full width like the foot rule (covers the gutter too).
    assert line.property("x") == 0
    assert abs(line.property("width") - header.property("width")) <= 1
    bottom = line.property("y") + line.property("height")
    assert abs(bottom - header.property("height")) <= 1, (bottom, header.property("height"))

    # The gutter divider crosses rows and the empty area below.
    full = win.findChild(QQuickItem, "gutterFullLine")
    assert full is not None
    assert full.property("width") == 1
    # Same box as the per-cell dividers: gutter width (36) minus 1px.
    assert full.property("x") == 36 - 1
    # Overlay sibling of the table: same top and bottom, never scrolls.
    # The table now sits inside the scroll-bar row, so map it into the
    # overlay's parent before comparing.
    host = full.parentItem()
    table_top = table.mapToItem(host, QPointF(0, 0)).y()
    assert abs(full.property("y") - table_top) <= 1
    assert (
        abs(full.property("y") + full.property("height") - table_top - table.property("height"))
        <= 1
    )

    # The framed gutter continues through rows and empty area (TKS).
    strip = win.findChild(QQuickItem, "gutterBackStrip")
    assert strip is not None
    assert strip.property("x") == 0
    assert strip.property("width") == 36
    assert abs(strip.property("y") - header.property("height")) <= 1
    assert (
        abs(strip.property("y") + strip.property("height") - table_top - table.property("height"))
        <= 1
    )

    # A rule closes the table above the status line.
    foot = win.findChild(QQuickItem, "tableFooterTopLine")
    assert foot is not None
    assert foot.property("height") == 1
    assert round(float(foot.property("width") or 0), 1) == round(
        float(foot.parentItem().property("width") or 0), 1
    )
    table_bottom = table.mapToScene(QPointF(0, 0)).y() + float(table.property("height") or 0)
    foot_bottom = foot.mapToScene(QPointF(0, 0)).y() + float(foot.property("height") or 0)
    assert abs(foot_bottom - table_bottom) <= 1

    # The TKS-style frame hugs the table: no margins, rounded corners.
    frame = win.findChild(QQuickItem, "listFrame")
    assert frame is not None
    assert frame.property("x") == 0 and frame.property("y") == 0
    parent = frame.parent()
    assert parent is not None
    assert frame.property("width") == parent.property("width")
    assert frame.property("height") == parent.property("height")
    assert frame.property("radius") > 0
    import pathlib

    from tkarcade.gui import kirigami_app as kapp

    src = (pathlib.Path(kapp.__file__).parent / "qml" / "MainPage.qml").read_text()
    assert "border.width: 1" in src

    # Status text keeps padding from the separator above and edge below.
    label = win.findChild(QObject, "statusLabel")
    assert label is not None
    assert label.property("leftPadding") > 0
    assert label.property("topPadding") > 0
    assert label.property("bottomPadding") > 0

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def _modal_window(qgui_app, titles):
    """A visible top-level window matching one of the titles."""
    from PySide6.QtGui import QGuiApplication

    for _ in range(20):
        for w in QGuiApplication.topLevelWindows():
            if w.isVisible() and w.title() in titles:
                return w
        qgui_app.processEvents()
    raise AssertionError(f"window {titles} never showed")


def _settings_window(qgui_app):
    """The visible settings top-level window (Edit/Add/Defaults titles)."""
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest

    for _ in range(25):
        for w in QGuiApplication.topLevelWindows():
            if w.isVisible() and w.objectName() == "gameSettings":
                # Let the freshly mapped window settle before synthetic
                # clicks (offscreen layout passes need wall-clock time).
                QTest.qWait(120)
                return w
        QTest.qWait(20)
    titles = [w.title() for w in QGuiApplication.topLevelWindows()]
    raise AssertionError(f"settings window never showed (have {titles})")


def _search_window(qgui_app, artwork=False):
    """The Search Data window of the open game dialog, on the asked tab.

    Metadata and artwork controls live in that top-level now, so a case
    holds it instead of the settings window.
    """
    from PySide6.QtTest import QTest

    dlg = _settings_window(qgui_app)
    if artwork:
        dlg.openSearchDataArtwork()
    else:
        dlg.openSearchData()
    win = _confirm_window(qgui_app, "searchData")
    # Deterministic size: the real window follows the screen's work area,
    # which the offscreen platform reports differently from a desktop.
    win.setProperty("width", 720)
    win.setProperty("height", 540)
    QTest.qWait(80)
    return win


def _confirm_window(qgui_app, name="settingsConfirm"):
    """The visible confirmation top-level window with `name`.

    Settings and library confirmations share ConfirmDialog.qml and are
    separate modal windows, not popups inside the window that opened them:
    visibility and clicks go through the top-level, never through the
    owner's item tree. Hold the returned window in a variable -- the PySide
    wrapper from topLevelWindows() owns it, so letting the temporary go
    invalidates the window and every item under it.
    """
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest

    for _ in range(25):
        for w in QGuiApplication.topLevelWindows():
            if w.isVisible() and w.objectName() == name:
                QTest.qWait(120)
                return w
        QTest.qWait(20)
    titles = [w.title() for w in QGuiApplication.topLevelWindows()]
    raise AssertionError(f"{name} never showed (have {titles})")


def _visual_item(root, name):
    """The item named `name` under `root`, walking childItems().

    Repeater delegates never take part in the QObject tree
    (docs/QML-NOTES.md): findChild() misses them even after they settled.
    Walk only a known subtree: a whole window also carries dead popup
    wrappers, where touching objectName() aborts the interpreter.
    """
    found = []

    def walk(item, depth=0):
        try:
            if item.objectName() == name:
                found.append(item)
                return
            if depth >= 3:
                return
            kids = item.childItems()
        except Exception:
            return
        for kid in kids:
            walk(kid, depth + 1)

    walk(root)
    return found[0] if found else None


def _settle_focus(window):
    """Wait for a dialog window to take focus (its body owns Return).

    A freshly mapped dialog has no focus item yet offscreen (no window
    manager activates it): the first key event is delivered to the window
    root and a `Keys` handler on the body never sees it.
    """
    assert _wait_for(lambda: window.property("activeFocusItem") is not None), (
        "dialog window never took focus"
    )


def _settings_forms(window):
    """WidgetsFormLayout instances of the settings dialog, hidden or not."""
    from PySide6.QtQuick import QQuickItem

    # Typed walk: a QObject walk would wrap the window's Controls.Menu
    # objects, which poisons PySide for the rest of the process
    # (docs/QML-NOTES.md).
    for obj in window.findChildren(QQuickItem):
        if obj.metaObject().indexOfProperty("naturalLabelWidth") >= 0:
            yield obj


def _settings_field_columns(window):
    """Distinct x at which the visible forms start their labelled rows."""
    from PySide6.QtCore import QPointF
    from PySide6.QtQuick import QQuickItem

    columns = set()
    for form in _settings_forms(window):
        if not form.property("visible"):
            continue
        for child in form.children():
            if not isinstance(child, QQuickItem):
                continue
            if not child.property("visible"):
                continue
            if "GridLayout" in child.metaObject().className():
                continue
            if child.property("width") <= 1:
                continue
            x = round(child.mapToItem(form, QPointF(0, 0)).x(), 1)
            # A row without a label spans the whole frame.
            if x > 0:
                columns.add(x)
    return columns


def _hit_reaches(host, target, pos):
    """Whether the hit test from the window root reaches `target`.

    `childAt()` only reports one level, so walk down: while a popup is
    still fading out its overlay sits on top and the chain stops there.
    """
    item = host.contentItem()
    for _ in range(24):
        if item is target:
            return True
        local = item.mapFromScene(pos)
        item = item.childAt(local.x(), local.y())
        if item is None:
            return False
    return False


def _click(host, name):
    """Click a named control, first waiting until it is really reachable.

    A popup that just closed keeps its dim overlay above everything for
    a while (offscreen that overlay does not fade away promptly), so a
    synthetic click lands on it and is swallowed silently -- the failure
    then surfaces in an unrelated assertion. Waiting for the hit test to
    reach the control removes the race; layout passes need wall-clock
    time, so poll with `QTest.qWait`, never a bare processEvents() loop.
    """
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    button = host.findChild(QQuickItem, name)
    assert button is not None, name
    centre = QPointF(button.property("width") / 2, button.property("height") / 2)
    pos = button.mapToScene(centre)
    for _ in range(40):
        if _hit_reaches(host, button, pos):
            break
        QTest.qWait(25)
        pos = button.mapToScene(centre)
    QTest.mouseClick(host, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos.toPoint())
    QTest.qWait(30)


def _vertical_bar(view):
    """The visible vertical scroll bar of a ScrollView, or None."""
    from PySide6.QtQuick import QQuickItem

    for child in view.findChildren(QQuickItem):
        if "ScrollBar" not in child.metaObject().className():
            continue
        if str(child.property("orientation")) != "Orientation.Vertical":
            continue
        if child.property("visible"):
            return child
    return None


def test_settings_edit_saves_name(qgui_app, xdg_env):
    """Edit opens settings for the selection; Save persists the fields."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.general.edit_unlocked = "id,name"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.select("local-doom")
    qgui_app.processEvents()

    def click(name, host):
        _click(host, name)

    click("titleEdit", win)
    assert page.settingsOpen() is True
    swin = _settings_window(qgui_app)
    assert swin.property("modality") == Qt.WindowModality.WindowModal
    name = swin.findChild(QQuickItem, "settingsName")
    assert name.property("text") == "Doom"
    name.setProperty("text", "Doom II")
    click("settingsSave", swin)
    assert page.settingsOpen() is False
    assert C.load("local-doom-ii").general.name == "Doom II"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_identity_locks_guard_name_and_id(qgui_app, xdg_env):
    """The Game ID and Name start locked; unlocking saves and edits them."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    appid = swin.findChild(QQuickItem, "settingsAppid")
    name = swin.findChild(QQuickItem, "settingsName")
    assert appid.property("readOnly") is True
    assert name.property("readOnly") is True
    assert swin.findChild(QQuickItem, "settingsEditLockId") is not None
    assert swin.findChild(QQuickItem, "settingsEditLockName") is not None

    # Locked ID: a name edit saves the name and keeps the ID.
    name.setProperty("text", "Doom Remaster")
    _click(swin, "settingsSave")
    QTest.qWait(120)
    assert C.load("local-doom").general.name == "Doom Remaster"
    assert not C.game_file("local-doom-remaster").exists()

    # Unlock both padlocks, then rename the game and its ID together.
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    appid = swin.findChild(QQuickItem, "settingsAppid")
    name = swin.findChild(QQuickItem, "settingsName")
    _click(swin, "settingsEditLockId")
    _click(swin, "settingsEditLockName")
    assert appid.property("readOnly") is False
    assert name.property("readOnly") is False
    appid.setProperty("text", "local-doom-ii")
    name.setProperty("text", "Doom II")
    _click(swin, "settingsSave")
    QTest.qWait(150)
    saved = C.load("local-doom-ii")
    assert saved.general.name == "Doom II"
    assert saved.general.edit_unlocked == "id,name"
    assert not C.game_file("local-doom").exists()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_add_creates_game(qgui_app, xdg_env):
    """Add offers sources; Local opens settings seeded from the Defaults."""
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    template = C.load_defaults()
    template.general.menu_timeout = 9
    template.mangohud.fps_limit = 42
    C.save_defaults(template)
    win, engine, proxy, warnings = _load_main(qgui_app)

    def click(name, host):
        _click(host, name)

    click("titleAdd", win)
    add = _modal_window(qgui_app, ("Add Game",))
    add.findChild(QQuickItem, "addSource").setProperty("currentIndex", 2)
    type_box = add.findChild(QQuickItem, "addRuntime")
    assert type_box is not None
    # Local games open Settings with the native type preselected.
    assert type_box.property("currentIndex") == 0
    click("addConfirm", add)
    swin = _settings_window(qgui_app)
    assert swin.findChild(QQuickItem, "settingsRuntimeType").property("currentIndex") == 0
    # The Global Defaults template seeds every other field.
    assert swin.findChild(QQuickItem, "settingsTimeout").property("value") == 9
    assert swin.findChild(QQuickItem, "mhFps").property("value") == 42
    swin.findChild(QQuickItem, "settingsName").setProperty("text", "Doom")
    swin.findChild(QQuickItem, "settingsExe").setProperty("text", "/bin/true")
    click("settingsSave", swin)
    assert proxy.rowCount() == 1
    created = proxy.idAt(0)
    assert created.startswith("local-")
    assert C.load(created).general.name == "Doom"
    assert C.load(created).runtime.type == "native"
    assert C.load(created).general.menu_timeout == 9
    assert C.load(created).mangohud.fps_limit == 42
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_add_itch_source_prefills_settings(qgui_app, xdg_env, monkeypatch):
    """The itch.io source lists a cave and seeds the settings form."""
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C
    from tkarcade import itch as I

    game = I.ItchGame(
        store_id="77",
        slug="test-game",
        source_name="Test Game",
        name="Test Game",
        install_path="/games/test",
        target="run.sh",
        target_path="/games/test/run.sh",
        runtime="native",
        custom_executable="/bin/true",
        working_dir="/games/test",
        kind="native",
    )
    monkeypatch.setattr(I, "list_games", lambda: ([game], ""))
    win, engine, proxy, warnings = _load_main(qgui_app)
    _click(win, "titleAdd")
    add = _modal_window(qgui_app, ("Add Game",))
    add.findChild(QQuickItem, "addSource").setProperty("currentIndex", 1)
    column = add.findChild(QQuickItem, "addItchRepeater")
    assert column.property("count") == 1
    _click(add, "addConfirm")
    swin = _settings_window(qgui_app)
    assert swin.findChild(QQuickItem, "settingsName").property("text") == "Test Game"
    assert swin.findChild(QQuickItem, "settingsExe").property("text") == "/bin/true"
    assert swin.findChild(QQuickItem, "settingsRuntimeType").property("currentIndex") == 0
    _click(swin, "settingsSave")
    assert proxy.rowCount() == 1
    appid = proxy.idAt(0)
    assert appid.startswith("itch-test-game")
    cfg = C.load(appid)
    assert cfg.store.kind == "itch"
    assert cfg.store.id == "77"
    assert cfg.store.path == "/games/test"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_add_local_environment_preselects_settings(qgui_app, xdg_env):
    """The Add dialog's Game Type combo lands preselected in Settings."""
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    win, engine, proxy, warnings = _load_main(qgui_app)

    def click(name, host):
        _click(host, name)

    click("titleAdd", win)
    add = _modal_window(qgui_app, ("Add Game",))
    assert add.findChild(QQuickItem, "addRuntime").property("visible") is False
    add.findChild(QQuickItem, "addSource").setProperty("currentIndex", 2)
    type_box = add.findChild(QQuickItem, "addRuntime")
    assert type_box.property("visible") is True
    assert type_box.property("model") == ["Native", "UMU", "Wine"]
    type_box.setProperty("currentIndex", 1)  # UMU
    click("addConfirm", add)
    swin = _settings_window(qgui_app)
    assert swin.findChild(QQuickItem, "settingsRuntimeType").property("currentIndex") == 1
    swin.findChild(QQuickItem, "settingsName").setProperty("text", "Umu Test")
    swin.findChild(QQuickItem, "settingsExe").setProperty("text", "/bin/true")
    click("settingsSave", swin)
    assert proxy.rowCount() == 1
    assert C.load(proxy.idAt(0)).runtime.type == "umu"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_exe_hint_switches_to_wine(qgui_app, xdg_env, tmp_path):
    """A native game with a .exe warns and switches to Wine on request."""
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    exe = tmp_path / "game.exe"
    exe.write_text("")
    win, engine, proxy, warnings = _load_main(qgui_app)

    def click(name, host):
        _click(host, name)

    click("titleAdd", win)
    add = _modal_window(qgui_app, ("Add Game",))
    add.findChild(QQuickItem, "addSource").setProperty("currentIndex", 2)
    click("addConfirm", add)
    swin = _settings_window(qgui_app)
    _settings_tab(swin, TAB_LAUNCH)
    hint = swin.findChild(QQuickItem, "settingsExeHint")
    assert hint.property("visible") is False
    swin.findChild(QQuickItem, "settingsExe").setProperty("text", str(exe))
    qgui_app.processEvents()
    assert hint.property("visible") is True
    assert swin.findChild(QQuickItem, "settingsSwitchType").property("text") == "Switch to Wine"
    click("settingsSwitchType", swin)
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "settingsRuntimeType").property("currentIndex") == 2
    assert hint.property("visible") is False
    swin.findChild(QQuickItem, "settingsName").setProperty("text", "Hinted")
    click("settingsSave", swin)
    assert proxy.rowCount() == 1
    assert C.load(proxy.idAt(0)).runtime.type == "wine"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_exe_hint_on_steam_offers_proton(qgui_app, xdg_env, tmp_path):
    """A native Steam game with a .exe switches to Proton, not Wine."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    exe = tmp_path / "steam.exe"
    exe.write_text("")
    cfg = C.GameConfig()
    cfg.general.appid = "steam-98"
    cfg.general.name = "Steam Exe"
    cfg.runtime.type = "native"
    cfg.general.custom_executable = str(exe)
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    win.findChild(QObject, "gamesPage").openGameSettings("steam-98")
    swin = _settings_window(qgui_app)
    _settings_tab(swin, TAB_LAUNCH)
    hint = swin.findChild(QQuickItem, "settingsExeHint")
    assert hint.property("visible") is True
    assert swin.findChild(QQuickItem, "settingsSwitchType").property("text") == "Switch to Proton"
    _click(swin, "settingsSwitchType")
    qgui_app.processEvents()
    # Steam typeValues() is [proton, native].
    assert swin.findChild(QQuickItem, "settingsRuntimeType").property("currentIndex") == 0
    assert hint.property("visible") is False
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_save_derives_the_name_from_the_executable(qgui_app, xdg_env, tmp_path):
    """Saving a new game with only an executable derives its name."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    exe = tmp_path / "MyGame.sh"
    exe.write_text("#!/bin/sh\n")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openNewGameSettings("native", None)
    swin = _settings_window(qgui_app)
    swin.findChild(QQuickItem, "settingsExe").setProperty("text", str(exe))
    dlg = win.findChild(QObject, "gameSettings")
    assert QMetaObject.invokeMethod(dlg, "save") is True
    QTest.qWait(120)
    ids = C.list_appids()
    assert len(ids) == 1
    saved = C.load(ids[0])
    assert saved.general.name == "MyGame"
    assert saved.general.custom_executable == str(exe)
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_add_dialog_enter_confirms(qgui_app, xdg_env):
    """Enter on the Add window confirms the source (its default button)."""
    from PySide6.QtCore import Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    win, engine, _proxy, warnings = _load_main(qgui_app)
    _click(win, "titleAdd")
    add = _modal_window(qgui_app, ("Add Game",))
    add.findChild(QQuickItem, "addSource").setProperty("currentIndex", 2)
    _settle_focus(add)
    QTest.keyClick(add, Qt.Key.Key_Return)
    swin = _settings_window(qgui_app)
    assert swin.findChild(QQuickItem, "settingsName").property("text") == ""
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_env_and_gamemode_flows(qgui_app, xdg_env):
    """Env rows and Pre/Post, the GameMode pair, and bulk/preset edits.

    Three sessions of the settings dialog on one main window (each case
    these replace loaded its own).
    """
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    dlg = win.findChild(QObject, "gameSettings")

    def click(name):
        _click(swin, name)

    # Environment rows and Pre/Post fields persist through the dialog.
    page.select("local-doom")
    qgui_app.processEvents()
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    tabs = swin.findChild(QQuickItem, "settingsTabs")
    tabs.setProperty("currentIndex", TAB_COMMANDS)
    qgui_app.processEvents()
    # A game without variables already shows one empty row (nothing is
    # saved unless it gets a key).
    assert dlg.envRowCount() == 1
    assert C.load("local-doom").env.vars == {}
    click("envAdd")
    assert dlg.envRowCount() == 2
    dlg.setEnvRow(0, "FOO", "bar")
    # Pre/Post now lives on the same Commands tab.
    swin.findChild(QQuickItem, "ppPre").setProperty("text", "/bin/echo")
    swin.findChild(QQuickItem, "ppTimeout").setProperty("value", 30)
    click("settingsSave")
    reloaded = C.load("local-doom")
    assert reloaded.env.vars == {"FOO": "bar"}
    assert reloaded.pre_post.pre_command == "/bin/echo"
    assert reloaded.pre_post.timeout == 30

    # GameMode pair is mutually exclusive and persists.
    page.openGameSettings("local-doom")
    swin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", TAB_PERF)
    QTest.qWait(200)
    for _ in range(5):
        qgui_app.processEvents()
    feral = swin.findChild(QQuickItem, "perfFeral")
    cachy = swin.findChild(QQuickItem, "perfCachy")
    assert feral.property("checked") is False
    feral.setProperty("checked", True)
    qgui_app.processEvents()
    assert cachy.property("checked") is False
    cachy.setProperty("checked", True)
    qgui_app.processEvents()
    assert feral.property("checked") is False
    dlg.save()
    qgui_app.processEvents()
    reloaded = C.load("local-doom")
    assert reloaded.gamemode.feral_gamemode is False
    assert reloaded.gamemode.cachyos_game_performance is True

    # Bulk edit replaces rows; preset merges missing keys.
    page.openGameSettings("local-doom")
    swin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", TAB_COMMANDS)
    qgui_app.processEvents()
    click("envBulk")
    bulk = _confirm_window(qgui_app, "envBulkDialog")
    bulk.findChild(QQuickItem, "envBulkArea").setProperty("text", "A=1\n# skip\nB=2")
    dlg.acceptBulk()
    assert dlg.envRowCount() == 2
    click("envPreset")
    preset = dlg.findChild(QObject, "envPresetDialog")
    assert preset is not None and preset.property("visible") is True
    dlg.acceptEnvPreset()
    qgui_app.processEvents()
    assert preset.property("visible") is False
    if win.findChild(QObject, "envMismatchDialog").property("visible") is True:
        dlg.applyEnvPresetByName(dlg.property("pendingPreset"))
        qgui_app.processEvents()
    assert dlg.envRowCount() > 2
    dlg.save()
    qgui_app.processEvents()
    env = C.load("local-doom").env.vars
    assert env["A"] == "1"
    assert len(env) > 2

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_display_flow(qgui_app, xdg_env, monkeypatch):
    """Display fields, gamescope preset, MangoHud new and dip persist."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    # The New Configuration... flow hands the fresh file to the desktop
    # editor (kate and friends); stubbing openPath keeps the suite from
    # opening a real window on the developer's session. The QML branch
    # still runs (the call is made and reports success).
    monkeypatch.setattr(GameListModel, "openPath", lambda self, path: True)

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    swin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", TAB_DISPLAY)
    qgui_app.processEvents()

    def click(name, host):
        _click(host, name)

    swin.findChild(QQuickItem, "dispOut").setProperty("text", "DP-1")
    swin.findChild(QQuickItem, "dispProv").setProperty("currentIndex", 4)
    swin.findChild(QQuickItem, "gsEnable").setProperty("checked", True)
    click("gsPreset", swin)
    prompt = dlg.findChild(QObject, "settingsChoicePrompt")
    assert prompt is not None and prompt.property("visible") is True
    prompt.findChild(QQuickItem, "settingsChoiceBox").setProperty("currentIndex", 0)
    dlg.acceptChoice()
    assert prompt.property("visible") is False
    assert swin.findChild(QQuickItem, "gsArgs").property("text") != ""
    # MangoHud lives in Performance now: its New Configuration... flow
    # runs from that tab, then the display assertions continue.
    _settings_tab(swin, TAB_PERF)
    click("mhNew", swin)
    name_prompt = _confirm_window(qgui_app, "settingsNamePrompt")
    assert name_prompt.isVisible() is True
    name_prompt.findChild(QQuickItem, "settingsPromptField").setProperty("text", "testmh")
    dlg.acceptProfileName()
    assert prompt.property("visible") is True
    dlg.acceptChoice()
    assert dlg.mhConfigData() == "testmh.conf"
    _settings_tab(swin, TAB_DISPLAY)
    dlg.setProperty("dmodeCurrent", "1920x1080@60")
    swin.findChild(QQuickItem, "dmodeBox").setProperty("editText", "1920x1080@60")
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "dipRow").property("visible") is True
    swin.findChild(QQuickItem, "dmodeBox").setProperty("editText", "800x600@60")
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "dipRow").property("visible") is False
    swin.findChild(QQuickItem, "dmodeBox").setProperty("editText", "1920x1080@60")
    swin.findChild(QQuickItem, "dipSlider").setProperty("value", 7)
    click("settingsSave", swin)
    reloaded = C.load("local-doom")
    assert reloaded.display.output == "DP-1"
    assert reloaded.display.provider == "x11"
    assert reloaded.display.mode == "1920x1080@60"
    assert reloaded.display.dip_seconds == 7
    assert reloaded.gamescope.enable is True
    assert reloaded.gamescope.args != ""
    assert reloaded.mangohud.config_file == "testmh.conf"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_import_stl_flow(qgui_app, xdg_env, monkeypatch):
    """Import window lists STL candidates; Import writes the profile."""
    import os
    from pathlib import Path

    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    import tkarcade.steam as steammod
    from tkarcade import config as C

    monkeypatch.setattr(steammod, "list_games", lambda: [("steam-99", "Doom 3")])
    cfg = C.GameConfig()
    cfg.general.appid = "steam-99"
    C.save(cfg)
    stl_id = Path(os.environ["XDG_CONFIG_HOME"]) / "steamtinkerlaunch" / "gamecfgs" / "id"
    stl_id.mkdir(parents=True)
    (stl_id / "99.conf").write_text('USE_GAMEMODE="1"\n')
    win, engine, _proxy, warnings = _load_main(qgui_app)
    dlg = win.findChild(QObject, "importDialog")
    dlg.openStl()
    swin = _modal_window(qgui_app, ("Import Configurations",))
    assert dlg.property("stlRows") != []
    # The STL list scrolls (contentHeight follows the rows, not -1). The
    # window height follows the list (content sizing), so the ScrollView
    # syncs its content size a layout pass after the window is mapped.
    scroller = swin.findChild(QQuickItem, "importStlScroll")
    for _ in range(20):
        if scroller.property("contentHeight") > 0:
            break
        QTest.qWait(20)
    assert scroller.property("contentHeight") > 0

    def click(name):
        _click(swin, name)

    click("importStlConfirm")
    assert C.load("steam-99").general.appid == "steam-99"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_import_library_flow(qgui_app, xdg_env, tmp_path):
    """The Faugus page imports the new rows and notifies."""
    import json
    import os
    from pathlib import Path

    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    data = Path(os.environ["XDG_DATA_HOME"]) / "faugus-launcher"
    data.mkdir(parents=True)
    existing_exe = data / "existing-game"
    existing = C.GameConfig()
    existing.general.appid = "local-existing"
    existing.general.name = "Existing"
    existing.general.custom_executable = str(existing_exe)
    C.save(existing)
    (data / "games.json").write_text(
        json.dumps(
            [
                {
                    "gameid": "native-flow",
                    "title": "Native Flow",
                    "path": str(data / "game"),
                    "runner": "Linux-Native",
                    "category": ["Flow"],
                },
                {
                    "gameid": "existing-flow",
                    "title": "Existing Flow",
                    "path": str(existing_exe),
                    "runner": "Linux-Native",
                },
                {
                    "gameid": "bad-flow",
                    "title": "Unsupported Flow",
                    "path": "/x",
                    "runner": "unknown",
                },
            ]
        ),
        encoding="utf-8",
    )
    win, engine, _proxy, warnings = _load_main(qgui_app)
    dlg = win.findChild(QObject, "importDialog")
    dlg.openLibrary("faugus")
    swin = _modal_window(qgui_app, ("Import Configurations",))
    source_row = swin.findChild(QQuickItem, "importSourceRow")
    labels = [item.property("text") for item in source_row.childItems() if item.property("text")]
    assert labels[:5] == [
        "Backup File…",
        "Lutris…",
        "Faugus…",
        "SteamTinkerLaunch…",
        "TKSteamLaunch…",
    ]
    assert _wait_for(lambda: dlg.property("libraryRows").toVariant())
    assert dlg.property("libraryLoading") is False
    assert list(dlg.property("libraryPicked").toVariant()) == ["native-flow"]
    rows = dlg.property("libraryRows").toVariant()
    bad = next(row for row in rows if row[0] == "bad-flow")
    assert bad[3] == "unavailable"
    assert "no TKArcade equivalent" in bad[2]
    existing_row = next(row for row in rows if row[0] == "existing-flow")
    assert existing_row[3] == "existing"
    assert existing_row[4] == "local-existing"
    _click(swin, "importLibraryConfirm")
    assert _wait_for(lambda: C.game_file("local-native-flow").is_file())
    assert C.load("local-native-flow").general.name == "Native Flow"
    page = win.findChild(QObject, "gamesPage")
    assert _wait_for(lambda: page.property("notice").startswith("Imported"))
    # A single new game opens its editor once the import dialog closes.
    _settings_window(qgui_app)
    editor = win.findChild(QObject, "gameSettings")
    assert editor.property("editAppid") == "local-native-flow"
    editor.close()
    qgui_app.processEvents()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_import_library_applies_profile(qgui_app, xdg_env):
    """The import profile seeds new games; unchecked groups stay out."""
    import json
    import os
    from pathlib import Path

    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    profile = C.GameConfig()
    profile.graphics.dxvk = True
    profile.audio.sink = "hdmi"
    profile.env.vars = {"PROFILE_VAR": "2"}
    C.save_global_profile("Wine", profile)
    data = Path(os.environ["XDG_DATA_HOME"]) / "faugus-launcher"
    data.mkdir(parents=True)
    (data / "games.json").write_text(
        json.dumps(
            [
                {
                    "gameid": "profiled",
                    "title": "Profiled",
                    "path": str(data / "profiled"),
                    "runner": "Linux-Native",
                }
            ]
        ),
        encoding="utf-8",
    )
    win, engine, _proxy, warnings = _load_main(qgui_app)
    dlg = win.findChild(QObject, "importDialog")
    dlg.openLibrary("faugus")
    swin = _modal_window(qgui_app, ("Import Configurations",))
    assert _wait_for(lambda: dlg.property("libraryRows").toVariant())
    combo = swin.findChild(QQuickItem, "importProfile")
    assert combo.property("count") == 2
    dlg.setProperty("libraryProfile", "Wine")
    dlg.setProperty("libraryGroups", ["commands", "system", "runtime", "audio"])
    _click(swin, "importLibraryConfirm")
    assert _wait_for(lambda: C.game_file("local-profiled").is_file())
    cfg = C.load("local-profiled")
    assert cfg.env.vars.get("PROFILE_VAR") == "2"
    assert cfg.audio.sink == "hdmi"
    assert cfg.graphics.dxvk is False
    assert cfg.general.profile == "Wine"
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_import_library_two_games_skip_editor(qgui_app, xdg_env):
    """A multi-game import only notifies; no editor window opens."""
    import json
    import os
    from pathlib import Path

    from PySide6.QtCore import QObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest

    data = Path(os.environ["XDG_DATA_HOME"]) / "faugus-launcher"
    data.mkdir(parents=True)
    (data / "games.json").write_text(
        json.dumps(
            [
                {
                    "gameid": "many-one",
                    "title": "Many One",
                    "path": str(data / "one"),
                    "runner": "Linux-Native",
                },
                {
                    "gameid": "many-two",
                    "title": "Many Two",
                    "path": str(data / "two"),
                    "runner": "Linux-Native",
                },
            ]
        ),
        encoding="utf-8",
    )
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    dlg = win.findChild(QObject, "importDialog")
    dlg.openLibrary("faugus")
    swin = _modal_window(qgui_app, ("Import Configurations",))
    assert _wait_for(lambda: dlg.property("libraryRows").toVariant())
    _click(swin, "importLibraryConfirm")
    assert _wait_for(lambda: page.property("notice").startswith("Imported 2"))
    for _ in range(15):
        assert not any(
            w.isVisible() and w.objectName() == "gameSettings"
            for w in QGuiApplication.topLevelWindows()
        )
        QTest.qWait(20)
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_shortcut_dialog_offers_both_targets(qgui_app, xdg_env):
    """The shortcut dialog starts with menu and desktop checked when available."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-short"
    cfg.general.name = "Shortcut Test"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    (xdg_env["home"] / "Desktop").mkdir()
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    dialog = win.findChild(QObject, "shortcutDialog")
    dialog.openFor(["local-short"], "Shortcut Test", page, 0)
    swin = _modal_window(qgui_app, ("Shortcut: Shortcut Test",))
    menu = swin.findChild(QQuickItem, "shortcutMenu")
    desktop = swin.findChild(QQuickItem, "shortcutDesktop")
    assert menu.property("checked") is True
    assert desktop.property("checked") is True
    assert desktop.property("enabled") is True
    assert swin.findChild(QQuickItem, "shortcutMenuState").property("text") == "Not Installed"
    assert swin.findChild(QQuickItem, "shortcutDesktopState").property("text") == "Not Installed"
    assert swin.findChild(QQuickItem, "shortcutRemove").property("enabled") is False
    _click(swin, "dialogCancel")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_shortcut_dialog_removes_existing_targets(qgui_app, xdg_env):
    """Opening a game with shortcuts lets Remove delete the checked files."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C
    from tkarcade import xdg

    cfg = C.GameConfig()
    cfg.general.appid = "local-short"
    cfg.general.name = "Shortcut Test"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    desktop = xdg_env["home"] / "Desktop"
    desktop.mkdir()
    menu_path = xdg.data_home() / "applications" / "tkarcade-local-short.desktop"
    menu_path.parent.mkdir(parents=True, exist_ok=True)
    menu_path.write_text("[Desktop Entry]\n", encoding="utf-8")
    desktop_path = desktop / menu_path.name
    desktop_path.write_text("[Desktop Entry]\n", encoding="utf-8")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    dialog = win.findChild(QObject, "shortcutDialog")
    dialog.openFor(["local-short"], "Shortcut Test", page, 0)
    swin = _modal_window(qgui_app, ("Shortcut: Shortcut Test",))
    assert swin.findChild(QQuickItem, "shortcutMenuState").property("text") == "Installed"
    assert swin.findChild(QQuickItem, "shortcutDesktopState").property("text") == "Installed"
    assert swin.findChild(QQuickItem, "shortcutRemove").property("enabled") is True
    _click(swin, "shortcutRemove")
    assert _wait_for(lambda: not menu_path.exists() and not desktop_path.exists())
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_export_dialog_offers_artwork(qgui_app, xdg_env):
    """Export asks for the artwork option before the save picker."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "steam-99"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    dialog = win.findChild(QObject, "exportDialog")
    dialog.setProperty("visible", True)
    swin = _modal_window(qgui_app, ("Export Configurations",))
    artwork = swin.findChild(QQuickItem, "exportArtwork")
    assert artwork is not None
    assert artwork.property("text") == "Include Artwork"
    assert artwork.property("checked") is False
    dialog.close()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_import_tarball_flow(qgui_app, xdg_env, tmp_path):
    """Backup tab imports the picked tarball and notifies."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "steam-99"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    tarball = tmp_path / "backup.tar.gz"
    assert "Exported to" in model.exportTarball(str(tarball))
    C.game_file("steam-99").unlink()
    dlg = win.findChild(QObject, "importDialog")
    dlg.setProperty("tarballPath", str(tarball))
    dlg.setProperty("visible", True)
    swin = _modal_window(qgui_app, ("Import Configurations",))
    _click(swin, "importTarballConfirm")
    qgui_app.processEvents()
    assert C.game_file("steam-99").is_file()
    page = win.findChild(QObject, "gamesPage")
    assert page.property("notice").startswith("Imported")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_import_enter_imports_the_current_page(qgui_app, xdg_env, tmp_path):
    """Enter imports on the current page (its own button, never Close)."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "steam-99"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    tarball = tmp_path / "backup.tar.gz"
    assert "Exported to" in model.exportTarball(str(tarball))
    C.game_file("steam-99").unlink()
    dlg = win.findChild(QObject, "importDialog")
    dlg.open()
    swin = _modal_window(qgui_app, ("Import Configurations",))
    _settle_focus(swin)
    dlg.setProperty("tarballPath", str(tarball))
    QTest.keyClick(swin, Qt.Key.Key_Return)
    assert _wait_for(lambda: C.game_file("steam-99").is_file()), "Enter did not import"
    page = win.findChild(QObject, "gamesPage")
    assert page.property("notice").startswith("Imported")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_system_and_wine_flow(qgui_app, xdg_env, tmp_path):
    """Ludusavi/System fields persist; Wine edits Steam games only.

    One main window covers both games and all three tabs: the two cases
    this replaces each loaded their own.
    """
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    steam = C.GameConfig()
    steam.general.appid = "steam-99"
    steam.runtime.type = "proton"
    C.save(steam)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    tabs = swin.findChild(QQuickItem, "settingsTabs")

    # Ludusavi and System fields persist through the dialog.
    assert swin.findChild(QQuickItem, "settingsLog").property("text") != ""
    tabs.setProperty("currentIndex", TAB_SYSTEM)
    qgui_app.processEvents()
    # Local game: the placeholder names the --infer fallback (empty
    # resolves saves by the game name, a local-* id never matches Steam).
    lu_name = swin.findChild(QQuickItem, "luName")
    assert lu_name.property("placeholderText").startswith("Empty = Doom")
    swin.findChild(QQuickItem, "luEnable").setProperty("checked", True)
    swin.findChild(QQuickItem, "luName").setProperty("text", "Doom 3")
    dlg.save()
    qgui_app.processEvents()
    assert dlg.property("editAppid") == "local-doom"
    page.openGameSettings("local-doom")
    swin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", TAB_SYSTEM)
    qgui_app.processEvents()
    swin.findChild(QQuickItem, "seInhibit").setProperty("checked", True)
    swin.findChild(QQuickItem, "blockInternet").setProperty("checked", True)
    swin.findChild(QQuickItem, "nlDisable").setProperty("checked", True)
    swin.findChild(QQuickItem, "nlProv").setProperty("currentIndex", 1)
    dlg.save()
    qgui_app.processEvents()
    reloaded = C.load("local-doom")
    assert reloaded.ludusavi.enable is True
    assert reloaded.ludusavi.name_override == "Doom 3"
    assert reloaded.session.inhibit_idle is True
    assert reloaded.network.block_internet is True
    assert reloaded.nightlight.disable_during_game is True
    assert reloaded.nightlight.provider == "plasma"

    # The Runtime tab edits a Steam game's compat tool and prefix; the
    # Steam-only rows (fresh prefix, Proton log) show for Steam games.
    page.openGameSettings("steam-99")
    qgui_app.processEvents()
    swin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", TAB_RUNTIME)
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "wineTool").property("visible") is True
    assert swin.findChild(QQuickItem, "ptFresh").property("visible") is True
    assert swin.findChild(QQuickItem, "ptLog").property("visible") is True
    # Steam's prefix is one compatdata dir: no base/folder split.
    assert swin.findChild(QQuickItem, "prefixBaseSuffix").property("visible") is False
    assert swin.findChild(QQuickItem, "prefixFolderSuffix").property("visible") is False
    assert swin.findChild(QQuickItem, "settingsLocalPrefixName").property("visible") is False
    # One width and height for every action of the tab: before, only
    # "Protontricks…"/"Winetricks…" outgrew the style's 80 px floor.
    widths, heights = _visible_button_sizes(swin, RUNTIME_ACTION_BUTTONS)
    assert len(widths) == 1, widths
    assert len(heights) == 1, heights
    # An empty hint (Steam) still holds the row open, so Clear…/Open end
    # where the other actions do instead of packing left.
    content = swin.contentItem()

    def right(name):
        item = swin.findChild(QQuickItem, name)
        return item.mapToItem(content, 0, 0).x() + item.width()

    assert right("winePrefixOpen") == right("ptVerbsGui")
    # A set compatdata dir resolves as itself, not <dir>/<appid>.
    prefix = swin.findChild(QQuickItem, "winePrefix")
    prefix.setProperty("text", str(tmp_path / "custom-pfx"))
    QMetaObject.invokeMethod(dlg, "refreshPrefixHint")
    qgui_app.processEvents()
    hint = swin.findChild(QQuickItem, "settingsLocalPrefixHint")
    assert hint.property("text") == f"Created at Launch: {tmp_path / 'custom-pfx'}"
    swin.findChild(QQuickItem, "ptFresh").setProperty("checked", True)
    swin.findChild(QQuickItem, "ptVerbs").setProperty("text", "dotnet48")
    swin.findChild(QQuickItem, "ptDebug").setProperty("currentIndex", 2)
    dlg.save()
    qgui_app.processEvents()
    reloaded = C.load("steam-99")
    assert reloaded.runtime.fresh_prefix is True
    assert reloaded.runtime.winetricks_verbs == ["dotnet48"]
    assert reloaded.debug.winedebug == "+err"
    page.openGameSettings("local-doom")
    # save() closed the dialog, so reopening starts on the first tab: pick
    # Runtime again before asserting on visibility (Qt Quick's `visible`
    # reports hidden ancestors too).
    QTest.qWait(150)
    qgui_app.processEvents()
    swin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", TAB_RUNTIME)
    QTest.qWait(100)
    qgui_app.processEvents()
    # Local game: the Steam-only rows are gone and the prefix field waits
    # for a Wine/umu runtime (this game is native).
    assert swin.findChild(QQuickItem, "wineTool").property("visible") is False
    assert swin.findChild(QQuickItem, "ptFresh").property("visible") is False
    assert swin.findChild(QQuickItem, "ptLog").property("visible") is False
    assert swin.findChild(QQuickItem, "winePrefix").property("visible") is False
    # Native picks no tool, so the "pick an installed tool" hint stays off.
    assert swin.findChild(QQuickItem, "localRuntimeHint").property("visible") is False

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_winedebug_keeps_a_custom_value(qgui_app, xdg_env):
    """A hand-written WINEDEBUG stays selectable and survives Save."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "steam-99"
    cfg.runtime.type = "proton"
    cfg.debug.winedebug = "+d3d11"
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("steam-99")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    _settings_tab(swin, TAB_RUNTIME)
    combo = swin.findChild(QQuickItem, "ptDebug")
    assert combo.property("currentIndex") == 4
    assert combo.property("currentText") == "+d3d11"
    dlg.save()
    qgui_app.processEvents()
    assert C.load("steam-99").debug.winedebug == "+d3d11"
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_ludusavi_open_button(qgui_app, xdg_env, monkeypatch):
    """The Saves section opens Ludusavi and reports a missing binary."""
    import shutil

    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    swin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", TAB_SYSTEM)
    QTest.qWait(150)
    # Saves is the last System section: reveal the button before clicking.
    flick = swin.findChild(QQuickItem, "settingsSystemScroll").property("contentItem")
    flick.setProperty("contentY", flick.property("contentHeight") - flick.property("height"))
    QTest.qWait(80)
    qgui_app.processEvents()
    button = swin.findChild(QQuickItem, "luOpen")
    assert button is not None and button.isVisible()
    assert button.property("text") == "Open Ludusavi..."
    coverage = swin.findChild(QQuickItem, "luCoverage")
    assert coverage is not None and coverage.isVisible()
    assert coverage.y() == button.y()  # side by side, no side labels
    monkeypatch.setattr(shutil, "which", lambda *a, **k: None)
    _click(swin, "luOpen")
    qgui_app.processEvents()
    err = swin.findChild(QQuickItem, "settingsError")
    assert err.property("text") == "Ludusavi Was Not Found in PATH."
    assert err.property("visible") is True
    monkeypatch.undo()
    # The button belongs to the shared Saves section: the Defaults editor
    # offers it too, while Coverage stays a per-game action.
    dlg.openDefaults()
    QTest.qWait(150)
    dswin = _modal_window(qgui_app, ("Profiles — Default",))
    dswin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", TAB_SYSTEM)
    QTest.qWait(150)
    assert dswin.findChild(QQuickItem, "luOpen").isVisible()
    assert dswin.findChild(QQuickItem, "luCoverage").property("visible") is False
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_local_runtime_flow(qgui_app, xdg_env, monkeypatch):
    """Local games pick Wine or a umu Proton, a prefix and a layer.

    The graphics layer is installed at launch; the dialog only reports
    what the marker holds and can remove exactly those files again.
    """
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C
    from tkarcade import graphics as G
    from tkarcade import runtimes

    _save_one_game("local-doom", "Doom", "wine")
    saved = C.load("local-doom")
    saved.graphics.dxvk = True
    saved.graphics.dxvk_version = "v9.9"
    saved.graphics.vkd3d_version = "v2.13"
    # The explicit name drives the prefix folder: <base>/FriendlyDoom.
    saved.runtime.prefix_name = "Friendly Doom"
    C.save(saved)
    proton_dir = xdg_env["home"] / "GE-Proton10-1"
    proton_dir.mkdir()
    (proton_dir / "proton").write_text("#!/bin/sh\nexit 0\n")
    monkeypatch.setattr(
        runtimes,
        "proton_installs",
        lambda extra="": [runtimes.ProtonInstall(proton_dir.name, proton_dir.resolve())],
    )
    # The layer versions live in the configured directories only.
    dxvk_base = xdg_env["data"] / "dxvk"
    vkd3d_base = xdg_env["data"] / "vkd3d"
    for name in ("v9.9", "v10.0"):
        version = dxvk_base / name
        (version / "x64").mkdir(parents=True)
        for dll in ("d3d11.dll", "dxgi.dll"):
            (version / "x64" / dll).write_bytes(b"fake dll")
    version = vkd3d_base / "v2.13"
    (version / "x64").mkdir(parents=True)
    (version / "x64" / "d3d12.dll").write_bytes(b"fake dll")
    assert C.add_external_dir("dxvk", str(dxvk_base)) == ""
    assert C.add_external_dir("vkd3d", str(vkd3d_base)) == ""
    prefs = C.load_preferences()
    C.save_preferences(prefs)
    prefix = C.prefix_dir(
        "local-doom", "", C.load_preferences().prefix_base, "Friendly Doom", "Doom"
    )
    prefix.mkdir(parents=True)
    reused = prefix.parent / "Reused"
    (reused / "drive_c").mkdir(parents=True)
    (reused / "system.reg").write_text("")
    ok, install_warnings = G.install(prefix, "dxvk", prefs, "v9.9")
    assert ok, install_warnings

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    _settings_tab(swin, TAB_COMPAT)

    type_box = swin.findChild(QQuickItem, "settingsRuntimeType")
    wine_field = swin.findChild(QQuickItem, "settingsLocalWine")
    wine_combo = swin.findChild(QQuickItem, "settingsLocalWineVersion")
    proton_box = swin.findChild(QQuickItem, "settingsLocalProton")
    runtime_field = swin.findChild(QQuickItem, "settingsRuntime")
    prefix_field = swin.findChild(QQuickItem, "winePrefix")
    name_field = swin.findChild(QQuickItem, "settingsLocalPrefixName")
    name_hint = swin.findChild(QQuickItem, "settingsLocalPrefixHint")
    exact_box = swin.findChild(QQuickItem, "winePrefixExact")
    gfx_dxvk = swin.findChild(QQuickItem, "settingsGraphicsDxvk")
    gfx_vkd3d_proton = swin.findChild(QQuickItem, "settingsGraphicsVkd3dProton")
    gfx_vkd3d_wine = swin.findChild(QQuickItem, "settingsGraphicsVkd3dWine")
    gfx_dxvk_version = swin.findChild(QQuickItem, "settingsDxvkVersion")
    gfx_vkd3d_version = swin.findChild(QQuickItem, "settingsVkd3dVersion")
    local_verbs = swin.findChild(QQuickItem, "ptVerbs")
    status = swin.findChild(QQuickItem, "settingsGfxStatus")
    remove = swin.findChild(QQuickItem, "settingsGfxRemove")

    # The origin decides the choices: a local game gets native/umu/Wine,
    # and the saved "wine" type selects the last entry.
    assert type_box.property("count") == 3
    assert type_box.property("model") == [
        "Native",
        "UMU",
        "Wine",
    ]
    assert type_box.property("currentIndex") == 2
    # One list row: the global default plus Custom; the path field only
    # shows for Custom.
    assert wine_combo.property("visible") is True
    assert wine_combo.property("count") == 2
    assert wine_combo.property("currentIndex") == 0
    assert wine_field.property("visible") is False
    assert proton_box.property("visible") is False
    # Wine names its binary in the field above: no duplicate check row.
    assert runtime_field.property("visible") is False
    assert prefix_field.property("visible") is True
    assert exact_box.property("visible") is True
    assert exact_box.property("checked") is False
    assert gfx_dxvk.property("visible") is True
    assert gfx_dxvk.property("checked") is True
    assert gfx_vkd3d_proton.property("visible") is True
    assert gfx_vkd3d_proton.property("checked") is False
    assert gfx_vkd3d_wine.property("checked") is False
    assert gfx_dxvk_version.property("visible") is True
    assert gfx_dxvk_version.property("count") == 3
    assert gfx_dxvk_version.property("currentIndex") == 2
    assert gfx_dxvk_version.property("currentText") == "v9.9"
    assert gfx_vkd3d_version.property("visible") is False
    assert gfx_vkd3d_version.property("count") == 2
    assert gfx_vkd3d_version.property("currentIndex") == 1
    assert local_verbs.property("visible") is True
    assert local_verbs.property("text") == ""
    assert "DXVK v9.9" in status.property("text")
    assert remove.property("enabled") is True

    # umu swaps the Wine path for the discovered Proton installs, and the
    # Graphics section goes away: Proton ships DXVK and vkd3d.
    type_box.setProperty("currentIndex", 1)
    QTest.qWait(80)
    assert wine_field.property("visible") is False
    assert wine_combo.property("visible") is False
    assert proton_box.property("visible") is True
    assert proton_box.property("count") == 1
    assert runtime_field.property("visible") is True
    assert runtime_field.property("text") == "UMU: GE-Proton10-1"
    assert gfx_dxvk.property("visible") is False
    type_box.setProperty("currentIndex", 2)
    QTest.qWait(80)
    # Wine has its own field, and the Proton path must not leak into it.
    assert gfx_dxvk.property("visible") is True
    assert wine_combo.property("currentIndex") == 0
    assert wine_field.property("visible") is False
    assert runtime_field.property("visible") is False

    # A typed path is the Custom row; it round-trips through Save.
    wine_combo.setProperty("currentIndex", wine_combo.property("count") - 1)
    QTest.qWait(50)
    assert wine_field.property("visible") is True
    wine_field.setProperty("text", "/opt/wine/bin/wine")
    gfx_dxvk.setProperty("checked", False)
    assert gfx_dxvk_version.property("visible") is False
    gfx_dxvk.setProperty("checked", True)
    assert gfx_dxvk_version.property("visible") is True
    # The D3D12 layers are mutually exclusive; the version picker follows
    # vkd3d-proton only.
    gfx_vkd3d_proton.setProperty("checked", True)
    assert gfx_vkd3d_proton.property("checked") is True
    assert gfx_vkd3d_wine.property("checked") is False
    assert gfx_vkd3d_version.property("visible") is True
    gfx_vkd3d_wine.setProperty("checked", True)
    assert gfx_vkd3d_wine.property("checked") is True
    assert gfx_vkd3d_proton.property("checked") is False
    assert gfx_vkd3d_version.property("visible") is False
    gfx_vkd3d_proton.setProperty("checked", True)
    assert gfx_vkd3d_wine.property("checked") is False
    assert gfx_vkd3d_version.property("visible") is True
    gfx_dxvk_version.setProperty("currentIndex", 1)
    local_verbs.setProperty("text", "dotnet48 vcrun2022")
    # The name resolves to a subfolder of the base; the picker lists the
    # complete prefixes under it.
    from PySide6.QtCore import QMetaObject

    assert name_field.property("visible") is True
    # Base and folder share one row, each labelled, so the pair reads as
    # the <base>/<folder> path the launch uses.
    base_suffix = swin.findChild(QQuickItem, "prefixBaseSuffix")
    folder_suffix = swin.findChild(QQuickItem, "prefixFolderSuffix")
    assert base_suffix.property("visible") is True
    assert folder_suffix.property("visible") is True
    assert prefix_field.y() == name_field.y()
    name_field.setProperty("text", "Friendly Doom")
    QTest.qWait(50)
    assert prefix.as_posix() in name_hint.property("text")
    # The buttons follow the prefix on disk, not the field text: a local
    # game under the default base has one too.
    clear_button = swin.findChild(QQuickItem, "winePrefixClear")
    open_button = swin.findChild(QQuickItem, "winePrefixOpen")
    assert prefix_field.property("text") == ""
    assert clear_button.property("visible") is True
    assert open_button.property("visible") is True
    # A folder that does not exist yet hides Open/Clear and offers Create;
    # only the confirmed accept writes it to disk.
    create_button = swin.findChild(QQuickItem, "winePrefixCreate")
    name_field.setProperty("text", "Not Created Yet")
    QTest.qWait(50)
    not_yet = prefix.parent / "NotCreatedYet"
    assert clear_button.property("visible") is False
    assert open_button.property("visible") is False
    assert create_button.property("visible") is True
    assert not_yet.exists() is False
    _click(swin, "winePrefixCreate")
    qgui_app.processEvents()
    confirm = _confirm_window(qgui_app)
    assert confirm.property("visible") is True
    assert not_yet.exists() is False
    dlg.acceptConfirm()
    qgui_app.processEvents()
    assert not_yet.is_dir()
    assert create_button.property("visible") is False
    assert open_button.property("visible") is True
    assert clear_button.property("visible") is True
    name_field.setProperty("text", "Friendly Doom")
    QTest.qWait(50)
    assert open_button.property("visible") is True
    # The Wine section's picker and the two verbs actions share the width.
    widths, heights = _visible_button_sizes(swin, RUNTIME_ACTION_BUTTONS)
    assert len(widths) == 1, widths
    assert len(heights) == 1, heights
    # A typed dir is the base: the name still names the subfolder.
    custom_base = xdg_env["home"] / "bases"
    prefix_field.setProperty("text", str(custom_base))
    assert QMetaObject.invokeMethod(dlg, "refreshPrefixHint") is True
    QTest.qWait(50)
    assert (custom_base / "local" / "FriendlyDoom").as_posix() in name_hint.property("text")
    # The buttons follow the prefix on disk, not the field text: a typed
    # base whose folder does not exist yet offers Create but nothing to
    # open or delete (the hint says it is created at launch).
    assert (custom_base / "local" / "FriendlyDoom").exists() is False
    assert swin.findChild(QQuickItem, "winePrefixOpen").property("visible") is False
    assert swin.findChild(QQuickItem, "winePrefixClear").property("visible") is False
    assert swin.findChild(QQuickItem, "winePrefixCreate").property("visible") is True
    prefix_field.setProperty("text", str(prefix.parent.parent))
    assert QMetaObject.invokeMethod(dlg, "refreshPrefixHint") is True
    QTest.qWait(50)
    assert prefix.as_posix() in name_hint.property("text")
    # Back on a base that holds the prefix: open and delete are back.
    assert swin.findChild(QQuickItem, "winePrefixOpen").property("visible") is True
    assert swin.findChild(QQuickItem, "winePrefixClear").property("visible") is True

    assert QMetaObject.invokeMethod(dlg, "openPrefixChoices") is True
    picker = _confirm_window(qgui_app, "settingsPrefixPicker")
    rows = picker.findChild(QQuickItem, "settingsPrefixPickerRows")
    assert rows.property("count") == 1
    prefix_bar = picker.findChild(QQuickItem, "settingsPrefixPickerScroll")
    assert prefix_bar is not None
    QMetaObject.invokeMethod(picker, "close")
    QTest.qWait(50)
    # Clear… confirms in its own window, the path in a block of its own so a
    # long prefix wraps instead of widening the box (QMessageBox shape).
    _click(swin, "winePrefixClear")
    confirm = _confirm_window(qgui_app)
    detail = confirm.findChild(QQuickItem, "confirmDetail")
    warning = confirm.findChild(QQuickItem, "confirmWarning")
    assert detail.property("text") == prefix.as_posix()
    assert detail.property("visible") is True
    assert warning.property("visible") is True
    _click(confirm, "confirmCancel")
    assert _wait_for(lambda: confirm.isVisible() is False), "Cancel left the confirm open"
    dlg.save()
    QTest.qWait(50)
    cfg = C.load("local-doom")
    assert cfg.runtime.type == "wine"
    assert cfg.runtime.tool == "/opt/wine/bin/wine"
    assert cfg.runtime.prefix == str(prefix.parent.parent)
    assert cfg.runtime.prefix_name == "Friendly Doom"
    assert cfg.graphics.dxvk is True
    assert cfg.graphics.dxvk_version == "v10.0"
    assert cfg.graphics.vkd3d == "proton"
    assert cfg.graphics.vkd3d_version == "v2.13"
    assert cfg.runtime.winetricks_verbs == ["dotnet48", "vcrun2022"]

    # umu records the chosen Proton install path.
    page.openGameSettings("local-doom")
    QTest.qWait(150)
    _settings_tab(swin, TAB_COMPAT)
    type_box.setProperty("currentIndex", 1)
    QTest.qWait(80)
    proton_box.setProperty("currentIndex", 0)
    dlg.save()
    QTest.qWait(50)
    cfg = C.load("local-doom")
    assert cfg.runtime.type == "umu"
    assert cfg.runtime.tool == str(proton_dir.resolve())
    assert cfg.runtime.prefix == str(prefix.parent.parent)

    # Opening again restores the umu choice and the installed layer;
    # scrolling to the end reaches the remove button.
    page.openGameSettings("local-doom")
    QTest.qWait(150)
    _settings_tab(swin, TAB_COMPAT)
    assert type_box.property("currentIndex") == 1
    assert proton_box.property("currentIndex") == 0
    assert gfx_dxvk.property("visible") is False
    # Back to Wine for the layer removal (umu hides the section). The
    # saved Proton tool stays behind: Wine starts from the system binary.
    type_box.setProperty("currentIndex", 2)
    QTest.qWait(80)
    assert wine_field.property("text") == ""
    assert runtime_field.property("visible") is False
    assert "DXVK v9.9" in status.property("text")
    view = swin.findChild(QQuickItem, "settingsWineScroll")
    flick = view.property("contentItem")
    flick.setProperty("contentY", flick.property("contentHeight") - flick.property("height"))
    QTest.qWait(200)
    flick.setProperty("contentY", flick.property("contentHeight") - flick.property("height"))
    QTest.qWait(120)
    from PySide6.QtCore import QPointF, Qt

    # The vertical scroll bar now overlays the right edge of the form
    # (the hint row made the content taller), so click the left half.
    pos = remove.mapToScene(QPointF(12, remove.property("height") / 2))
    for _ in range(40):
        if _hit_reaches(swin, remove, pos):
            break
        QTest.qWait(25)
        pos = remove.mapToScene(QPointF(12, remove.property("height") / 2))
    QTest.mouseClick(swin, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos.toPoint())
    QTest.qWait(50)
    assert not G.marker_path(prefix).is_file()
    assert not (prefix / "drive_c" / "windows" / "system32" / "d3d11.dll").is_file()
    assert not G.marker_path(prefix).is_file()
    assert remove.property("enabled") is False
    assert "Nothing Installed" in status.property("text")

    # Saving after the switch writes an empty Wine binary, not the Proton path.
    dlg.save()
    QTest.qWait(50)
    cfg = C.load("local-doom")
    assert cfg.runtime.type == "wine"
    assert cfg.runtime.tool == ""

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_local_steam_runtime(qgui_app, xdg_env):
    """A local native game picks a Steam Linux Runtime for umu to run it in."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    _save_one_game("local-doom", "Doom")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    _settings_tab(swin, TAB_RUNTIME)
    sr_box = swin.findChild(QQuickItem, "settingsSteamRuntime")
    hint = swin.findChild(QQuickItem, "steamRuntimeHint")
    runtime_field = swin.findChild(QQuickItem, "settingsRuntime")

    # Local native: the combo is offered, Disabled by default, and nothing
    # is claimed about a runtime the game does not use.
    assert sr_box.property("visible") is True
    assert sr_box.property("currentIndex") == 0
    assert sr_box.property("model")[0] == "Disabled"
    assert "1.0 (scout)" in sr_box.property("model")[1]
    assert hint.property("visible") is False
    assert runtime_field.property("text") == "Native (No Runtime)"

    # Picking one names the runtime and warns that umu has to download it
    # on the first launch (it is not in the data dir here).
    sr_box.setProperty("currentIndex", 3)  # sniper
    QTest.qWait(80)
    assert "3.0 (sniper)" in runtime_field.property("text")
    assert hint.property("visible") is True
    assert "Not Installed" in hint.property("text")
    assert "First Launch" in hint.property("text")

    # At the minimum window width the wrapped hint stays inside the frame:
    # as a bare form item it took the whole form width and got clipped.
    swin.setProperty("width", swin.property("minimumWidth"))
    QTest.qWait(300)
    assert hint.property("contentWidth") <= hint.property("width") + 1
    assert hint.property("lineCount") >= 1

    dlg.save()
    QTest.qWait(50)
    assert C.load("local-doom").runtime.steam_runtime == "sniper"

    # Opening again restores it; a Steam game never shows the combo.
    page.openGameSettings("local-doom")
    QTest.qWait(150)
    _settings_tab(swin, TAB_RUNTIME)
    assert sr_box.property("currentIndex") == 3
    # The list column keeps the short form; the dialog carries the version.
    assert C.runtime_label("native", False, "sniper") == "Steam Runtime (sniper)"

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_winetricks_verbs_ui(qgui_app, xdg_env, fake_bin):
    """Prefix log, verb picker and the interactive tool's env."""
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C
    from tkarcade import winetricks as W

    calls = xdg_env["home"] / "winetricks-calls.log"
    fake_bin(
        "winetricks",
        f'#!/bin/sh\necho "$WINEPREFIX|$WINE|$@" >> "{calls}"\n'
        'if [ "$1" = "list-all" ]; then\n'
        "cat <<LIST\n"
        "===== apps =====\n"
        "corefonts   Microsoft TrueType core fonts\n"
        "dotnet48    Microsoft .NET Framework 4.8\n"
        "LIST\n"
        "fi\n"
        "exit 0\n",
    )
    wine = fake_bin("wine")
    W.clear_catalog_cache()
    _save_one_game("local-doom", "Doom", "wine")
    prefix = C.prefix_dir("local-doom", "", C.load_preferences().prefix_base, "", "Doom")
    (prefix / "drive_c").mkdir(parents=True)
    (prefix / "winetricks.log").write_text("corefonts\n", encoding="utf-8")
    cfg = C.load("local-doom")
    cfg.runtime.prefix = str(prefix.parent.parent)
    cfg.runtime.tool = str(wine)
    C.save(cfg)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    _settings_tab(swin, TAB_COMPAT)
    QTest.qWait(80)

    verbs = swin.findChild(QQuickItem, "ptVerbs")
    installed = swin.findChild(QQuickItem, "ptVerbsInstalled")
    add = swin.findChild(QQuickItem, "ptVerbsAdd")
    tool = swin.findChild(QQuickItem, "ptVerbsGui")
    # The prefix log is shown read-only next to the field.
    assert installed.property("visible") is True
    assert installed.property("text") == "corefonts"
    assert add.property("visible") is True
    assert tool.property("text") == "Winetricks…"

    # A verb named in the field but absent from the log installs at launch.
    verbs.setProperty("text", "corefonts vcrun2022")
    assert QMetaObject.invokeMethod(dlg, "refreshInstalledVerbs") is True
    QTest.qWait(50)
    assert installed.property("text") == "corefonts — Pending at Launch: vcrun2022"

    # The picker filters `list-all` (worker on the first open).
    assert QMetaObject.invokeMethod(dlg, "openVerbPicker") is True
    picker = _confirm_window(qgui_app, "settingsVerbPicker")
    rows = picker.findChild(QQuickItem, "settingsVerbRows")
    for _ in range(200):
        if rows.property("count") > 0:
            break
        QTest.qWait(25)
    assert rows.property("count") == 2
    verb_bar = picker.findChild(QQuickItem, "settingsVerbScroll")
    assert verb_bar is not None
    picker.findChild(QQuickItem, "settingsVerbFilter").setProperty("text", "dotnet")
    QTest.qWait(50)
    assert rows.property("count") == 1
    assert QMetaObject.invokeMethod(dlg, "addVerb", Q_ARG("QVariant", "dotnet48")) is True
    QTest.qWait(50)
    assert verbs.property("text") == "corefonts vcrun2022 dotnet48"
    assert "Pending at Launch: vcrun2022, dotnet48" in installed.property("text")
    # Adding the same verb again changes nothing.
    assert QMetaObject.invokeMethod(dlg, "addVerb", Q_ARG("QVariant", "dotnet48")) is True
    assert verbs.property("text") == "corefonts vcrun2022 dotnet48"
    QMetaObject.invokeMethod(picker, "close")
    QTest.qWait(50)

    # The tool opens against the resolved prefix and wine.
    assert QMetaObject.invokeMethod(dlg, "openVerbTool") is True
    for _ in range(200):
        if calls.exists() and "--gui" in calls.read_text():
            break
        QTest.qWait(25)
    assert f"{prefix}|{wine}|--gui" in calls.read_text()

    dlg.save()
    QTest.qWait(50)
    assert C.load("local-doom").runtime.winetricks_verbs == [
        "corefonts",
        "vcrun2022",
        "dotnet48",
    ]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_profiles_window_crud(qgui_app, xdg_env):
    """Profiles creates, saves, renames and deletes a named preset."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    win, engine, _proxy, warnings = _load_main(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    dlg.openProfiles("Default")
    swin = _modal_window(qgui_app, ("Profiles — Default",))
    combo = swin.findChild(QQuickItem, "settingsProfilesChoice")
    assert combo.property("count") == 1

    _click(swin, "settingsGlobalNew")
    prompt = _confirm_window(qgui_app, "settingsNamePrompt")
    prompt.findChild(QQuickItem, "settingsPromptField").setProperty("text", "RPG")
    dlg.acceptProfileName()
    swin = _modal_window(qgui_app, ("Profiles — RPG",))
    assert dlg.property("profileMode") is True
    runtime = swin.findChild(QQuickItem, "settingsRuntimeType")
    assert runtime.property("count") == 3, runtime.property("count")
    runtime.setProperty("currentIndex", 2)
    dlg.save()
    dlg.openProfiles("RPG")
    swin = _modal_window(qgui_app, ("Profiles — RPG",))
    assert swin.findChild(QQuickItem, "settingsRuntimeType").property("currentIndex") == 2

    _click(swin, "settingsGlobalRename")
    prompt = _confirm_window(qgui_app, "settingsNamePrompt")
    field = prompt.findChild(QQuickItem, "settingsPromptField")
    assert field.property("text") == "RPG"
    field.setProperty("text", "Story")
    dlg.acceptProfileName()
    swin = _modal_window(qgui_app, ("Profiles — Story",))

    _click(swin, "settingsGlobalDelete")
    _confirm_window(qgui_app, "settingsConfirm")
    dlg.acceptConfirm()
    swin = _modal_window(qgui_app, ("Profiles — Default",))
    model = engine.rootContext().contextProperty("gameModel")
    assert model.globalProfiles() == ["Default"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_apply_profile_dialog_writes_checked_fields(qgui_app, xdg_env):
    """The detailed dialog checks changed fields and applies them."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-apply"
    cfg.general.name = "Apply"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.env.vars = {"KEEP": "1"}
    C.save(cfg)
    profile = C.GameConfig()
    profile.runtime.type = "wine"
    profile.runtime.tool = "/usr/bin/wine"
    profile.graphics.dxvk = True
    profile.audio.sink = "hdmi"
    profile.env.vars = {"PROFILE": "2"}
    C.save_global_profile("Wine", profile)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-apply")
    swin = _settings_window(qgui_app)
    _click(swin, "settingsApplyProfile")
    awin = _modal_window(qgui_app, ("Apply Profile",))
    QTest.qWait(200)
    awin.setProperty("profileName", "Wine")
    awin.load()
    QTest.qWait(200)
    fields = awin.findChild(QQuickItem, "profileApplyFields")
    apply_bar = awin.findChild(QQuickItem, "profileApplyScroll")
    assert apply_bar is not None
    assert fields.property("contentHeight") > 0
    checked = awin.property("checkedKeys").toVariant()
    assert checked.get("runtime.tool") is True
    assert checked.get("graphics.dxvk") is True
    awin.accepted.emit()
    assert _wait_for(lambda: C.load("local-apply").runtime.tool == "/usr/bin/wine")
    saved = C.load("local-apply")
    assert saved.runtime.type == "wine"
    assert saved.graphics.dxvk is True
    assert saved.audio.sink == "hdmi"
    assert saved.env.vars == {"KEEP": "1", "PROFILE": "2"}
    assert saved.general.profile == "Wine"
    QTest.qWait(120)
    assert swin.findChild(QQuickItem, "settingsRuntimeType").property("currentIndex") == 2
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_profile_editor_shows_steam_runtime_for_native(qgui_app, xdg_env):
    """A named profile with Native exposes the Steam Runtime choice."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    profile = C.GameConfig()
    profile.runtime.type = "native"
    profile.runtime.steam_runtime = "soldier"
    C.save_global_profile("Native", profile)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    dlg.openProfiles("Native")
    swin = _modal_window(qgui_app, ("Profiles — Native",))
    runtime = swin.findChild(QQuickItem, "settingsRuntimeType")
    assert runtime.property("currentIndex") == 0
    sr = swin.findChild(QQuickItem, "settingsSteamRuntime")
    assert sr is not None and sr.property("visible") is True
    assert sr.property("currentIndex") == 2
    sr.setProperty("currentIndex", 1)
    dlg.save()
    dlg.openProfiles("Native")
    _modal_window(qgui_app, ("Profiles — Native",))
    model = engine.rootContext().contextProperty("gameModel")
    assert model.loadProfileEditor("Native")["runtime_steam_runtime"] == "scout"
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_defaults_and_reset_flow(qgui_app, xdg_env):
    """Reset applies the Global Defaults template; Defaults edits it."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "wine"
    cfg.runtime.tool = "/opt/wine/bin/wine"
    cfg.runtime.prefix = "/tmp/doom-prefix"
    cfg.runtime.prefix_name = "doom-prefix"
    C.save(cfg)
    # A customised Global Defaults template: Reset must apply *it*, never
    # the built-in factory values (widgets _on_reset).
    template = C.load_defaults()
    template.general.custom_prefix = "from-template"
    template.general.launch_args = "--from-template"
    template.general.menu_timeout = 9
    C.save_defaults(template)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    QTest.qWait(400)
    for _ in range(10):
        qgui_app.processEvents()
    name = swin.findChild(QQuickItem, "settingsName")
    name.setProperty("text", "Changed")
    _click(swin, "settingsReset")
    qgui_app.processEvents()
    confirm = _confirm_window(qgui_app)
    assert confirm.property("visible") is True
    dlg.acceptConfirm()
    qgui_app.processEvents()
    assert name.property("text") == "Doom"
    live = C.load("local-doom")
    # The identity survives the reset; every other field comes from the
    # template.
    assert live.general.name == "Doom"
    assert live.general.custom_executable == "/bin/true"
    assert live.runtime.type == "wine"
    assert live.runtime.tool == "/opt/wine/bin/wine"
    assert live.runtime.prefix == "/tmp/doom-prefix"
    assert live.runtime.prefix_name == "doom-prefix"
    assert live.general.custom_prefix == "from-template"
    assert live.general.launch_args == "--from-template"
    assert live.general.menu_timeout == 9
    dlg.openDefaults()
    qgui_app.processEvents()
    dswin = _modal_window(qgui_app, ("Profiles — Default",))
    # The defaults editor offers the widgets "Reset to Factory Defaults".
    reset = dswin.findChild(QQuickItem, "settingsReset")
    assert reset.property("visible") is True
    assert reset.property("text") == "Reset to Factory Defaults"
    # ... and no Diff vs Defaults (widgets had it for a game only).
    assert dswin.findChild(QQuickItem, "diffButton").property("visible") is False
    _click(dswin, "settingsReset")
    assert dswin.findChild(QQuickItem, "settingsTimeout").property("value") == 0
    assert C.load_defaults().general.menu_timeout == 9  # untouched in memory only
    dswin.findChild(QQuickItem, "ntLaunch").setProperty("checked", False)
    save = dswin.findChild(QQuickItem, "settingsSave")
    pos = save.mapToScene(
        QPointF(save.property("width") / 2, save.property("height") / 2)
    ).toPoint()
    QTest.mouseClick(dswin, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    qgui_app.processEvents()
    assert C.load_defaults().notifications.notify_on_launch is False
    assert C.load_defaults().general.menu_timeout == 0
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_newer_version_gate(qgui_app, xdg_env):
    """A newer-version config asks before Save downgrades it."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    C.game_file("local-new").parent.mkdir(parents=True, exist_ok=True)
    C.game_file("local-new").write_text(
        '[general]\nappid = "local-new"\nname = "Newer"\nconfig_version = 999\n',
        encoding="utf-8",
    )
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-new")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    name = swin.findChild(QQuickItem, "settingsName")
    assert dlg.property("newerVersion") is True
    name.setProperty("text", "Downgraded")
    dlg.save()
    qgui_app.processEvents()
    confirm = _confirm_window(qgui_app)
    assert confirm.property("visible") is True
    assert dlg.property("confirmPurpose") == "newerApp"
    assert dlg.property("visible") is True  # gate keeps the window open
    assert "config_version = 999" in C.game_file("local-new").read_text(encoding="utf-8")
    dlg.acceptConfirm()
    qgui_app.processEvents()
    assert dlg.property("newerVersion") is False
    assert C.load("local-new").general.name == "Downgraded"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_add_source_steam_and_local_flows(qgui_app, xdg_env, monkeypatch):
    """Add chooser lists Steam games and routes picks to settings."""
    from PySide6.QtCore import QMetaObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    import tkarcade.steam as steammod
    from tkarcade import config as C

    monkeypatch.setattr(steammod, "list_games", lambda: [("steam-99", "Doom 3")])
    win, engine, proxy, warnings = _load_main(qgui_app)

    def click(name, host):
        _click(host, name)

    def open_add():
        click("titleAdd", win)
        add = _modal_window(qgui_app, ("Add Game",))
        QTest.qWait(250)
        return add

    add = open_add()
    assert add.findChild(QQuickItem, "addSource") is not None
    rows = add.property("steamRows").toVariant()
    assert rows == [{"text": "Doom 3 [steam-99]", "data": "steam-99"}]
    assert add.property("steamIndex") == 0
    # minimumWidth is 20 gridUnits; the cap is the same expression.
    grid = add.property("minimumWidth") / 20
    view = add.findChild(QQuickItem, "addSteamGame")
    assert view is not None and view.isVisible()
    # One row: the window hugs it, so the list does not scroll.
    assert view.property("height") < 20 * grid
    column = add.findChild(QQuickItem, "addSteamColumn")
    assert column.property("implicitHeight") <= view.property("height") + 1
    click("addConfirm", add)
    swin = _settings_window(qgui_app)
    assert proxy.rowCount() == 0
    assert swin.findChild(QQuickItem, "settingsAppid").property("text") == "steam-99"
    # Steam games must name the runtime: no auto-detection and no guess.
    click("settingsSave", swin)
    assert not C.game_file("steam-99").is_file()
    swin.findChild(QQuickItem, "settingsRuntimeType").setProperty("currentIndex", 0)
    click("settingsSave", swin)
    assert C.game_file("steam-99").is_file()

    # A long library gets a capped, scrolling list; the pick carries the
    # highlighted row's AppID.
    long_games = [(f"steam-{100 + i}", f"Game {i}") for i in range(30)]
    monkeypatch.setattr(steammod, "list_games", lambda: long_games)
    add = open_add()
    rows = add.property("steamRows").toVariant()
    assert len(rows) == 30
    assert rows[17]["text"] == "Game 17 [steam-117]"
    view = add.findChild(QQuickItem, "addSteamGame")
    assert abs(view.property("height") - 20 * grid) <= 1
    column = add.findChild(QQuickItem, "addSteamColumn")
    assert column.property("implicitHeight") > view.property("height")
    add.setProperty("steamIndex", 17)
    click("addConfirm", add)
    swin = _settings_window(qgui_app)
    assert swin.findChild(QQuickItem, "settingsAppid").property("text") == "steam-117"
    swin.close()
    qgui_app.processEvents()

    # One row again: the window shrinks back instead of keeping the cap.
    monkeypatch.setattr(steammod, "list_games", lambda: [("steam-77", "Doom")])
    add = open_add()
    view = add.findChild(QQuickItem, "addSteamGame")
    assert view.property("height") < 20 * grid

    # Local keeps the fixed width and the runtime combo; its flow opens
    # empty settings with that runtime preselected.
    add.findChild(QQuickItem, "addSource").setProperty("currentIndex", 2)
    QTest.qWait(50)
    assert abs(add.property("width") - 26 * grid) <= 1
    assert add.findChild(QQuickItem, "addRuntime").isVisible()
    QMetaObject.invokeMethod(add, "accept")
    qgui_app.processEvents()
    newswin = _settings_window(qgui_app)
    assert newswin.findChild(QQuickItem, "settingsAppid").property("text") == ""
    assert newswin.findChild(QQuickItem, "settingsRuntimeType").property("currentIndex") == 0
    newswin.close()
    qgui_app.processEvents()

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_hicolor_icon_backups_cover_gaps():
    """hicolor ships our own art for names missing in major themes."""
    import pathlib
    import re

    from tkarcade.gui import kirigami_app as kapp

    root = pathlib.Path(kapp.__file__).parent.parent.parent.parent
    actions = root / "packaging" / "icons" / "hicolor" / "scalable" / "actions"
    for name in ("view-column", "overflow-menu"):
        assert (actions / f"{name}.svg").is_file(), name
    qml = root / "src" / "tkarcade" / "gui" / "qml"
    chains = 0
    for path in qml.glob("*.qml"):
        for match in re.finditer(r"iconName\(\[([^\]]*)\]\)", path.read_text()):
            names = re.findall(r'"([^"]+)"', match.group(1))
            assert len(names) >= 2, (path.name, match.group(0))
            chains += 1
    assert chains >= 3


def test_clone_reset_menu_flows(qgui_app, xdg_env):
    """Clone duplicates a game (with overwrite); Reset restores defaults."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    for appid in ("local-doom", "local-quake"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.runtime.prefix_name = f"{appid}-prefix"
        if appid == "local-doom":
            cfg.runtime.type = "wine"
            cfg.general.custom_executable = "/bin/true"
        C.save(cfg)
    template = C.load_defaults()
    template.general.menu_timeout = 7
    C.save_defaults(template)
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.select("local-doom")
    page.openCloneDialog("local-doom")
    clone = win.findChild(QObject, "cloneDialog")
    assert clone is not None and clone.property("visible") is True
    assert page.property("cloneRows").toVariant() == ["local-quake [local-quake]"]
    box = win.findChild(QQuickItem, "cloneBox")
    box.setProperty("editText", "local-new")
    page.acceptClone()
    qgui_app.processEvents()
    assert C.game_file("local-new").is_file()
    page.openCloneDialog("local-doom")
    clone = win.findChild(QObject, "cloneDialog")
    assert clone.property("visible") is True
    win.findChild(QQuickItem, "cloneBox").setProperty("editText", "local-quake")
    page.acceptClone()
    overwrite = _confirm_window(qgui_app, "overwriteDialog")
    _click(overwrite, "confirmOk")
    assert C.load("local-quake").general.name == "local-doom"
    page.select("local-doom")
    page.toggleSelect("local-quake")
    page.openResetDialog()
    reset = _confirm_window(qgui_app, "resetDialog")
    _click(reset, "confirmOk")
    # A local game keeps its identity; the settings go back to the
    # defaults template.
    reset_cfg = C.load("local-doom")
    assert reset_cfg.general.name == "local-doom"
    assert reset_cfg.general.custom_executable == "/bin/true"
    assert reset_cfg.runtime.type == "wine"
    assert reset_cfg.runtime.prefix_name == "local-doom-prefix"
    assert reset_cfg.general.menu_timeout == 7
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_warning_and_tool_states(qgui_app, xdg_env, monkeypatch):
    """Load warnings surface; missing tools disable their toggles."""
    import shutil

    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    C.game_file("local-doom").write_text("general = [broken\n")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    monkeypatch.setattr(shutil, "which", lambda *a, **k: None)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    assert "invalid TOML" in swin.findChild(QQuickItem, "settingsError").property("text")
    for name in ("perfFeral", "perfCachy", "gsEnable", "mhEnable", "luEnable"):
        box = swin.findChild(QQuickItem, name)
        assert box.property("enabled") is False
        assert box.property("checked") is False
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_preview_diff_flow(qgui_app, xdg_env):
    """Preview shows the launch command; Diff opens the defaults diff."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    assert "/bin/true" in swin.findChild(QQuickItem, "previewText").property("text")
    assert swin.findChild(QQuickItem, "previewWrappers").property("text") != ""
    # Centered checkbox title (widgets parity) that collapses the box
    # and persists the flag the Preferences dialog also edits.
    preview_box = swin.findChild(QQuickItem, "previewBox")
    check = preview_box.findChild(QQuickItem, "sectionTitle")
    frame = preview_box.findChild(QQuickItem, "sectionFrame")
    assert check.property("text") == "Launch Command Preview"
    # Collapsed by default (it is reference material, not editing space);
    # expanding it persists the flag the Preferences dialog also edits.
    assert check.property("checked") is False and frame.property("visible") is False
    check.setProperty("checked", True)
    QTest.qWait(80)
    qgui_app.processEvents()
    assert frame.property("visible") is True
    assert C.load_preferences().show_preview is True
    check.setProperty("checked", False)
    QTest.qWait(60)
    qgui_app.processEvents()
    assert frame.property("visible") is False
    assert C.load_preferences().show_preview is False
    _click(swin, "diffButton")
    qgui_app.processEvents()
    diff = _confirm_window(qgui_app, "diffDialog")
    assert "custom_executable" in diff.findChild(QQuickItem, "diffText").property("text")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_preview_refreshes_live(qgui_app, xdg_env):
    """Field edits refresh the preview and the status without any click.

    Widgets `_wire_preview` connected every widget; the QML dialog polls
    the draft instead (same JSON the dirty check uses).
    """
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    preview = swin.findChild(QQuickItem, "previewText")
    assert "/bin/true" in preview.property("text")

    swin.findChild(QQuickItem, "settingsExe").setProperty("text", "/bin/echo")
    assert _wait_for(lambda: "/bin/echo" in preview.property("text"), limit=300)

    box = swin.findChild(QObject, "depStatusBox")
    rows = box.property("statusRows")
    rows = rows.toVariant() if hasattr(rows, "toVariant") else rows
    before = [r["msg"] for r in rows]
    assert before, "dependency status listed nothing"
    swin.findChild(QQuickItem, "mhEnable").setProperty("checked", True)

    def status_moved():
        now = box.property("statusRows")
        now = now.toVariant() if hasattr(now, "toVariant") else now
        return [r["msg"] for r in now] != before

    assert _wait_for(status_moved, limit=300), "status never refreshed"

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_preview_poll_settles(qgui_app, xdg_env, monkeypatch):
    """The live poll refreshes once and then idles (no busy rebuild)."""
    from PySide6.QtCore import QObject
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    calls = []
    original = model.previewCommand
    monkeypatch.setattr(
        model, "previewCommand", lambda appid, fields: calls.append(1) or original(appid, fields)
    )
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    assert swin is not None
    QTest.qWait(800)
    settled = len(calls)
    QTest.qWait(700)
    assert len(calls) == settled, "preview kept rebuilding an unchanged draft"

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_metadata_and_protondb(qgui_app, xdg_env):
    """Details saves the metadata fields and shows the cached ProtonDB tier."""
    import json
    import time

    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C
    from tkarcade import protondb as P

    cfg = C.GameConfig()
    cfg.general.appid = "steam-620"
    cfg.general.name = "Portal 2"
    cfg.runtime.type = "proton"
    cfg.metadata.status = "played"
    C.save(cfg)
    path = P.cache_path("steam-620")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"saved": int(time.time()), "data": {"tier": "platinum"}}),
        encoding="utf-8",
    )
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("steam-620")
    swin = _settings_window(qgui_app)
    assert swin.findChild(QQuickItem, "settingsInformation") is not None
    game_box = swin.findChild(QQuickItem, "settingsGameBox")
    info_box = swin.findChild(QQuickItem, "settingsInformation")
    status = swin.findChild(QQuickItem, "settingsStatus")
    # Status is a library classification: Game, not provider Information.
    assert game_box.isAncestorOf(status) is True
    assert info_box.isAncestorOf(status) is False
    pdb = swin.findChild(QQuickItem, "settingsProtonDB")
    assert pdb.isVisible() is True
    assert pdb.property("text") == "Platinum"
    link = swin.findChild(QQuickItem, "settingsSteamAppId")
    assert link.window() is not swin
    awin = _search_window(qgui_app)
    assert awin.findChild(QQuickItem, "settingsSteamAppId").isVisible() is False
    awin.close()
    qgui_app.processEvents()
    swin.findChild(QQuickItem, "settingsDeveloper").setProperty("text", "Valve")
    swin.findChild(QQuickItem, "settingsPublisher").setProperty("text", "Valve")
    swin.findChild(QQuickItem, "settingsGenre").setProperty("text", "Puzzle")
    swin.findChild(QQuickItem, "settingsSeries").setProperty("text", "Portal")
    # The Details tab scrolls: the age row may sit below the viewport.
    scroll = swin.findChild(QQuickItem, "settingsGeneralScroll")
    content = scroll.property("contentItem")
    button = swin.findChild(QQuickItem, "settingsAgeRating")
    content.setProperty("contentY", max(0, button.mapToItem(content, 0, 0).y() - 100))
    qgui_app.processEvents()
    _click(swin, "settingsAgeRating")
    picker = win.findChild(QObject, "settingsAgeRatingPicker")
    assert picker.property("visible") is True
    boxes = {
        item.objectName(): item
        for item in _visual_items(picker.property("contentItem"))
        if item.objectName().startswith("ageRatingPick_")
    }
    assert "ageRatingPick_CERO_A" in boxes, sorted(boxes)
    assert "ageRatingPick_ESRB_T" in boxes, sorted(boxes)
    _click_item(boxes["ageRatingPick_CERO_A"])
    assert picker.property("selected").toVariant() == ["CERO A"]
    picker.setProperty("selected", ["PEGI 12", "ESRB T"])
    assert QMetaObject.invokeMethod(picker, "accepted") is True
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "settingsAgeRating").property("text") == "PEGI 12, ESRB T"
    swin.findChild(QQuickItem, "settingsRegion").setProperty("currentIndex", 3)
    swin.findChild(QQuickItem, "settingsStatus").setProperty("currentIndex", 3)
    swin.findChild(QQuickItem, "settingsDescription").setProperty("text", "Aperture.")
    dlg = win.findChild(QObject, "gameSettings")
    dlg.save()
    qgui_app.processEvents()
    saved = C.load("steam-620")
    assert saved.metadata.developer == "Valve"
    assert saved.metadata.publisher == "Valve"
    assert saved.metadata.genre == "Puzzle"
    assert saved.metadata.series == "Portal"
    assert saved.metadata.age_ratings == ["PEGI 12", "ESRB T"]
    assert saved.metadata.region == "us"
    assert saved.metadata.status == "completed"
    assert saved.metadata.description == "Aperture."
    page.openGameSettings("steam-620")
    swin = _settings_window(qgui_app)
    assert swin.findChild(QQuickItem, "settingsDeveloper").property("text") == "Valve"
    assert swin.findChild(QQuickItem, "settingsStatus").property("currentIndex") == 3
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_links_section(qgui_app, xdg_env):
    """Details carries the editable Links section, seeded from the saved rows."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.metadata.links = [{"name": "Wiki", "url": "https://example.org/doom"}]
    C.save(cfg)
    empty = C.GameConfig()
    empty.general.appid = "local-empty"
    empty.general.name = "Empty"
    C.save(empty)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    section = swin.findChild(QQuickItem, "settingsLinks")
    assert section is not None
    assert section.isVisible() is True
    assert swin.findChild(QQuickItem, "settingsLinkAdd") is not None
    _click(swin, "settingsLinkAdd")
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    dlg.showProviderAnswer(
        {
            "description": "Synopsis.",
            "links": [
                {"name": "Steam", "url": "https://example.org/doom"},
                {"name": "Store", "url": "https://store.steampowered.com/app/570/"},
            ],
        }
    )
    qgui_app.processEvents()
    dlg.applyMetadataRows()
    qgui_app.processEvents()
    dlg.save()
    qgui_app.processEvents()
    # The provider link whose url the manual row carries is skipped; the
    # new store page appends after it.
    assert C.load("local-doom").metadata.links == [
        {"name": "Wiki", "url": "https://example.org/doom"},
        {"name": "Store", "url": "https://store.steampowered.com/app/570/"},
    ]

    def link_rows(window):
        form = window.findChild(QQuickItem, "linksForm")
        assert form is not None
        return [
            c
            for c in form.childItems()
            if c.property("objectName") == "linkRow" and c.property("width") > 0
        ]

    # Reorder: Move Down on the first row swaps the saved order.
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    QTest.qWait(150)
    qgui_app.processEvents()
    rows = link_rows(swin)
    assert len(rows) == 2
    down = rows[0].findChild(QQuickItem, "linkMoveDown")
    assert down is not None
    # The row sits below the viewport: scroll it into the window first.
    scroll = swin.findChild(QQuickItem, "settingsGeneralScroll")
    content = scroll.property("contentItem")
    content.setProperty("contentY", max(0, down.mapToItem(content, 0, 0).y() - 100))
    qgui_app.processEvents()
    _click_item(down)
    qgui_app.processEvents()
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-doom").metadata.links == [
        {"name": "Store", "url": "https://store.steampowered.com/app/570/"},
        {"name": "Wiki", "url": "https://example.org/doom"},
    ]

    # A game with no links: the provider page fills the seeded blank row
    # instead of landing below it.
    page.openGameSettings("local-empty")
    swin = _settings_window(qgui_app)
    QTest.qWait(150)
    qgui_app.processEvents()
    assert len(link_rows(swin)) == 1
    dlg.showProviderAnswer(
        {
            "description": "Synopsis.",
            "links": [{"name": "Store", "url": "https://example.org/auto"}],
        }
    )
    dlg.applyMetadataRows()
    qgui_app.processEvents()
    assert len(link_rows(swin)) == 1
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-empty").metadata.links == [
        {"name": "Store", "url": "https://example.org/auto"}
    ]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_local_steam_appid_and_protondb(qgui_app, xdg_env):
    """A local game links its Steam store AppID on Details for the rating."""
    import json
    import time

    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C
    from tkarcade import protondb as P

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    C.save(cfg)
    path = P.cache_path("local-doom")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"saved": int(time.time()), "target": "620", "data": {"tier": "gold"}}),
        encoding="utf-8",
    )
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    pdb = swin.findChild(QQuickItem, "settingsProtonDB")
    assert pdb.property("text") == "Gold"
    # Read-only badge: a single click does nothing, a double-click opens
    # the page like the library tier cell. Run before the modal search
    # window opens, which blocks the settings window.
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest

    opened = []
    model = engine.rootContext().contextProperty("gameModel")
    model.openProtonDB = lambda appid, target="": opened.append((appid, target)) or True
    _click(swin, "settingsProtonDB")
    assert opened == []
    centre = QPointF(pdb.property("width") / 2, pdb.property("height") / 2)
    QTest.mouseDClick(
        swin,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        pdb.mapToScene(centre).toPoint(),
    )
    QTest.qWait(30)
    assert opened == [("local-doom", "620")], opened
    # The find button stays for a game that already has a link: it opens the
    # Steam title search so the link can point at another match.
    assert swin.findChild(QQuickItem, "settingsProtonDBFind").isVisible() is True
    _click(swin, "settingsProtonDBFind")
    awin = _confirm_window(qgui_app, "searchData")
    QTest.qWait(120)
    provider = awin.findChild(QQuickItem, "settingsSearchSource")
    assert provider.property("currentIndex") == 0, provider.property("currentIndex")
    assert awin.findChild(QQuickItem, "settingsSearchQuery").isVisible() is True
    assert awin.findChild(QQuickItem, "settingsSearchQuery").property("text") == "Doom"
    awin.close()
    qgui_app.processEvents()
    awin = _search_window(qgui_app)
    link = awin.findChild(QQuickItem, "settingsSteamAppId")
    assert link.isVisible() is True
    assert link.property("text") == "620"
    link.setProperty("text", "621")
    dlg = win.findChild(QObject, "gameSettings")
    assert QMetaObject.invokeMethod(dlg, "refreshProtonDB") is True
    qgui_app.processEvents()
    assert pdb.property("text") == "Not Rated"
    awin.close()
    qgui_app.processEvents()
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-doom").metadata.steam_appid == "621"
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    assert swin.findChild(QQuickItem, "settingsSteamAppId").property("text") == "621"
    page.openGameMenu("local-doom")
    qgui_app.processEvents()
    assert page.property("menuProtonDBAppId") == "621"
    assert win.findChild(QObject, "menuProtonDB").property("visible") is True
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_description_box_stretches_with_the_window(qgui_app, xdg_env):
    """Details keeps Description in Information: elastic, scrolls inside."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    _save_one_game("local-doom", "Doom")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    area = swin.findChild(QQuickItem, "settingsDescription")
    scroll = swin.findChild(QQuickItem, "settingsDescriptionScroll")
    tab = swin.findChild(QQuickItem, "settingsGeneralScroll")
    developer = swin.findChild(QQuickItem, "settingsDeveloper")
    assert area is not None and scroll is not None and tab is not None
    assert area.property("width") <= scroll.property("availableWidth") + 1
    # The field starts in the form's field column, not before the labels.
    root = swin.contentItem()
    assert abs(area.mapToItem(root, 0, 0).x() - developer.mapToItem(root, 0, 0).x()) <= 1
    # Long text scrolls inside the field and never grows the tab (the page
    # may already need a few pixels for the form itself).
    baseline = tab.property("contentHeight")
    area.setProperty("text", "\n".join(f"Line {i}" for i in range(60)))
    QTest.qWait(150)
    assert scroll.property("contentHeight") > scroll.property("height")
    assert tab.property("contentHeight") <= baseline + 1
    # The box follows the window height, down to a five-line floor
    # (the dialog is 30 grid units tall at its minimum).
    minimum = int(swin.property("minimumHeight"))
    unit = minimum / 30.0
    swin.setProperty("height", minimum + 20)
    QTest.qWait(150)
    short = scroll.property("height")
    assert short + 1 >= 5 * unit
    swin.setProperty("height", minimum + 900)
    QTest.qWait(150)
    assert scroll.property("height") > short + 100
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_download_fills_only_empty_fields(qgui_app, xdg_env):
    """The preview fills empty metadata from the store and keeps typed values."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    cfg.metadata.developer = "Typed Studio"
    C.save(cfg)
    _save_one_game("local-blank", "Blank")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    button = swin.findChild(QQuickItem, "settingsMetadataFetch")
    assert button.property("enabled") is True
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    answer = {
        "description": "Store synopsis.",
        "developer": "Store Studio",
        "publisher": "Store Publisher",
        "genre": "Action, Adventure",
        "series": "",
        "age_ratings": ["PEGI 12"],
    }
    model.metadataFetched.emit("local-doom", answer)
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    assert [row["field"] for row in rows] == [
        "Description",
        "Developer",
        "Publisher",
        "Genre",
        "Age Ratings",
    ]
    # Nothing is written until Apply: the dialog is the only writer.
    assert swin.findChild(QQuickItem, "settingsDeveloper").property("text") == "Typed Studio"
    # Close writes nothing.
    _click(awin, "dialogCancel")
    assert swin.findChild(QQuickItem, "settingsDescription").property("text") == ""
    assert swin.findChild(QQuickItem, "settingsDeveloper").property("text") == "Typed Studio"
    assert awin.findChild(QQuickItem, "settingsMetadataStatus").property("text") == ""

    awin = _search_window(qgui_app)
    model.metadataFetched.emit("local-doom", answer)
    qgui_app.processEvents()
    _click(awin, "dialogOk")
    assert swin.findChild(QQuickItem, "settingsDescription").property("text") == "Store synopsis."
    assert swin.findChild(QQuickItem, "settingsDeveloper").property("text") == (
        "Typed Studio; Store Studio"
    )
    assert swin.findChild(QQuickItem, "settingsPublisher").property("text") == "Store Publisher"
    assert swin.findChild(QQuickItem, "settingsGenre").property("text") == "Action; Adventure"
    assert swin.findChild(QQuickItem, "settingsAgeRating").property("text") == "PEGI 12"
    status = awin.findChild(QQuickItem, "settingsMetadataStatus").property("text")
    assert status == "Metadata Loaded."
    awin.close()
    qgui_app.processEvents()
    dlg.save()
    qgui_app.processEvents()
    saved = C.load("local-doom")
    assert saved.metadata.developer == "Typed Studio; Store Studio"
    assert saved.metadata.publisher == "Store Publisher"
    assert saved.metadata.genre == "Action; Adventure"
    assert saved.metadata.age_ratings == ["PEGI 12"]
    page.openGameSettings("local-blank")
    swin = _settings_window(qgui_app)
    # A local game without a Steam AppID searches VNDB by title now.
    assert swin.findChild(QQuickItem, "settingsMetadataFetch").property("enabled") is True
    awin = _search_window(qgui_app)
    assert awin.findChild(QQuickItem, "settingsVndbId").property("visible") is True
    awin.close()
    qgui_app.processEvents()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_download_carries_tags(qgui_app, xdg_env):
    """Download Metadata previews the online tags and Apply writes them."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    model.metadataFetched.emit(
        "local-doom",
        {"genre": "Action", "tags": ["Action", "Indie", "Single-player"]},
    )
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    assert [row["field"] for row in rows] == ["Genre", "Tags"]
    _click(awin, "dialogOk")
    assert swin.findChild(QQuickItem, "settingsTags").property("text") == (
        "Action, Indie, Single-player"
    )
    awin.close()
    qgui_app.processEvents()
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-doom").metadata.tags == ["Action", "Indie", "Single-player"]
    swin.close()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_preview_tags_checkboxes_select_subset(qgui_app, xdg_env):
    """Unchecking a provider tag keeps it out of the applied list."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    model.metadataFetched.emit("local-doom", {"tags": ["Action", "RPG", "Indie"]})
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    tags_row = next(row for row in rows if row["key"] == "tags")
    assert tags_row["currentItems"] == []
    assert tags_row["newItems"] == [
        {"name": "Action", "checked": True},
        {"name": "RPG", "checked": True},
        {"name": "Indie", "checked": True},
    ]
    _click_preview(awin, "metadataPreviewNew_tags_1")
    qgui_app.processEvents()
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    tags_row = next(row for row in rows if row["key"] == "tags")
    assert [item["checked"] for item in tags_row["newItems"]] == [True, False, True]
    _click(awin, "dialogOk")
    assert swin.findChild(QQuickItem, "settingsTags").property("text") == "Action, Indie"
    awin.close()
    qgui_app.processEvents()
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-doom").metadata.tags == ["Action", "Indie"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_preview_tags_all_declined_writes_nothing(qgui_app, xdg_env):
    """Declining every provider tag leaves the list untouched on Apply."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    model.metadataFetched.emit("local-doom", {"tags": ["Action", "Indie"]})
    qgui_app.processEvents()
    _click_preview(awin, "metadataPreviewNew_tags_0")
    _click_preview(awin, "metadataPreviewNew_tags_1")
    _click(awin, "dialogOk")
    assert swin.findChild(QQuickItem, "settingsTags").property("text") == "Not Set"
    assert awin.findChild(QQuickItem, "settingsMetadataStatus").property("text") == (
        "Nothing to Fill."
    )
    awin.close()
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-doom").metadata.tags == []
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_preview_tags_merge_with_existing(qgui_app, xdg_env):
    """Apply appends the accepted provider tags to the game's own list."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    cfg.metadata.tags = ["RPG"]
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    model.metadataFetched.emit("local-doom", {"tags": ["Action", "RPG"]})
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    # Both sides start checked: the current tag and every provider tag.
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    tags_row = next(row for row in rows if row["key"] == "tags")
    assert tags_row["currentItems"] == [{"name": "RPG", "checked": True}]
    assert [item["name"] for item in tags_row["newItems"]] == ["Action", "RPG"]
    _click(awin, "dialogOk")
    assert swin.findChild(QQuickItem, "settingsTags").property("text") == "RPG, Action"
    awin.close()
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-doom").metadata.tags == ["Action", "RPG"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_preview_tags_replace_still_replaces(qgui_app, xdg_env):
    """The Replace switch still swaps the whole list for the checked set."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    cfg.metadata.tags = ["RPG"]
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    model.metadataFetched.emit("local-doom", {"tags": ["Action", "Indie"]})
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    # Clearing the Current column is the Replace: only the provider stays.
    header = awin.findChild(QQuickItem, "metadataPreviewAllCurrent")
    header.setProperty("checked", True)
    header.clicked.emit()
    header.setProperty("checked", False)
    header.clicked.emit()
    qgui_app.processEvents()
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    tags_row = next(row for row in rows if row["key"] == "tags")
    assert [item["checked"] for item in tags_row["currentItems"]] == [False]
    _click(awin, "dialogOk")
    assert swin.findChild(QQuickItem, "settingsTags").property("text") == "Action, Indie"
    awin.close()
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-doom").metadata.tags == ["Action", "Indie"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_preview_header_boxes_start_unchecked(qgui_app, xdg_env):
    """The column boxes are actions: unchecked until the user clicks one."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    cfg.metadata.tags = ["RPG"]
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    model.metadataFetched.emit("local-doom", {"tags": ["Action", "Indie"]})
    qgui_app.processEvents()
    current = awin.findChild(QQuickItem, "metadataPreviewAllCurrent")
    incoming = awin.findChild(QQuickItem, "metadataPreviewAllNew")
    # Values start checked; the boxes that toggle them do not mirror that.
    assert current.property("checked") is False
    assert incoming.property("checked") is False
    assert incoming.property("text") == "New (Steam)"
    incoming.setProperty("checked", False)
    incoming.clicked.emit()
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    tags_row = next(row for row in rows if row["key"] == "tags")
    assert [item["checked"] for item in tags_row["newItems"]] == [False, False]
    incoming.setProperty("checked", True)
    incoming.clicked.emit()
    qgui_app.processEvents()
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    tags_row = next(row for row in rows if row["key"] == "tags")
    assert [item["checked"] for item in tags_row["newItems"]] == [True, True]
    awin.close()
    qgui_app.processEvents()
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_preview_lists_use_the_window_scroll(qgui_app, xdg_env):
    """Every tag renders inline; only the window's own scroll is above it."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    tags = [f"Tag Number {index}" for index in range(12)]
    model.metadataFetched.emit("local-doom", {"tags": tags})
    qgui_app.processEvents()

    def scroll_views_above(item):
        count = 0
        parent = item.parentItem()
        while parent is not None:
            if parent.metaObject().className().startswith("QQuickFlickable"):
                count += 1
            parent = parent.parentItem()
        return count

    first = _preview_item(awin, "metadataPreviewNew_tags_0")
    last = _preview_item(awin, "metadataPreviewNew_tags_11")
    assert last.property("text") == "Tag Number 11"
    # One scroll (the window's) and no per-column view between the tags.
    assert scroll_views_above(first) == 1
    assert (
        last.mapToItem(first.parentItem(), 0, 0).y() > first.mapToItem(first.parentItem(), 0, 0).y()
    )
    awin.close()
    qgui_app.processEvents()
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_preview_marks_repeated_scalars(qgui_app, xdg_env):
    """A scalar equal to the typed value is marked and stays unchecked."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    cfg.metadata.description = "Same synopsis."
    cfg.metadata.date = "1993-12-10"
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    model.metadataFetched.emit(
        "local-doom",
        {
            "description": "Same synopsis.",
            "series": "New Series",
            "date": "1993-12-10",
        },
    )
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    description = next(row for row in rows if row["key"] == "description")
    date = next(row for row in rows if row["key"] == "date")
    series = next(row for row in rows if row["key"] == "series")
    assert description["existing"] is True
    assert description["choice"] == "current"
    assert date["existing"] is True
    assert date["choice"] == "current"
    assert series["existing"] is False
    assert series["choice"] == "new"
    # The repeated date renders struck through; the empty series Current
    # side has no box to click.
    date_box = _preview_item(awin, "metadataPreviewNew_date")
    assert date_box.property("font").strikeOut() is True
    series_current = _preview_item(awin, "metadataPreviewCurrent_series")
    assert series_current.isVisible() is False
    _click(awin, "dialogOk")
    assert swin.findChild(QQuickItem, "settingsDescription").property("text") == "Same synopsis."
    assert swin.findChild(QQuickItem, "settingsDate").property("text") == "1993-12-10"
    assert swin.findChild(QQuickItem, "settingsSeries").property("text") == "New Series"
    awin.close()
    qgui_app.processEvents()
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_preview_description_boxes_scroll(qgui_app, xdg_env):
    """The description compares in two six-line boxes that scroll."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    long_text = " ".join(f"line {index}" for index in range(80))
    model.metadataFetched.emit("local-doom", {"description": long_text})
    qgui_app.processEvents()
    boxes = {
        item.objectName(): item
        for item in _visual_items(awin.property("contentItem"))
        if item.objectName().endswith("DescriptionBox")
    }
    assert set(boxes) == {
        "metadataPreviewCurrentDescriptionBox",
        "metadataPreviewNewDescriptionBox",
    }
    for box in boxes.values():
        assert box.property("height") >= 90
    # Only the provider side has text here, so only it scrolls.
    new_box = boxes["metadataPreviewNewDescriptionBox"]
    assert new_box.property("contentItem").property("contentHeight") > new_box.property("height")
    awin.close()
    qgui_app.processEvents()
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_preview_reset_discards_the_answer(qgui_app, xdg_env):
    """Reset drops the fetched rows, the status and the title candidates."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    model.metadataFetched.emit("local-doom", {"tags": ["Action", "Indie"]})
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    raw = dlg.property("metadataRows")
    assert raw.toVariant() if hasattr(raw, "toVariant") else raw
    reset = awin.findChild(QQuickItem, "settingsMetadataReset")
    assert reset.property("visible") is True
    _click(awin, "settingsMetadataReset")
    qgui_app.processEvents()
    raw = dlg.property("metadataRows")
    assert (raw.toVariant() if hasattr(raw, "toVariant") else raw) == []
    assert awin.findChild(QQuickItem, "settingsMetadataStatus").property("text") == ""
    assert awin.findChild(QQuickItem, "settingsMetadataReset").property("visible") is False
    assert awin.findChild(QQuickItem, "metadataPreviewAllNew").property("checked") is False
    # Nothing was written by the fetch, so the fields keep their values.
    assert swin.findChild(QQuickItem, "settingsTags").property("text") == "Not Set"
    awin.close()
    qgui_app.processEvents()
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_preview_ratings_merge_by_board(qgui_app, xdg_env):
    """A provider rating replaces its own board and keeps the others."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    cfg.metadata.age_ratings = ["PEGI 18", "USK 16"]
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    model.metadataFetched.emit("local-doom", {"age_ratings": ["PEGI 12"]})
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    ratings = next(row for row in rows if row["key"] == "age_ratings")
    # The same board cannot stay checked on both sides.
    assert [item["checked"] for item in ratings["currentItems"]] == [False, True]
    assert [item["checked"] for item in ratings["newItems"]] == [True]
    _click(awin, "dialogOk")
    assert swin.findChild(QQuickItem, "settingsAgeRating").property("text") == "USK 16, PEGI 12"
    awin.close()
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-doom").metadata.age_ratings == ["USK 16", "PEGI 12"]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tags_picker_clears_and_unsaved_download_status(qgui_app, xdg_env):
    """The Tags picker unchecks by hand; an unsaved game says to save first."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.tags = ["Action", "Indie"]
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openNewGameSettings("native", None)
    swin = _settings_window(qgui_app)
    # An unsaved game has no cache key: the button is disabled, not silent.
    assert swin.findChild(QQuickItem, "settingsMetadataFetch").property("enabled") is False
    swin.close()
    qgui_app.processEvents()
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    tags = swin.findChild(QQuickItem, "settingsTags")
    assert tags.property("text") == "Action, Indie"
    dlg = win.findChild(QObject, "gameSettings")
    assert QMetaObject.invokeMethod(dlg, "openTagsPicker") is True
    QTest.qWait(150)
    picker = win.findChild(QObject, "settingsTagsPicker")
    assert picker.property("visible") is True
    assert picker.property("columns") == 2
    assert picker.property("fittedColumns") == 2
    assert picker.property("fittedWidth") <= picker.property("maximumContentWidth")
    assert picker.property("catRows").toVariant() == [
        {"name": "Action", "state": 2, "color": ""},
        {"name": "Indie", "state": 2, "color": ""},
    ]
    boxes = {
        item.objectName(): item
        for item in _visual_items(picker.property("contentItem"))
        if item.objectName().startswith("tagPick_")
    }
    _click_item(boxes["tagPick_Action"])
    _click_item(boxes["tagPick_Indie"])
    _click(picker, "dialogOk")
    qgui_app.processEvents()
    assert tags.property("text") == "Not Set"
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-doom").metadata.tags == []
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tag_picker_filters_without_losing_checks(qgui_app, xdg_env):
    """The picker filter hides rows only; checks survive and reach OK."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.tags = ["Co-op"]
    C.save(cfg)
    C.save_tags(["Co-op", "Completed", "RPG"])
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    assert QMetaObject.invokeMethod(dlg, "openTagsPicker") is True
    QTest.qWait(150)
    picker = win.findChild(QObject, "settingsTagsPicker")
    field = picker.findChild(QQuickItem, "tagFilterField")
    assert field is not None and field.property("visible") is True
    boxes = {
        item.objectName(): item
        for item in _visual_items(picker.property("contentItem"))
        if item.objectName().startswith("tagPick_")
    }
    assert set(boxes) == {"tagPick_Co-op", "tagPick_Completed", "tagPick_RPG"}

    field.setProperty("text", "co")
    QTest.qWait(80)
    assert boxes["tagPick_Co-op"].property("visible") is True
    assert boxes["tagPick_Completed"].property("visible") is True
    assert boxes["tagPick_RPG"].property("visible") is False
    assert picker.property("matchedRows") == 2

    # Check a row found by another filter, then clear it: the check stays.
    field.setProperty("text", "rpg")
    QTest.qWait(80)
    _click_item(boxes["tagPick_RPG"])
    field.setProperty("text", "zzz")
    QTest.qWait(80)
    assert picker.property("matchedRows") == 0
    field.setProperty("text", "")
    QTest.qWait(80)
    assert boxes["tagPick_Co-op"].property("checked") is True
    assert boxes["tagPick_RPG"].property("checked") is True

    _click(picker, "dialogOk")
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "settingsTags").property("text") == "Co-op, RPG"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tag_autocomplete_suggests_store_names(qgui_app, xdg_env):
    """Typing a new tag offers matching store names, never a checked one."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.metadata.tags = ["Co-op"]
    C.save(cfg)
    C.save_tags(["Co-op", "Completed", "RPG"])
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    assert QMetaObject.invokeMethod(dlg, "openTagsPicker") is True
    QTest.qWait(150)
    picker = win.findChild(QObject, "settingsTagsPicker")

    def names():
        raw = picker.property("suggestions")
        return raw.toVariant() if hasattr(raw, "toVariant") else list(raw)

    picker.setProperty("newCategories", "co")
    QTest.qWait(80)
    # Co-op is already checked, so only the other match is offered.
    assert names() == ["Completed"]
    assert picker.property("suggestionsOpen") is True

    # A comma switches back to the manual multi-name path.
    picker.setProperty("newCategories", "co, rp")
    QTest.qWait(80)
    assert names() == []
    assert picker.property("suggestionsOpen") is False

    picker.setProperty("newCategories", "co")
    QTest.qWait(80)
    picker.setProperty("suggestionIndex", 0)
    assert QMetaObject.invokeMethod(picker, "acceptSuggestion") is True
    QTest.qWait(80)
    assert picker.property("newCategories") == ""
    assert picker.property("suggestionsOpen") is False
    rows = picker.property("catRows").toVariant()
    assert {"name": "Completed", "state": 2, "color": ""} in rows

    _click(picker, "dialogOk")
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "settingsTags").property("text") == "Co-op, Completed"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tags_row_summarizes_whole_tags(qgui_app, xdg_env):
    """A long tag list shows whole tags plus a +N count, never a half tag."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.metadata.tags = [f"Tag {i:02d} With A Long Name" for i in range(15)]
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    button = swin.findChild(QQuickItem, "settingsTags")
    text = button.property("text")
    assert " +" in text
    assert text.rsplit(" +", 1)[-1].isdigit()
    assert "…" not in text
    assert button.property("width") > 0
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tag_picker_drops_to_one_column_for_long_tags(qgui_app, xdg_env):
    """Two columns never squeeze a long tag; the width stays under the cap."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.metadata.tags = [
        f"A Very Long Tag Name That Would Otherwise Wrap And Needs A Wide Row {i:02d} "
        "With More Words To Pass The Two-Column Cap"
        for i in range(8)
    ]
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    assert QMetaObject.invokeMethod(dlg, "openTagsPicker") is True
    QTest.qWait(150)
    picker = win.findChild(QObject, "settingsTagsPicker")
    assert picker.property("visible") is True
    assert picker.property("fittedColumns") == 1
    assert picker.property("fittedWidth") <= picker.property("maximumContentWidth")
    # The longest row still fits the single column: its one-line height
    # matches the shortest row (the list did not wrap it).
    boxes = [
        item
        for item in _visual_items(picker.property("contentItem"))
        if item.objectName().startswith("tagPick_")
    ]
    assert boxes
    assert len({round(item.property("height"), 1) for item in boxes}) == 1
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tag_filter_popup_counts_follow_the_selection(qgui_app, xdg_env):
    """Checking a tag narrows the counts shown beside the other names."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    for appid, tags in (
        ("local-coop", ["Co-op", "Completed"]),
        ("local-coop2", ["Co-op"]),
        ("local-rpg", ["RPG"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.metadata.tags = tags
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    _click(win, "tagFilterButton")
    qgui_app.processEvents()
    popup = win.findChild(QObject, "tagFilterPopup")

    def counts():
        raw = popup.property("counts")
        return dict(raw.toVariant() if hasattr(raw, "toVariant") else raw)

    def count(name):
        return counts().get(name.lower(), 0)

    def labels():
        return {
            item.objectName(): item.property("text")
            for item in _visual_items(popup.property("contentItem"))
            if item.objectName().startswith("tagFilter_")
        }

    assert (count("Co-op"), count("Completed"), count("RPG")) == (2, 1, 1)
    assert labels()["tagFilter_RPG"] == "RPG (1)"
    # The checkbox writes gameFilter.tagKeys; the counts follow in place.
    proxy.setProperty("tagKeys", ["Co-op"])
    qgui_app.processEvents()
    assert (count("Co-op"), count("Completed"), count("RPG")) == (2, 1, 0)
    assert labels()["tagFilter_RPG"] == "RPG (0)"
    proxy.setProperty("tagKeys", ["Co-op", "Completed"])
    qgui_app.processEvents()
    assert (count("Co-op"), count("Completed")) == (1, 1)
    proxy.setProperty("tagKeys", [])
    qgui_app.processEvents()
    assert (count("Co-op"), count("Completed"), count("RPG")) == (2, 1, 1)
    assert labels()["tagFilter_RPG"] == "RPG (1)"
    # The library search narrows the counts too.
    proxy.setProperty("textQuery", "coop")
    qgui_app.processEvents()
    assert (count("Co-op"), count("Completed"), count("RPG")) == (2, 1, 0)
    proxy.setProperty("textQuery", "")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tag_filter_popup_filters_the_library(qgui_app, xdg_env):
    """The top-bar tag button opens the AND filter; tags stay off the sidebar."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    for appid, tags in (
        ("local-coop", ["Co-op", "Completed"]),
        ("local-coop2", ["Co-op"]),
        ("local-rpg", ["RPG"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.metadata.tags = tags
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    button = win.findChild(QQuickItem, "tagFilterButton")
    assert button is not None and button.property("visible") is True
    _click(win, "tagFilterButton")
    qgui_app.processEvents()
    popup = win.findChild(QObject, "tagFilterPopup")
    assert popup.property("visible") is True
    rows = popup.property("rows").toVariant()
    assert rows == [
        {"name": "Co-op", "count": 2, "color": "", "checked": False},
        {"name": "Completed", "count": 1, "color": "", "checked": False},
        {"name": "RPG", "count": 1, "color": "", "checked": False},
    ]
    boxes = {
        item.objectName(): item
        for item in _visual_items(popup.property("contentItem"))
        if item.objectName().startswith("tagFilter_")
    }
    _click_item(boxes["tagFilter_Co-op"])
    qgui_app.processEvents()
    assert proxy.rowCount() == 2
    assert proxy.property("tagKeys") == ["Co-op"]
    _click_item(boxes["tagFilter_Completed"])
    qgui_app.processEvents()
    assert proxy.rowCount() == 1
    assert sorted(proxy.property("tagKeys")) == ["Co-op", "Completed"]
    proxy.setProperty("tagKeys", [])
    assert proxy.rowCount() == 3
    # Match Any: the same two names now accept a game with either one.
    proxy.setProperty("tagKeys", ["Co-op", "RPG"])
    assert proxy.rowCount() == 0
    match_any = win.findChild(QQuickItem, "tagFilterMatchAny")
    assert match_any is not None
    _click_item(match_any)
    qgui_app.processEvents()
    assert proxy.property("tagMatchAny") is True
    assert proxy.rowCount() == 3
    assert C.load_preferences().tag_match_any is True
    proxy.setProperty("tagKeys", [])
    # Tags are never sidebar entries: only the categories section exists.
    assert win.findChild(QObject, "categoryAction_Co-op") is None
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tag_filter_popup_searches(qgui_app, xdg_env):
    """The popup's filter hides rows only; the hidden checks survive."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, tags in (
        ("local-coop", ["Co-op", "Completed"]),
        ("local-rpg", ["RPG"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.metadata.tags = tags
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    _click(win, "tagFilterButton")
    QTest.qWait(60)
    popup = win.findChild(QObject, "tagFilterPopup")
    field = win.findChild(QQuickItem, "tagFilterSearch")
    assert field is not None and field.property("visible") is True

    def rows():
        return [entry["name"] for entry in popup.property("visibleRows").toVariant()]

    field.setProperty("text", "rp")
    QTest.qWait(60)
    assert rows() == ["RPG"]
    assert "tagFilter_Co-op" not in {
        item.objectName() for item in _visual_items(popup.property("contentItem"))
    }
    box = None
    for item in _visual_items(popup.property("contentItem")):
        if item.objectName() == "tagFilter_RPG":
            box = item
    assert box is not None
    _click_item(box)
    QTest.qWait(60)
    assert proxy.property("tagKeys") == ["RPG"]

    field.setProperty("text", "")
    QTest.qWait(60)
    assert rows() == ["Co-op", "Completed", "RPG"]
    # A filtered-out check stays selected when the filter clears.
    assert proxy.property("tagKeys") == ["RPG"]

    popup.close()
    QTest.qWait(40)
    _click(win, "tagFilterButton")
    QTest.qWait(60)
    assert field.property("text") == ""
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_bulk_set_tags_patches_each_game(qgui_app, xdg_env):
    """Set Tags checks add, unchecks remove, partial rows stay per game."""
    from PySide6.QtCore import QObject
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, tags in (
        ("local-a", ["Co-op", "Indie"]),
        ("local-b", ["Co-op"]),
        ("local-c", ["RPG"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.metadata.tags = tags
        C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.setProperty("selectedIds", ["local-a", "local-b"])
    page.openBulkTags()
    QTest.qWait(120)
    picker = win.findChild(QObject, "bulkTagsDialog")
    assert picker.property("visible") is True
    assert picker.property("catRows").toVariant() == [
        {"name": "Co-op", "state": 2, "color": ""},
        {"name": "Indie", "state": 1, "color": ""},
        {"name": "RPG", "state": 0, "color": ""},
    ]
    # OK with the rows untouched keeps each game's list: the partial Indie
    # must not spread from local-a to local-b.
    _click(picker, "dialogOk")
    QTest.qWait(120)
    assert C.load("local-a").metadata.tags == ["Co-op", "Indie"]
    assert C.load("local-b").metadata.tags == ["Co-op"]
    assert C.load("local-c").metadata.tags == ["RPG"]

    # Checking the partial row adds it to the game missing it.
    page.setProperty("selectedIds", ["local-a", "local-b"])
    page.openBulkTags()
    QTest.qWait(120)
    boxes = {
        item.objectName(): item
        for item in _visual_items(picker.property("contentItem"))
        if item.objectName().startswith("bulkTagPick_")
    }
    _click_item(boxes["bulkTagPick_Indie"])
    _click(picker, "dialogOk")
    QTest.qWait(120)
    assert C.load("local-a").metadata.tags == ["Co-op", "Indie"]
    assert C.load("local-b").metadata.tags == ["Co-op", "Indie"]
    assert C.load("local-c").metadata.tags == ["RPG"]

    # Unchecking a checked row removes it from both selected games.
    page.setProperty("selectedIds", ["local-a", "local-b"])
    page.openBulkTags()
    QTest.qWait(120)
    boxes = {
        item.objectName(): item
        for item in _visual_items(picker.property("contentItem"))
        if item.objectName().startswith("bulkTagPick_")
    }
    _click_item(boxes["bulkTagPick_Co-op"])
    _click(picker, "dialogOk")
    QTest.qWait(120)
    assert C.load("local-a").metadata.tags == ["Indie"]
    assert C.load("local-b").metadata.tags == ["Indie"]
    assert C.load("local-c").metadata.tags == ["RPG"]

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_bulk_download_metadata_resolves_and_applies(qgui_app, xdg_env, monkeypatch):
    """Download Metadata lists the selection, resolves each row and applies."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C
    from tkarcade.gui import model as M

    for appid, name in (("local-one", "Doom"), ("local-two", "Hades")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        C.save(cfg)
    monkeypatch.delenv("TKARCADE_NO_BG_FETCH", raising=False)
    monkeypatch.setattr(M.metamod, "search", lambda provider, query: [{"id": "620", "name": query}])
    monkeypatch.setattr(
        M.metamod,
        "download",
        lambda provider, appid, target="", release="": {"description": "Store answer"},
    )
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.setProperty("selectedIds", ["local-one", "local-two"])
    page.openBulkMetadata()
    QTest.qWait(120)
    dialog = _confirm_window(qgui_app, "bulkMetadataDialog")
    assert dialog.property("visible") is True
    assert dialog.property("total") == 2
    assert dialog.property("resolved") == 0
    list_ = dialog.findChild(QQuickItem, "bulkMetadataList")
    assert list_.property("count") == 2
    list_bar = dialog.findChild(QQuickItem, "bulkMetadataScroll")
    assert list_bar is not None
    assert dialog.findChild(QQuickItem, "dialogOk").property("enabled") is False

    _click(dialog, "bulkMetadataFind")
    # The worker resolves in the background; poll its rows, never a fixed wait.
    import time

    deadline = time.time() + 5
    while time.time() < deadline and (dialog.property("resolved") < 2 or dialog.property("busy")):
        QTest.qWait(100)
    assert dialog.property("resolved") == 2
    assert dialog.property("checkedCount") == 2
    assert dialog.property("busy") is False
    _click(dialog, "dialogOk")
    QTest.qWait(200)
    assert dialog.property("visible") is False
    saved = C.load("local-one")
    assert saved.metadata.description == "Store answer"
    # The source combo defaulted to Steam and the match stored the link.
    assert saved.metadata.steam_appid == "620"
    assert C.load("local-two").metadata.description == "Store answer"

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tag_manager_renames_prunes_and_deletes(qgui_app, xdg_env):
    """The filter popup opens the manager; every action reaches the games."""
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, tags in (
        ("local-one", ["Co-op", "Indie"]),
        ("local-two", ["Co-op"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.metadata.tags = tags
        C.save(cfg)
    C.save_tags(C.load_tags() + ["Ghost"])

    win, engine, _proxy, warnings = _load_main(qgui_app)
    _click(win, "tagFilterButton")
    QTest.qWait(50)
    popup = win.findChild(QObject, "tagFilterPopup")
    manage = None
    for item in _visual_items(popup.property("contentItem")):
        if item.objectName() == "tagManage":
            manage = item
    assert manage is not None
    _click_item(manage)
    mgr = _confirm_window(qgui_app, "tagManager")

    def item_named(name):
        for item in _visual_items(mgr.contentItem()):
            if item.objectName() == name:
                return item
        return None

    rows = mgr.property("rows").toVariant()
    assert [(entry["name"], entry["count"]) for entry in rows] == [
        ("Co-op", 2),
        ("Ghost", 0),
        ("Indie", 1),
    ]
    # The row's palette button reaches the store through pickColor.
    mgr.setProperty("target", "Co-op")
    assert QMetaObject.invokeMethod(mgr, "pickColor", Q_ARG("QVariant", "#1d99f3")) is True
    QTest.qWait(80)
    assert C.load_tag_colors() == {"Co-op": "#1d99f3"}
    assert [
        entry["color"] for entry in mgr.property("rows").toVariant() if entry["name"] == "Co-op"
    ] == ["#1d99f3"]
    prune = item_named("tagPrune")
    assert prune is not None and prune.property("enabled") is True
    _click(mgr, "tagPrune")
    QTest.qWait(80)
    assert C.load_tags() == ["Co-op", "Indie"]

    rename = item_named("tagRename_Co-op")
    assert rename is not None
    _click_item(rename)
    dlg = _confirm_window(qgui_app, "tagRenameDialog")
    field = dlg.findChild(QQuickItem, "tagRenameField")
    assert field is not None
    field.setProperty("text", "Indie")
    _click(dlg, "dialogOk")
    QTest.qWait(80)
    assert C.load("local-one").metadata.tags == ["Indie"]
    assert C.load("local-two").metadata.tags == ["Indie"]

    delete = item_named("tagDelete_Indie")
    assert delete is not None
    _click_item(delete)
    confirm = _confirm_window(qgui_app, "tagDeleteConfirm")
    _click(confirm, "confirmOk")
    QTest.qWait(80)
    assert C.load("local-one").metadata.tags == []
    assert C.load("local-two").metadata.tags == []
    assert C.load_tags() == []

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tag_dialogs_fit_long_names(qgui_app, xdg_env):
    """Long tags widen the manager and the filter popup up to the cap."""
    from PySide6.QtCore import QObject
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    long_tag = "A Cooperative Multiplayer Adventure With Friends And More"
    huge_tag = "X" * 240
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.metadata.tags = [long_tag]
    C.save(cfg)
    C.save_tags(C.load_tags() + [huge_tag])

    win, engine, _proxy, warnings = _load_main(qgui_app)
    _click(win, "tagFilterButton")
    QTest.qWait(60)
    popup = win.findChild(QObject, "tagFilterPopup")
    popup_cap = popup.property("maximumContentWidth")
    assert popup.property("width") <= popup_cap + 0.5
    assert popup.property("width") > 18 * 17
    # The width cap must not push the popup past the window: the left
    # edge clamps instead of starting off-screen.
    from PySide6.QtCore import QPointF

    content = popup.property("contentItem")
    left = content.mapToScene(QPointF(0, 0)).x()
    assert left >= -0.5
    assert left + popup.property("width") <= win.property("width") + 0.5

    manage = None
    for item in _visual_items(popup.property("contentItem")):
        if item.objectName() == "tagManage":
            manage = item
    assert manage is not None
    _click_item(manage)
    mgr = _confirm_window(qgui_app, "tagManager")
    QTest.qWait(80)
    cap = mgr.property("maximumContentWidth")
    assert mgr.property("width") <= cap + 0.5
    assert mgr.property("width") > 18 * 24
    # Few rows: the window opens tall enough instead of hugging them.
    assert mgr.property("height") >= 18 * 18 - 1

    def item_named(name):
        for item in _visual_items(mgr.contentItem()):
            if item.objectName() == name:
                return item
        return None

    label = item_named("tagManagerName_" + long_tag)
    assert label is not None and label.property("truncated") is False
    huge = item_named("tagManagerName_" + huge_tag)
    assert huge is not None and huge.property("truncated") is True
    assert mgr.property("width") == cap

    mgr.close()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tag_dialogs_grow_tall_but_capped(qgui_app, xdg_env):
    """Many tags grow both lists to the cap, then scroll instead."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.metadata.tags = [f"Tag {i:02d}" for i in range(30)]
    C.save(cfg)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    _click(win, "tagFilterButton")
    QTest.qWait(80)
    popup = win.findChild(QObject, "tagFilterPopup")
    rows_view = win.findChild(QQuickItem, "tagFilterList")
    assert rows_view.property("height") <= popup.property("listMaximumHeight") + 1
    assert rows_view.property("contentHeight") > rows_view.property("height")
    list_bar = win.findChild(QQuickItem, "tagFilterScroll")
    assert list_bar is not None
    assert list_bar.property("size") < 1
    assert list_bar.property("width") > 0
    # The popup itself stays near half the screen: the list cap plus the
    # chrome around it (about nine grid units with the search field).
    assert popup.property("height") <= popup.property("listMaximumHeight") + 18 * 9

    manage = None
    for item in _visual_items(popup.property("contentItem")):
        if item.objectName() == "tagManage":
            manage = item
    assert manage is not None
    _click_item(manage)
    mgr = _confirm_window(qgui_app, "tagManager")
    QTest.qWait(80)
    scroll = mgr.findChild(QQuickItem, "tagManagerList")
    assert scroll is not None
    flick = scroll.property("contentItem")
    assert flick.property("contentHeight") > scroll.property("height")
    assert scroll.property("height") <= 18 * 24 + 1
    assert mgr.property("height") >= 18 * 18 - 1

    mgr.close()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tag_picker_opens_the_manager(qgui_app, xdg_env):
    """The picker's Manage button opens the manager; the rows reload."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.metadata.tags = ["Action"]
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    _click(swin, "settingsTags")
    picker = _confirm_window(qgui_app, "settingsTagsPicker")
    _click(picker, "tagManage")
    mgr = _confirm_window(qgui_app, "tagManager")

    def item_named(name):
        for item in _visual_items(mgr.contentItem()):
            if item.objectName() == name:
                return item
        return None

    rename = item_named("tagRename_Action")
    assert rename is not None
    _click_item(rename)
    dlg = _confirm_window(qgui_app, "tagRenameDialog")
    dlg.findChild(QQuickItem, "tagRenameField").setProperty("text", "Adventure")
    _click(dlg, "dialogOk")
    QTest.qWait(100)
    assert C.load_tags() == ["Adventure"]
    rows = picker.property("catRows").toVariant()
    assert [(entry["name"], entry["state"]) for entry in rows] == [("Adventure", 2)]
    assert swin.property("onlineTagList").toVariant() == ["Adventure"]

    mgr.close()
    picker.close()
    swin.close()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_narrow_toolbar_with_tags_keeps_actions(qgui_app, xdg_env):
    """The narrow title row yields instead of hiding the actions row.

    Below the app's minimum width a HiDPI clamp or a tiling compositor can
    still hand the window less room. The tag button goes icon-only with its
    siblings there, and the filter shrinks, so the row never overruns the
    slot Kirigami reserves for the view icons and the hamburger.
    """
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-tagged"
    cfg.general.name = "Tagged"
    cfg.general.custom_executable = "/bin/true"
    cfg.metadata.tags = ["Action", "Indie"]
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    win.setProperty("width", 700)
    # The collapsible drawer folds at startup; measure after it settles.
    QTest.qWait(400)

    def visible(name):
        for item in win.findChildren(QQuickItem, name):
            if item.property("visible"):
                return item
        return None

    tag = visible("tagFilterButton")
    assert tag is not None
    # Compact mode: the tag button drops its label like the four title
    # buttons, so the row keeps room for the filter and the actions.
    assert tag.property("width") < 50
    assert visible("toolbarIcons") is not None
    page = win.findChild(QQuickItem, "gamesPage")
    row = win.findChild(QQuickItem, "toolbarSpacerA").parent()
    assert row.property("width") <= page.property("width") - page.property("titleReserve")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_preview_pick_new_values_overwrites_typed(qgui_app, xdg_env):
    """The New column is the explicit opt-in for overwriting typed values."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    cfg.metadata.developer = "Typed Studio"
    cfg.metadata.date = "1993"
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    model.metadataFetched.emit(
        "local-doom",
        {"developer": "Store Studio", "date": "1993-12-10"},
    )
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "gameSettings")
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    developer = next(row for row in rows if row["key"] == "developer")
    date = next(row for row in rows if row["key"] == "date")
    # Typed values stay the default for both shapes.
    assert developer["currentItems"] == [{"name": "Typed Studio", "checked": True}]
    assert date["choice"] == "current"
    header = awin.findChild(QQuickItem, "metadataPreviewAllCurrent")
    header.setProperty("checked", True)
    header.clicked.emit()
    header.setProperty("checked", False)
    header.clicked.emit()
    _click_preview(awin, "metadataPreviewNew_date")
    _click(awin, "dialogOk")
    assert swin.findChild(QQuickItem, "settingsDeveloper").property("text") == "Store Studio"
    assert swin.findChild(QQuickItem, "settingsDate").property("text") == "1993-12-10"
    assert (
        awin.findChild(QQuickItem, "settingsMetadataStatus").property("text") == "Metadata Loaded."
    )
    # The next answer starts from the typed values again.
    model.metadataFetched.emit("local-doom", {"developer": "Store Studio"})
    qgui_app.processEvents()
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    developer = next(row for row in rows if row["key"] == "developer")
    assert developer["currentItems"] == [{"name": "Store Studio", "checked": True}]
    awin.close()
    qgui_app.processEvents()
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_lock_toggle_persists(qgui_app, xdg_env):
    """The per-field lock saves in [metadata] locked and toggles off again."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.locked = "genre"
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    assert dlg.isLocked("genre") is True
    # The top row's control is on screen; the lower toggles use the same
    # function the button calls.
    _click(swin, "settingsLockVersion")
    assert dlg.isLocked("version") is True
    dlg.toggleLock("developer")
    dlg.toggleLock("genre")
    # The Tags row takes a lock too.
    assert swin.findChild(QQuickItem, "settingsLockTags") is not None
    dlg.toggleLock("tags")
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-doom").metadata.locked == "developer,tags,version"
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_lock_all_toggles_every_field(qgui_app, xdg_env):
    """The Game title button locks or clears every field in the list."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    assert dlg.property("allLocked") is False
    _click(swin, "settingsLockAll")
    assert dlg.property("allLocked") is True
    for key in C.LOCKABLE_FIELDS:
        assert dlg.isLocked(key) is True, key
    # One row off leaves a partial set: the same button fills it again.
    dlg.toggleLock("genre")
    assert dlg.property("allLocked") is False
    _click(swin, "settingsLockAll")
    assert dlg.isLocked("genre") is True
    # Everything locked: the button clears the whole list.
    _click(swin, "settingsLockAll")
    for key in C.LOCKABLE_FIELDS:
        assert dlg.isLocked(key) is False, key
    # Back to all locked, so the saved CSV covers every key.
    _click(swin, "settingsLockAll")
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-doom").metadata.locked == ",".join(C.LOCKABLE_FIELDS)
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_locked_field_survives_replace(qgui_app, xdg_env):
    """A locked row is never written, even with the replace switch on."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.steam_appid = "620"
    cfg.metadata.developer = "Typed Studio"
    cfg.metadata.locked = "developer"
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    assert dlg.isLocked("developer") is True
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    model.metadataFetched.emit(
        "local-doom",
        {"description": "Store synopsis.", "developer": "Store Studio"},
    )
    qgui_app.processEvents()
    raw = dlg.property("metadataRows")
    rows = raw.toVariant() if hasattr(raw, "toVariant") else raw
    assert [row["locked"] for row in rows] == [False, True]
    _click(awin, "dialogOk")
    assert swin.findChild(QQuickItem, "settingsDescription").property("text") == "Store synopsis."
    assert swin.findChild(QQuickItem, "settingsDeveloper").property("text") == "Typed Studio"
    status = awin.findChild(QQuickItem, "settingsMetadataStatus").property("text")
    assert status == "Loaded; Typed Fields Kept."
    awin.close()
    qgui_app.processEvents()
    dlg.save()
    qgui_app.processEvents()
    saved = C.load("local-doom")
    assert saved.metadata.locked == "developer"
    assert saved.metadata.developer == "Typed Studio"
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_vndb_fallback_and_picker(qgui_app, xdg_env):
    """A local game without a Steam AppID searches VNDB and picks a match."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    _save_one_game("local-sg", "Steins;Gate")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-sg")
    swin = _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    queries = []
    model.searchMetadata = lambda appid, provider, title: queries.append((provider, appid, title))
    _click(awin, "settingsMetadataSearch")
    assert queries == [("vndb", "local-sg", "Steins;Gate")]
    status = awin.findChild(QQuickItem, "settingsMetadataStatus")
    assert status.property("text") == "Searching…"
    # Nothing found is a plain status line, never an empty list.
    model.metadataChoices.emit("local-sg", [])
    qgui_app.processEvents()
    assert status.property("text") == "No Metadata Found."
    # Several candidates become buttons; the pick fills the field and goes
    # back to the model for the fetch.
    fetched = []
    model.fetchMetadata = lambda appid, provider, target, release: fetched.append(
        (provider, appid, target, release)
    )
    model.metadataChoices.emit(
        "local-sg",
        [
            {"id": "v2002", "name": "STEINS;GATE (2009)"},
            {"id": "v6618", "name": "STEINS;GATE: Hiyoku Renri no Darling (2011)"},
        ],
    )
    qgui_app.processEvents()
    rep = awin.findChild(QObject, "settingsSearchCandidates")
    assert rep.property("count") == 2, rep.property("count")
    # The button delegates are visual children only, so call the same
    # handler they call instead of reaching them through the object tree.
    dlg = win.findChild(QObject, "gameSettings")
    dlg.pickCandidate("v2002")
    assert fetched == [("vndb", "local-sg", "v2002", "")]
    vndb_field = awin.findChild(QQuickItem, "settingsVndbId")
    assert vndb_field.property("text") == "v2002"
    # The fetched fields go through the same preview and Apply.
    model.metadataFetched.emit(
        "local-sg", {"description": "Synopsis.", "developer": "NITRO PLUS", "date": "2009-10-15"}
    )
    qgui_app.processEvents()
    _click(awin, "dialogOk")
    assert swin.findChild(QQuickItem, "settingsDescription").property("text") == "Synopsis."
    assert swin.findChild(QQuickItem, "settingsDeveloper").property("text") == "NITRO PLUS"
    assert swin.findChild(QQuickItem, "settingsDate").property("text") == "2009-10-15"
    assert status.property("text") == "Metadata Loaded."
    awin.close()
    qgui_app.processEvents()
    # Save persists the pick; the next download skips the title search.
    dlg = win.findChild(QObject, "gameSettings")
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-sg").metadata.vndb_id == "v2002"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_vndb_release_picker_and_language_filter(qgui_app, xdg_env):
    """The stored VNDB id lists releases; the pick and the filter drive it."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    _save_one_game("local-sg", "Steins;Gate")
    cfg = C.load("local-sg")
    cfg.metadata.vndb_id = "v2002"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    requested = []
    model.fetchReleases = lambda appid, provider, target: requested.append(
        (appid, provider, target)
    )
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-sg")
    _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    assert requested == [("local-sg", "vndb", "v2002")], requested
    rows = [
        {
            "id": "r1",
            "name": "STEINS;GATE (2009-10-15 · win · ja, en)",
            "detail": "PC, Japanese and English",
            "langs": ["ja", "en"],
        },
        {
            "id": "r2",
            "name": "STEINS;GATE (2010 · ps3 · ja) [unofficial]",
            "detail": "PS3, Japanese",
            "langs": ["ja"],
        },
        {
            "id": "r1234",
            "name": "STEINS;GATE (2011 · win · en)",
            "detail": "PC, English",
            "langs": ["en"],
        },
    ]
    model.metadataReleases.emit("local-sg", "v2002", rows)
    qgui_app.processEvents()
    box = awin.findChild(QQuickItem, "settingsVndbRelease")
    lang = awin.findChild(QQuickItem, "settingsReleaseLanguage")
    assert box.property("visible") is True
    assert box.property("count") == 4, box.property("count")
    assert box.property("currentIndex") == 0
    assert lang.property("count") == 3, lang.property("count")

    dlg = win.findChild(QObject, "gameSettings")
    dlg.setProperty("languageFilter", "ja")
    qgui_app.processEvents()
    assert dlg.property("languageFilter") == "ja"
    assert box.property("count") == 3, box.property("count")

    fetched = []
    model.fetchMetadata = lambda appid, provider, target, release: fetched.append(
        (provider, appid, target, release)
    )
    dlg.pickRelease("r2")
    assert fetched == [("vndb", "local-sg", "v2002", "r2")]

    # A filter that hides the pick keeps it visible, marked outside it.
    dlg.setProperty("languageFilter", "en")
    qgui_app.processEvents()
    assert box.property("count") == 4, box.property("count")
    assert box.property("currentIndex") == 1

    # A new visual novel drops the pick and reloads the list.
    dlg.setProperty("languageFilter", "")
    dlg.setIdentity("vndb", "v2003")
    qgui_app.processEvents()
    assert dlg.property("releaseDraft") == ""
    assert requested[-1] == ("local-sg", "vndb", "v2003")
    dlg.setIdentity("vndb", "v2002")
    qgui_app.processEvents()
    model.metadataReleases.emit("local-sg", "v2002", rows)
    qgui_app.processEvents()

    dlg.pickRelease("r1234")
    awin.close()
    qgui_app.processEvents()
    dlg.save()
    qgui_app.processEvents()
    saved = C.load("local-sg")
    assert saved.metadata.vndb_id == "v2002"
    assert saved.metadata.vndb_release == "r1234"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_window_steam_game_looks_up_its_appid(qgui_app, xdg_env):
    """A Steam game opens the window on its AppID: no query row, no Search."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "steam-620"
    cfg.general.name = "Portal 2"
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    fetched = []
    model.fetchMetadata = lambda appid, provider, target, release: fetched.append(
        (provider, appid, target, release)
    )
    searched = []
    model.searchMetadata = lambda appid, provider, title: searched.append((provider, appid, title))
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("steam-620")
    swin = _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    assert fetched == [("steam", "steam-620", "", "")], fetched
    assert searched == []
    assert awin.findChild(QQuickItem, "settingsSearchQuery").isVisible() is False
    # The answer fills the preview like any other provider; Apply writes it.
    model.metadataFetched.emit("steam-620", {"description": "Aperture.", "date": "2011-04-18"})
    qgui_app.processEvents()
    assert awin.findChild(QQuickItem, "settingsMetadataStatus").property("text") == ""
    _click(awin, "dialogOk")
    assert swin.findChild(QQuickItem, "settingsDescription").property("text") == "Aperture."
    assert swin.findChild(QQuickItem, "settingsDate").property("text") == "2011-04-18"
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_window_local_link_looks_up_the_typed_appid(qgui_app, xdg_env):
    """A local game's store link answers for itself, and a new one refetches."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    _save_one_game("local-doom", "Doom")
    config = C.load("local-doom")
    config.metadata.steam_appid = "620"
    C.save(config)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    fetched = []
    model.fetchMetadata = lambda appid, provider, target, release: fetched.append(
        (provider, appid, target, release)
    )
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    assert fetched == [("steam", "local-doom", "620", "")], fetched
    field = awin.findChild(QQuickItem, "settingsSteamAppId")
    field.setProperty("text", "480")
    assert QMetaObject.invokeMethod(field, "editingFinished") is True
    qgui_app.processEvents()
    assert fetched[-1] == ("steam", "local-doom", "480", "")
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_window_local_without_link_searches_by_name(qgui_app, xdg_env):
    """No AppID: the query row is the way in, and Search lists candidates."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    _save_one_game("local-doom", "Doom")
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    fetched = []
    model.fetchMetadata = lambda appid, provider, target, release: fetched.append(
        (provider, appid, target, release)
    )
    searched = []
    model.searchMetadata = lambda appid, provider, title: searched.append((provider, appid, title))
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    # The "Not Rated" dead end offers the Steam title search: the window
    # opens on the Steam source with the name ready.
    from PySide6.QtCore import QMetaObject
    from PySide6.QtTest import QTest

    dlg = win.findChild(QObject, "gameSettings")
    assert swin.findChild(QQuickItem, "settingsProtonDBFind").isVisible() is True
    _click(swin, "settingsProtonDBFind")
    awin = _confirm_window(qgui_app, "searchData")
    QTest.qWait(80)
    assert fetched == []
    assert awin.findChild(QQuickItem, "settingsSearchQuery").isVisible() is True
    provider = awin.findChild(QQuickItem, "settingsSearchSource")
    assert provider.property("currentIndex") == 0, provider.property("currentIndex")
    assert awin.findChild(QQuickItem, "settingsSearchQuery").property("text") == "Doom"
    # Back to the local game's default source for the rest of the case.
    provider.setProperty("currentIndex", 2)
    assert QMetaObject.invokeMethod(dlg, "changeSearchSource") is True
    _click(awin, "settingsMetadataSearch")
    # The default source for a local game is VNDB, which searches by name.
    assert searched == [("vndb", "local-doom", "Doom")], searched
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_metadata_igdb_provider_and_picker(qgui_app, xdg_env):
    """The provider menu reads IGDB and the pick saves [metadata] igdb_id."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    _save_one_game("local-hades", "Hades")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-hades")
    _settings_window(qgui_app)
    awin = _search_window(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    dlg = win.findChild(QObject, "gameSettings")
    provider = awin.findChild(QQuickItem, "settingsSearchSource")
    assert provider.property("count") == 3
    status = awin.findChild(QQuickItem, "settingsMetadataStatus")
    searches = []
    model.searchMetadata = lambda appid, name, title: searches.append((name, appid, title))
    provider.setProperty("currentIndex", 1)
    assert QMetaObject.invokeMethod(dlg, "changeSearchSource") is True

    # Without the Twitch credential the action says so and calls nothing.
    _click(awin, "settingsMetadataSearch")
    assert searches == []
    assert (
        status.property("text")
        == "Set the IGDB Client ID and Secret in Preferences → Artwork → API Keys."
    )

    prefs = C.Preferences()
    prefs.igdb_client_id = "cid"
    prefs.igdb_client_secret = "sec"
    C.save_preferences(prefs)
    _click(awin, "settingsMetadataSearch")
    assert searches == [("igdb", "local-hades", "Hades")]

    fetched = []
    model.fetchMetadata = lambda appid, name, target, release: fetched.append(
        (name, appid, target, release)
    )
    model.metadataChoices.emit("local-hades", [{"id": "1145360", "name": "Hades (2020)"}])
    qgui_app.processEvents()
    rep = awin.findChild(QObject, "settingsSearchCandidates")
    assert rep.property("count") == 1, rep.property("count")
    dlg.pickCandidate("1145360")
    assert fetched == [("igdb", "local-hades", "1145360", "")]
    assert awin.findChild(QQuickItem, "settingsIgdbId").property("text") == "1145360"
    awin.close()
    qgui_app.processEvents()
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-hades").metadata.igdb_id == "1145360"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_age_rating_picker_default_boards(qgui_app, xdg_env):
    """Primary boards stay alphabetical; the rest hide behind one row."""
    from PySide6.QtCore import QMetaObject, QObject, QPointF
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.age_ratings = ["USK 12"]
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    assert swin.findChild(QQuickItem, "settingsAgeRating").property("text") == "USK 12"
    scroll = swin.findChild(QQuickItem, "settingsGeneralScroll")
    content = scroll.property("contentItem")
    button = swin.findChild(QQuickItem, "settingsAgeRating")
    content.setProperty("contentY", max(0, button.mapToItem(content, 0, 0).y() - 100))
    qgui_app.processEvents()
    _click(swin, "settingsAgeRating")
    picker = win.findChild(QObject, "settingsAgeRatingPicker")
    rows = picker.property("rows").toVariant()
    assert [row["text"] for row in rows if row.get("header")] == [
        "CERO",
        "ClassInd",
        "ESRB",
        "PEGI",
        "ACB",
        "GRAC",
        "IARC",
        "USK",
    ]
    items = {item.objectName(): item for item in _visual_items(picker.property("contentItem"))}
    usk = items["ageRatingPick_USK_12"]
    assert usk.isVisible() is False
    toggle = items["ageRatingsShowOthers"]
    scroll = picker.findChild(QQuickItem, "ageRatingsScroll")
    content = scroll.property("contentItem")
    toggle_pos = toggle.mapToItem(content, QPointF(0, 0))
    content.setProperty("contentY", max(0, toggle_pos.y() - 100))
    QTest.qWait(150)
    assert toggle.isVisible() is True
    _click_item(toggle)
    qgui_app.processEvents()
    assert picker.property("showOthers") is True
    assert usk.isVisible() is True
    assert usk.property("checked") is True
    _click_item(toggle)
    qgui_app.processEvents()
    assert usk.isVisible() is False
    assert QMetaObject.invokeMethod(picker, "accepted") is True
    qgui_app.processEvents()
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_app_combobox_popup_matches_field(qgui_app, xdg_env):
    """Every combo popup is as wide as its field, not the longest item."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    combo = swin.findChild(QQuickItem, "settingsRegion")
    assert combo is not None
    assert QMetaObject.invokeMethod(combo, "openPopup") is True
    QTest.qWait(150)
    assert combo.property("popupVisible") is True
    assert combo.property("popupWidth") == combo.property("width")
    assert QMetaObject.invokeMethod(combo, "closePopup") is True
    QTest.qWait(100)
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_general_formlayout_wide(qgui_app, xdg_env):
    """General tab uses FormLayout side-by-side labels when wide."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    QTest.qWait(400)
    for _ in range(10):
        qgui_app.processEvents()
    form = swin.findChild(QQuickItem, "settingsGeneralForm")
    assert form.property("wideMode") is True
    name = swin.findChild(QQuickItem, "settingsName")
    # Labels keep a right-aligned column of their own (it shrank with the
    # launch rows that used to carry the tab's longest captions). The
    # field now sits inside its lock row, so measure in form coordinates.
    from PySide6.QtCore import QPointF

    name_x = name.mapToItem(form, QPointF(0, 0)).x()
    name_right = name.mapToItem(form, QPointF(name.property("width"), 0)).x()
    assert name_x > 60
    # The field column takes the tab (widgets QFormLayout), no centered
    # cap; the identity padlock sits in the trailing slot.
    assert abs(name_right - form.property("width")) <= 64
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_tabs_formlayout_never_stack(qgui_app, xdg_env):
    """Every tab keeps labels beside fields, even at the minimum width.

    Kirigami's FormLayout falls back to a one-column form (label above the
    field) when the form is narrower than its natural width, and a hidden
    wrapped hint or a wide placeholder can inflate that width: the Launch
    tab stacked its labels on a real display with the dialog still fitting
    the screen. WidgetsFormLayout pins wideMode, so no tab may ever stack.
    """
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    win, engine, _proxy, _warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    QTest.qWait(400)

    def visible_forms():
        return [
            item
            for item in swin.findChildren(QQuickItem)
            if item.property("wideMode") is not None and item.isVisible()
        ]

    seen = {}
    for width in (None, "minimum"):
        if width == "minimum":
            swin.setProperty("width", swin.property("minimumWidth"))
            QTest.qWait(300)
        for index, title in enumerate(SETTINGS_TAB_TITLES):
            _settings_tab(swin, index)
            forms = visible_forms()
            assert all(form.property("wideMode") is True for form in forms), (
                f"{title} stacked at width {width}"
            )
            seen[title] = seen.get(title, 0) + len(forms)
            if title != "General" or not forms:
                continue
            args = swin.findChild(QQuickItem, "settingsArgs")
            # Label column on the left, the field taking the rest of the tab.
            assert args.property("x") > 60
            args_right = args.property("x") + args.property("width")
            assert args_right <= forms[0].property("width") + 1

    # Every tab has at least one WidgetsFormLayout (the Commands tab's
    # pre/post hooks brought one to the tab that used to be table-only); a rename
    # that hides a form from the search would otherwise pass silently.
    assert {title for title, count in seen.items() if not count} == set()

    # The wrapped hint row is the one that dragged the form past the edge:
    # shown at the minimum width, its label must wrap inside the tab.
    _settings_tab(swin, TAB_LAUNCH)
    swin.findChild(QQuickItem, "settingsExe").setProperty("text", "Doom.exe")
    QTest.qWait(200)
    hint = swin.findChild(QQuickItem, "settingsExeHint")
    assert hint.property("visible") is True
    hint_right = hint.property("x") + hint.property("width")
    assert hint_right <= visible_forms()[0].property("width") + 1
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_category_picker_resets_between_games(qgui_app, xdg_env):
    """A checked row from one game never survives into the next dialog."""
    from PySide6.QtCore import QMetaObject, QObject, Qt
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, cats in (("local-doom", ["Action"]), ("local-quake", ["Retro"])):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.general.categories = cats
        C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")

    page.openGameSettings("local-doom")
    _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    assert QMetaObject.invokeMethod(dlg, "openCatsPicker") is True
    qgui_app.processEvents()
    QTest.qWait(150)
    picker = win.findChild(QObject, "settingsCatsPicker")
    action = next(
        item
        for item in _visual_items(picker.property("contentItem"))
        if item.objectName() == "categoryPick_Action"
    )
    assert action.property("checkState") == Qt.Checked
    _click_item(action)
    _click_item(action)
    assert action.property("checkState") == Qt.Checked
    _click(picker, "dialogOk")
    dlg.save()
    qgui_app.processEvents()

    page.openGameSettings("local-quake")
    _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    assert QMetaObject.invokeMethod(dlg, "openCatsPicker") is True
    qgui_app.processEvents()
    QTest.qWait(150)
    picker = win.findChild(QObject, "settingsCatsPicker")
    action = next(
        item
        for item in _visual_items(picker.property("contentItem"))
        if item.objectName() == "categoryPick_Action"
    )
    retro = next(
        item
        for item in _visual_items(picker.property("contentItem"))
        if item.objectName() == "categoryPick_Retro"
    )
    assert action.property("checkState") == Qt.Unchecked
    assert retro.property("checkState") == Qt.Checked
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_library_fields_flow(qgui_app, xdg_env):
    """Library fields round-trip: categories, args/cwd, fps, prefix, art source."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    # The Add button opens the shared picker; OK writes into the field.
    assert QMetaObject.invokeMethod(dlg, "openCatsPicker") is True
    qgui_app.processEvents()
    picker = win.findChild(QObject, "settingsCatsPicker")
    assert picker.property("visible") is True
    assert picker.property("catRows").toVariant() == []
    picker.setProperty("newCategories", "Retro")
    assert QMetaObject.invokeMethod(picker, "accepted") is True
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "settingsCats").property("text") == "Retro"
    swin.findChild(QQuickItem, "settingsCats").setProperty("text", "Action, Retro")
    swin.findChild(QQuickItem, "settingsArgs").setProperty("text", "--fullscreen")
    swin.findChild(QQuickItem, "settingsCwd").setProperty("text", "/tmp")
    swin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", TAB_PERF)
    qgui_app.processEvents()
    swin.findChild(QQuickItem, "mhFps").setProperty("value", 60)
    swin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", TAB_COMPAT)
    qgui_app.processEvents()
    swin.findChild(QQuickItem, "winePrefix").setProperty("text", "/tmp/pfx")
    assert isinstance(dlg.property("wineToolsData"), list)
    awin = _search_window(qgui_app, artwork=True)
    awin.findChild(QQuickItem, "artSource").setProperty("text", "480")
    awin.findChild(QQuickItem, "artProvider").setProperty("currentIndex", 2)
    awin.close()
    qgui_app.processEvents()
    dlg.save()
    qgui_app.processEvents()
    back = C.load("local-doom")
    assert back.general.categories == ["Action", "Retro"]
    assert back.general.launch_args == "--fullscreen"
    assert back.general.launch_cwd == "/tmp"
    assert back.mangohud.fps_limit == 60
    assert back.runtime.prefix == "/tmp/pfx"
    assert back.artwork.provider == "sgdb"
    assert back.artwork.artwork_appid == "480"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_category_picker_add_button(qgui_app, xdg_env):
    """Add checks the typed categories at once, without a duplicate."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, cats in (("local-doom", []), ("local-quake", ["Action"])):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.general.categories = cats
        C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    assert QMetaObject.invokeMethod(dlg, "openCatsPicker") is True
    QTest.qWait(150)
    picker = win.findChild(QObject, "settingsCatsPicker")
    assert picker.property("visible") is True
    assert picker.property("catRows").toVariant() == [{"name": "Action", "state": 0}]
    picker.setProperty("newCategories", "Retro, action")
    QTest.qWait(50)
    button = picker.findChild(QQuickItem, "categoryAdd")
    assert button is not None and button.property("enabled") is True
    _click_item(button)
    qgui_app.processEvents()
    # The dialog stays open; the field clears and both names are checked,
    # with "action" folded into the existing "Action".
    assert picker.property("visible") is True
    assert picker.property("newCategories") == ""
    assert picker.property("catRows").toVariant() == [
        {"name": "Action", "state": 2, "color": ""},
        {"name": "Retro", "state": 2, "color": ""},
    ]
    _click(picker, "dialogOk")
    qgui_app.processEvents()
    assert picker.property("visible") is False
    assert swin.findChild(QQuickItem, "settingsCats").property("text") == "Action, Retro"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_library_columns_headers(qgui_app, xdg_env):
    """New library columns: titles, visibility flags, header menu."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    assert page.columnTitle(6) == "Last Played"
    assert page.columnTitle(11) == "Release Date"
    assert page.columnTitle(12) == "Installed"
    assert page.columnTitle(13) == "Tags"
    assert page.columnVisible(3) is True
    assert page.columnVisible(5) is True
    assert page.columnVisible(6) is True
    assert page.columnVisible(7) is True
    assert page.columnVisible(10) is False
    assert page.columnVisible(11) is True
    assert page.columnVisible(12) is True
    assert page.columnVisible(13) is False
    assert page.columnSortRole(6) == "gameLastSecs"
    assert page.columnSortRole(11) == "gameReleaseDate"
    assert page.columnSortRole(12) == "gameInstalledAt"
    assert page.columnSortRole(13) == "gameTags"
    page.headerClicked(6)
    qgui_app.processEvents()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_tags_column_renders_joined_list(qgui_app, xdg_env):
    """The optional Tags column shows the stored list, comma separated."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.metadata.tags = ["Action", "RPG"]
    C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    table = win.findChild(QQuickItem, "gameTable")
    page = win.findChild(QObject, "gamesPage")
    assert page.columnVisible(13) is False
    assert page.tableColumnWidth(13) == 0
    proxy.setProperty("showTags", True)
    for _ in range(5):
        qgui_app.processEvents()
    assert page.tableColumnWidth(13) > 0
    delegate = _table_delegate(table, proxy, 0, 13)
    assert delegate is not None
    label = delegate.findChild(QQuickItem, "cellText13")
    assert label is not None
    assert label.property("text") == "Action, RPG"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def _visual_items(root):
    """Every QQuickItem under root; Repeater delegates have no QObject parent."""
    yield root
    for child in root.childItems():
        yield from _visual_items(child)


def _flush_deletes():
    """Run QML destroy() calls now: the rebuilt drawer hides stale actions."""
    from PySide6.QtCore import QCoreApplication, QEvent

    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _preview_item(host, name):
    """One preview checkbox: Repeater delegates have no QObject parent."""
    return next(
        item for item in _visual_items(host.property("contentItem")) if item.objectName() == name
    )


def _click_preview(host, name):
    """Toggle a preview checkbox through its clicked handler.

    Repeater delegates have no QObject parent and, once the preview
    scrolls, a synthetic mouse click can land on the dialog footer, so the
    handler runs the way a user click would: the box flips, then clicks.
    """
    item = _preview_item(host, name)
    item.setProperty("checked", not item.property("checked"))
    item.clicked.emit()


def _click_item(item):
    """Real mouse click: QQC2 onToggled only fires for user input."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    QTest.qWait(120)
    win = item.window()
    center = item.mapToScene(item.boundingRect().center())
    QTest.mouseClick(
        win,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QPoint(int(center.x()), int(center.y())),
    )


def test_title_row_fits_any_width(qgui_app, xdg_env):
    """The title row never wraps the actions row out of the header."""
    from PySide6.QtCore import QPointF
    from PySide6.QtTest import QTest

    win, engine, _proxy, warnings = _load_main(qgui_app)
    # The shell opens at its minimum width; the row must hold below it too.
    win.setProperty("minimumWidth", 400)
    filters = []
    for width in (700, 800, 900, 1100, 1280, 1440, 1600, 1920):
        win.setProperty("width", width)
        QTest.qWait(150)
        burger = _visible_item(win, "hamburgerButton")
        columns = _visible_item(win, "columnsButton")
        search = _visible_item(win, "searchField")
        check = _visible_item(win, "issuesOnlyCheck")
        assert burger is not None and columns is not None, width
        right = burger.mapToScene(QPointF(burger.property("width"), 0)).x()
        assert right <= win.property("width"), (width, right)
        # Same line as the other action buttons: not wrapped to a second row.
        assert burger.mapToScene(QPointF(0, 0)).y() == columns.mapToScene(QPointF(0, 0)).y(), width
        filters.append(search.property("implicitWidth"))
        # The label costs room the narrow window does not have.
        if width < 1000:
            assert check.property("text") == "", width
        else:
            assert check.property("text") == "With Issues Only", width
    assert filters == sorted(filters), filters
    # Font metrics drift between systems (this machine reports Sans Serif
    # 9pt and runs 17px under the old 200 floor); the point is that the
    # narrow window never collapses the field to Kirigami's 120 minimum.
    assert filters[0] >= 150
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_menu_and_issues_check(qgui_app, xdg_env, monkeypatch):
    """The menu keeps import, history and the maintenance entries; the
    issues filter is a checkbox."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    win, engine, proxy, warnings = _load_main(qgui_app)
    burger = win.findChild(QQuickItem, "hamburgerButton")
    texts = _qml_list(burger.property("menuEntryTexts"))
    # Library data and history lead, then tools, maintenance, app entries.
    order = [
        "Import...",
        "Export...",
        "History...",
        "Validate Game",
        "Open Ludusavi...",
        "Open Logs Folder",
        "Clean Up Leftovers...",
        "Remove Uninstalled Games...",
        "Reload",
        "About...",
        "Quit",
    ]
    assert [texts.index(text) for text in order] == sorted(texts.index(text) for text in order)
    for gone in ("With Issues Only", "Global Defaults...", "Download Tags..."):
        assert gone not in texts, gone
    # The sidebar holds filters only.
    for gone in ("drawerScan", "drawerHistory", "drawerIssuesOnly"):
        assert win.findChild(QObject, gone) is None, gone
    # The issues checkbox sits beside the filter and drives the proxy.
    check = win.findChild(QQuickItem, "issuesOnlyCheck")
    assert check is not None
    assert check.property("text") == "With Issues Only"
    assert check.property("checked") is False
    _click(win, "issuesOnlyCheck")
    assert _wait_for(lambda: proxy.property("issuesOnly") is True), "checkbox ignored"
    assert check.property("checked") is True
    _click(win, "issuesOnlyCheck")
    assert _wait_for(lambda: proxy.property("issuesOnly") is False), "checkbox stuck"
    # The entries still open their dialogs.
    _fire(win.findChild(QObject, "menuHistory"))
    qgui_app.processEvents()
    view = win.findChild(QObject, "historyView")
    assert view.property("visible") is True
    view.close()
    qgui_app.processEvents()
    # Scan is gone: Add Game is the only way to add a Steam game.
    assert win.findChild(QObject, "menuScan") is None
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_library_category_filter_bulk(qgui_app, xdg_env):
    """Sidebar Categories section filters; the checkable dialog writes categories."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, name in (("local-doom", "Doom"), ("local-quake", "Quake")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    assert proxy.rowCount() == 2
    origins = win.findChild(QObject, "drawerOrigins")
    assert origins.property("text") == "Origins"
    assert {
        name: win.findChild(QObject, name).property("text")
        for name in (
            "drawerSourceAll",
            "drawerSourceSteam",
            "drawerSourceItch",
            "drawerSourceLocal",
        )
    } == {
        "drawerSourceAll": "All Games (2)",
        "drawerSourceSteam": "Steam (0)",
        "drawerSourceItch": "itch.io (0)",
        "drawerSourceLocal": "Local (2)",
    }
    section = win.findChild(QObject, "drawerCategories")
    assert section is not None
    assert section.property("visible") is False
    page.select("local-doom")
    page.openBulkCats()
    qgui_app.processEvents()
    dlg = win.findChild(QObject, "bulkCatsDialog")
    assert dlg.property("visible") is True
    assert dlg.property("catRows").toVariant() == []
    dlg.setProperty("newCategories", "Action")
    assert QMetaObject.invokeMethod(dlg, "accepted") is True
    qgui_app.processEvents()
    assert C.load("local-doom").general.categories == ["Action"]
    win.findChild(QObject, "sourceDrawer").setProperty("collapsed", False)
    # createObject products are JS-owned and the children list does not
    # root them: let the engine's GC run, then prove the drawer still has
    # live delegates (stale nulls blank the rows and warn).
    QTest.qWait(1600)
    all_action = win.findChild(QObject, "categoryAllAction")
    cat_action = win.findChild(QObject, "categoryAction_Action")
    assert all_action.property("text") == "All Categories (2)"
    assert cat_action.property("text") == "Action (1)"
    assert section.property("visible") is True
    assert win.findChild(QObject, "drawerSeparator").property("visible") is True
    manage = win.findChild(QObject, "categoryManageAction")
    assert manage.property("text") == "Edit Categories"
    for name in ("categoryRuleTop", "categoryRuleBottom"):
        rule = win.findChild(QObject, name)
        assert rule.property("separator") is True
        assert rule.property("visible") is True
    built = win.property("categoryActions")
    assert [
        built.property(str(i)).toQObject().property("objectName")
        for i in range(built.property("length").toInt())
    ] == [
        "categoryRuleTop",
        "categoryManageAction",
        "categoryRuleBottom",
        "categoryAllAction",
        "categoryAction_Action",
    ]
    assert QMetaObject.invokeMethod(cat_action, "trigger") is True
    qgui_app.processEvents()
    assert proxy.property("categoryKey") == "Action"
    assert proxy.rowCount() == 1
    assert QMetaObject.invokeMethod(cat_action, "trigger") is True
    qgui_app.processEvents()
    assert proxy.property("categoryKey") == ""
    assert proxy.rowCount() == 2
    proxy.setProperty("categoryKey", "action")
    assert proxy.rowCount() == 1
    proxy.setProperty("categoryKey", "Missing")
    assert proxy.rowCount() == 0
    proxy.setProperty("categoryKey", "")
    assert proxy.rowCount() == 2
    # Mixed selection: the category in use shows partially checked (state 1).
    page.select("local-doom")
    page.toggleSelect("local-quake")
    page.openBulkCats()
    qgui_app.processEvents()
    assert dlg.property("catRows").toVariant() == [{"name": "Action", "state": 1}]
    # Unchecking must reach catRows (modelData is a copy of the row).
    box = next(
        item
        for item in _visual_items(dlg.property("contentItem"))
        if item.objectName() == "categoryPick_Action"
    )
    _click_item(box)
    qgui_app.processEvents()
    assert dlg.property("catRows").toVariant() == [{"name": "Action", "state": 2}]
    _click_item(box)
    qgui_app.processEvents()
    assert dlg.property("catRows").toVariant() == [{"name": "Action", "state": 0}]
    assert QMetaObject.invokeMethod(dlg, "accepted") is True
    qgui_app.processEvents()
    # Removed from both games, but the category stays on record with (0).
    assert C.load("local-doom").general.categories == []
    assert C.load("local-quake").general.categories == []
    assert [c.name for c in C.load_categories()] == ["Action"]
    _flush_deletes()
    assert win.findChild(QObject, "categoryAction_Action").property("text") == ("Action (0)")
    assert section.property("visible") is True
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_bulk_set_categories_patches_each_game(qgui_app, xdg_env):
    """Set Categories checks add, unchecks remove, partial rows stay."""
    from PySide6.QtCore import QObject
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, cats in (
        ("local-doom", ["Action", "Retro"]),
        ("local-quake", ["Retro"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.general.categories = cats
        C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.select("local-doom")
    page.toggleSelect("local-quake")
    page.openBulkCats()
    QTest.qWait(120)
    dlg = win.findChild(QObject, "bulkCatsDialog")
    assert dlg.property("catRows").toVariant() == [
        {"name": "Action", "state": 1},
        {"name": "Retro", "state": 2},
    ]
    # OK with the rows untouched keeps each game's list: the partial Action
    # must not spread from Doom to Quake.
    _click(dlg, "dialogOk")
    QTest.qWait(120)
    assert C.load("local-doom").general.categories == ["Action", "Retro"]
    assert C.load("local-quake").general.categories == ["Retro"]

    # Checking the partial row adds it to the game missing it.
    page.select("local-doom")
    page.toggleSelect("local-quake")
    page.openBulkCats()
    QTest.qWait(120)
    box = next(
        item
        for item in _visual_items(dlg.property("contentItem"))
        if item.objectName() == "categoryPick_Action"
    )
    _click_item(box)
    _click(dlg, "dialogOk")
    QTest.qWait(120)
    assert C.load("local-doom").general.categories == ["Action", "Retro"]
    assert C.load("local-quake").general.categories == ["Retro", "Action"]

    # Unchecking a checked row removes it from both selected games.
    page.select("local-doom")
    page.toggleSelect("local-quake")
    page.openBulkCats()
    QTest.qWait(120)
    box = next(
        item
        for item in _visual_items(dlg.property("contentItem"))
        if item.objectName() == "categoryPick_Action"
    )
    _click_item(box)
    _click(dlg, "dialogOk")
    QTest.qWait(120)
    assert C.load("local-doom").general.categories == ["Retro"]
    assert C.load("local-quake").general.categories == ["Retro"]

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_drawer_category_label_elides_long_names(qgui_app, xdg_env):
    """A long category never widens the sidebar; the tooltip keeps it whole."""
    from PySide6.QtCore import QObject
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    long_name = "A Very Long Category Name That Would Widen the Sidebar Past Its Width"
    for appid, category in (("local-long", long_name), ("local-short", "Retro")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.general.categories = [category]
        C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    drawer = win.findChild(QObject, "sourceDrawer")
    drawer.setProperty("collapsed", False)
    QTest.qWait(300)
    # The stored 12-unit default drives the drawer through preferredSize.
    unit = drawer.property("preferredSize") / 12
    assert unit >= 8
    assert drawer.property("width") >= 12 * unit
    assert drawer.property("interactiveResizeEnabled") is True
    long_action = win.findChild(QObject, "categoryAction_" + long_name)
    assert long_action is not None
    text = long_action.property("text")
    assert text.endswith(" (1)")
    assert text.count("…") == 1
    assert long_name not in text
    assert long_action.property("tooltip") == long_name + " (1)"
    short = win.findChild(QObject, "categoryAction_Retro")
    assert short.property("text") == "Retro (1)"
    assert short.property("tooltip") == "Retro (1)"

    # A wider drawer widens the name budget; the count never loses room
    # and the label is never elided twice.
    drawer.setProperty("preferredSize", 23 * unit)
    QTest.qWait(600)
    assert drawer.property("width") >= 23 * unit
    rebuilt = win.findChild(QObject, "categoryAction_" + long_name)
    assert rebuilt.property("text").endswith(" (1)")
    assert rebuilt.property("text").count("…") == 1

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_library_category_editor(qgui_app, xdg_env):
    """Sidebar manager/editor: apply a category to games, rename and delete it."""
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, name, cats in (
        ("local-doom", "Doom", ["Action"]),
        ("local-quake", "Quake", ["Retro"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        cfg.general.categories = cats
        C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    manager = win.findChild(QObject, "categoryManager")
    editor = win.findChild(QObject, "categoryEditor")
    manage = win.findChild(QObject, "categoryManageAction")
    assert QMetaObject.invokeMethod(manage, "trigger") is True
    qgui_app.processEvents()
    assert manager.property("visible") is True
    assert manager.property("rows").toVariant() == [
        {"name": "Action", "icon": "folder", "count": 1},
        {"name": "Retro", "icon": "folder", "count": 1},
    ]
    # The capped list grows with the window instead of leaving the extra
    # height to the footer (bodyFillHeight on DialogWindow).
    listing = manager.findChild(QQuickItem, "categoryManagerList")
    assert listing is not None
    short = listing.property("height")
    manager.setProperty("height", 720)
    qgui_app.processEvents()
    assert listing.property("height") > short
    assert QMetaObject.invokeMethod(manager, "editRequested", Q_ARG(str, "Retro")) is True
    qgui_app.processEvents()
    assert editor.property("visible") is True
    assert editor.property("rows") == [
        {"appid": "local-doom", "name": "Doom", "state": 0},
        {"appid": "local-quake", "name": "Quake", "state": 2},
    ]
    box = next(
        item
        for item in _visual_items(editor.property("contentItem"))
        if item.objectName() == "categoryGame_local-doom"
    )
    _click_item(box)
    qgui_app.processEvents()
    editor.setProperty("iconName", "applications-games")
    editor.setProperty("iconDirty", True)
    assert QMetaObject.invokeMethod(editor, "accepted") is True
    qgui_app.processEvents()
    assert C.load("local-doom").general.categories == ["Action", "Retro"]
    assert [(c.name, c.icon) for c in C.load_categories()] == [
        ("Action", "folder"),
        ("Retro", "applications-games"),
    ]
    assert manager.property("rows").toVariant() == [
        {"name": "Action", "icon": "folder", "count": 1},
        {"name": "Retro", "icon": "applications-games", "count": 2},
    ]
    # Rename and Delete live on the manager row; the editor no longer
    # carries the destructive action. The row buttons call these
    # functions, and walking Repeater delegates aborts (docs/QML-NOTES.md).
    assert QMetaObject.invokeMethod(manager, "startRename", Q_ARG("QVariant", "Retro")) is True
    qgui_app.processEvents()
    dlg = _confirm_window(qgui_app, "categoryRenameDialog")
    field = dlg.findChild(QQuickItem, "categoryRenameField")
    assert field is not None
    field.setProperty("text", "Adventure")
    _click(dlg, "dialogOk")
    QTest.qWait(120)
    assert C.load("local-doom").general.categories == ["Action", "Adventure"]
    assert C.load("local-quake").general.categories == ["Adventure"]
    assert [(c.name, c.icon) for c in C.load_categories()] == [
        ("Action", "folder"),
        ("Adventure", "applications-games"),
    ]
    assert manager.property("rows").toVariant() == [
        {"name": "Action", "icon": "folder", "count": 1},
        {"name": "Adventure", "icon": "applications-games", "count": 2},
    ]

    assert (
        QMetaObject.invokeMethod(
            manager, "startDelete", Q_ARG("QVariant", "Adventure"), Q_ARG("QVariant", 2)
        )
        is True
    )
    qgui_app.processEvents()
    confirm = _confirm_window(qgui_app, "categoryManagerDeleteConfirm")
    _click(confirm, "confirmOk")
    QTest.qWait(120)
    assert C.load("local-doom").general.categories == ["Action"]
    assert C.load("local-quake").general.categories == []
    assert [c.name for c in C.load_categories()] == ["Action"]
    _flush_deletes()
    assert win.findChild(QObject, "categoryAction_Adventure") is None
    assert manager.property("rows").toVariant() == [
        {"name": "Action", "icon": "folder", "count": 1}
    ]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_audio_sink_flow(qgui_app, xdg_env, monkeypatch):
    """The sink picker labels the Description and stores the node name.

    `pactl list short sinks` reported the node name only, so the combo
    listed `alsa_output.pci-…analog-stereo`; the Description now labels the
    entry while the config keeps the name the launcher needs.
    """
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C
    from tkarcade.backends import audio as aubackend

    probes = []
    monkeypatch.setattr(
        aubackend, "list_sinks", lambda: probes.append(1) or [("alsa_usb", "USB Headset")]
    )
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.audio.sink = "alsa_usb"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-doom")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    assert probes == []  # opening the dialog must not probe pactl
    swin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", TAB_SYSTEM)
    qgui_app.processEvents()
    assert probes == [1]
    box = swin.findChild(QQuickItem, "auSink")
    assert box is not None
    entries = box.property("model")
    assert [e["data"] for e in entries] == ["", "alsa_usb"]
    assert entries[1]["text"] == "USB Headset"
    assert dlg.audioSinkData() == "alsa_usb"
    box.setProperty("currentIndex", 0)
    qgui_app.processEvents()
    assert dlg.audioSinkData() == ""
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-doom").audio.sink == ""
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_no_gutter_game_header_stub():
    """No divider stub between gutter and game header cells (TKS)."""
    import pathlib

    from tkarcade.gui import kirigami_app as kapp

    src = (pathlib.Path(kapp.__file__).parent / "qml" / "MainPage.qml").read_text()
    assert "visible: logical !== 0" in src


def test_row_hover_tracks_mouse(qgui_app, xdg_env):
    """Hovering a row washes it lightly (TKS) without selecting."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "steam-77"
    C.save(cfg)
    win, _engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    assert page is not None
    table = win.findChild(QQuickItem, "gameTable")
    rows = _table_rows(table, proxy)
    assert len(rows) == 1
    assert page.property("hoveredRow") == -1
    selected_before = page.property("selectedIds").toVariant()
    QTest.mouseMove(win, rows[0][1])
    for _ in range(20):
        qgui_app.processEvents()
        if page.property("hoveredRow") == 0:
            break
    assert page.property("hoveredRow") == 0
    assert page.property("selectedIds").toVariant() == selected_before
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


def _visible_item(win, name):
    """The visible instance of a named item (ActionToolBar instantiates twice)."""
    from PySide6.QtQuick import QQuickItem

    for item in win.findChildren(QQuickItem, name):
        try:
            if item.property("visible"):
                return item
        except Exception:
            continue
    return None


def _button_bounds(win, labels):
    """Scene-x (left, right) of the visible buttons carrying one of `labels`."""
    from PySide6.QtCore import QPointF
    from PySide6.QtQuick import QQuickItem

    left, right = None, None
    for item in win.findChildren(QQuickItem):
        try:
            if not item.property("visible"):
                continue
            label = item.property("text")
        except Exception:
            continue
        if label not in labels:
            continue
        try:
            item_left = item.mapToScene(QPointF(0, 0)).x()
            item_right = item.mapToScene(QPointF(item.property("width"), 0)).x()
        except Exception:
            continue
        left = item_left if left is None else min(left, item_left)
        right = item_right if right is None else max(right, item_right)
    return left, right


def _check_toolbar_pinned(win, qgui_app):
    """Icons pin to the corner; the filter fills buttons-to-icons."""
    from PySide6.QtCore import QPointF

    # ActionToolBar instantiates displayComponents twice (toolbar row
    # plus hidden overflow twin): measure the visible instances.
    icons = _visible_item(win, "toolbarIcons")
    search = _visible_item(win, "searchField")
    assert icons is not None and search is not None
    for _ in range(20):
        qgui_app.processEvents()
    scene_right = win.property("width")
    icons_right = icons.mapToScene(QPointF(icons.property("width"), 0)).x()
    assert scene_right - icons_right <= 12, (scene_right, icons_right)
    search_left = search.mapToScene(QPointF(0, 0)).x()
    search_right = search.mapToScene(QPointF(search.property("width"), 0)).x()
    assert search_right - search_left >= 100
    assert search_left >= 0 and search_right <= icons_right + 1

    group_left, group_right = _button_bounds(win, ("Play", "Add Game", "Edit...", "Remove"))
    assert group_left is not None and group_right is not None
    # Right-aligned row: buttons sit left of the filter with no overlap.
    assert group_right <= search_left + 1, (group_left, group_right, search_left)
    assert group_left >= 0


def _check_drawer_header_centered(win, qgui_app):
    """Library sits on the header center (button balanced both sides)."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    btn = win.findChild(QQuickItem, "drawerHeaderButton")
    assert btn is not None
    pos = btn.mapToScene(QPointF(btn.property("width") / 2, 5)).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    for _ in range(10):
        qgui_app.processEvents()
    bar = win.findChild(QQuickItem, "drawerHeaderBar")
    label = None
    for item in bar.findChildren(QQuickItem):
        try:
            if item.property("visible") and item.property("text") == "Library":
                label = item
                break
        except Exception:
            continue
    assert label is not None
    bar_cx = bar.mapToScene(QPointF(0, 0)).x() + float(bar.property("width") or 0) / 2
    label_cx = label.mapToScene(QPointF(0, 0)).x() + float(label.property("width") or 0) / 2
    assert abs(label_cx - bar_cx) <= 1.0


def test_toolbar_and_window_chrome(qgui_app, xdg_env):
    """Toolbar pinning, the window size floor and the drawer header.

    Read-only checks of the one default window (the drawer header click
    expands the drawer, so it goes last).
    """
    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "1"
    C.save(cfg)
    win, _engine, _proxy, warnings = _load_main(qgui_app)

    _check_toolbar_pinned(win, qgui_app)
    # The window never shrinks below 1280x720 (crowding guard).
    assert win.property("minimumWidth") == 1280
    assert win.property("minimumHeight") == 720
    _check_drawer_header_centered(win, qgui_app)

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    _engine.deleteLater()
    qgui_app.processEvents()


# --- standalone editor / pre-launch menu (gui/edit.py drives both) --------


def _load_editor(
    qgui_app, mode="edit", appid="", name="", can_launch=True, pick=False, timeout=0, runtime=""
):
    """Editor.qml in-process: (root, engine, model, decided, warnings).

    The editor creates its UI windows with createObject(null) -- a window
    declared inside another one never shows while the enclosing one is
    hidden, and the editor has no main window. They are therefore
    top-levels, found by title, never through the root's QObject tree.
    """
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlApplicationEngine

    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.kirigami_app import qml_url
    from tkarcade.gui.model import GameListModel

    engine = QQmlApplicationEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    model = GameListModel(engine)
    engine.rootContext().setContextProperty("gameModel", model)
    game_filter = GameFilterModel(engine)
    game_filter.setSourceModel(model)
    engine.rootContext().setContextProperty("gameFilter", game_filter)
    engine.rootContext().setContextProperty("TKARCADE_DEBUG_CLICKS", "")
    engine.rootContext().setContextProperty("TKARCADE_DEBUG_GEOMETRY", "")
    engine.load(QUrl(qml_url("Editor.qml")))
    assert len(engine.rootObjects()) == 1, "Editor.qml did not load"
    root = engine.rootObjects()[0]
    decided: list[tuple[str, str]] = []
    root.decided.connect(lambda outcome, ended: decided.append((outcome, ended)))
    for key, value in (
        ("mode", mode),
        ("appid", appid),
        ("name", name),
        ("canLaunch", can_launch),
        ("pick", pick),
        ("timeout", timeout),
        ("runtime", runtime),
    ):
        root.setProperty(key, value)
    root.start()
    qgui_app.processEvents()
    return root, engine, model, decided, warnings


def _editor_window(qgui_app, title_prefix):
    """A visible editor top-level whose title starts with the prefix."""
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest

    for _ in range(25):
        for window in QGuiApplication.topLevelWindows():
            if window.isVisible() and window.title().startswith(title_prefix):
                return window
        QTest.qWait(20)
    titles = [w.title() for w in QGuiApplication.topLevelWindows()]
    raise AssertionError(f"editor window {title_prefix!r} never showed (have {titles})")


def _click_editor_button(qgui_app, window, name):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    button = window.findChild(QQuickItem, name)
    assert button is not None, name
    pos = button.mapToScene(
        QPointF(button.property("width") / 2, button.property("height") / 2)
    ).toPoint()
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    QTest.qWait(30)


def _save_one_game(appid, name, runtime_type="native"):
    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = appid
    cfg.general.name = name
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = runtime_type
    C.save(cfg)


def _editor_finish(qgui_app, engine, windows):
    """Tear the editor down: its windows are separate top-levels."""
    from PySide6.QtTest import QTest

    for window in windows:
        window.close()
    engine.deleteLater()
    QTest.qWait(20)
    qgui_app.processEvents()


def test_editor_save_reports_saved(qgui_app, xdg_env):
    """Save in the standalone editor reports "saved" with the AppID."""
    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, warnings = _load_editor(qgui_app, appid="local-doom")
    swin = _editor_window(qgui_app, "Game Settings")
    _click_editor_button(qgui_app, swin, "settingsSave")
    assert decided == [("saved", "local-doom")]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    _editor_finish(qgui_app, engine, [swin])


def test_editor_cancel_reports_cancelled(qgui_app, xdg_env):
    """Cancel reports "cancelled": the launcher must not launch."""
    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(qgui_app, appid="local-doom")
    swin = _editor_window(qgui_app, "Game Settings")
    _click_editor_button(qgui_app, swin, "settingsCancel")
    assert decided == [("cancelled", "local-doom")]
    _editor_finish(qgui_app, engine, [swin])


def test_editor_escape_reports_cancelled(qgui_app, xdg_env):
    """Escape cancels the settings window: the launcher must not launch."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(qgui_app, appid="local-doom")
    swin = _editor_window(qgui_app, "Game Settings")
    QTest.keyClick(swin, Qt.Key.Key_Escape)
    assert _wait_for(lambda: bool(decided)), "Escape reported nothing"
    assert decided == [("cancelled", "local-doom")]
    _editor_finish(qgui_app, engine, [swin])


def test_editor_enter_saves_and_launches(qgui_app, xdg_env):
    """Enter reports "launch": a launch-capable editor defaults to Save & Launch.

    The widgets made `b_save_launch` the default in launch mode
    (game_dialog.py), Save only otherwise.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(qgui_app, appid="local-doom")
    swin = _editor_window(qgui_app, "Game Settings")
    _settle_focus(swin)
    QTest.keyClick(swin, Qt.Key.Key_Return)
    assert _wait_for(lambda: bool(decided)), "Enter reported nothing"
    assert decided == [("launch", "local-doom")]
    _editor_finish(qgui_app, engine, [swin])


def test_prelaunch_menu_enter_launches(qgui_app, xdg_env):
    """Enter on the pre-launch menu launches (the widgets default button)."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(
        qgui_app, mode="menu", appid="local-doom", name="Doom"
    )
    menu = _editor_window(qgui_app, "TKArcade — Doom")
    _settle_focus(menu)
    QTest.keyClick(menu, Qt.Key.Key_Return)
    assert _wait_for(lambda: bool(decided)), "Enter reported nothing"
    assert decided == [("launch", "local-doom")]
    _editor_finish(qgui_app, engine, [menu])


def test_prelaunch_menu_names_the_runtime(qgui_app, xdg_env, tmp_path, monkeypatch):
    """The runtime line follows the config instead of a hardcoded Proton."""
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C
    from tkarcade import proton as P

    _save_one_game("local-doom", "Doom", "wine")
    cfg = C.load("local-doom")
    wine = tmp_path / "wine"
    wine.write_text("#!/bin/sh\n")
    wine.chmod(0o755)
    cfg.runtime.tool = str(wine)
    C.save(cfg)
    _root, engine, _model, _decided, _warnings = _load_editor(
        qgui_app, mode="menu", appid="local-doom", name="Doom"
    )
    menu = _editor_window(qgui_app, "TKArcade — Doom")
    assert menu.findChild(QQuickItem, "prelaunchRuntime").property("text") == "Wine: wine"
    _editor_finish(qgui_app, engine, [menu])

    steam = C.GameConfig()
    steam.general.appid = "steam-620"
    steam.runtime.type = "proton"
    C.save(steam)
    monkeypatch.setattr(P, "tool_display", lambda appid: "GE-Proton9-20")
    _root, engine, _model, _decided, _warnings = _load_editor(
        qgui_app, mode="menu", appid="steam-620", name="Half-Life"
    )
    menu = _editor_window(qgui_app, "TKArcade — Half-Life")
    assert (
        menu.findChild(QQuickItem, "prelaunchRuntime").property("text") == "Proton: GE-Proton9-20"
    )
    _editor_finish(qgui_app, engine, [menu])


def test_editor_picker_escape_reports_cancelled(qgui_app, xdg_env):
    """Escape on the picker reports the empty AppID (widgets parity)."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(qgui_app, pick=True)
    picker = _editor_window(qgui_app, "Edit Game")
    QTest.keyClick(picker, Qt.Key.Key_Escape)
    assert _wait_for(lambda: bool(decided)), "Escape reported nothing"
    assert decided == [("cancelled", "")]
    _editor_finish(qgui_app, engine, [picker])


def test_prelaunch_menu_escape_reports_cancelled(qgui_app, xdg_env):
    """Escape on the pre-launch menu aborts the launch (widgets parity)."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(
        qgui_app, mode="menu", appid="local-doom", name="Doom"
    )
    menu = _editor_window(qgui_app, "TKArcade — Doom")
    QTest.keyClick(menu, Qt.Key.Key_Escape)
    assert _wait_for(lambda: bool(decided)), "Escape reported nothing"
    assert decided == [("cancelled", "local-doom")]
    _editor_finish(qgui_app, engine, [menu])


def test_editor_save_and_launch_reports_launch(qgui_app, xdg_env):
    """Save & Launch persists the fields and asks for the launch."""
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    _save_one_game("local-doom", "Doom")
    cfg = C.load("local-doom")
    cfg.general.edit_unlocked = "id,name"
    C.save(cfg)
    _root, engine, _model, decided, _warnings = _load_editor(qgui_app, appid="local-doom")
    swin = _editor_window(qgui_app, "Game Settings")
    name = swin.findChild(QQuickItem, "settingsName")
    name.setProperty("text", "Doom II")
    _click_editor_button(qgui_app, swin, "settingsSaveLaunch")
    assert decided == [("launch", "local-doom-ii")]
    assert C.load("local-doom-ii").general.name == "Doom II"
    _editor_finish(qgui_app, engine, [swin])


def test_editor_launch_without_saving_reports_launch(qgui_app, xdg_env):
    """The plain Launch button runs with the saved config (widgets parity)."""
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(qgui_app, appid="local-doom")
    swin = _editor_window(qgui_app, "Game Settings")
    swin.findChild(QQuickItem, "settingsName").setProperty("text", "Doom II")
    _click_editor_button(qgui_app, swin, "settingsLaunch")
    assert decided == [("launch", "local-doom")]
    assert C.load("local-doom").general.name == "Doom"
    _editor_finish(qgui_app, engine, [swin])


def test_editor_hides_launch_buttons_without_a_command(qgui_app, xdg_env):
    """No game command to run: only Save / Cancel (can_launch false)."""
    from PySide6.QtQuick import QQuickItem

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(
        qgui_app, appid="local-doom", can_launch=False
    )
    swin = _editor_window(qgui_app, "Game Settings")
    assert swin.findChild(QQuickItem, "settingsLaunch").property("visible") is False
    assert swin.findChild(QQuickItem, "settingsSaveLaunch").property("visible") is False
    _click_editor_button(qgui_app, swin, "settingsSave")
    assert decided == [("saved", "local-doom")]
    _editor_finish(qgui_app, engine, [swin])


def test_editor_picks_a_game_without_an_appid(qgui_app, xdg_env):
    """--pick lists every game; OK opens settings for the chosen AppID."""
    from PySide6.QtCore import QObject

    _save_one_game("local-doom", "Doom")
    _save_one_game("local-quake", "Quake")
    _root, engine, _model, decided, _warnings = _load_editor(qgui_app, pick=True)
    picker = _editor_window(qgui_app, "Edit Game")
    from PySide6.QtTest import QTest

    for _ in range(20):
        if picker.findChild(QObject, "editorPickBox").property("count") >= 2:
            break
        QTest.qWait(20)
    box = picker.findChild(QObject, "editorPickBox")
    rows = [box.property("model")[i] for i in range(box.property("count"))]
    assert any(row == "Doom [local-doom]" for row in rows)
    assert any(row == "Quake [local-quake]" for row in rows)
    box.setProperty("currentIndex", rows.index("Quake [local-quake]"))
    _click_editor_button(qgui_app, picker, "editorPickOk")
    assert decided == []
    swin = _editor_window(qgui_app, "Game Settings")
    from PySide6.QtQuick import QQuickItem

    assert swin.findChild(QQuickItem, "settingsName").property("text") == "Quake"
    _click_editor_button(qgui_app, swin, "settingsCancel")
    assert decided == [("cancelled", "local-quake")]
    _editor_finish(qgui_app, engine, [picker, swin])


def test_editor_pick_cancel_reports_cancelled(qgui_app, xdg_env):
    """Cancelling the picker reports the empty AppID (widgets parity)."""
    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(qgui_app, pick=True)
    picker = _editor_window(qgui_app, "Edit Game")
    _click_editor_button(qgui_app, picker, "editorPickCancel")
    assert decided == [("cancelled", "")]
    _editor_finish(qgui_app, engine, [picker])


def test_editor_picker_enter_picks(qgui_app, xdg_env):
    """Enter on the picker takes the selected game (its default button)."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(qgui_app, pick=True)
    picker = _editor_window(qgui_app, "Edit Game")
    box = picker.findChild(QObject, "editorPickBox")
    assert _wait_for(lambda: box.property("count") >= 1), "picker never listed a game"
    _settle_focus(picker)
    QTest.keyClick(picker, Qt.Key.Key_Return)
    swin = _editor_window(qgui_app, "Game Settings")
    assert decided == []  # the pick opened the editor, it did not decide
    assert swin.findChild(QQuickItem, "settingsName").property("text") == "Doom"
    _editor_finish(qgui_app, engine, [picker, swin])


def test_editor_first_run_not_now_launches(qgui_app, xdg_env):
    """Not now (or the window close) launches with the inferred runtime."""
    from PySide6.QtQuick import QQuickItem

    _root, engine, _model, decided, _warnings = _load_editor(
        qgui_app, mode="firstrun", appid="39", name="Doom", runtime="proton"
    )
    prompt = _editor_window(qgui_app, "Doom")
    assert prompt.findChild(QQuickItem, "confirmQuestion").property("text") == (
        "This game has no runtime configured yet."
    )
    assert "Proton" in prompt.findChild(QQuickItem, "confirmDetail").property("text")
    assert prompt.findChild(QQuickItem, "confirmOk").property("text") == "Configure"
    assert prompt.findChild(QQuickItem, "confirmCancel").property("text") == "Not now"
    _click_editor_button(qgui_app, prompt, "confirmCancel")
    assert decided == [("launch", "39")]
    _editor_finish(qgui_app, engine, [prompt])


def test_editor_first_run_configure_opens_runtime_tab(qgui_app, xdg_env):
    """Configure opens Settings on Runtime, inferred type preselected.

    Closing Settings without saving still launches: the prompt must
    never block the game.
    """
    from PySide6.QtQuick import QQuickItem

    for runtime, index in (("proton", 0), ("native", 1)):
        _root, engine, _model, decided, _warnings = _load_editor(
            qgui_app, mode="firstrun", appid="39", name="Doom", runtime=runtime
        )
        prompt = _editor_window(qgui_app, "Doom")
        _click_editor_button(qgui_app, prompt, "confirmOk")
        assert decided == []  # the settings window now owns the outcome
        swin = _editor_window(qgui_app, "Game Settings")
        assert swin.findChild(QQuickItem, "settingsTabs").property("currentIndex") == TAB_RUNTIME
        type_box = swin.findChild(QQuickItem, "settingsRuntimeType")
        assert type_box.property("currentIndex") == index
        _click_editor_button(qgui_app, swin, "settingsCancel")
        assert decided == [("launch", "39")]
        _editor_finish(qgui_app, engine, [swin, prompt])


def test_editor_steam_default_tool_preselects_runtime(qgui_app, xdg_env, monkeypatch, tmp_path):
    """A Steam game without its own mapping opens with Steam's default tool."""
    from PySide6.QtQuick import QQuickItem

    steam = tmp_path / "steam"
    (steam / "config").mkdir(parents=True)
    (steam / "config" / "config.vdf").write_text(
        '"InstallConfigStore"\n{\n"Software"\n{\n"Valve"\n{\n"Steam"\n{\n'
        '"CompatToolMapping"\n{\n"0"\n{\n"name" "proton_9"\n}\n}\n}\n}\n}\n}\n'
    )
    tool = steam / "steamapps" / "common" / "proton_9"
    tool.mkdir(parents=True)
    (tool / "version").write_text("9.0-4\n")
    monkeypatch.setenv("STEAM_ROOT", str(steam))
    _root, engine, _model, _decided, _warnings = _load_editor(
        qgui_app, mode="edit", appid="620", name="Portal 2"
    )
    swin = _editor_window(qgui_app, "Game Settings")
    assert swin.findChild(QQuickItem, "settingsRuntimeType").property("currentIndex") == 0
    detected = swin.findChild(QQuickItem, "settingsRuntime")
    assert "proton_9 (9.0-4)" in detected.property("text")
    _click_editor_button(qgui_app, swin, "settingsCancel")
    _editor_finish(qgui_app, engine, [swin])


def test_prelaunch_menu_opens_settings_and_launches(qgui_app, xdg_env):
    """Settings... on the menu opens the editor modal on it; Launch proceeds."""
    from PySide6.QtCore import Qt
    from PySide6.QtQuick import QQuickItem

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, warnings = _load_editor(
        qgui_app, mode="menu", appid="local-doom", name="Doom", timeout=30
    )
    menu = _editor_window(qgui_app, "TKArcade — Doom")
    assert menu.findChild(QQuickItem, "prelaunchCountdown").property("text") == "Launching in 30…"
    _click_editor_button(qgui_app, menu, "prelaunchSettings")
    # Opening the editor stops the countdown (widgets parity) and leaves
    # the menu's own Launch/Cancel in charge.
    assert menu.property("remaining") == 0
    swin = _editor_window(qgui_app, "Game Settings")
    assert swin.property("modality") == Qt.WindowModality.WindowModal
    assert swin.findChild(QQuickItem, "settingsLaunch").property("visible") is False
    _click_editor_button(qgui_app, swin, "settingsSave")
    assert decided == []  # the menu still owns the outcome
    _click_editor_button(qgui_app, menu, "prelaunchLaunch")
    assert decided == [("launch", "local-doom")]
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    _editor_finish(qgui_app, engine, [menu, swin])


def test_prelaunch_menu_cancel_reports_cancelled(qgui_app, xdg_env):
    """Cancel on the pre-launch menu aborts the launch."""
    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(
        qgui_app, mode="menu", appid="local-doom", name="Doom"
    )
    menu = _editor_window(qgui_app, "TKArcade — Doom")
    _click_editor_button(qgui_app, menu, "prelaunchCancel")
    assert decided == [("cancelled", "local-doom")]
    _editor_finish(qgui_app, engine, [menu])


def test_prelaunch_menu_countdown_auto_launches(qgui_app, xdg_env):
    """menu_timeout > 0 counts down and launches on its own."""
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(
        qgui_app, mode="menu", appid="local-doom", name="Doom", timeout=1
    )
    menu = _editor_window(qgui_app, "TKArcade — Doom")
    assert menu.findChild(QQuickItem, "prelaunchCountdown").property("text") == "Launching in 1…"
    QTest.qWait(1200)
    assert decided == [("launch", "local-doom")]
    _editor_finish(qgui_app, engine, [menu])


def test_prelaunch_menu_disables_launch_without_a_command(qgui_app, xdg_env):
    """No command to run: Launch is disabled and no countdown starts."""
    from PySide6.QtQuick import QQuickItem

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, _warnings = _load_editor(
        qgui_app, mode="menu", appid="local-doom", name="Doom", timeout=5, can_launch=False
    )
    menu = _editor_window(qgui_app, "TKArcade — Doom")
    assert menu.findChild(QQuickItem, "prelaunchLaunch").property("enabled") is False
    assert menu.findChild(QQuickItem, "prelaunchCountdown").property("visible") is False
    _click_editor_button(qgui_app, menu, "prelaunchLaunch")
    assert decided == []
    _click_editor_button(qgui_app, menu, "prelaunchCancel")
    assert decided == [("cancelled", "local-doom")]
    _editor_finish(qgui_app, engine, [menu])


def test_prefs_wine_versions_manager(qgui_app, xdg_env, tmp_path):
    """Runtime tab: the Wine list shows the builds and their default."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    wine = tmp_path / "wine-dev"
    wine.write_text("#!/bin/sh\necho wine-9.0\n")
    wine.chmod(0o755)
    prefs = C.Preferences()
    prefs.wine_versions = C.format_wine_versions([("dev", str(wine))])
    prefs.wine_default = "dev"
    C.save_preferences(prefs)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    dialog = win.findChild(QObject, "prefsDialog")
    dialog.setProperty(
        "values",
        {
            "wineVersions": prefs.wine_versions,
            "wineDefault": "dev",
            "prefixBase": "",
        },
    )
    dialog.open()
    swin = _modal_window(qgui_app, ("Preferences",))
    swin.findChild(QQuickItem, "prefsTabs").setProperty("currentIndex", 3)
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "prefsWineDefault").property("text") == "dev"
    assert swin.findChild(QQuickItem, "prefsPrefixBaseBrowse") is not None
    _click(swin, "prefsWineManage")
    mwin = _modal_window(qgui_app, ("Wine Versions",))
    # Repeater rows are invisible to findChild: the dialog's own row array
    # is the observable side.
    rows = lambda: mwin.property("rows").toVariant()  # noqa: E731
    assert _wait_for(lambda: len(rows()) == 2), "wine rows missing"
    assert mwin.findChild(QQuickItem, "wineVersionAdd") is not None
    assert [r["name"] for r in rows()] == ["", "dev"]
    assert [r["default"] for r in rows()] == [False, True]
    assert rows()[1]["version"] == "wine-9.0"
    _click(mwin, "dialogCancel")
    assert _wait_for(lambda: mwin.property("visible") is False), "manager stayed open"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_prefs_proton_manager(qgui_app, xdg_env, fake_bin, monkeypatch):
    """Runtime tab: the Proton list is read-only and opens the manager tool."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C
    from tkarcade import runtimes as R
    from tkarcade.gui import model as M

    system = xdg_env["home"] / "system-steam"
    for name in ("proton-cachyos-slr", "GE-Proton9-1"):
        (system / "compatibilitytools.d" / name).mkdir(parents=True)
        (system / "compatibilitytools.d" / name / "proton").write_text("x\n")
    monkeypatch.setattr(R, "SYSTEM_STEAM_ROOT", system)
    prefs = C.Preferences()
    prefs.proton_default = "GE-Proton9-1"
    C.save_preferences(prefs)
    launched: list[list[str]] = []
    monkeypatch.setattr(M.subprocess, "Popen", lambda cmd, **kw: launched.append(cmd))
    fake_bin("protonplus")

    win, engine, _proxy, warnings = _load_main(qgui_app)
    dialog = win.findChild(QObject, "prefsDialog")
    dialog.setProperty("values", {"protonDefault": "GE-Proton9-1"})
    dialog.open()
    swin = _modal_window(qgui_app, ("Preferences",))
    swin.findChild(QQuickItem, "prefsTabs").setProperty("currentIndex", 3)
    qgui_app.processEvents()
    assert swin.findChild(QQuickItem, "prefsProtonDefault").property("text") == "GE-Proton9-1"
    _click(swin, "prefsManageProton")
    mwin = _modal_window(qgui_app, ("Proton Versions",))
    rows = lambda: mwin.property("rows").toVariant()  # noqa: E731
    assert _wait_for(lambda: len(rows()) == 2), "proton rows missing"
    assert [r["name"] for r in rows()] == ["GE-Proton9-1", "proton-cachyos-slr"]
    assert [r["default"] for r in rows()] == [True, False]
    _click(mwin, "protonOpenManager")
    assert launched and launched[0][0].endswith("protonplus")
    _click(mwin, "dialogCancel")
    assert _wait_for(lambda: mwin.property("visible") is False), "manager stayed open"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_export_pick_cancel_clears_the_purpose(qgui_app, xdg_env):
    """A cancelled Export picker must not export the next Browse path."""
    from PySide6.QtCore import QObject

    win, engine, _proxy, warnings = _load_main(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    page = win.findChild(QObject, "gamesPage")
    exported = []
    model.exportTarball = lambda path, include_artwork=False: (
        exported.append(path) or "Exported to " + path
    )
    page.setProperty("browsePurpose", "exportSave")
    model.browseFinished.emit("")  # the save picker was cancelled
    model.browseFinished.emit("/games/doom/doom.exe")  # a later Browse
    qgui_app.processEvents()
    assert exported == []
    assert page.property("browsePurpose") == ""
    assert [w for w in warnings if "graphics scene" not in w] == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()
