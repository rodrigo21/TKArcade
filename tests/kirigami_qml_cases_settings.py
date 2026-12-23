"""QML game-settings dialog cases (split from kirigami_qml_cases.py)."""

import base64

import PySide6.QtQuickControls2  # noqa: F401 (registers QQC2 wrappers)
from kirigami_qml_helpers import (
    RUNTIME_ACTION_BUTTONS,
    SETTINGS_TAB_BODIES,
    SETTINGS_TAB_TITLES,
    TAB_COMMANDS,
    TAB_COMPAT,
    TAB_DISPLAY,
    TAB_GENERAL,
    TAB_LAUNCH,
    TAB_PERF,
    TAB_RUNTIME,
    TAB_SYSTEM,
    _check_dependency_box,
    _check_settings_sections,
    _check_settings_title_footer,
    _click,
    _click_editor_button,
    _click_item,
    _click_row,
    _confirm_window,
    _editor_finish,
    _editor_window,
    _fire,
    _hit_reaches,
    _load_editor,
    _load_main,
    _modal_window,
    _save_one_game,
    _search_window,
    _selected_ids,
    _settings_field_columns,
    _settings_tab,
    _settings_window,
    _settings_windows,
    _settle_focus,
    _table_rows,
    _vertical_bar,
    _visible_button_sizes,
    _visual_item,
    _wait_for,
)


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
    assert swin.property("modality") == Qt.WindowModality.NonModal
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
    swin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", 1)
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


