"""QML metadata/Search Data cases (split from kirigami_qml_cases.py)."""

import PySide6.QtQuickControls2  # noqa: F401 (registers QQC2 wrappers)
from kirigami_qml_helpers import (
    _click,
    _click_item,
    _click_preview,
    _column_cell_x,
    _confirm_window,
    _load_main,
    _preview_item,
    _save_one_game,
    _search_window,
    _settings_window,
    _table_rows,
    _visual_items,
)

from tkarcade import metadata as metamod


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
    # menuProtonDB lives inside the closed Open submenu, so its visible is
    # false with the parent hidden; the page property above drives it.
    assert win.findChild(QObject, "menuProtonDB").property("text") == "Open ProtonDB Page"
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


def test_bulk_download_metadata_resolves_and_applies(qgui_app, xdg_env, monkeypatch):
    """Download Metadata lists the selection, resolves each row and applies."""
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tkarcade import config as C

    for appid, name in (("local-one", "Doom"), ("local-two", "Hades")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        C.save(cfg)
    monkeypatch.delenv("TKARCADE_NO_BG_FETCH", raising=False)
    monkeypatch.setattr(metamod, "search", lambda provider, query: [{"id": "620", "name": query}])
    monkeypatch.setattr(
        metamod,
        "download",
        lambda provider, appid, target="", release="": {"description": "Store answer"},
    )
    monkeypatch.setattr(
        metamod,
        "cached",
        lambda provider, appid, target="", release="": (
            {"description": "Store answer"},
            True,
        ),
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
