"""Kirigami model artwork cases (split from test_kirigami_model.py)."""

import json
import os
import time
from pathlib import Path

import pytest
from kirigami_model_helpers import (
    _artwork_events,
    _ico_payload,
    _model,
    _png_payload,
    _wait_events,
)

from tkarcade import config as C


def test_store_artwork_keeps_other_cleared_kinds(qgui_app, xdg_env, tmp_path):
    from tkarcade import artwork
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    C.save(cfg)
    artwork.clear_kind("local-doom", "banner")
    src = tmp_path / "cover.png"
    src.write_bytes(_png_payload(8, 8))
    model = GameListModel()
    done = []
    model.artworkStored.connect(lambda *args: done.append(args))
    assert model.storeArtwork("local-doom", "cover", str(src)) == ""
    for _ in range(200):
        if done:
            break
        qgui_app.processEvents()
        time.sleep(0.01)
    assert done
    assert artwork.is_kind_cleared("local-doom", "banner") is True


def test_store_artwork_rejects_too_large_file_before_reading(qgui_app, xdg_env, tmp_path):
    from tkarcade import artwork

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    C.save(cfg)
    src = tmp_path / "huge.png"
    with src.open("wb") as handle:
        handle.truncate(artwork.URL_IMAGE_LIMIT + 1)
    model = _model(qgui_app)
    seen = _artwork_events(model)
    assert model.storeArtwork("local-doom", "cover", str(src)) == ""
    assert _wait_events(qgui_app, seen) == [("local-doom", "cover", "too-large")]


def test_save_prefs_keeps_igdb_as_the_artwork_source(qgui_app, xdg_env):
    """IGDB is a first-class source; a partial Save must not reset it."""
    prefs = C.load_preferences()
    prefs.artwork_source = "igdb"
    prefs.sgdb_api_key = "key"
    prefs.igdb_client_id = "cid"
    prefs.igdb_client_secret = "sec"
    C.save_preferences(prefs)
    model = _model(qgui_app)
    assert model.savePrefs({"artworkSource": "igdb"}) is True
    saved = C.load_preferences()
    assert saved.artwork_source == "igdb"
    # Toggling a status bar saves a partial map; the source and keys stay.
    assert model.savePrefs({"showPreview": True}) is True
    saved = C.load_preferences()
    assert saved.artwork_source == "igdb"
    assert saved.sgdb_api_key == "key"
    assert saved.igdb_client_id == "cid"
    assert saved.igdb_client_secret == "sec"


def test_icon_name_first_available(qgui_app, xdg_env, monkeypatch):
    from PySide6.QtGui import QIcon

    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    monkeypatch.setattr(QIcon, "hasThemeIcon", lambda name: name == "table")
    assert model.iconName(["view-column", "table"]) == "table"
    monkeypatch.setattr(QIcon, "hasThemeIcon", lambda name: True)
    assert model.iconName(["view-column", "table"]) == "view-column"
    monkeypatch.setattr(QIcon, "hasThemeIcon", lambda name: False)
    assert model.iconName(["view-column", "table"]) == "view-column"
    assert model.iconName([]) == ""


def test_settings_coverage_reports(qgui_app, xdg_env):
    import threading

    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    done, out = threading.Event(), []
    model.coverageFinished.connect(lambda s, d: (out.append((s, d)), done.set()))
    model.checkCoverage("local-missing", "")
    import time

    deadline = time.monotonic() + 30
    while not done.is_set() and time.monotonic() < deadline:
        qgui_app.processEvents()
        done.wait(0.05)
    assert done.is_set()
    assert out[0][0] in ("covered", "no-local-saves", "no-entry", "unavailable")


def test_settings_coverage_uses_the_dialog_name(qgui_app, xdg_env, monkeypatch):
    """A local game resolves saves by the dialog name, before any Save."""
    import time

    from tkarcade.backends import ludusavi as lumod
    from tkarcade.gui.model import GameListModel

    seen = []
    monkeypatch.setattr(
        lumod,
        "check_coverage",
        lambda appid, name="": (seen.append((appid, name)), ("no-entry", ""))[1],
    )
    model = GameListModel()

    def run(*args):
        out = []
        model.coverageFinished.connect(lambda s, d: out.append((s, d)))
        model.checkCoverage(*args)
        deadline = time.monotonic() + 30
        while not out and time.monotonic() < deadline:
            qgui_app.processEvents()
            time.sleep(0.01)
        model.coverageFinished.disconnect()
        assert out, f"no coverage result for {args}"
        return out[0]

    # The dialog name, the override, then Steam (its id infers the title).
    run("local-dialog", "", "Doom")
    run("local-dialog", "Other", "Doom")
    run("12345", "", "Portal 2")
    assert seen == [
        ("local-dialog", "Doom"),
        ("local-dialog", "Other"),
        ("12345", ""),
    ]

    # Without a dialog name a local game falls back to the saved one.
    cfg = C.GameConfig()
    cfg.general.appid = "local-saved"
    cfg.general.name = "Quake"
    C.save(cfg)
    run("local-saved", "", "")
    assert seen[-1] == ("local-saved", "Quake")


def test_row_icon_uses_the_cached_artwork(qgui_app, xdg_env):
    """A local game's row icon is its own cached icon."""
    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    icon = artwork.grid_path("local-doom", "icon")
    cover = artwork.grid_path("local-doom", "cover")
    icon.parent.mkdir(parents=True, exist_ok=True)
    icon.write_bytes(b"I")
    cover.write_bytes(b"C")
    model = _model(qgui_app)
    row = next(
        i
        for i in range(model.rowCount())
        if model.data(model.index(i, 0), model.IdRole) == "local-doom"
    )
    assert model.data(model.index(row, 0), model.IconRole) == str(icon)
    assert model.effectiveArtwork("local-doom", "icon") == str(icon)
    assert model.artworkStatus("local-doom") == "partial"
    assert model.artworkStatus("local-missing") == "none"


