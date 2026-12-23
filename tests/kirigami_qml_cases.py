"""QML smoke: main.qml loads warning-free with a live model (offscreen)."""

import PySide6.QtQuickControls2  # noqa: F401 (registers QQC2 wrappers)
from kirigami_qml_helpers import (
    OFFSCREEN_NOISE,
    TAB_GENERAL,
    TAB_RUNTIME,
    TAB_SYSTEM,
    _card_play_button,
    _check_drawer_header_centered,
    _check_header_cell_tiling,
    _check_header_titles,
    _check_page_header_height,
    _check_toolbar_pinned,
    _check_view_shortcuts,
    _click,
    _click_item,
    _click_row,
    _column_cell_x,
    _confirm_window,
    _current_row,
    _delegate_rows,
    _fire,
    _load_main,
    _modal_window,
    _page_selected_ids,
    _qml_list,
    _rendered_names,
    _save_one_game,
    _selected_ids,
    _settings_tab,
    _settings_window,
    _settle_cards,
    _settle_focus,
    _standalone_component,
    _table_delegate,
    _table_rows,
    _visible_item,
    _visual_items,
    _wait_for,
)

from tkarcade import runtime_archives as archivesmod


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
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []

    root = engine.rootObjects()[0]
    table = root.findChild(QQuickItem, "gameTable")
    assert table is not None
    qgui_app.processEvents()
    assert game_filter.rowCount() == 1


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
            "gameHidden": False,
            "gameFavorite": False,
            "gameSection": 0,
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


