"""Shared helpers for the kirigami QML case files."""

import PySide6.QtQuickControls2  # noqa: F401 (registers QQC2 wrappers)

OFFSCREEN_NOISE = (
    "was not placed in the graphics scene",
    # Kirigami OverlaySheet template: its close-button margins loop
    # whenever a sheet with a header opens (upstream noise).
    'Binding loop detected for property "shortHeaderMargins"',
)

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


def _current_row(table):
    """The row the table's selection model calls current (-1 when none)."""
    cur = table.property("selectionModel").property("currentIndex")
    return cur.row() if cur is not None and cur.isValid() else -1


def _page_selected_ids(page):
    """`selectedIds` as a Python list (the property is a JS array)."""
    ids = page.property("selectedIds")
    return ids.toVariant() if hasattr(ids, "toVariant") else ids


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


def _settings_windows(qgui_app):
    """Every visible settings top-level window, primary or extra."""
    from PySide6.QtGui import QGuiApplication

    return [
        w
        for w in QGuiApplication.topLevelWindows()
        if w.isVisible() and w.objectName() == "gameSettings"
    ]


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