def test_artwork_preview_url_is_versioned_and_empty_when_missing(qgui_app, xdg_env):
    """The dialog previews the art the views use, stamped for QML caching."""
    import os

    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    icon = artwork.grid_path("local-doom", "icon")
    icon.parent.mkdir(parents=True, exist_ok=True)
    icon.write_bytes(b"I")
    model = _model(qgui_app)
    url = model.artworkPreview("local-doom", "icon")
    assert url == f"file://{icon}?v={icon.stat().st_mtime_ns}", url
    # A replaced file gets a new URL, so QML drops the cached picture.
    os.utime(icon, ns=(1, 1))
    assert model.artworkPreview("local-doom", "icon") != url
    assert model.artworkPreview("local-doom", "banner") == ""
    assert model.artworkPreview("local-missing", "icon") == ""


def test_artwork_origin_names_the_source(qgui_app, xdg_env, tmp_path):
    """The dialog's tooltip can say where each kind came from."""
    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    model = _model(qgui_app)
    assert model.artworkOrigin("local-doom", "icon") == ""
    picked = tmp_path / "m.png"
    picked.write_bytes(b"\x89PNG\r\n\x1a\nP")
    manual = artwork.store_manual_bytes("local-doom", "icon", picked.read_bytes())
    assert manual is not None
    assert model.artworkOrigin("local-doom", "icon") == "manual"
    # A downloaded file carries its provider in the sidecar.
    cached = artwork.grid_path("local-doom", "cover")
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(b"C")
    artwork._write_manifest("local-doom", "cover", "sgdb")
    assert model.artworkOrigin("local-doom", "cover") == "cache:sgdb"
    # No sidecar: plain downloaded art.
    other = artwork.grid_path("local-doom", "banner")
    other.write_bytes(b"B")
    assert model.artworkOrigin("local-doom", "banner") == "cache"


def test_artwork_panel_resolves_each_kind_once(qgui_app, xdg_env, monkeypatch, tmp_path):
    """The dialog gets previews, origins, status and provider in one pass."""
    from tkarcade import artwork
    from tkarcade import config as cfgmod

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    picked = tmp_path / "m.png"
    picked.write_bytes(_png_payload())
    assert artwork.store_manual_bytes("local-doom", "icon", picked.read_bytes()) is not None
    cover = artwork.grid_path("local-doom", "cover")
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(_png_payload())
    artwork._write_manifest("local-doom", "cover", "sgdb")
    model = _model(qgui_app)
    import time

    for _ in range(200):  # drain the validation warming worker first
        qgui_app.processEvents()
        if not model._issues_busy:
            break
        time.sleep(0.02)
    loads: list[str] = []
    resolves: list[str] = []
    real_load = cfgmod.load
    real_resolve = artwork.resolve

    def counted_load(appid, *args, **kwargs):
        loads.append(str(appid))
        return real_load(appid, *args, **kwargs)

    def counted_resolve(appid, kind="icon", *args, **kwargs):
        resolves.append(kind)
        return real_resolve(appid, kind, *args, **kwargs)

    monkeypatch.setattr(cfgmod, "load", counted_load)
    monkeypatch.setattr(artwork, "resolve", counted_resolve)
    panel = model.artworkPanel("local-doom")
    assert resolves == list(artwork.ART_KINDS)
    assert loads == ["local-doom"]
    assert set(panel) == {
        "iconPreview",
        "iconOrigin",
        "coverPreview",
        "coverOrigin",
        "bannerPreview",
        "bannerOrigin",
        "backgroundPreview",
        "backgroundOrigin",
        "status",
        "provider",
    }
    assert panel["iconPreview"].startswith("file://")
    assert panel["iconOrigin"] == "manual"
    assert panel["coverOrigin"] == "cache:sgdb"
    assert panel["bannerPreview"] == ""
    assert panel["status"] == "partial"
    assert panel["provider"] == "sgdb"
    # The single slot answers exactly what the old per-kind calls did.
    assert panel["iconPreview"] == model.artworkPreview("local-doom", "icon")
    assert panel["coverOrigin"] == model.artworkOrigin("local-doom", "cover")
    assert panel["status"] == model.artworkStatus("local-doom")
    assert panel["provider"] == model.artworkProvider("local-doom")


def test_artwork_from_url_stores_the_manual_slot(qgui_app, xdg_env, monkeypatch):
    """A pasted URL downloads off-thread into the game's manual slot."""
    from tkarcade import artwork
    from tkarcade import config as C

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    prefs = C.load_preferences()
    prefs.artwork_format = "png"
    C.save_preferences(prefs)
    payload = _png_payload()
    monkeypatch.setattr(artwork, "fetch_image", lambda url, limit=None: (payload, ""))
    model = _model(qgui_app)
    seen = _artwork_events(model)
    assert model.storeArtworkUrl("local-doom", "cover", "https://x/y.png") == ""
    assert _wait_events(qgui_app, seen) == [("local-doom", "cover", "")]
    stored = C.load("local-doom").artwork.cover
    assert stored.endswith("cover.png")
    assert Path(stored).stat().st_size > 0


def test_artwork_url_converts_a_format_into_the_stored_one(qgui_app, xdg_env, monkeypatch):
    """An SVG from a URL is decoded and written as PNG when PNG is chosen."""
    from PySide6.QtGui import QImage

    from tkarcade import artwork
    from tkarcade import config as C

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    prefs = C.load_preferences()
    prefs.artwork_format = "png"
    C.save_preferences(prefs)
    svg = (
        b"<svg xmlns='http://www.w3.org/2000/svg' width='40' height='30'>"
        b"<rect width='40' height='30' fill='red'/></svg>"
    )
    monkeypatch.setattr(artwork, "fetch_image", lambda url, limit=None: (svg, ""))
    model = _model(qgui_app)
    seen = _artwork_events(model)
    assert model.storeArtworkUrl("local-doom", "cover", "https://x/y.svg") == ""
    assert _wait_events(qgui_app, seen) == [("local-doom", "cover", "")]
    stored = C.load("local-doom").artwork.cover
    assert stored.endswith("cover.png")
    image = QImage(stored)
    assert (image.width(), image.height()) == (40, 30)