def test_command_palette_searches_and_plays(qgui_app, xdg_env, monkeypatch):
    """Ctrl+K opens the palette; a game row plays, an action row is listed."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, name in (("local-doom", "Doom"), ("local-other", "Other")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        cfg.runtime.type = "native"
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    played = []
    monkeypatch.setattr(proxy.sourceModel(), "play", lambda gid: played.append(gid) or True)
    assert QMetaObject.invokeMethod(page, "openPalette")
    dlg = _modal_window(qgui_app, ("Command Palette",))
    QTest.qWait(120)
    search = dlg.findChild(QQuickItem, "paletteSearch")
    assert search is not None
    search.setProperty("text", "doom")
    QTest.qWait(80)
    results = list(dlg.property("results").toVariant())
    assert any(r["kind"] == "game" and r["id"] == "local-doom" for r in results)
    assert not any(r["kind"] == "game" and r["id"] == "local-other" for r in results)
    assert any(r["kind"] == "action" for r in results) is False
    assert QMetaObject.invokeMethod(dlg, "activateCurrent")
    assert played == ["local-doom"]
    assert _wait_for(lambda: dlg.isVisible() is False)

    assert QMetaObject.invokeMethod(page, "openPalette")
    dlg = _modal_window(qgui_app, ("Command Palette",))
    QTest.qWait(120)
    search = dlg.findChild(QQuickItem, "paletteSearch")
    search.setProperty("text", "pref")
    QTest.qWait(80)
    actions = [r for r in dlg.property("results").toVariant() if r["kind"] == "action"]
    assert any(r["id"] == "preferences" and r["label"] == "Preferences" for r in actions)
    _click(dlg, "dialogCancel")
    assert _wait_for(lambda: dlg.isVisible() is False)
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_views_popover_recent_save_and_manage(qgui_app, xdg_env):
    """Header Views popover applies Recent/saved views and saves the current filter."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C
    from tkarcade import xdg

    for appid, size, status, runtime in (
        ("local-alpha", "Doom", "playing", "wine"),
        ("local-beta", "Quake", "", "native"),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = size
        cfg.general.custom_executable = "/bin/true"
        cfg.metadata.status = status
        cfg.runtime.type = runtime
        C.save(cfg)
    xdg.log_file().parent.mkdir(parents=True, exist_ok=True)
    xdg.log_file().write_text(
        "2026-01-02T10:00:00 appid=local-alpha exit=0 dur=60 cmd=tkarcade\n",
        encoding="utf-8",
    )
    C.save_saved_views([C.SavedView(name="Wine", runtime="wine")])

    win, engine, proxy, warnings = _load_main(qgui_app)
    _click(win, "viewsButton")
    QTest.qWait(100)
    popup = win.findChild(QObject, "viewsPopup")
    assert popup is not None and popup.property("visible") is True
    items = {item.objectName(): item for item in _visual_items(popup.property("contentItem"))}
    assert "viewsRecent" in items and "viewsAdvanced" in items and "viewsSave" in items
    assert "viewsManage" in items and "viewsClear" in items

    saved = next(item for item in items.values() if item.objectName() == "viewsSaved_0")
    _click_item(saved)
    assert _wait_for(lambda: proxy.property("activeView") == "Wine")
    assert proxy.rowCount() == 1

    _click(win, "viewsButton")
    QTest.qWait(100)
    items = {item.objectName(): item for item in _visual_items(popup.property("contentItem"))}
    _click_item(items["viewsRecent"])
    assert _wait_for(lambda: proxy.property("activeView") == "__recent")
    assert proxy.property("historyOnly") is True
    assert proxy.rowCount() == 1
    assert proxy.property("librarySortRole") == "gameLastPlayed"
    assert proxy.property("librarySortDescending") is True

    _click(win, "viewsButton")
    QTest.qWait(100)
    items = {item.objectName(): item for item in _visual_items(popup.property("contentItem"))}
    _click_item(items["viewsSave"])
    sv = _confirm_window(qgui_app, "saveViewDialog")
    sv.findChild(QQuickItem, "saveViewName").setProperty("text", "Recent Only")
    _click(sv, "dialogOk")
    assert _wait_for(
        lambda: any(
            row["name"] == "Recent Only"
            for row in engine.rootContext().contextProperty("gameModel").savedViews()
        )
    )
    assert _wait_for(lambda: proxy.property("activeView") == "Recent Only")

    _click(win, "viewsButton")
    QTest.qWait(100)
    items = {item.objectName(): item for item in _visual_items(popup.property("contentItem"))}
    _click_item(items["viewsManage"])
    manager = _confirm_window(qgui_app, "viewsManager")
    assert any(
        item.objectName().startswith("viewApply_") for item in _visual_items(manager.contentItem())
    )
    manager.close()

    _click(win, "viewsButton")
    QTest.qWait(100)
    items = {item.objectName(): item for item in _visual_items(popup.property("contentItem"))}
    _click_item(items["viewsAdvanced"])
    fd = _confirm_window(qgui_app, "filterDialog")
    fd.findChild(QQuickItem, "filterStatus").setProperty("currentIndex", 1)  # Playing
    fd.findChild(QQuickItem, "filterRuntime").setProperty("currentIndex", 2)  # Wine
    _click(fd, "dialogOk")
    assert _wait_for(
        lambda: proxy.property("statusKey") == "playing" and proxy.property("runtimeKey") == "wine"
    )
    assert proxy.property("activeView") == ""
    assert proxy.rowCount() == 1

    _click(win, "viewsButton")
    QTest.qWait(100)
    items = {item.objectName(): item for item in _visual_items(popup.property("contentItem"))}
    _click_item(items["viewsClear"])
    assert _wait_for(lambda: proxy.property("statusKey") == "" and proxy.rowCount() == 2)
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()
    real = [w for w in warnings if not any(n in w for n in OFFSCREEN_NOISE)]
    assert real == []


def test_collections_dialog_imports_selected(qgui_app, xdg_env, monkeypatch):
    """Import Collections lists configured-source collections and adds the checked one."""
    from PySide6.QtCore import QObject
    from PySide6.QtTest import QTest

    from tkarcade import config as C
    from tkarcade import itch as I
    from tkarcade import steam as S

    steam = C.GameConfig()
    steam.general.appid = "steam-570"
    steam.general.name = "Steam Game"
    steam.runtime.type = "proton"
    C.save(steam)
    itch = C.GameConfig()
    itch.general.appid = "itch-cozy"
    itch.general.name = "Cozy"
    itch.store.kind = "itch"
    itch.store.id = "101"
    C.save(itch)
    monkeypatch.setattr(
        S,
        "list_collections",
        lambda: ([S.SteamCollection("RPG", ["570", "999"])], ""),
    )
    monkeypatch.setattr(
        I,
        "list_collections",
        lambda: ([I.ItchCollection("7", "Cozy Games", ["101"])], ""),
    )
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openCollectionsDialog()
    dlg = _confirm_window(qgui_app, "collectionsDialog")
    choices = {
        item.objectName(): item
        for item in _visual_items(dlg.contentItem())
        if item.objectName().startswith("collectionChoice_")
    }
    assert len(choices) == 2
    _click_item(choices["collectionChoice_0"])
    assert _wait_for(lambda: dlg.property("acceptEnabled") is True)
    _click(dlg, "dialogOk")
    assert _wait_for(
        lambda: (
            C.load_imported_collections()
            == [C.ImportedCollection("steam:rpg", "RPG", "steam", ["570", "999"])]
        )
    )
    assert C.load("steam-570").general.categories == []
    assert C.load("itch-cozy").general.categories == []

    # The imported collection appears in Views and filters the library.
    _click(win, "viewsButton")
    QTest.qWait(100)
    popup = win.findChild(QObject, "viewsPopup")
    items = {item.objectName(): item for item in _visual_items(popup.property("contentItem"))}
    assert "viewsCollection_0" in items and "viewsCollectionRemove_0" in items
    assert "viewsCollectionRefresh_0" in items and "viewsImportCollections" in items
    _click_item(items["viewsCollection_0"])
    assert _wait_for(lambda: proxy.property("collectionKey") == "steam:rpg")
    assert proxy.rowCount() == 1

    # Removing directly from the Views row clears the active filter too.
    _click(win, "viewsButton")
    QTest.qWait(100)
    items = {item.objectName(): item for item in _visual_items(popup.property("contentItem"))}
    _click_item(items["viewsCollectionRemove_0"])
    assert _wait_for(lambda: C.load_imported_collections() == [])
    assert _wait_for(lambda: proxy.property("collectionKey") == "")
    assert proxy.rowCount() == 2
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()
    real = [w for w in warnings if not any(n in w for n in OFFSCREEN_NOISE)]
    assert real == []


def test_bulk_edit_dialog_applies_fields(qgui_app, xdg_env):
    """Bulk Edit sets only the checked fields on the selection."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-bulk"
    cfg.general.name = "Bulk"
    cfg.metadata.status = "not_played"
    cfg.metadata.region = "us"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.select("local-bulk")
    page.openGameMenu("local-bulk")
    qgui_app.processEvents()
    entry = win.findChild(QObject, "menuBulkEdit")
    assert entry is not None
    _fire(entry)
    dlg = _modal_window(qgui_app, ("Bulk Edit",))
    QTest.qWait(120)
    dlg.findChild(QQuickItem, "bulkEditStatusCheck").setProperty("checked", True)
    dlg.findChild(QQuickItem, "bulkEditStatus").setProperty("currentIndex", 8)  # Playing
    dlg.findChild(QQuickItem, "bulkEditRegionCheck").setProperty("checked", True)
    dlg.findChild(QQuickItem, "bulkEditRegion").setProperty("currentIndex", 4)  # World
    dlg.findChild(QQuickItem, "bulkEditDevCheck").setProperty("checked", True)
    dlg.findChild(QQuickItem, "bulkEditDeveloper").setProperty("text", "Dev")
    QTest.qWait(60)
    _click(dlg, "dialogOk")
    assert _wait_for(lambda: C.load("local-bulk").metadata.status == "playing")
    saved = C.load("local-bulk")
    assert saved.metadata.region == "world"
    assert saved.metadata.developer == "Dev"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_set_runtime_bulk_dialog_and_steam_actions(qgui_app, xdg_env):
    """Set Runtime applies to a selection; Steam games show the launch actions."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    local = C.GameConfig()
    local.general.appid = "local-sr"
    local.general.name = "SR"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    steam = C.GameConfig()
    steam.general.appid = "steam-570"
    steam.general.name = "Dota"
    steam.runtime.type = "proton"
    C.save(steam)
    prefs = C.load_preferences()
    prefs.show_dependency_status = True
    C.save_preferences(prefs)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.select("local-sr")
    page.openGameMenu("local-sr")
    qgui_app.processEvents()
    entry = win.findChild(QObject, "menuSetRuntime")
    assert entry is not None and entry.property("visible") is True
    _fire(entry)
    dlg = _modal_window(qgui_app, ("Set Runtime",))
    QTest.qWait(120)
    runtime = dlg.findChild(QQuickItem, "bulkRuntimeType")
    assert runtime is not None
    runtime.setProperty("currentIndex", 2)  # Wine
    tool = dlg.findChild(QQuickItem, "bulkRuntimeTool")
    assert tool is not None and tool.property("visible") is True
    tool.setProperty("text", "/opt/wine/bin/wine")
    QTest.qWait(60)
    _click(dlg, "dialogOk")
    assert _wait_for(lambda: C.load("local-sr").runtime.type == "wine")
    saved = C.load("local-sr")
    assert saved.runtime.tool == "/opt/wine/bin/wine"

    page.openGameSettings("steam-570")
    swin = _settings_window(qgui_app)
    QTest.qWait(120)
    install = swin.findChild(QQuickItem, "settingsSteamInstall")
    remove = swin.findChild(QQuickItem, "settingsSteamRemove")
    assert install is not None and remove is not None
    assert install.isVisible() is True and remove.isVisible() is True
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_launch_preview_dialog_and_diagnostics(qgui_app, xdg_env):
    """Preview Launch shows the built command; Copy Diagnostics copies text."""
    from PySide6.QtCore import QObject
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-prev"
    cfg.general.name = "Preview"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.select("local-prev")
    page.openGameMenu("local-prev")
    qgui_app.processEvents()
    entry = win.findChild(QObject, "menuPreviewLaunch")
    assert entry is not None
    _fire(entry)
    dlg = _modal_window(qgui_app, ("Launch Preview",))
    QTest.qWait(120)
    text = dlg.findChild(QObject, "launchPreviewText")
    assert text is not None
    body = text.property("text")
    assert "Game ID: local-prev" in body
    assert "Final:" in body and "/bin/true" in body
    _click(dlg, "dialogCancel")
    assert _wait_for(lambda: dlg.isVisible() is False), "preview stayed open"

    _fire(win.findChild(QObject, "menuCopyDiagnostics"))
    qgui_app.processEvents()
    notice = page.property("notice")
    assert "TKArcade " in notice or "Clipboard" in notice
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_context_menu_groups_in_order(qgui_app, xdg_env):
    """The menu keeps its groups in order with the destructive tail last."""
    from PySide6.QtCore import QObject

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.select("local-doom")
    page.openGameMenu("local-doom")
    qgui_app.processEvents()
    texts = [str(t) for t in page.property("gameMenuEntryTexts").toVariant()]
    assert texts == [
        "Play",
        "Terminate",
        "Edit Settings",
        "Apply Profile…",
        "Clone Settings To...",
        "Set Runtime…",
        "Change Game ID…",
        "Set Categories…",
        "Set Tags…",
        "Bulk Edit…",
        "Reset to Global Defaults",
        "Copy",
        "Open",
        "Preview Launch…",
        "Validate Game",
        "Download Metadata…",
        "Clear Shader Cache",
        "Clear History",
        "Shortcut…",
        "Export Selected Game…",
        "Version History…",
        "Hide Game",
        "Unhide Game",
        "Add to Favorites",
        "Remove Game",
    ]
    assert page.property("gameMenuOpen") is True
    # Both submenus start closed: they open only on hover/click.
    assert page.property("gameMenuCopyOpen") is False
    assert page.property("gameMenuOpenSubOpen") is False
    # Copy is a real submenu; its entries stay reachable by objectName.
    assert win.findChild(QObject, "menuCopyLaunch") is not None
    assert win.findChild(QObject, "menuCopyName") is not None
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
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
    assert item("menuCopyId").property("text") == "Copy Game ID"
    assert item("menuCopySteamAppId").property("text") == "Copy Steam AppID"
    # Items inside a closed submenu report visible == false (Qt propagates
    # the parent's hidden state), so origin rules are asserted through the
    # page properties that drive them plus the top-level entries.
    assert item("menuPrefix").property("text") == "Open Prefix Folder"
    assert item("menuPrefix").property("enabled") is False
    assert item("menuInstall").property("enabled") is False
    assert item("menuShader").property("visible") is True
    assert item("menuShader").property("enabled") is False
    assert page.property("menuProtonDBAppId") == "77"

    page.openGameMenu("local-doom")
    qgui_app.processEvents()
    assert page.property("menuIsSteam") is False
    assert page.property("menuInstall") == os.fspath(exe.parent)
    assert page.property("menuPrefixApplicable") is False
    assert item("menuInstall").property("enabled") is True
    assert item("menuPrefix").property("enabled") is False
    assert item("menuShader").property("visible") is False
    assert item("menuDesktopShortcut").property("visible") is True
    assert page.property("menuProtonDBAppId") == ""

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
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
            "webBrowser": "firefox",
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
    days = swin.findChild(QQuickItem, "prefsTrashDays")
    assert days is not None and days.property("to") == 3650
    assert swin.findChild(QQuickItem, "prefsImportBackupsInfo") is not None
    assert swin.findChild(QQuickItem, "prefsImportBackupsClear") is not None
    assert swin.findChild(QQuickItem, "prefsCacheInfo") is not None
    assert swin.findChild(QQuickItem, "prefsCacheBudgetMb") is not None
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
        "prefsWebBrowserSection",
        "prefsDownloadsSection",
    ):
        assert swin.findChild(QQuickItem, name) is not None
    browser = swin.findChild(QQuickItem, "prefsWebBrowser")
    assert browser is not None
    assert browser.property("text") == "firefox"
    game_start_tray = swin.findChild(QQuickItem, "prefsCloseToTrayOnGameStart")
    assert game_start_tray is not None
    assert game_start_tray.property("enabled") is False  # tray is off here
    browser.setProperty("text", "  /usr/bin/firefox  ")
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
    assert prefs.web_browser == "/usr/bin/firefox"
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