def test_profile_editor_shares_age_ratings_and_region(qgui_app, xdg_env):
    """Named profiles edit Age Ratings and Region; Default hides them."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    profile = C.GameConfig()
    profile.runtime.type = "wine"
    profile.metadata.age_ratings = ["PEGI 18"]
    profile.metadata.region = "eu"
    C.save_global_profile("Story", profile)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    dlg.openProfiles("Story")
    swin = _modal_window(qgui_app, ("Profiles — Story",))
    QTest.qWait(120)
    # The window opens on Details (first tab) now.
    assert swin.findChild(QQuickItem, "settingsTabs").property("currentIndex") == 0
    assert swin.findChild(QQuickItem, "settingsProfileDetailsNote").property("visible") is True
    assert swin.findChild(QQuickItem, "settingsDeveloper").isVisible() is False
    assert swin.findChild(QQuickItem, "settingsName").isVisible() is False
    assert swin.findChild(QQuickItem, "settingsTags").isVisible() is False
    assert swin.findChild(QQuickItem, "settingsMetadataFetch").isVisible() is False
    cats = swin.findChild(QQuickItem, "settingsCats")
    assert cats.isVisible() is True
    cats.setProperty("text", "Puzzle")
    assert swin.findChild(QQuickItem, "settingsAgeRating").isVisible() is True
    assert swin.findChild(QQuickItem, "settingsAgeRating").property("text") == "PEGI 18"
    region = swin.findChild(QQuickItem, "settingsRegion")
    assert region.isVisible() is True
    region.setProperty("currentIndex", 4)  # World
    QTest.qWait(60)
    dlg.save()
    saved = C.load_global_profile("Story")
    assert saved.general.categories == ["Puzzle"]
    assert saved.metadata.age_ratings == ["PEGI 18"]
    assert saved.metadata.region == "world"

    dlg.openProfiles("Default")
    swin = _modal_window(qgui_app, ("Profiles — Default",))
    swin.findChild(QQuickItem, "settingsTabs").setProperty("currentIndex", 0)
    QTest.qWait(120)
    assert swin.findChild(QQuickItem, "settingsDefaultsDetailsNote").property("visible") is True
    assert swin.findChild(QQuickItem, "settingsInformation").property("visible") is False
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_apply_profile_lists_details_but_not_for_default(qgui_app, xdg_env):
    """Apply Profile offers Age Ratings and Region for named profiles only."""
    from PySide6.QtCore import QObject
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-details"
    cfg.general.name = "Details Game"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.region = "us"
    C.save(cfg)
    profile = C.GameConfig()
    profile.general.categories = ["Puzzle"]
    profile.metadata.age_ratings = ["ESRB M"]
    profile.metadata.region = "eu"
    C.save_global_profile("Rated", profile)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-details")
    swin = _settings_window(qgui_app)
    _click(swin, "settingsApplyProfile")
    awin = _modal_window(qgui_app, ("Apply Profile",))
    QTest.qWait(200)
    awin.setProperty("profileName", "Rated")
    awin.load()
    QTest.qWait(120)
    rows = {row["key"]: row for row in awin.property("rows")}
    assert rows["general.categories"]["changed"] is True
    assert rows["metadata.age_ratings"]["changed"] is True
    assert rows["metadata.region"]["profile"] == "eu"
    checked = awin.property("checkedKeys").toVariant()
    assert checked.get("general.categories") is True
    assert checked.get("metadata.region") is True
    assert checked.get("metadata.age_ratings") is True

    awin.setProperty("profileName", "Default")
    awin.load()
    QTest.qWait(80)
    keys = [row["key"] for row in awin.property("rows")]
    assert not any(key.startswith("metadata.") or key == "general.categories" for key in keys)

    awin.setProperty("profileName", "Rated")
    awin.load()
    QTest.qWait(80)
    awin.accepted.emit()
    assert _wait_for(lambda: C.load("local-details").metadata.region == "eu")
    saved = C.load("local-details")
    assert saved.general.categories == ["Puzzle"]
    assert saved.metadata.age_ratings == ["ESRB M"]
    assert saved.metadata.region == "eu"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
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


def test_settings_categories_sorted(qgui_app, xdg_env):
    """Categories show, pick and save alphabetically regardless of stored order."""
    from PySide6.QtCore import QMetaObject, QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-order"
    cfg.general.name = "Order"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.general.categories = ["Retro", "Puzzle", "Action"]
    C.save(cfg)
    other = C.GameConfig()
    other.general.appid = "local-other-cat"
    other.general.name = "Other"
    other.general.custom_executable = "/bin/true"
    other.runtime.type = "native"
    other.general.categories = ["Alpha"]
    C.save(other)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-order")
    swin = _settings_window(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    cats = swin.findChild(QQuickItem, "settingsCats")
    assert cats.property("text") == "Action, Puzzle, Retro"

    assert QMetaObject.invokeMethod(dlg, "openCatsPicker") is True
    QTest.qWait(150)
    picker = win.findChild(QObject, "settingsCatsPicker")
    assert picker.property("catRows").toVariant() == [
        {"name": "Action", "state": 2},
        {"name": "Alpha", "state": 0},
        {"name": "Puzzle", "state": 2},
        {"name": "Retro", "state": 2},
    ]
    picker.setProperty("newCategories", "Beta")
    assert QMetaObject.invokeMethod(picker, "accepted") is True
    qgui_app.processEvents()
    assert cats.property("text") == "Action, Beta, Puzzle, Retro"

    cats.setProperty("text", "Retro, Action, action")
    dlg.save()
    qgui_app.processEvents()
    assert C.load("local-order").general.categories == ["Action", "Retro"]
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


def test_editor_footer_fits_at_minimum_width(qgui_app, xdg_env):
    """Launch mode keeps Cancel inside the window at the minimum width."""
    from PySide6.QtCore import QPointF
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, _decided, _warnings = _load_editor(qgui_app, appid="local-doom")
    swin = _editor_window(qgui_app, "Game Settings")
    swin.setWidth(swin.minimumWidth())
    QTest.qWait(60)
    for name in (
        "settingsLaunch",
        "settingsSave",
        "settingsSaveLaunch",
        "settingsCancel",
    ):
        button = swin.findChild(QQuickItem, name)
        assert button is not None, name
        assert button.property("visible") is True, name
        right = button.mapToScene(
            QPointF(button.property("width"), button.property("height") / 2)
        ).x()
        assert right <= swin.width(), (name, right, swin.width())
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
    # The version comes from a background probe; the dialog polls it.
    assert _wait_for(lambda: rows()[1]["version"] == "wine-9.0"), "version not probed"
    _click(mwin, "dialogCancel")
    assert _wait_for(lambda: mwin.property("visible") is False), "manager stayed open"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_dirty_close_prompts_save_discard_cancel(qgui_app, xdg_env):
    """Dirty close asks Save/Discard/Cancel; Save writes, Discard drops."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-dirty"
    cfg.general.name = "Dirty"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-dirty")
    swin = _settings_window(qgui_app)
    name = swin.findChild(QQuickItem, "settingsName")
    name.setProperty("text", "Draft")
    _click(swin, "settingsCancel")
    prompt = _confirm_window(qgui_app, "settingsConfirm")
    assert swin.isVisible()
    assert prompt.findChild(QQuickItem, "confirmSave").property("visible") is True
    assert prompt.property("question") == "Save the Changes Before Closing?"

    # Cancel on the prompt returns to the draft.
    _click(prompt, "confirmCancel")
    assert _wait_for(lambda: not prompt.isVisible())
    assert swin.isVisible()
    assert name.property("text") == "Draft"

    # The window close button asks too; Discard closes without writing.
    swin.close()
    QTest.qWait(50)
    prompt = _confirm_window(qgui_app, "settingsConfirm")
    assert swin.isVisible()
    _click(prompt, "confirmOk")
    assert _wait_for(lambda: not swin.isVisible())
    assert C.load("local-dirty").general.name == "Dirty"

    # Save on the prompt persists and closes.
    page.openGameSettings("local-dirty")
    swin = _settings_window(qgui_app)
    swin.findChild(QQuickItem, "settingsName").setProperty("text", "Saved")
    swin.close()
    QTest.qWait(50)
    prompt = _confirm_window(qgui_app, "settingsConfirm")
    _click(prompt, "confirmSave")
    assert _wait_for(lambda: not swin.isVisible())
    assert C.load("local-dirty").general.name == "Saved"

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_dirty_close_save_error_keeps_open(qgui_app, xdg_env):
    """A validation error from the prompt's Save keeps the window open."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-invalid"
    cfg.general.name = "Invalid"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-invalid")
    swin = _settings_window(qgui_app)
    swin.findChild(QQuickItem, "settingsDate").setProperty("text", "not-a-date")
    _click(swin, "settingsCancel")
    prompt = _confirm_window(qgui_app, "settingsConfirm")
    _click(prompt, "confirmSave")
    assert _wait_for(lambda: not prompt.isVisible())
    assert swin.isVisible()
    error = swin.findChild(QQuickItem, "settingsError")
    assert "Release Date" in error.property("text")
    assert C.load("local-invalid").metadata.date == ""

    _click(swin, "settingsCancel")
    prompt = _confirm_window(qgui_app, "settingsConfirm")
    _click(prompt, "confirmOk")
    assert _wait_for(lambda: not swin.isVisible())
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_editor_dirty_escape_prompts_and_discard_cancels(qgui_app, xdg_env):
    """Escape on a dirty standalone editor asks before cancelling."""
    from PySide6.QtCore import Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, warnings = _load_editor(qgui_app, appid="local-doom")
    swin = _editor_window(qgui_app, "Game Settings")
    swin.findChild(QQuickItem, "settingsName").setProperty("text", "Doom II")
    QTest.keyClick(swin, Qt.Key.Key_Escape)
    prompt = _confirm_window(qgui_app, "settingsConfirm")
    assert decided == []
    assert swin.isVisible()
    _click(prompt, "confirmOk")
    assert _wait_for(lambda: decided == [("cancelled", "local-doom")])
    assert C.load("local-doom").general.name == "Doom"
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    _editor_finish(qgui_app, engine, [swin])


def test_editor_dirty_escape_save_reports_saved(qgui_app, xdg_env):
    """The prompt's Save in the standalone editor reports saved."""
    from PySide6.QtCore import Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    _save_one_game("local-doom", "Doom")
    _root, engine, _model, decided, warnings = _load_editor(qgui_app, appid="local-doom")
    swin = _editor_window(qgui_app, "Game Settings")
    swin.findChild(QQuickItem, "settingsName").setProperty("text", "Doom III")
    QTest.keyClick(swin, Qt.Key.Key_Escape)
    prompt = _confirm_window(qgui_app, "settingsConfirm")
    _click(prompt, "confirmSave")
    assert _wait_for(lambda: decided == [("saved", "local-doom")])
    assert C.load("local-doom").general.name == "Doom III"
    assert _wait_for(lambda: not swin.isVisible())
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    _editor_finish(qgui_app, engine, [swin])