def test_artwork_from_an_exe_stores_its_icon(qgui_app, xdg_env, monkeypatch, tmp_path):
    """A picked .exe stores the largest frame of its embedded icon."""
    from tkarcade import config as C
    from tkarcade import exeicon

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    prefs = C.load_preferences()
    prefs.artwork_format = "png"
    C.save_preferences(prefs)
    monkeypatch.setattr(exeicon, "icon_bytes", lambda path: _ico_payload((16, 64)))
    exe = tmp_path / "game.exe"
    exe.write_bytes(b"MZ")
    model = _model(qgui_app)
    seen = _artwork_events(model)
    assert model.storeArtwork("local-doom", "icon", str(exe)) == ""
    assert _wait_events(qgui_app, seen) == [("local-doom", "icon", "")]
    stored = C.load("local-doom").artwork.icon
    assert stored.endswith("icon.png")
    from PySide6.QtGui import QImage

    image = QImage(stored)
    assert (image.width(), image.height()) == (64, 64)


def test_artwork_exe_without_an_icon_reports_it(qgui_app, xdg_env, monkeypatch, tmp_path):
    from tkarcade import config as C
    from tkarcade import exeicon

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    monkeypatch.setattr(exeicon, "icon_bytes", lambda path: None)
    exe = tmp_path / "empty.exe"
    exe.write_bytes(b"MZ")
    model = _model(qgui_app)
    seen = _artwork_events(model)
    assert model.storeArtwork("local-doom", "icon", str(exe)) == ""
    assert _wait_events(qgui_app, seen) == [("local-doom", "icon", "no-icon")]


def test_auto_exe_icon_uses_the_largest_frame(qgui_app, xdg_env, monkeypatch, tmp_path):
    """The cache keeps the best ICO frame, not the 16x16 one Qt reads first."""
    from PySide6.QtGui import QImage

    from tkarcade import artwork, exeicon
    from tkarcade import config as C

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    monkeypatch.setattr(exeicon, "icon_bytes", lambda path: _ico_payload((16, 64)))
    exe = tmp_path / "game.exe"
    exe.write_bytes(b"MZ")
    path, source = artwork.resolve("local-doom", "icon", "", str(exe))
    assert source == "exe" and path is not None and path.suffix == ".png"
    image = QImage(str(path))
    assert (image.width(), image.height()) == (64, 64)


def test_icon_conversion_caps_the_longest_side(qgui_app, xdg_env):
    """A stored icon never exceeds 1024 px; the warning follows the result."""
    from PySide6.QtGui import QImage

    from tkarcade import config as C
    from tkarcade.gui import artwork_io as io

    prefs = C.load_preferences()
    prefs.artwork_format = "png"
    C.save_preferences(prefs)
    body, suffix, token = io.convert_to(_png_payload(4100, 100), "icon")
    assert suffix == ".png" and token == ""
    image = QImage.fromData(body)
    assert max(image.width(), image.height()) == 1024
    body, _suffix, token = io.convert_to(_png_payload(4100, 100), "cover")
    assert token == "large"
    cover = QImage.fromData(body)
    assert (cover.width(), cover.height()) == (4100, 100)


def test_convert_file_downscales_an_oversized_icon_in_place(qgui_app, xdg_env, tmp_path):
    from PySide6.QtGui import QImage

    from tkarcade import config as C
    from tkarcade.gui import artwork_io as io

    prefs = C.load_preferences()
    prefs.artwork_format = "png"
    C.save_preferences(prefs)
    icon = tmp_path / "icon.png"
    icon.write_bytes(_png_payload(2000, 1500))
    assert io.convert_file(icon, "icon") == (icon, "")
    image = QImage(str(icon))
    assert (image.width(), image.height()) == (1024, 768)
    cover = tmp_path / "cover.png"
    cover.write_bytes(_png_payload(2000, 1500))
    before = cover.read_bytes()
    assert io.convert_file(cover, "cover") == (cover, "")
    assert cover.read_bytes() == before


def test_convert_exe_icon_rewrites_it_and_records_the_suffix(
    qgui_app, xdg_env, monkeypatch, tmp_path
):
    """An executable icon joins the stored format and the cache still hits."""
    from tkarcade import artwork, exeicon
    from tkarcade import config as C
    from tkarcade.gui import artwork_io as io

    if "avif" not in io._writers():
        pytest.skip("the AVIF writer is not installed")
    prefs = C.load_preferences()
    prefs.artwork_format = "auto"
    C.save_preferences(prefs)
    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    exe = tmp_path / "game.exe"
    exe.write_bytes(b"MZ")
    local.general.custom_executable = str(exe)
    local.runtime.type = "native"
    C.save(local)
    monkeypatch.setattr(exeicon, "icon_bytes", lambda path: _ico_payload((16, 64)))
    png = artwork.exe_icon("local-doom", str(exe))
    assert png is not None and png.suffix == ".png"
    # An icon cached before the frame rule has no version marker; the
    # conversion proves the frame and must keep it from re-extracting.
    data = artwork.read_manifest("local-doom")
    data[artwork.EXE_ICON_KEY].pop("icon_version")
    artwork.manifest_path("local-doom").write_text(json.dumps(data))
    assert (png, "icon") in io.stored_images()
    new = io.convert_exe_icon("local-doom", png)
    assert new is not None and new.suffix == ".avif" and new.is_file()
    assert not png.exists()
    record = artwork.read_manifest("local-doom")[artwork.EXE_ICON_KEY]
    assert record["suffix"] == ".avif"
    assert record["icon_version"] == artwork.EXE_ICON_VERSION
    assert artwork.exe_icon("local-doom", str(exe)) == new
    assert new in artwork.cache_files("local-doom")
    # A pass over a file already in the format keeps the marker too.
    data = artwork.read_manifest("local-doom")
    data[artwork.EXE_ICON_KEY].pop("icon_version")
    artwork.manifest_path("local-doom").write_text(json.dumps(data))
    io.reencode_all()
    assert artwork.read_manifest("local-doom")[artwork.EXE_ICON_KEY]["icon_version"] == 2
    # A cache without an entry gets one from the game's executable.
    data = artwork.read_manifest("local-doom")
    data.pop(artwork.EXE_ICON_KEY)
    artwork.manifest_path("local-doom").write_text(json.dumps(data))
    io.reencode_all()
    record = artwork.read_manifest("local-doom")[artwork.EXE_ICON_KEY]
    assert record["suffix"] == ".avif" and record["icon_version"] == 2
    assert artwork.exe_icon("local-doom", str(exe)) == artwork.exe_icon_path("local-doom", ".avif")