def test_library_backdrop_and_info_panel(qgui_app, xdg_env):
    """The display prefs draw the backdrop and the info panel art."""
    from PySide6.QtCore import QObject, QPointF, Qt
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
    cfg.metadata.description = "Rip and tear."
    cfg.metadata.developer = "id Software"
    cfg.metadata.genre = "FPS"
    cfg.metadata.date = "1993-12-10"
    cfg.metadata.status = "not_played"
    cfg.metadata.region = "eu"
    cfg.metadata.links = [{"name": "Wiki", "url": "https://example.org/doom"}]
    C.save(cfg)
    for kind in ("banner", "cover"):
        kind_path = artwork.grid_path("local-doom", kind)
        kind_path.parent.mkdir(parents=True, exist_ok=True)
        kind_pic = QImage(460, 215, QImage.Format.Format_ARGB32)
        kind_pic.fill(0xFFAA5522)
        assert kind_pic.save(str(kind_path))
    wide = artwork.grid_path("local-doom", "background")
    wide.parent.mkdir(parents=True, exist_ok=True)
    picture = QImage(960, 310, QImage.Format_ARGB32)
    picture.fill(0xFF336699)
    assert picture.save(str(wide))
    prefs = C.load_preferences()
    prefs.library_backdrop = True
    prefs.background_preview = True
    prefs.info_panel = True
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
    centre = QPointF(card.property("width") / 2, card.property("height") / 2)
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, card.mapToScene(centre).toPoint())
    # The sheet is lazy and appears only when the scheduled open fires.
    assert _wait_for(lambda: win.findChild(QObject, "gameInfoSheet") is not None)
    sheet = win.findChild(QObject, "gameInfoSheet")
    assert _wait_for(lambda: bool(sheet.property("opened"))), "info panel did not open"
    assert sheet.property("gameId") == "local-doom"
    preview = sheet.findChild(QQuickItem, "gameInfoBackground")
    assert preview is not None
    assert str(wide) in preview.property("source").toString()
    # The gallery thumbs and the Details-tab metadata ride along.
    desc = sheet.findChild(QQuickItem, "gameInfoDescription")
    assert desc is not None
    assert _wait_for(lambda: desc.property("text") == "Rip and tear.")
    cover = sheet.findChild(QQuickItem, "gameInfoCover")
    assert cover is not None
    # Seeded after the panel opened: the async load settles shortly.
    assert _wait_for(lambda: cover.parent().property("visible") is True)
    assert str(artwork.grid_path("local-doom", "cover")) in cover.property("source").toString()
    # Clicking a thumb opens the centered viewer on that art.
    from PySide6.QtCore import Qt as _Qt

    c = cover.mapToScene(QPointF(cover.property("width") / 2, cover.property("height") / 2))
    QTest.mouseClick(win, _Qt.LeftButton, _Qt.NoModifier, c.toPoint())
    viewer = win.findChild(QObject, "gameInfoViewer")
    assert viewer is not None
    assert _wait_for(lambda: bool(viewer.property("opened"))), "viewer did not open"
    vimg = viewer.findChild(QQuickItem, "gameInfoViewerImage")
    assert vimg is not None
    assert str(artwork.grid_path("local-doom", "cover")) in vimg.property("source").toString()
    QTest.keyClick(win, _Qt.Key.Key_Escape)
    assert _wait_for(lambda: not viewer.property("opened")), "viewer did not close on Escape"
    subtitle = sheet.findChild(QQuickItem, "gameInfoSubtitle")
    assert subtitle is not None and "Not Played" in subtitle.property("text")
    sheet.close()
    assert _wait_for(lambda: not sheet.property("opened"))
    QTest.qWait(500)  # the exit fade swallows clicks (docs/QML-NOTES.md)

    page.setProperty("viewMode", "list")
    qgui_app.processEvents()
    table = win.findChild(QQuickItem, "gameTable")
    name_cell = _table_delegate(table, _proxy, 0, 1)
    assert name_cell is not None
    name_label = name_cell.findChild(QQuickItem, "gameNameCell")
    assert name_label is not None and name_label.property("font").bold()
    centre = QPointF(name_cell.property("width") / 2, name_cell.property("height") / 2)
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, name_cell.mapToScene(centre).toPoint())
    assert _wait_for(lambda: bool(sheet.property("opened"))), (
        "info panel did not reopen from the list"
    )
    # Tags row opens the single-game tag picker.
    tags_btn = sheet.findChild(QQuickItem, "gameInfoTags")
    assert tags_btn is not None and tags_btn.property("visible") is True
    from PySide6.QtCore import QMetaObject

    # The button may sit below the sheet's fold; invoke the same
    # slot its onClicked calls.
    assert QMetaObject.invokeMethod(page, "openPanelTags")
    tags_dialog = win.findChild(QObject, "panelTagsDialog")
    assert tags_dialog is not None
    assert _wait_for(lambda: tags_dialog.property("visible") is True), (
        "panel tags picker did not open"
    )
    tags_dialog.close()
    assert _wait_for(lambda: tags_dialog.property("visible") is False)
    QTest.qWait(300)
    # Escape closes the panel itself.
    QTest.keyClick(win, Qt.Key.Key_Escape)
    assert _wait_for(lambda: not sheet.property("opened")), "Escape did not close the panel"
    QTest.qWait(300)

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
    # OFFSCREEN_NOISE also covers the sheet template's binding loop.
    real = [w for w in warnings if not any(n in w for n in OFFSCREEN_NOISE)]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_info_panel_hide_sizes_and_extras(qgui_app, xdg_env, tmp_path):
    """The panel toggles hidden, shows install/prefix sizes and extras."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    folder = tmp_path / "InfoGame"
    folder.mkdir()
    exe = folder / "run.sh"
    exe.write_bytes(b"x" * 1024)
    prefs = C.load_preferences()
    prefs.prefix_base = str(tmp_path / "prefixes")
    prefs.info_panel = True
    C.save_preferences(prefs)
    cfg = C.GameConfig()
    cfg.general.appid = "local-info"
    cfg.general.name = "Info Game"
    cfg.general.custom_executable = str(exe)
    cfg.general.installed_at = "2026-01-02T03:04:00"
    cfg.general.favorite = True
    cfg.runtime.type = "wine"
    cfg.runtime.prefix_name = "InfoGame"
    cfg.metadata.version = "1.0"
    C.save(cfg)
    prefix = tmp_path / "prefixes" / "local" / "InfoGame" / "drive_c"
    prefix.mkdir(parents=True)
    (prefix / "save.bin").write_bytes(b"x" * 2048)
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.select("local-info")
    table = win.findChild(QQuickItem, "gameTable")
    cell = _table_delegate(table, proxy, 0, 1)
    assert cell is not None
    badge = next(item for item in _visual_items(cell) if item.objectName() == "rowFavoriteBadge")
    color = badge.property("color")
    color_name = color.name() if hasattr(color, "name") else str(color)
    assert badge.property("visible") is True
    assert color_name.lower().startswith("#f5c542")
    page.openInfoPanel("local-info")
    sheet = win.findChild(QObject, "gameInfoSheet")
    assert sheet is not None
    assert _wait_for(lambda: bool(sheet.property("opened")))
    assert _wait_for(
        lambda: all(
            any(token in str(row[1]) for row in sheet.property("playRows").toVariant())
            for token in ("1.0 KB", "2.0 KB")
        ),
        limit=200,
    )
    rows = {row[0]: row for row in sheet.property("playRows").toVariant()}
    assert rows["Runtime"][1] == "Wine"
    assert str(folder) in rows["Install Folder"][1]
    assert rows["Install Folder"][3] != ""
    assert "2.0 KB" in rows["Prefix"][1]
    assert rows["Prefix"][3] != ""
    details = {row[0]: row[1] for row in sheet.property("detailRows").toVariant()}
    assert "2026-01-02" in details["Added"]
    hidden = sheet.findChild(QQuickItem, "infoHidden")
    assert hidden is not None and hidden.property("checked") is False
    _click(win, "infoHidden")
    assert _wait_for(lambda: C.load("local-info").general.hidden is True)
    assert _wait_for(lambda: not bool(sheet.property("opened")))
    real = [w for w in warnings if not any(n in w for n in OFFSCREEN_NOISE)]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_game_column_double_click_plays_without_panel(qgui_app, xdg_env, monkeypatch):
    """Panel on: double-click plays (no sheet); single click opens it delayed."""
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    prefs = C.load_preferences()
    prefs.info_panel = True
    C.save_preferences(prefs)

    win, engine, proxy, warnings = _load_main(qgui_app)
    played = []
    monkeypatch.setattr(proxy.sourceModel(), "play", lambda gid: played.append(gid) or True)
    page = win.findChild(QObject, "gamesPage")
    table = win.findChild(QQuickItem, "gameTable")
    cell = _table_delegate(table, proxy, 0, 1)
    label = cell.findChild(QQuickItem, "gameNameCell")
    assert label is not None
    center = label.mapToScene(
        QPointF(label.property("width") / 2, label.property("height") / 2)
    ).toPoint()

    QTest.mouseDClick(win, Qt.LeftButton, Qt.NoModifier, center)
    qgui_app.processEvents()
    assert played == ["local-doom"]
    sheet = win.findChild(QObject, "gameInfoSheet")
    assert sheet is None or not sheet.property("opened")

    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, center)
    qgui_app.processEvents()
    # Scheduled, not opened: the delay is what lets a double-click win.
    assert page.property("pendingInfoGid") == "local-doom"
    assert _wait_for(
        lambda: (
            (s := win.findChild(QObject, "gameInfoSheet")) is not None
            and bool(s.property("opened"))
        )
    ), "info panel did not open"
    sheet = win.findChild(QObject, "gameInfoSheet")
    assert sheet.property("gameId") == "local-doom"
    sheet.close()
    assert _wait_for(lambda: not sheet.property("opened"))
    QTest.qWait(500)  # the exit fade swallows clicks (docs/QML-NOTES.md)
    real = [w for w in warnings if not any(n in w for n in OFFSCREEN_NOISE)]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_toolbar_icon_buttons_have_tooltips(qgui_app, xdg_env):
    """Every icon-only toolbar button names itself on hover."""
    from PySide6.QtCore import QPointF
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    win, engine, _proxy, warnings = _load_main(qgui_app)
    expected = {
        "viewButton": "Switch Library View",
        "viewArrow": "View Options",
        "columnsButton": "Configure Columns",
        "infoPanelButton": "Game Info Panel",
        "defaultsButton": "Profiles",
        "prefsButton": "Preferences",
        "hamburgerButton": "More Actions",
    }
    for name, text in expected.items():
        btn = win.findChild(QQuickItem, name)
        assert btn is not None, name
        from PySide6.QtCore import QObject

        tip = btn.findChild(QObject, name + "Tip")
        assert tip is not None and tip.property("text") == text, name
        center = btn.mapToScene(
            QPointF(btn.property("width") / 2, btn.property("height") / 2)
        ).toPoint()
        QTest.mouseMove(win, center)
        assert _wait_for(lambda tip=tip: bool(tip.property("visible"))), name
    QTest.mouseMove(win, QPointF(2, 2).toPoint())
    real = [w for w in warnings if not any(n in w for n in OFFSCREEN_NOISE)]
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
    browser = swin.findChild(QQuickItem, "prefsWebBrowser")
    assert browser is not None
    assert browser.property("text") == ""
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

    monkeypatch.setattr(
        archivesmod,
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

    long_tag = "v3.1.1-rc1-long-prerelease-build-name-for-the-elision-check-and-more-text"
    monkeypatch.setattr(
        archivesmod,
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
    assert _wait_for(lambda: proxy.rowCount() == 2), "issues filter never narrowed"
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
    assert _wait_for(
        lambda: [badge.property("visible") for badge in badges] == [True, False, True]
    ), "issue badges never appeared"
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
    assert _wait_for(
        lambda: [badge.property("visible") for badge in card_badges] == [True, False, True]
    ), "card issue badges never appeared"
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
    assert badge is not None
    assert _wait_for(lambda: badge.property("visible") is True), "issue badge never appeared"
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
    assert card_badge is not None
    assert _wait_for(lambda: card_badge.property("visible") is True), "card badge never appeared"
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
    # Escape: first press clears the text (focus stays), second drops it.
    search_field = focus
    for ch in "doom":
        QTest.keyClick(win, getattr(Qt.Key, f"Key_{ch.upper()}"))
    assert search_field.property("text") == "doom"
    QTest.keyClick(win, Qt.Key.Key_Escape)
    assert search_field.property("text") == ""
    assert win.property("activeFocusItem") is search_field
    QTest.keyClick(win, Qt.Key.Key_Escape)
    qgui_app.processEvents()
    assert win.property("activeFocusItem") is not search_field
    # Focus lands back on the table: arrows navigate again.
    focus = win.property("activeFocusItem")
    assert focus is not None and focus.objectName() == "gameTable"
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


def test_window_title_shows_version_and_running_game(qgui_app, xdg_env, monkeypatch):
    """Window title names the version and running games."""
    from tkarcade import __version__
    from tkarcade.gui import launch_service

    _save_one_game("local-run", "Running")
    win, engine, proxy, warnings = _load_main(qgui_app)
    model = proxy.sourceModel()
    expected = f"TKArcade {__version__}"
    assert win.title() == expected
    record = {"local-run": {"appid": "local-run", "pid": 4242, "start": 7, "started": 0}}
    monkeypatch.setattr(launch_service, "load_running", lambda host: record)
    model._refresh_running()
    qgui_app.processEvents()
    running = f"{expected} — Running"
    assert _wait_for(lambda: win.title() == running)
    monkeypatch.setattr(launch_service, "load_running", lambda host: {})
    model._refresh_running()
    qgui_app.processEvents()
    assert _wait_for(lambda: win.title() == expected)
    real = [w for w in warnings if not any(n in w for n in OFFSCREEN_NOISE)]
    assert real == []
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
    tabs = dswin.findChild(QQuickItem, "settingsTabs")
    # Every profile window opens on Details (the first tab); for the
    # template it only explains what stays with the game.
    assert tabs.property("currentIndex") == TAB_GENERAL
    qgui_app.processEvents()
    assert dswin.findChild(QQuickItem, "settingsCats").isVisible() is False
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


def test_trash_dialog_restores_a_removed_game(qgui_app, xdg_env):
    """The hamburger lists trashed configs and Restore puts one back."""
    from PySide6.QtCore import QObject
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-keeper"
    cfg.general.name = "Keeper"
    C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    source = proxy.sourceModel()
    assert source.removeGames(["local-keeper"]) == ""
    assert not C.game_file("local-keeper").exists()
    entry = win.findChild(QObject, "menuRemovedGames")
    assert entry is not None
    _fire(entry)
    dlg = _modal_window(qgui_app, ("Removed Games",))
    QTest.qWait(120)
    qlist = dlg.findChild(QObject, "trashList")
    button = next(
        (
            child
            for row in qlist.childItems()
            for child in row.childItems()
            if child.objectName() == "trashRestore0"
        ),
        None,
    )
    assert button is not None
    _click_item(button)
    assert _wait_for(lambda: C.game_file("local-keeper").is_file())
    assert C.load("local-keeper").general.name == "Keeper"
    QTest.qWait(120)
    assert _wait_for(lambda: dlg.isVisible() is False), "trash dialog kept open"
    # Nothing left to restore: the menu reports instead of opening.
    _fire(entry)
    qgui_app.processEvents()
    assert "No Removed Games in the Trash." in page.property("notice")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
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
    # Views joins the icon-only header controls, costing one icon width.
    assert filters[0] >= 130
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


def test_info_panel_keyboard(qgui_app, xdg_env):
    """Panel keys: Down walks games, viewer arrows cycle art, Esc layers."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtGui import QImage
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import artwork as artmod
    from tkarcade import config as C

    prefs = C.Preferences()
    prefs.info_panel = True
    prefs.background_preview = True
    C.save_preferences(prefs)
    for i, name in enumerate(("Alpha", "Beta", "Gamma")):
        cfg = C.GameConfig()
        cfg.general.appid = f"local-g{i}"
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        cfg.runtime.type = "native"
        C.save(cfg)
    for kind in ("banner", "cover", "background"):
        path = artmod.grid_path("local-g0", kind)
        path.parent.mkdir(parents=True, exist_ok=True)
        pic = QImage(460, 215, QImage.Format.Format_ARGB32)
        pic.fill(0xFF336699)
        assert pic.save(str(path))

    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    table = win.findChild(QQuickItem, "gameTable")
    cell = _table_delegate(table, proxy, 0, 1)
    assert cell is not None
    _click_item(cell)
    # The sheet is lazy and appears only when the scheduled open fires.
    assert _wait_for(lambda: win.findChild(QObject, "gameInfoSheet") is not None)
    sheet = win.findChild(QObject, "gameInfoSheet")
    assert _wait_for(lambda: bool(sheet.property("opened")))
    assert sheet.property("gameId") == "local-g0"

    # Down walks to the next game and the panel follows.
    QTest.keyClick(win, Qt.Key.Key_Down)
    assert _wait_for(lambda: sheet.property("gameId") == "local-g1")
    assert _page_selected_ids(page) == ["local-g1"]

    # Open the viewer on the cover thumb (now game 1: no art there,
    # so go back to game 0 first through its thumb exists only there).
    QTest.keyClick(win, Qt.Key.Key_Up)
    assert _wait_for(lambda: sheet.property("gameId") == "local-g0")
    cover = sheet.findChild(QQuickItem, "gameInfoCover")
    assert cover is not None
    from kirigami_qml_helpers import _click_item as _ci

    _ci(cover)
    viewer = win.findChild(QObject, "gameInfoViewer")
    assert viewer is not None
    assert _wait_for(lambda: bool(viewer.property("opened"))), "viewer did not open"
    vimg = viewer.findChild(QQuickItem, "gameInfoViewerImage")
    src_cover = vimg.property("source").toString()
    assert "local-g0.png" in src_cover
    # Right cycles to the next art (background), Left back to cover.
    QTest.keyClick(win, Qt.Key.Key_Right)
    assert _wait_for(lambda: "background" in vimg.property("source").toString())
    QTest.keyClick(win, Qt.Key.Key_Left)
    assert _wait_for(
        lambda: str(artmod.grid_path("local-g0", "cover")) in vimg.property("source").toString()
    )
    # Escape closes only the viewer; the panel stays open.
    QTest.keyClick(win, Qt.Key.Key_Escape)
    assert _wait_for(lambda: not viewer.property("opened")), "viewer did not close on Escape"
    assert sheet.property("opened") is True
    QTest.qWait(300)
    # Escape again closes the panel and hands focus to the table.
    QTest.keyClick(win, Qt.Key.Key_Escape)
    assert _wait_for(lambda: not sheet.property("opened")), "panel did not close on Escape"
    focus = win.property("activeFocusItem")
    assert focus is not None and focus.objectName() == "gameTable"
    # Arrows navigate the list again.
    QTest.keyClick(win, Qt.Key.Key_Down)
    QTest.qWait(120)
    assert _page_selected_ids(page) == ["local-g1"]
    real = [w for w in warnings if not any(n in w for n in OFFSCREEN_NOISE)]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_cards_keyboard_navigation(qgui_app, xdg_env):
    """Cards: arrows move the selection, Return opens the info panel."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    prefs = C.Preferences()
    prefs.info_panel = True
    C.save_preferences(prefs)
    for i in range(8):
        cfg = C.GameConfig()
        cfg.general.appid = f"local-c{i}"
        cfg.general.name = f"Card {i}"
        cfg.general.custom_executable = "/bin/true"
        cfg.runtime.type = "native"
        C.save(cfg)

    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.setProperty("viewMode", "cards")
    qgui_app.processEvents()
    layout = win.findChild(QQuickItem, "cardLayout")
    _settle_cards(qgui_app, layout)
    first = next(c for c in _delegate_rows(layout) if c.property("gameId") == "local-c0")
    _click_item(first)
    assert _page_selected_ids(page) == ["local-c0"]
    # The grid owns the keys once a card click handed it focus.
    from PySide6.QtCore import QMetaObject

    assert QMetaObject.invokeMethod(page, "restoreListFocus")
    QTest.keyClick(win, Qt.Key.Key_Right)
    assert _wait_for(lambda: _page_selected_ids(page) == ["local-c1"])
    cols = int(page.property("cardColumns"))
    QTest.keyClick(win, Qt.Key.Key_Down)
    QTest.qWait(300)
    _tbl = win.findChild(QQuickItem, "gameTable")
    assert _wait_for(lambda: _page_selected_ids(page) == [f"local-c{1 + cols}"])
    QTest.keyClick(win, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    sheet = win.findChild(QObject, "gameInfoSheet")
    assert sheet is not None
    assert _wait_for(lambda: bool(sheet.property("opened"))), "Return did not open the panel"
    assert sheet.property("gameId") == f"local-c{1 + cols}"
    real = [w for w in warnings if not any(n in w for n in OFFSCREEN_NOISE)]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_library_enter_shortcuts(qgui_app, xdg_env, monkeypatch):
    """Enter asks before playing; Ctrl+Enter edits; Shift+Enter panels."""
    from PySide6.QtCore import QObject, Qt, QUrl
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickItem, QQuickWindow
    from PySide6.QtTest import QTest

    from tkarcade import config as C
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.kirigami_app import qml_url
    from tkarcade.gui.model import GameListModel

    prefs = C.Preferences()
    prefs.info_panel = True
    C.save_preferences(prefs)
    cfg = C.GameConfig()
    cfg.general.appid = "local-alpha"
    cfg.general.name = "Alpha"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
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
    table.forceActiveFocus()
    qgui_app.processEvents()
    assert win.property("activeFocusItem") is table
    page = win.findChild(QObject, "gamesPage")
    assert page.property("primarySelected") == "local-alpha"

    # Enter asks first; cancelling must not play.
    QTest.keyClick(win, Qt.Key.Key_Return)
    confirm = win.findChild(QObject, "playConfirmDialog")
    assert confirm is not None
    assert _wait_for(lambda: confirm.property("visible") is True), "play confirm did not open"
    assert played == []
    QTest.keyClick(confirm, Qt.Key.Key_Escape)
    assert _wait_for(lambda: confirm.property("visible") is False)
    assert played == []

    # Accepting plays the selected game.
    table.forceActiveFocus()
    qgui_app.processEvents()
    QTest.keyClick(win, Qt.Key.Key_Return)
    assert _wait_for(lambda: confirm.property("visible") is True)
    _click(confirm, "confirmOk")
    assert _wait_for(lambda: played == ["local-alpha"])

    # Ctrl+Enter opens the settings; Ctrl+E aliases it.
    table.forceActiveFocus()
    QTest.keyClick(win, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    swin = _settings_window(qgui_app)
    assert swin is not None
    swin.close()
    qgui_app.processEvents()
    table.forceActiveFocus()
    QTest.keyClick(win, Qt.Key.Key_E, Qt.KeyboardModifier.ControlModifier)
    swin = _settings_window(qgui_app)
    assert swin is not None
    swin.close()
    qgui_app.processEvents()

    # Shift+Enter opens the info panel.
    table.forceActiveFocus()
    QTest.keyClick(win, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    sheet = win.findChild(QObject, "gameInfoSheet")
    assert sheet is not None
    assert _wait_for(lambda: bool(sheet.property("opened"))), "Shift+Enter did not open the panel"

    # F2 opens Change Game ID for a local game.
    table.forceActiveFocus()
    QTest.keyClick(win, Qt.Key.Key_F2)
    rename = win.findChild(QObject, "gameIdRenameDialog")
    assert rename is not None
    assert _wait_for(lambda: rename.property("visible") is True), "F2 did not open rename"

    real = [w for w in warnings if not any(n in w for n in OFFSCREEN_NOISE)]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_help_dialog(qgui_app, xdg_env):
    """F1 opens the Help window; Escape closes it."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-alpha"
    cfg.general.name = "Alpha"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    assert page is not None
    help_dialog = win.findChild(QObject, "helpDialog")
    assert help_dialog is not None
    assert help_dialog.property("visible") is False

    QTest.keyClick(win, Qt.Key.Key_F1)
    assert _wait_for(lambda: help_dialog.property("visible") is True), "F1 did not open Help"
    texts = [
        item.property("text")
        for item in help_dialog.findChildren(QQuickItem)
        if item.property("text")
    ]
    joined = "\n".join(str(t) for t in texts)
    assert "keeps Steam, itch.io and local games" in joined
    # Shortcut rows are Repeater delegates (lazy offscreen): the
    # source tables are the contract.
    keys = [row[0] for row in help_dialog.property("libraryShortcuts").toVariant()]
    assert "Ctrl+F" in keys and "Shift+Enter or Space" in keys and "F1" in keys
    assert "Ctrl+S" in keys
    panel_keys = [row[0] for row in help_dialog.property("panelShortcuts").toVariant()]
    assert "Tab / Shift+Tab" in panel_keys
    close_btn = help_dialog.findChild(QObject, "helpClose")
    assert close_btn is not None
    docs_btn = help_dialog.findChild(QObject, "helpDocs")
    assert docs_btn is not None

    QTest.keyClick(help_dialog, Qt.Key.Key_Escape)
    assert _wait_for(lambda: help_dialog.property("visible") is False), "Escape did not close Help"
    QTest.qWait(200)
    real = [w for w in warnings if not any(n in w for n in OFFSCREEN_NOISE)]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()
