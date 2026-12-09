"""QML artwork cases (split from kirigami_qml_cases.py)."""

import PySide6.QtQuickControls2  # noqa: F401 (registers QQC2 wrappers)
from kirigami_qml_helpers import (
    _click,
    _confirm_window,
    _load_main,
    _modal_window,
    _search_window,
    _table_delegate,
)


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