def _window_texts(window):
    from PySide6.QtQuick import QQuickItem

    return [
        item.property("text")
        for item in window.findChildren(QQuickItem)
        if isinstance(item.property("text"), str)
    ]


def test_settings_changed_field_markers(qgui_app, xdg_env):
    """Editing a field prefixes its label with the marker; reverting clears it."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-marker"
    cfg.general.name = "Marker"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    dlg = win.findChild(QObject, "gameSettings")
    page.openGameSettings("local-marker")
    swin = _settings_window(qgui_app)
    assert "Game Name:" in _window_texts(swin)
    assert "● Game Name:" not in _window_texts(swin)

    name = swin.findChild(QQuickItem, "settingsName")
    name.setProperty("text", "Changed")
    assert _wait_for(lambda: "● Game Name:" in _window_texts(swin), limit=80)
    assert "Release Date:" in _window_texts(swin)
    name.setProperty("text", "Marker")
    assert _wait_for(lambda: "Game Name:" in _window_texts(swin), limit=80)
    assert "● Game Name:" not in _window_texts(swin)

    date = swin.findChild(QQuickItem, "settingsDate")
    date.setProperty("text", "2024")
    assert _wait_for(lambda: "● Release Date:" in _window_texts(swin), limit=80)
    date.setProperty("text", "")
    assert _wait_for(lambda: "Release Date:" in _window_texts(swin), limit=80)

    menu = swin.findChild(QQuickItem, "settingsMenu")
    menu.setProperty("checked", True)
    assert _wait_for(lambda: "● Show Menu Before Launch" in _window_texts(swin), limit=80)
    menu.setProperty("checked", False)
    assert _wait_for(lambda: "Show Menu Before Launch" in _window_texts(swin), limit=80)

    env_add = swin.findChild(QQuickItem, "envAdd")
    env_add.clicked.emit()
    assert _wait_for(lambda: "● Environment Variables" in _window_texts(swin), limit=80)
    link_add = swin.findChild(QQuickItem, "settingsLinkAdd")
    link_add.clicked.emit()
    assert _wait_for(lambda: "● Links" in _window_texts(swin), limit=80)
    dlg.finish("cancelled")
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_defaults_factory_reset_marks_and_prompts(qgui_app, xdg_env):
    """Reset to Factory Defaults leaves a dirty template that prompts on close."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    template = C.load_defaults()
    template.general.menu_timeout = 9
    C.save_defaults(template)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    dlg = win.findChild(QObject, "gameSettings")
    dlg.openDefaults()
    dswin = _modal_window(qgui_app, ("Profiles — Default",))
    assert dswin.findChild(QQuickItem, "settingsTimeout").property("value") == 9
    _click(dswin, "settingsReset")
    assert dswin.findChild(QQuickItem, "settingsTimeout").property("value") == 0
    assert _wait_for(lambda: "● Menu Timeout (Seconds):" in _window_texts(dswin), limit=80)
    assert C.load_defaults().general.menu_timeout == 9

    dswin.close()
    prompt = _confirm_window(qgui_app, "settingsConfirm")
    assert prompt.findChild(QQuickItem, "confirmSave").property("visible") is True
    _click(prompt, "confirmOk")
    assert _wait_for(lambda: not dswin.isVisible())
    assert C.load_defaults().general.menu_timeout == 9
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_prefs_changed_field_markers(qgui_app, xdg_env):
    """Preferences marks edited controls and clears the marker on revert."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    prefs = C.Preferences()
    prefs.library_backdrop = False
    prefs.web_browser = ""
    C.save_preferences(prefs)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    dialog = win.findChild(QObject, "prefsDialog")
    dialog.load()
    dialog.open()
    swin = _modal_window(qgui_app, ("Preferences",))
    swin.findChild(QQuickItem, "prefsTabs").setProperty("currentIndex", 1)
    QTest.qWait(120)
    assert "Background Behind the Library" in _window_texts(swin)
    _click(swin, "prefsLibraryBackdrop")
    assert _wait_for(lambda: "● Background Behind the Library" in _window_texts(swin), limit=80)
    _click(swin, "prefsLibraryBackdrop")
    assert _wait_for(lambda: "Background Behind the Library" in _window_texts(swin), limit=80)
    assert "● Background Behind the Library" not in _window_texts(swin)

    swin.findChild(QQuickItem, "prefsTabs").setProperty("currentIndex", 3)
    QTest.qWait(120)
    browser = swin.findChild(QQuickItem, "prefsWebBrowser")
    browser.setProperty("text", "/usr/bin/firefox")
    assert _wait_for(lambda: "● Browser:" in _window_texts(swin), limit=80)
    browser.setProperty("text", "")
    assert _wait_for(lambda: "Browser:" in _window_texts(swin), limit=80)
    assert "● Browser:" not in _window_texts(swin)
    dialog.close()
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_multiple_settings_windows_compare_and_close(qgui_app, xdg_env):
    """Two games open in parallel, duplicate Edit focuses, each draft stays."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, name in (("local-compare-a", "Alpha"), ("local-compare-b", "Beta")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        cfg.runtime.type = "native"
        C.save(cfg)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    dlg = win.findChild(QObject, "gameSettings")
    prim = win.findChild(QObject, "profileApplyDialog")
    assert page.settingsOpen() is False

    page.openGameSettings("local-compare-a")
    assert _wait_for(lambda: len(_settings_windows(qgui_app)) == 1)
    assert page.settingsOpen() is True
    page.openGameSettings("local-compare-b")
    assert _wait_for(lambda: len(_settings_windows(qgui_app)) == 2)

    def by_appid(appid):
        for window in _settings_windows(qgui_app):
            if window.property("editAppid") == appid:
                return window
        return None

    wa = by_appid("local-compare-a")
    wb = by_appid("local-compare-b")
    assert wa is not None and wb is not None and wa is not wb
    assert "Alpha" in wa.title() and "Alpha" not in wb.title()
    assert wa.property("slotCount") == 2 and wb.property("slotCount") == 2
    assert {wa.property("slotIndex"), wb.property("slotIndex")} == {0, 1}

    # Both windows keep independent drafts.
    wa.findChild(QQuickItem, "settingsName").setProperty("text", "Alpha Draft")
    wb.findChild(QQuickItem, "settingsName").setProperty("text", "Beta Draft")
    assert wa.findChild(QQuickItem, "settingsName").property("text") == "Alpha Draft"
    assert wb.findChild(QQuickItem, "settingsName").property("text") == "Beta Draft"

    # Re-requesting an open game focuses the existing window, no duplicate.
    page.openGameSettings("local-compare-a")
    QTest.qWait(80)
    assert len(_settings_windows(qgui_app)) == 2

    # Applying a profile reloads the matching open window only.
    prim.applied.emit(["local-compare-a"])
    assert _wait_for(lambda: wa.findChild(QQuickItem, "settingsName").property("text") == "Alpha")
    assert wb.findChild(QQuickItem, "settingsName").property("text") == "Beta Draft"

    # Closing the primary leaves the extra window open and recentered.
    _click(wa, "settingsCancel")
    assert _wait_for(lambda: len(_settings_windows(qgui_app)) == 1)
    assert page.settingsOpen() is True
    assert by_appid("local-compare-b") is wb
    assert wb.property("slotCount") == 1

    # The extra window keeps the shared dirty-close prompt.
    wb.close()
    prompt = _confirm_window(qgui_app, "settingsConfirm")
    _click(prompt, "confirmOk")
    assert _wait_for(lambda: len(_settings_windows(qgui_app)) == 0)
    assert page.settingsOpen() is False
    assert C.load("local-compare-a").general.name == "Alpha"
    assert C.load("local-compare-b").general.name == "Beta"

    # Synthetic placement: centered alone, left/right pair, narrow fallback.
    def tile(aw, ah, index, count):
        value = dlg.tileRect(aw, ah, index, count)
        return value.toVariant() if hasattr(value, "toVariant") else value

    assert tile(1920, 1080, 0, 1) == [480, 0, 960, 1080]
    assert tile(1920, 1080, 0, 2) == [0, 0, 960, 1080]
    assert tile(1920, 1080, 1, 2) == [960, 0, 960, 1080]
    min_w = dlg.property("minimumWidth")
    narrow0 = tile(1280, 720, 0, 2)
    narrow1 = tile(1280, 720, 1, 2)
    assert narrow0[2] == min_w and narrow1[2] == min_w
    assert narrow1[0] > narrow0[0]
    cascade1 = tile(1920, 1080, 1, 3)
    cascade2 = tile(1920, 1080, 2, 3)
    assert 0 < cascade1[0] < cascade2[0]

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_ctrl_s_saves(qgui_app, xdg_env):
    """Ctrl+S activates the game settings Save button."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-shortcut"
    cfg.general.name = "Shortcut"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-shortcut")
    swin = _settings_window(qgui_app)
    swin.findChild(QQuickItem, "settingsName").setProperty("text", "Saved by Key")
    _settle_focus(swin)
    QTest.keyClick(swin, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    assert _wait_for(lambda: C.load("local-shortcut").general.name == "Saved by Key")
    assert _wait_for(lambda: not swin.isVisible())
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_prefs_ctrl_s_saves(qgui_app, xdg_env):
    """Ctrl+S activates the Preferences Save button."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    prefs = C.Preferences()
    prefs.library_backdrop = False
    C.save_preferences(prefs)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    dialog = win.findChild(QObject, "prefsDialog")
    dialog.load()
    dialog.open()
    swin = _modal_window(qgui_app, ("Preferences",))
    swin.findChild(QQuickItem, "prefsTabs").setProperty("currentIndex", 1)
    QTest.qWait(120)
    _click(swin, "prefsLibraryBackdrop")
    _settle_focus(swin)
    QTest.keyClick(swin, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    assert _wait_for(lambda: C.load_preferences().library_backdrop is True)
    assert _wait_for(lambda: not swin.isVisible())
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_hidden_games_modes_filter_and_markers(qgui_app, xdg_env):
    """Hidden modes, the separate section header, badges and empty state."""
    from kirigami_qml_helpers import _delegate_rows, _qml_list, _visual_items
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, name, hidden in (
        ("local-zulu", "Zulu", False),
        ("local-alpha", "Alpha", True),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.hidden = hidden
        cfg.general.custom_executable = "/bin/true"
        cfg.runtime.type = "native"
        C.save(cfg)

    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    model = engine.rootContext().contextProperty("gameModel")
    view = proxy.property("viewModel")
    table = win.findChild(QQuickItem, "gameTable")
    layout = win.findChild(QQuickItem, "cardLayout")
    burger = win.findChild(QQuickItem, "hamburgerButton")
    assert "Hidden Games" in _qml_list(burger.property("menuEntryTexts"))
    hide_menu = win.findChild(QObject, "menuHiddenHide")
    separate_menu = win.findChild(QObject, "menuHiddenSeparate")
    only_menu = win.findChild(QObject, "menuHiddenOnly")
    assert hide_menu.property("text") == "Don't Show"
    assert separate_menu.property("text") == "Show Hidden Last"
    assert only_menu.property("text") == "Only Hidden"
    assert view is not None and view.rowCount() == 1

    assert proxy.rowCount() == 1
    assert [proxy.idAt(r) for r in range(proxy.rowCount())] == ["local-zulu"]
    assert [view.idAt(r) for r in range(view.rowCount())] == ["local-zulu"]

    model.setProperty("hiddenGamesMode", "separate")
    QTest.qWait(150)
    assert C.load_preferences().hidden_games_mode == "separate"
    assert separate_menu.property("checked") is True
    assert proxy.rowCount() == 2
    assert view.columns == 0
    assert view.rowCount() == 3
    assert view.headerRow == 1
    assert view.hiddenStart == 2
    assert view.separateHidden is True
    assert [view.idAt(r) for r in range(view.rowCount())] == [
        "local-zulu",
        "",
        "local-alpha",
    ]
    headers = [
        item
        for item in _visual_items(table.property("contentItem"))
        if item.objectName() == "hiddenGamesHeader" and item.isVisible()
    ]
    assert len(headers) == 1
    assert headers[0].property("text") == "Hidden Games (1)"
    bands = [
        item
        for item in _visual_items(table.property("contentItem"))
        if item.objectName() == "hiddenGamesHeaderBand" and item.property("visible")
    ]
    assert bands
    numbers = sorted(
        int(item.property("text"))
        for item in _visual_items(table.property("contentItem"))
        if item.objectName() == "rowNumber" and item.isVisible()
    )
    assert numbers == [1, 2]
    badges = [
        item
        for item in _visual_items(table.property("contentItem"))
        if item.objectName() == "rowHiddenBadge" and item.isVisible()
    ]
    assert badges
    tints = [
        item
        for item in _visual_items(table.property("contentItem"))
        if item.objectName() == "rowHiddenTint" and item.property("visible")
    ]
    assert tints

    page.select("local-zulu")
    page.moveTableSelection(1)
    qgui_app.processEvents()
    assert page.property("selectedIds").toVariant() == ["local-alpha"]
    page.openGameMenu("local-alpha")
    qgui_app.processEvents()
    hide_item = win.findChild(QObject, "menuHide")
    unhide_item = win.findChild(QObject, "menuUnhide")
    assert hide_item.property("visible") is False
    assert unhide_item.property("visible") is True
    assert unhide_item.property("text") == "Unhide Game"
    QTest.keyClick(win, Qt.Key.Key_Escape)
    QTest.qWait(50)

    page.select("local-zulu")
    page.openGameMenu("local-zulu")
    qgui_app.processEvents()
    hide_item = win.findChild(QObject, "menuHide")
    unhide_item = win.findChild(QObject, "menuUnhide")
    assert hide_item.property("visible") is True
    assert hide_item.property("text") == "Hide Game"
    assert unhide_item.property("visible") is False
    QTest.keyClick(win, Qt.Key.Key_Escape)
    QTest.qWait(50)

    page.setProperty("viewMode", "cards")
    page.setProperty("cardColumns", 2)
    QTest.qWait(150)
    assert view.columns == 2
    assert view.hiddenStart == 2
    assert view.rowCount() == 3
    assert [view.idAt(r) for r in range(view.rowCount())] == [
        "local-zulu",
        "",
        "local-alpha",
    ]
    cards = _delegate_rows(layout)
    assert len(cards) == 2
    alpha_card = next(c for c in cards if c.property("gameId") == "local-alpha")
    assert alpha_card.property("gameHidden") is True
    assert alpha_card.property("hiddenMuted") is True
    card_badge = alpha_card.findChild(QQuickItem, "cardHiddenBadge")
    assert card_badge is not None and card_badge.property("visible") is True
    card_header = win.findChild(QQuickItem, "hiddenCardsHeader")
    assert card_header is not None and card_header.property("visible") is True
    assert card_header.property("text") == "Hidden Games (1)"
    assert win.findChild(QQuickItem, "hiddenCardsHeaderBand").property("visible") is True

    page.setProperty("viewMode", "list")
    QTest.qWait(150)
    assert view.columns == 0
    assert view.headerRow == 1
    assert view.hiddenStart == 2
    assert view.rowCount() == 3

    model.setProperty("hiddenGamesMode", "only")
    QTest.qWait(150)
    assert C.load_preferences().hidden_games_mode == "only"
    assert only_menu.property("checked") is True
    assert proxy.rowCount() == 1
    assert view.rowCount() == 1
    assert view.separateHidden is False
    assert view.idAt(0) == "local-alpha"
    assert not [
        item
        for item in _visual_items(table.property("contentItem"))
        if item.objectName() == "hiddenGamesHeader" and item.isVisible()
    ]
    assert not [
        item
        for item in _visual_items(table.property("contentItem"))
        if item.objectName() == "rowHiddenTint" and item.property("visible")
    ]
    page.setProperty("viewMode", "cards")
    page.setProperty("cardColumns", 2)
    QTest.qWait(150)
    cards = _delegate_rows(layout)
    assert [c.property("gameId") for c in cards] == ["local-alpha"]
    assert cards[0].property("hiddenMuted") is False
    assert win.findChild(QQuickItem, "hiddenCardsHeader").property("visible") is False

    page.setProperty("viewMode", "list")
    QTest.qWait(150)
    page.select("local-alpha")
    page.moveTableSelection(1)
    qgui_app.processEvents()
    assert page.property("selectedIds").toVariant() == ["local-alpha"]
    page.openGameMenu("local-alpha")
    qgui_app.processEvents()
    hide_item = win.findChild(QObject, "menuHide")
    unhide_item = win.findChild(QObject, "menuUnhide")
    assert hide_item.property("visible") is False
    assert unhide_item.property("visible") is True
    assert unhide_item.property("text") == "Unhide Game"
    QTest.keyClick(win, Qt.Key.Key_Escape)
    QTest.qWait(50)

    model.setHiddenGames(["local-alpha"], False)
    QTest.qWait(120)
    assert proxy.rowCount() == 0
    assert view.rowCount() == 0
    assert page.property("onlyHiddenEmpty") is True
    empty = win.findChild(QQuickItem, "emptyListMessage")
    assert empty.property("text") == "No Hidden Games"
    assert win.findChild(QQuickItem, "emptyListActions").property("visible") is False

    model.setProperty("hiddenGamesMode", "hide")
    QTest.qWait(120)
    assert proxy.rowCount() == 2
    assert view.rowCount() == 2
    assert view.separateHidden is False
    assert [proxy.idAt(r) for r in range(proxy.rowCount())] == ["local-alpha", "local-zulu"]
    page.select("local-zulu")
    page.openGameMenu("local-zulu")
    qgui_app.processEvents()
    hide_item = win.findChild(QObject, "menuHide")
    unhide_item = win.findChild(QObject, "menuUnhide")
    assert hide_item.property("visible") is True
    assert hide_item.property("text") == "Hide Game"
    assert unhide_item.property("visible") is False
    QTest.keyClick(win, Qt.Key.Key_Escape)
    QTest.qWait(50)
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_hidden_checkbox_hides_and_marks(qgui_app, xdg_env):
    """The title icon buttons are draft state; Save hides and favorites it."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    cfg = C.GameConfig()
    cfg.general.appid = "local-checkhide"
    cfg.general.name = "Check Hide"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-checkhide")
    swin = _settings_window(qgui_app)
    check = swin.findChild(QQuickItem, "settingsHidden")
    assert check is not None and check.property("checked") is False
    check.setProperty("checked", True)
    hidden_dot = swin.findChild(QQuickItem, "settingsHiddenChanged")
    assert hidden_dot is not None
    assert _wait_for(lambda: hidden_dot.property("visible") is True, limit=80)
    favorite = swin.findChild(QQuickItem, "settingsFavorite")
    assert favorite is not None and favorite.property("checked") is False
    favorite.setProperty("checked", True)
    favorite_dot = swin.findChild(QQuickItem, "settingsFavoriteChanged")
    assert favorite_dot is not None
    assert _wait_for(lambda: favorite_dot.property("visible") is True, limit=80)
    _click(swin, "settingsSave")
    assert _wait_for(lambda: not swin.isVisible())
    saved = C.load("local-checkhide")
    assert saved.general.hidden is True and saved.general.favorite is True
    assert _wait_for(lambda: proxy.rowCount() == 0)
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_settings_install_size_row_and_refresh(qgui_app, xdg_env, tmp_path):
    """Install Size sits after Working Directory and Refresh re-walks it."""
    from PySide6.QtCore import QObject, QPointF
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    folder = tmp_path / "SizeGame"
    folder.mkdir()
    exe = folder / "run.sh"
    exe.write_bytes(b"x" * 1024)
    cfg = C.GameConfig()
    cfg.general.appid = "local-sizetest"
    cfg.general.name = "Size Test"
    cfg.general.custom_executable = str(exe)
    cfg.metadata.version = "1.0"
    cfg.runtime.type = "native"
    C.save(cfg)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openGameSettings("local-sizetest")
    swin = _settings_window(qgui_app)
    _settings_tab(swin, TAB_LAUNCH)
    size_label = swin.findChild(QQuickItem, "settingsInstallSize")
    refresh = swin.findChild(QQuickItem, "settingsInstallSizeRefresh")
    assert size_label is not None and refresh is not None
    assert _wait_for(lambda: str(size_label.property("text")) == "1.0 KB", limit=150)
    cwd = swin.findChild(QQuickItem, "settingsCwd")
    menu = swin.findChild(QQuickItem, "settingsMenu")
    assert size_label.mapToScene(QPointF(0, 0)).y() > cwd.mapToScene(QPointF(0, 0)).y()
    assert size_label.mapToScene(QPointF(0, 0)).y() < menu.mapToScene(QPointF(0, 0)).y()
    assert refresh.property("visible") is True and refresh.property("enabled") is True
    exe.write_bytes(b"x" * 2048)
    _click(swin, "settingsInstallSizeRefresh")
    assert _wait_for(lambda: str(size_label.property("text")) == "2.0 KB", limit=150)
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_prefs_dirty_close_prompts_save_discard_cancel(qgui_app, xdg_env):
    """Preferences close asks Save/Discard/Cancel when edited."""
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    prefs = C.Preferences()
    prefs.library_backdrop = False
    C.save_preferences(prefs)

    win, engine, _proxy, warnings = _load_main(qgui_app)
    dialog = win.findChild(QObject, "prefsDialog")
    dialog.load()
    dialog.open()
    swin = _modal_window(qgui_app, ("Preferences",))
    swin.findChild(QQuickItem, "prefsTabs").setProperty("currentIndex", 1)
    QTest.qWait(120)
    check = swin.findChild(QQuickItem, "prefsLibraryBackdrop")
    assert check.property("checked") is False
    _click(swin, "prefsLibraryBackdrop")
    assert check.property("checked") is True

    _click(swin, "prefsCancel")
    prompt = _confirm_window(qgui_app, "prefsUnsavedConfirm")
    assert swin.isVisible()
    assert prompt.findChild(QQuickItem, "confirmSave").property("visible") is True
    assert prompt.property("question") == "Save the Changes Before Closing?"

    # Cancel keeps the dialog and draft.
    _click(prompt, "confirmCancel")
    assert _wait_for(lambda: not prompt.isVisible())
    assert swin.isVisible()
    assert check.property("checked") is True

    # Escape prompts; Discard closes without writing.
    QTest.keyClick(swin, Qt.Key.Key_Escape)
    prompt = _confirm_window(qgui_app, "prefsUnsavedConfirm")
    _click(prompt, "confirmOk")
    assert _wait_for(lambda: not swin.isVisible())
    assert C.load_preferences().library_backdrop is False

    # Reopen, edit, close and choose Save: writes and closes.
    dialog.load()
    dialog.open()
    swin = _modal_window(qgui_app, ("Preferences",))
    swin.findChild(QQuickItem, "prefsTabs").setProperty("currentIndex", 1)
    QTest.qWait(120)
    _click(swin, "prefsLibraryBackdrop")
    _click(swin, "prefsCancel")
    prompt = _confirm_window(qgui_app, "prefsUnsavedConfirm")
    _click(prompt, "confirmSave")
    assert _wait_for(lambda: not swin.isVisible())
    assert C.load_preferences().library_backdrop is True

    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()
