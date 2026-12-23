"""QML add/import/export dialog cases (split from kirigami_qml_cases.py)."""

import PySide6.QtQuickControls2  # noqa: F401 (registers QQC2 wrappers)
from kirigami_qml_helpers import (
    _click,
    _confirm_window,
    _load_main,
    _modal_window,
    _settings_window,
    _settle_focus,
    _wait_for,
)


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


def test_add_local_profile_and_scan_modes(qgui_app, xdg_env):
    """Local offers Single Game (runtime + Profile); Scan Folder opens the scan dialog."""
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    profile = C.GameConfig()
    profile.mangohud.fps_limit = 42
    C.save_global_profile("Cozy", profile)
    win, engine, _proxy, warnings = _load_main(qgui_app)

    def open_add():
        _click(win, "titleAdd")
        add = _modal_window(qgui_app, ("Add Game",))
        QTest.qWait(150)
        return add

    add = open_add()
    add.findChild(QQuickItem, "addSource").setProperty("currentIndex", 2)
    QTest.qWait(50)
    assert add.findChild(QQuickItem, "addLocalSingle").property("checked") is True
    assert add.findChild(QQuickItem, "addRuntime").isVisible()
    assert add.findChild(QQuickItem, "addProfile").isVisible()
    assert add.findChild(QQuickItem, "addScanKinds") is None
    profile_box = add.findChild(QQuickItem, "addProfile")
    assert profile_box.property("count") == 2
    profile_box.setProperty("currentIndex", 1)
    _click(add, "addConfirm")
    swin = _settings_window(qgui_app)
    assert swin.findChild(QQuickItem, "mhFps").property("value") == 42
    swin.findChild(QQuickItem, "settingsName").setProperty("text", "Cozy Game")
    swin.findChild(QQuickItem, "settingsExe").setProperty("text", "/bin/true")
    _click(swin, "settingsSave")
    QTest.qWait(100)
    cfg = C.load("local-cozy-game")
    assert cfg.general.profile == "Cozy" and cfg.mangohud.fps_limit == 42

    add = open_add()
    add.findChild(QQuickItem, "addSource").setProperty("currentIndex", 2)
    QTest.qWait(50)
    _click(add, "addLocalScan")
    QTest.qWait(50)
    assert add.findChild(QQuickItem, "addLocalScan").property("checked") is True
    assert add.findChild(QQuickItem, "addRuntime").property("visible") is False
    assert add.findChild(QQuickItem, "addProfile").property("visible") is False
    assert add.findChild(QQuickItem, "addScanKinds") is None
    _click(add, "addConfirm")
    scan = _modal_window(qgui_app, ("Scan Folder",))
    assert scan.findChild(QQuickItem, "folderScanKindNative").property("checked") is True
    assert scan.findChild(QQuickItem, "folderScanKindWindows").property("checked") is True
    assert scan.findChild(QQuickItem, "folderScanProfile").property("currentIndex") == 0
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    scan.close()
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_folder_scan_dialog_adds_with_profile(qgui_app, xdg_env, tmp_path):
    """The scan dialog filters by kind and applies the chosen profile."""
    import os

    from kirigami_qml_helpers import _visual_items
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem

    from tkarcade import config as C

    root = tmp_path / "games"
    script = root / "Game" / "run.sh"
    script.parent.mkdir(parents=True)
    script.write_text("#!/bin/sh\n", encoding="utf-8")
    script.chmod(0o755)
    exe = root / "Win" / "game.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("x", encoding="utf-8")
    old = root / "Old" / "old.sh"
    old.parent.mkdir(parents=True)
    old.write_text("#!/bin/sh\n", encoding="utf-8")
    old.chmod(0o755)
    existing = C.GameConfig()
    existing.general.appid = "local-old"
    existing.general.name = "Old Game"
    existing.general.custom_executable = str(old)
    C.save(existing)
    profile = C.GameConfig()
    profile.mangohud.fps_limit = 42
    C.save_global_profile("Cozy", profile)
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openFolderScan()
    scan = _modal_window(qgui_app, ("Scan Folder",))
    _click(scan, "folderScanKindWindows")
    assert scan.findChild(QQuickItem, "folderScanKindNative").property("checked") is True
    assert scan.findChild(QQuickItem, "folderScanKindWindows").property("checked") is False
    scan.findChild(QQuickItem, "folderScanProfile").setProperty("currentIndex", 1)
    scan.findChild(QQuickItem, "folderScanPath").setProperty("text", os.fspath(root))
    _click(scan, "folderScanStart")
    assert _wait_for(lambda: bool(scan.property("rows").toVariant()))
    rows = {row["path"]: row for row in scan.property("rows").toVariant()}
    assert set(rows) == {os.fspath(script), os.fspath(old)}
    assert rows[os.fspath(old)]["already_added"] is True
    assert rows[os.fspath(old)]["already_as"] == "Old Game"
    items = list(_visual_items(scan.property("contentItem")))
    assert len([item for item in items if item.objectName() == "folderScanItem_0"]) == 1
    existing_labels = [item for item in items if item.objectName() == "folderScanExisting_1"]
    assert len(existing_labels) == 1 and existing_labels[0].property("text") == "In Library"
    assert scan.findChild(QQuickItem, "folderScanProfile").property("currentIndex") == 1
    _click(scan, "dialogOk")
    assert _wait_for(lambda: C.game_file("local-game").is_file())
    cfg = C.load("local-game")
    assert cfg.general.profile == "Cozy" and cfg.mangohud.fps_limit == 42
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    win.close()
    engine.deleteLater()
    qgui_app.processEvents()