def test_weak_official_icon_is_upgraded_from_sgdb(qgui_app, xdg_env, monkeypatch):
    """A 32x32 Steam client icon is replaced by a community one."""
    from tkarcade import artwork

    model = _model(qgui_app)
    icon = artwork.grid_path("steam-42", "icon")
    icon.parent.mkdir(parents=True, exist_ok=True)
    icon.write_bytes(_png_payload(32, 32))
    artwork._write_manifest("steam-42", "icon", "steam")
    calls = []

    def fake_sgdb(target, key, **kwargs):
        calls.append((target, kwargs))
        return {}, ""

    monkeypatch.setattr(artwork, "fetch_sgdb", fake_sgdb)
    model._upgrade_weak_icon("steam-42", "KEY")
    assert calls and calls[0][0] == "steam-42"
    assert calls[0][1] == {"kinds": ("icon",), "force": True}
    # A big official icon, a community one and a missing key never ask.
    icon.write_bytes(_png_payload(256, 256))
    calls.clear()
    model._upgrade_weak_icon("steam-42", "KEY")
    assert calls == []
    icon.write_bytes(_png_payload(32, 32))
    artwork._write_manifest("steam-42", "icon", "sgdb")
    model._upgrade_weak_icon("steam-42", "KEY")
    assert calls == []
    artwork._write_manifest("steam-42", "icon", "steam")
    model._upgrade_weak_icon("steam-42", "")
    assert calls == []


def test_icon_upgrade_runs_once_and_dedupes_the_cache_key(qgui_app, xdg_env, monkeypatch):
    from tkarcade import artwork

    cfg = C.GameConfig()
    cfg.general.appid = "steam-42"
    cfg.general.name = "Test"
    C.save(cfg)
    icon = artwork.grid_path("steam-42", "icon")
    icon.parent.mkdir(parents=True, exist_ok=True)
    icon.write_bytes(_png_payload(32, 32))
    artwork._write_manifest("steam-42", "icon", "steam")
    calls = []
    monkeypatch.setattr(
        artwork,
        "fetch_sgdb",
        lambda target, key, **kwargs: calls.append(target) or ({}, ""),
    )
    model = _model(qgui_app)
    model._upgrade_weak_icons_once("KEY")
    model._upgrade_weak_icons_once("KEY")
    # One call, through one of the two names that share the cache slot.
    assert len(calls) == 1 and calls[0] in ("42", "steam-42")


def test_artwork_size_limits_warn_and_refuse(qgui_app, xdg_env, monkeypatch, tmp_path):
    from tkarcade import config as C

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    prefs = C.load_preferences()
    prefs.artwork_format = "png"
    C.save_preferences(prefs)
    model = _model(qgui_app)
    seen = _artwork_events(model)
    large = tmp_path / "large.png"
    large.write_bytes(_png_payload(5000, 8))
    assert model.storeArtwork("local-doom", "cover", str(large)) == ""
    assert _wait_events(qgui_app, seen) == [("local-doom", "cover", "large")]
    huge = tmp_path / "huge.png"
    huge.write_bytes(_png_payload(9000, 8))
    assert model.storeArtwork("local-doom", "banner", str(huge)) == ""
    assert _wait_events(qgui_app, seen, 2) == [
        ("local-doom", "cover", "large"),
        ("local-doom", "banner", "huge"),
    ]
    assert C.load("local-doom").artwork.banner == ""


def test_reencode_artwork_rewrites_files_and_config_paths(qgui_app, xdg_env, tmp_path):
    """Re-encode Existing Artwork converts the cache and the manual slots."""
    from tkarcade import artwork
    from tkarcade import config as C

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    prefs = C.load_preferences()
    prefs.artwork_format = "jpeg"
    prefs.artwork_quality = 85
    C.save_preferences(prefs)
    source = tmp_path / "pick.png"
    source.write_bytes(_png_payload(8, 8))
    manual = artwork.store_manual_bytes("local-doom", "cover", source.read_bytes())
    assert manual is not None and manual.suffix == ".png"
    cfg = C.load("local-doom")
    cfg.artwork.cover = os.fspath(manual)
    C.save(cfg)
    cached = artwork.grid_path("local-doom", "cover")
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(_png_payload(8, 8))
    model = _model(qgui_app)
    done = []
    model.artworkReencoded.connect(done.append)
    model.reencodeArtwork()
    for _ in range(200):
        if done:
            break
        qgui_app.processEvents()
        time.sleep(0.02)
    assert done and "Re-encoded 2" in done[0], done
    stored = C.load("local-doom").artwork.cover
    assert stored.endswith("cover.jpg")
    assert Path(stored).is_file() and not manual.exists()
    assert artwork.cached_path("local-doom", "cover") is not None
    assert not cached.exists()


