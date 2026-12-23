"""QML tag/category cases (split from kirigami_qml_cases.py)."""

import PySide6.QtQuickControls2  # noqa: F401 (registers QQC2 wrappers)
from kirigami_qml_helpers import (
    _click,
    _click_item,
    _confirm_window,
    _flush_deletes,
    _load_main,
    _settings_window,
    _table_delegate,
    _visual_items,
)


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
    scroll = swin.findChild(QQuickItem, "settingsGeneralScroll")
    assert scroll is not None
    flick = scroll.property("contentItem")
    flick.setProperty("contentY", max(0, flick.property("contentHeight") - scroll.height()))
    QTest.qWait(80)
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


def test_drawer_favorites_filter(qgui_app, xdg_env):
    """The sidebar Favorites action toggles the filter and hides when empty."""
    from PySide6.QtCore import QMetaObject, QObject

    from tkarcade import config as C

    for appid, name, favorite in (
        ("local-doom", "Doom", False),
        ("local-quake", "Quake", True),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.favorite = favorite
        cfg.general.custom_executable = "/bin/true"
        C.save(cfg)
    win, engine, proxy, warnings = _load_main(qgui_app)
    favorites = win.findChild(QObject, "drawerFavorites")
    assert favorites is not None
    assert favorites.property("visible") is True
    assert favorites.property("text") == "Favorites (1)"
    assert favorites.property("checked") is False
    assert QMetaObject.invokeMethod(favorites, "trigger") is True
    qgui_app.processEvents()
    assert proxy.property("favoritesOnly") is True
    assert proxy.rowCount() == 1
    assert favorites.property("checked") is True
    assert QMetaObject.invokeMethod(favorites, "trigger") is True
    qgui_app.processEvents()
    assert proxy.property("favoritesOnly") is False
    assert proxy.rowCount() == 2
    assert favorites.property("checked") is False

    proxy.sourceModel().setFavorites(["local-quake"], False)
    qgui_app.processEvents()
    assert favorites.property("text") == "Favorites (0)"
    assert favorites.property("visible") is False
    proxy.setProperty("favoritesOnly", True)
    qgui_app.processEvents()
    assert favorites.property("visible") is True
    assert favorites.property("checked") is True
    proxy.setProperty("favoritesOnly", False)
    qgui_app.processEvents()
    assert favorites.property("visible") is False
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