def test_folder_scan_columns_and_duplicate_warning(qgui_app, xdg_env, tmp_path):
    """The scan list has 3 aligned columns and flags same-folder duplicates."""
    import os

    from kirigami_qml_helpers import _visual_items
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    root = tmp_path / "games"
    script = root / "Renpy With a Very Long Folder Name" / "game.sh"
    script.parent.mkdir(parents=True)
    script.write_text("#!/bin/sh\n", encoding="utf-8")
    script.chmod(0o755)
    (script.parent / "game.exe").write_text("x", encoding="utf-8")
    win, engine, _proxy, warnings = _load_main(qgui_app)
    page = win.findChild(QObject, "gamesPage")
    page.openFolderScan()
    scan = _modal_window(qgui_app, ("Scan Folder",))
    scan.findChild(QQuickItem, "folderScanPath").setProperty("text", os.fspath(root))
    _click(scan, "folderScanStart")
    assert _wait_for(lambda: bool(scan.property("rows").toVariant()))
    QTest.qWait(100)
    rows = {row["path"]: row for row in scan.property("rows").toVariant()}
    assert rows[os.fspath(script.parent / "game.sh")]["folder_duplicate"] is False
    assert rows[os.fspath(script.parent / "game.exe")]["folder_duplicate"] is True
    items = list(_visual_items(scan.property("contentItem")))
    by_name = {item.objectName(): item for item in items if item.objectName()}
    assert by_name["folderScanHeaderGame"].property("text") == "Game"
    assert by_name["folderScanHeaderStatus"].property("text") == "Status"
    assert by_name["folderScanHeaderPath"].property("text") == "Executable Path"
    # Windows row is first alphabetically and starts unchecked; the native
    # row stays checked and carries no duplicate warning.
    assert by_name["folderScanItem_0"].property("checked") is False
    assert by_name["folderScanItem_1"].property("checked") is True
    assert by_name["folderScanDuplicateLabel_0"].property("visible") is True
    assert by_name["folderScanDuplicateLabel_1"].property("visible") is False
    name_w = by_name["folderScanHeaderGame"].width()
    status_w = by_name["folderScanHeaderStatus"].width()
    path_w = by_name["folderScanHeaderPath"].width()
    assert abs(by_name["folderScanItem_0"].width() - name_w) <= 1
    assert abs(by_name["folderScanStatus_0"].width() - status_w) <= 1
    assert abs(by_name["folderScanPath_0"].width() - path_w) <= 1
    assert not (abs(name_w - status_w) <= 1 and abs(status_w - path_w) <= 1)
    list_w = by_name["folderScanList"].width()
    spacing = by_name["folderScanList"].property("spacing")
    assert abs(name_w + status_w + path_w + 2 * spacing - list_w) <= 2
    # Widening the dialog hands the extra room to the path column.
    scan.setProperty("width", scan.property("width") + 220)
    QTest.qWait(150)
    wide = {
        item.objectName(): item
        for item in _visual_items(scan.property("contentItem"))
        if item.objectName()
    }
    assert wide["folderScanPath_0"].width() > path_w + 180
    # At the minimum width a long game name is capped so all three columns
    # fit inside the list instead of pushing the path column out.
    scan.setProperty("width", 576)
    QTest.qWait(150)
    narrow = {
        item.objectName(): item
        for item in _visual_items(scan.property("contentItem"))
        if item.objectName()
    }
    assert narrow["folderScanItem_0"].width() <= narrow["folderScanList"].width() * 0.4 + 2
    narrow_sum = (
        narrow["folderScanItem_0"].width()
        + narrow["folderScanStatus_0"].width()
        + narrow["folderScanPath_0"].width()
        + 2 * spacing
    )
    assert narrow_sum <= narrow["folderScanList"].width() + 2
    assert narrow["folderScanPath_0"].width() >= narrow["folderScanHeaderPath"].width() - 1
    real = [w for w in warnings if "graphics scene" not in w]
    assert real == []
    scan.close()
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
    assert _wait_for(lambda: C.game_file("steam-99").is_file())
    page = win.findChild(QObject, "gamesPage")
    assert _wait_for(lambda: str(page.property("notice")).startswith("Imported"))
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
    assert _wait_for(lambda: str(page.property("notice")).startswith("Imported"))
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


def test_export_pick_cancel_clears_the_purpose(qgui_app, xdg_env):
    """A cancelled Export picker must not export the next Browse path."""
    from PySide6.QtCore import QObject

    win, engine, _proxy, warnings = _load_main(qgui_app)
    model = engine.rootContext().contextProperty("gameModel")
    page = win.findChild(QObject, "gamesPage")
    exported = []
    model.startExportTarball = lambda path, include_artwork=False: (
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