def test_artwork_url_is_validated_before_downloading(qgui_app, xdg_env):
    model = _model(qgui_app)
    assert model.storeArtworkUrl("", "icon", "https://x/y.png") == "no-game"
    assert model.storeArtworkUrl("local-doom", "nope", "https://x/y.png") == "no-kind"
    assert model.storeArtworkUrl("local-doom", "icon", "file:///etc/passwd") == "bad-url"


def test_row_cover_uses_the_cached_artwork(qgui_app, xdg_env):
    """A local game's card cover is its own portrait art."""
    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    cover = artwork.grid_path("local-doom", "cover")
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(b"C")
    model = _model(qgui_app)
    row = next(
        i
        for i in range(model.rowCount())
        if model.data(model.index(i, 0), model.IdRole) == "local-doom"
    )
    assert model.data(model.index(row, 0), model.CoverRole) == str(cover)
    assert model.rowData(row)["gameCover"] == str(cover)


def test_row_banner_uses_the_cached_artwork(qgui_app, xdg_env):
    """The list banner is the wide cached art, separate from the cover."""
    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    banner = artwork.grid_path("local-doom", "banner")
    banner.parent.mkdir(parents=True, exist_ok=True)
    banner.write_bytes(b"B")
    model = _model(qgui_app)
    row = next(
        i
        for i in range(model.rowCount())
        if model.data(model.index(i, 0), model.IdRole) == "local-doom"
    )
    assert model.data(model.index(row, 0), model.BannerRole) == str(banner)
    assert model.rowData(row)["gameBanner"] == str(banner)
    assert model.rowData(row)["gameCover"] == ""


def test_row_icon_uses_the_artwork_source_appid(qgui_app, xdg_env):
    """An Artwork Source AppID wins over the game's own cached art."""
    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    local.artwork.artwork_appid = "480"
    C.save(local)
    own = artwork.grid_path("local-doom", "icon")
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_bytes(b"OWN")
    shared = artwork.grid_path("480", "icon")
    shared.write_bytes(b"SHARED")
    model = _model(qgui_app)
    row = next(
        i
        for i in range(model.rowCount())
        if model.data(model.index(i, 0), model.IdRole) == "local-doom"
    )
    assert model.data(model.index(row, 0), model.IconRole) == str(shared)
    assert model.effectiveArtwork("local-doom", "icon") == str(shared)
    assert model.effectiveArtwork("local-doom", "icon", "480") == str(shared)


def test_row_cover_uses_the_artwork_source_appid(qgui_app, xdg_env):
    """The Artwork Source AppID's portrait art is the card cover."""
    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    local.artwork.artwork_appid = "480"
    C.save(local)
    shared = artwork.grid_path("480", "cover")
    shared.parent.mkdir(parents=True, exist_ok=True)
    shared.write_bytes(b"C")
    model = _model(qgui_app)
    row = next(
        i
        for i in range(model.rowCount())
        if model.data(model.index(i, 0), model.IdRole) == "local-doom"
    )
    assert model.data(model.index(row, 0), model.CoverRole) == str(shared)
    assert model.rowData(row)["gameCover"] == str(shared)


def test_fetch_artwork_scans_the_local_folder_in_the_worker(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import artwork_service as arts

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    model = _model(qgui_app)
    started = []
    scanned = []

    class DeferredThread:
        def __init__(self, target=None, args=(), **kwargs):
            self.target = target
            self.args = args

        def start(self):
            started.append(self)

    monkeypatch.setattr(arts.threading, "Thread", DeferredThread)
    monkeypatch.setattr(arts, "local_folder_candidates", lambda appid: scanned.append(appid) or {})
    monkeypatch.setattr(
        arts.artmod,
        "art_gallery",
        lambda *args, **kwargs: {
            "provider": "steam",
            "groups": {
                "cover": [
                    {
                        "url": "https://cdn/c.png",
                        "thumb": "https://cdn/c.png",
                        "auto": True,
                        "label": "",
                        "note": "",
                    }
                ]
            },
            "igdb_id": "",
            "vndb_id": "",
            "game_id": "",
            "candidates": [],
            "error": "",
        },
    )
    assert model.fetchArtwork("local-doom", "steam") == ""
    assert scanned == []
    assert started
    started[-1].target(*started[-1].args)
    assert scanned == ["local-doom"]


def test_fetch_artwork_gallery_uses_the_typed_source_appid(qgui_app, xdg_env, monkeypatch):
    """A typed Artwork Source AppID is the gallery target, even before Save."""
    from tkarcade import artwork

    calls = []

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
        calls.append((appid, provider, tuple(names), igdb_id, vndb_id, game_id))
        return {
            "provider": "sgdb",
            "groups": {
                "cover": [
                    {
                        "url": "https://cdn/c.png",
                        "thumb": "https://cdn/c.png",
                        "auto": True,
                        "label": "",
                        "note": "",
                    }
                ]
            },
            "igdb_id": "",
            "vndb_id": "",
            "game_id": "7",
            "candidates": [],
            "error": "",
        }

    monkeypatch.setattr(artwork, "art_gallery", fake_gallery)
    local = C.GameConfig()
    local.general.appid = "local-quake"
    local.general.name = "Quake"
    local.general.custom_executable = "/bin/true"
    C.save(local)
    model = _model(qgui_app)
    seen = []
    model.artworkGallery.connect(lambda gid, data: seen.append((gid, data)))
    # The draft value wins over the saved config, like the old field did.
    assert model.fetchArtwork("local-quake", "", "480") == ""
    for _ in range(50):
        if seen:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    assert calls == [("480", "steam", (), "", "", "")], calls
    assert seen and seen[0][0] == "local-quake"
    assert seen[0][1]["provider"] == "sgdb"
    assert seen[0][1]["game_id"] == "7"
    assert seen[0][1]["groups"]["cover"][0]["auto"] is True
    # A non-numeric value is reported, not sent to the name search.
    assert model.fetchArtwork("local-quake", "", "not-a-number") == "no-appid"


def test_fetch_artwork_gallery_uses_the_game_name_and_its_provider(qgui_app, xdg_env, monkeypatch):
    """A local game opens the gallery by name, with its own provider."""
    from tkarcade import artwork

    calls = []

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
        calls.append((appid, provider, api_key, tuple(names)))
        return {
            "provider": "sgdb",
            "groups": {"cover": []},
            "igdb_id": "",
            "vndb_id": "",
            "game_id": "7",
            "candidates": [],
            "error": "no-art",
        }

    monkeypatch.setattr(artwork, "art_gallery", fake_gallery)
    local = C.GameConfig()
    local.general.appid = "local-quake"
    local.general.name = "Quake [v1.0]"
    local.general.custom_executable = "/bin/true"
    local.artwork.provider = "sgdb"
    C.save(local)
    model = _model(qgui_app)
    assert model.fetchArtwork("") == "no-game"
    started = []
    model.artworkFetched.connect(lambda gid, status, prov: started.append((gid, status, prov)))
    assert model.fetchArtwork("local-quake") == ""
    for _ in range(50):
        if started:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    assert started == [("local-quake", "no-art", "sgdb")], started
    # The name drops the version first, like the fetch used to.
    assert calls == [("local-quake", "sgdb", "", ("Quake", "Quake [v1.0]"))]
    # Without a name there is nothing to look up.
    local.general.name = ""
    C.save(local)
    assert model.fetchArtwork("local-quake") == "no-appid"


def test_fetch_artwork_gallery_reports_name_choices(qgui_app, xdg_env, monkeypatch):
    """Several provider entries: the dialog gets the list before any image."""
    from tkarcade import artwork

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
        return {
            "provider": "sgdb",
            "groups": {},
            "igdb_id": "",
            "vndb_id": "",
            "game_id": "",
            "candidates": [{"id": "5", "name": "Doom 3", "provider": "sgdb"}],
            "error": "no-match",
        }

    monkeypatch.setattr(artwork, "art_gallery", fake_gallery)
    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    C.save(local)
    model = _model(qgui_app)
    seen, statuses = [], []
    model.artworkChoices.connect(lambda gid, rows: seen.append((gid, rows)))
    model.artworkFetched.connect(lambda gid, status, prov: statuses.append(status))
    model.fetchArtwork("local-doom")
    for _ in range(50):
        if seen and statuses:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    assert seen and seen[0][0] == "local-doom"
    assert seen[0][1][0]["name"] == "Doom 3"
    assert statuses == ["choose"], statuses


def test_download_artwork_choices_stores_the_picks_and_fills_the_missing(
    qgui_app, xdg_env, monkeypatch
):
    """The confirm downloads the picks, then fills the source's missing kinds."""
    from pathlib import Path

    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.artwork.provider = "sgdb"
    C.save(local)
    stored, fills, ids = [], [], []

    monkeypatch.setattr(
        artwork,
        "store_choice",
        lambda appid, kind, url, provider: (
            stored.append((appid, kind, url, provider)) or Path(f"/tmp/{kind}.png")
        ),
    )
    monkeypatch.setattr(
        artwork,
        "store_sgdb_id",
        lambda appid, game_id, name="": ids.append((appid, game_id)),
    )

    def fake_best(
        appid,
        provider="steam",
        api_key="",
        kinds=artwork.FETCH_KINDS,
        force=False,
        names=(),
        igdb_id="",
        vndb_id="",
    ):
        fills.append((appid, provider, tuple(kinds), force, tuple(names)))
        return {
            "art": {"icon": Path("/tmp/icon.png")},
            "provider": "steam",
            "error": "",
            "name": "",
            "valid": False,
            "game_id": "",
            "igdb_id": "",
            "vndb_id": "",
            "candidates": [],
        }

    monkeypatch.setattr(artwork, "fetch_best", fake_best)
    model = _model(qgui_app)
    started = []
    model.artworkFetched.connect(lambda gid, status, prov: started.append((gid, status, prov)))
    picks = [{"kind": "cover", "url": "https://cdn/c.png", "provider": "sgdb"}]
    assert model.downloadArtworkChoices("local-doom", "sgdb", "", "", "", "7", picks) == ""
    for _ in range(50):
        if started:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    assert stored == [("local-doom", "cover", "https://cdn/c.png", "sgdb")], stored
    assert ids == [("local-doom", "7")], ids
    # Cover was offered; icon and banner stay to the chain.
    assert fills == [("local-doom", "sgdb", ("icon", "banner"), True, ("Doom",))], fills
    assert started == [("local-doom", "ok", "sgdb")], started


def test_download_artwork_choices_keeps_unselected_kinds(qgui_app, xdg_env, monkeypatch):
    """An empty pick marks a kind kept: the chain skips it, nothing is written."""
    from pathlib import Path

    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.artwork.provider = "vndb"
    C.save(local)
    stored, copies, fills = [], [], []

    monkeypatch.setattr(
        artwork,
        "store_choice",
        lambda appid, kind, url, provider: stored.append((kind, url)) or Path(f"/tmp/{kind}.png"),
    )
    monkeypatch.setattr(
        artwork,
        "store_kind_copy",
        lambda appid, kind, source, provider: (
            copies.append((kind, str(source), provider)) or Path(f"/tmp/{kind}.png")
        ),
    )

    def fake_best(
        appid,
        provider="steam",
        api_key="",
        kinds=artwork.FETCH_KINDS,
        force=False,
        names=(),
        igdb_id="",
        vndb_id="",
    ):
        fills.append(tuple(kinds))
        return {"art": {"icon": Path("/tmp/icon.png")}, "error": "", "provider": provider}

    monkeypatch.setattr(artwork, "fetch_best", fake_best)
    model = _model(qgui_app)
    started = []
    model.artworkFetched.connect(lambda gid, status, prov: started.append(status))
    picks = [
        {"kind": "banner", "url": "https://cdn/b.png", "provider": "vndb"},
        {"kind": "cover", "url": "", "provider": "vndb"},
        {"kind": "background", "url": "https://cdn/b.png", "provider": "vndb"},
    ]
    assert model.downloadArtworkChoices("local-doom", "vndb", "", "", "", "", picks) == ""
    for _ in range(50):
        if started:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    # The cover was offered and kept: no download, and no chain fill for it.
    assert stored == [("banner", "https://cdn/b.png")], stored
    assert copies == [("background", "/tmp/banner.png", "vndb")], copies
    assert fills == [("icon",)], fills
    assert started == ["ok"], started


def test_fetch_artwork_gallery_uses_the_picked_game_id(qgui_app, xdg_env, monkeypatch):
    """Picking a provider entry only resolves the game; the gallery follows."""
    from tkarcade import artwork

    calls = []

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
        calls.append(game_id)
        return {
            "provider": provider,
            "groups": {"cover": []},
            "igdb_id": "",
            "vndb_id": "",
            "game_id": game_id,
            "candidates": [],
            "error": "no-art",
        }

    monkeypatch.setattr(artwork, "art_gallery", fake_gallery)
    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    C.save(local)
    model = _model(qgui_app)
    finished = []
    model.artworkFetched.connect(lambda *args: finished.append(args))
    assert model.fetchArtwork("local-doom", "sgdb", "", "", "", "7") == ""
    for _ in range(50):
        if calls and finished:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    assert calls == ["7"], calls
    assert finished and finished[0][1] == "no-art"


def test_download_artwork_choices_stores_the_resolved_igdb_id(qgui_app, xdg_env, monkeypatch):
    """The resolved identity is written on confirm, not on the preview."""
    from pathlib import Path

    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-hades"
    local.general.name = "Hades"
    local.general.custom_executable = "/bin/true"
    C.save(local)
    monkeypatch.setattr(
        artwork, "store_choice", lambda appid, kind, url, provider: Path("/tmp/c.png")
    )
    # Every other kind already has a cache file: no chain pass.
    monkeypatch.setattr(artwork, "cached_path", lambda appid, kind: Path("/tmp/x.png"))
    model = _model(qgui_app)
    started, resolved = [], []
    model.artworkFetched.connect(lambda gid, status, prov: started.append(status))
    model.igdbResolved.connect(lambda gid, ident: resolved.append((gid, ident)))
    picks = [{"kind": "cover", "url": "https://cdn/c.png", "provider": "igdb"}]
    assert model.downloadArtworkChoices("local-hades", "igdb", "", "1", "", "", picks) == ""
    for _ in range(50):
        if started:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    assert started == ["ok"], started
    assert C.load("local-hades").metadata.igdb_id == "1"
    assert resolved == [("local-hades", "1")], resolved

    # A source AppID's identity is not this game's metadata.
    local = C.load("local-hades")
    local.artwork.artwork_appid = "480"
    C.save(local)
    started.clear()
    resolved.clear()
    assert (
        model.downloadArtworkChoices(
            "local-hades",
            "igdb",
            "480",
            "2",
            "",
            "",
            [{"kind": "cover", "url": "https://cdn/c.png", "provider": "igdb"}],
        )
        == ""
    )
    for _ in range(50):
        if started:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    assert started == ["ok"], started
    assert C.load("local-hades").metadata.igdb_id == "1"
    assert resolved == [], resolved


def test_clear_fetched_artwork_uses_the_game_id(qgui_app, xdg_env):
    """Clear works on a local game: the cache sits under its own id."""
    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    C.save(local)
    cover = artwork.grid_path("local-doom", "cover")
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(b"P")
    model = _model(qgui_app)
    assert model.clearFetchedArtwork("") == "no-game"
    assert model.clearFetchedArtwork("local-doom") == "done"
    assert artwork.cached_path("local-doom", "cover") is None
    assert artwork.is_cleared("local-doom") is True
    assert model.artworkStatus("local-doom") == "cleared"
    # The preview goes empty too: no Steam art, no exe icon, no sibling.
    assert model.artworkPreview("local-doom", "cover") == ""


def test_clear_artwork_empties_the_tile(qgui_app, xdg_env):
    """The tile's clear drops the downloaded copy, not only the manual slot."""
    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    C.save(local)
    cover = artwork.grid_path("local-doom", "cover")
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(b"P")
    model = _model(qgui_app)
    assert model.artworkPreview("local-doom", "cover") != ""
    assert model.clearArtwork("local-doom", "cover") is True
    assert artwork.cached_path("local-doom", "cover") is None
    assert artwork.is_kind_cleared("local-doom", "cover") is True
    assert model.artworkPreview("local-doom", "cover") == ""


def test_clear_fetched_artwork_uses_the_source_appid(qgui_app, xdg_env):
    """Clear targets the typed AppID, whose cache other games may share."""
    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    C.save(local)
    shared = artwork.grid_path("480", "cover")
    shared.parent.mkdir(parents=True, exist_ok=True)
    shared.write_bytes(b"P")
    model = _model(qgui_app)
    # The draft AppID wins over the saved (empty) config.
    assert model.clearFetchedArtwork("local-doom", "480") == "done"
    assert artwork.cached_path("480", "cover") is None
    assert artwork.is_cleared("480") is True
    assert model.artworkStatus("local-doom", "480") == "cleared"


def test_download_artwork_choices_clears_the_game_mark_with_a_source_appid(
    qgui_app, xdg_env, monkeypatch
):
    """The confirm restores a sourced tile: the game's own Clear mark goes too."""
    from pathlib import Path

    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    local.artwork.artwork_appid = "480"
    C.save(local)
    source_cover = artwork.grid_path("480", "cover")
    source_cover.parent.mkdir(parents=True, exist_ok=True)
    source_cover.write_bytes(b"P")
    model = _model(qgui_app)
    assert model.clearArtwork("local-doom", "cover") is True
    assert artwork.is_kind_cleared("local-doom", "cover") is True

    stored = []
    monkeypatch.setattr(
        artwork,
        "store_choice",
        lambda appid, kind, url, provider: (
            stored.append((appid, kind, url, provider)) or Path("/tmp/c.png")
        ),
    )
    # Every other kind already has a cache file: no chain pass.
    monkeypatch.setattr(artwork, "cached_path", lambda appid, kind: Path("/tmp/x.png"))
    started = []
    model.artworkFetched.connect(lambda gid, status, prov: started.append(status))
    picks = [{"kind": "cover", "url": "https://cdn/c.png", "provider": "steam"}]
    assert model.downloadArtworkChoices("local-doom", "steam", "480", "", "", "", picks) == ""
    for _ in range(50):
        if started:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    assert started == ["ok"], started
    assert stored == [("480", "cover", "https://cdn/c.png", "steam")], stored
    # The per-tile Clear marked the game; the source AppID has the file.
    assert artwork.is_kind_cleared("local-doom", "cover") is False


def test_fetch_artwork_gallery_passes_the_draft_igdb_id(qgui_app, xdg_env, monkeypatch):
    """A just-picked IGDB entry reaches the gallery query before Save."""
    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-hades"
    local.general.name = "Hades"
    local.general.custom_executable = "/bin/true"
    C.save(local)
    calls = []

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
        calls.append((appid, provider, igdb_id, vndb_id))
        return {
            "provider": provider,
            "groups": {"cover": []},
            "igdb_id": igdb_id,
            "vndb_id": "",
            "game_id": "",
            "candidates": [],
            "error": "no-art",
        }

    monkeypatch.setattr(artwork, "art_gallery", fake_gallery)
    model = _model(qgui_app)
    started = []
    model.artworkFetched.connect(lambda gid, status, prov: started.append(status))
    assert model.fetchArtwork("local-hades", "igdb", "", "1145360") == ""
    for _ in range(50):
        if started:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    assert started == ["no-art"], started
    assert calls == [("local-hades", "igdb", "1145360", "")], calls


def test_fetch_artwork_gallery_does_not_save_the_identity(qgui_app, xdg_env, monkeypatch):
    """The preview resolves the IGDB id but writes nothing before confirm."""
    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-hades"
    local.general.name = "Hades"
    local.general.custom_executable = "/bin/true"
    C.save(local)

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
        return {
            "provider": "igdb",
            "groups": {
                "cover": [
                    {
                        "url": "https://cdn/c.png",
                        "thumb": "https://cdn/c.png",
                        "auto": True,
                        "label": "",
                        "note": "",
                    }
                ]
            },
            "igdb_id": "1",
            "vndb_id": "",
            "game_id": "",
            "candidates": [],
            "error": "",
        }

    monkeypatch.setattr(artwork, "art_gallery", fake_gallery)
    model = _model(qgui_app)
    seen, resolved = [], []
    model.artworkGallery.connect(lambda gid, data: seen.append((gid, data)))
    model.igdbResolved.connect(lambda gid, ident: resolved.append((gid, ident)))
    assert model.fetchArtwork("local-hades", "igdb", "") == ""
    for _ in range(50):
        if seen:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    assert seen and seen[0][1]["igdb_id"] == "1"
    assert C.load("local-hades").metadata.igdb_id == ""
    assert resolved == [], resolved


def test_download_artwork_choices_clears_the_game_mark(qgui_app, xdg_env, monkeypatch):
    """A gallery pick is an explicit restore; the game's own mark goes too."""
    from pathlib import Path

    from tkarcade import artwork

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = "/bin/true"
    C.save(local)
    artwork.clear_kind("local-doom", "cover")
    assert artwork.is_kind_cleared("local-doom", "cover") is True
    monkeypatch.setattr(
        artwork, "store_choice", lambda appid, kind, url, provider: Path("/tmp/c.png")
    )
    # Every other kind already has a cache file: no chain pass.
    monkeypatch.setattr(artwork, "cached_path", lambda appid, kind: Path("/tmp/x.png"))
    model = _model(qgui_app)
    started = []
    model.artworkFetched.connect(lambda gid, status, prov: started.append(status))
    picks = [{"kind": "cover", "url": "https://cdn/c.png", "provider": "sgdb"}]
    assert model.downloadArtworkChoices("local-doom", "sgdb", "", "", "", "7", picks) == ""
    for _ in range(50):
        if started:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    assert started == ["ok"], started
    assert artwork.is_kind_cleared("local-doom", "cover") is False


def test_orphaned_leftovers_finds_cached_artwork(qgui_app, xdg_env):
    from tkarcade import artwork as A
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    grid = A.grid_path("steam-620", "cover")
    grid.parent.mkdir(parents=True)
    grid.write_bytes(b"png")
    A.manifest_path("steam-620").write_text("{}")
    proton = xdg.app_cache_dir() / "protondb"
    proton.mkdir(parents=True)
    (proton / "steam-620.json").write_text("{}")

    model = GameListModel()
    rows = model.orphanedLeftovers()
    assert len(rows) == 1
    assert rows[0]["appid"] == "steam-620"
    assert rows[0]["artwork"] == 3
    assert model.cleanLeftovers(["steam-620"], False) == 1
    assert A.cache_files("steam-620") == []
    assert not (proton / "steam-620.json").exists()
    assert model.orphanedLeftovers() == []


def test_stored_images_keeps_a_kind_named_game_cover(xdg_env):
    """A cover whose game ID ends in `-icon` is still a cover."""
    from tkarcade import artwork
    from tkarcade.gui import artwork_io as artio

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom-icon"
    C.save(cfg)
    cover = artwork.grid_path("local-doom-icon", "cover")
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(b"x")
    assert (cover, "cover") in artio.stored_images()
