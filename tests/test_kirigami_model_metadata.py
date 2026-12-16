"""Kirigami model metadata cases (split from test_kirigami_model.py)."""

import json
import time

from tkarcade import config as C
from tkarcade import metadata as metamod


def test_steam_metadata_fills_only_empty_and_unlocked(qgui_app, xdg_env):
    """A new Steam game absorbs the store answer; typed and locked stay."""
    from tkarcade.gui.metadata_service import _fill_metadata

    cfg = C.GameConfig()
    cfg.general.appid = "steam-620"
    cfg.metadata.developer = "Typed Studio"
    cfg.metadata.locked = "publisher"
    payload = {
        "description": "Store synopsis.",
        "developer": "Store Studio",
        "publisher": "Store Publisher",
        "genre": "Action",
        "series": "",
        "age_ratings": ["PEGI 12", "Bogus 99"],
        "date": "1993-12-10",
        "tags": ["Action", "Action", "Single-player"],
    }
    assert _fill_metadata(cfg, payload) is True
    assert cfg.metadata.description == "Store synopsis."
    assert cfg.metadata.developer == "Typed Studio"
    assert cfg.metadata.publisher == ""
    assert cfg.metadata.genre == "Action"
    assert cfg.metadata.series == ""
    assert cfg.metadata.age_ratings == ["PEGI 12"]
    assert cfg.metadata.date == "1993-12-10"
    assert cfg.metadata.tags == ["Action", "Single-player"]
    # Second pass changes nothing: only the locked field is still empty.
    assert _fill_metadata(cfg, payload) is False


def test_steam_metadata_respects_a_locked_tags_list(qgui_app, xdg_env):
    """A locked Tags list is not filled by the silent Steam pass."""
    from tkarcade.gui.metadata_service import _fill_metadata

    cfg = C.GameConfig()
    cfg.general.appid = "steam-620"
    cfg.metadata.locked = "tags"
    assert _fill_metadata(cfg, {"tags": ["Action"]}) is False
    assert cfg.metadata.tags == []


def test_steam_metadata_drops_an_invalid_date(qgui_app, xdg_env):
    """A date the config cannot store stays out of the auto-fill."""
    from tkarcade.gui.metadata_service import _fill_metadata

    cfg = C.GameConfig()
    cfg.general.appid = "steam-70"
    assert _fill_metadata(cfg, {"date": "soon"}) is False
    assert cfg.metadata.date == ""


def test_metadata_fill_appends_new_links_and_keeps_manual_ones(qgui_app, xdg_env):
    """Provider page links append by url; manual rows are never touched."""
    from tkarcade.gui.metadata_service import _fill_metadata

    cfg = C.GameConfig()
    cfg.general.appid = "itch-fjords"
    cfg.metadata.links = [{"name": "My Page", "url": "https://example.org/fjords"}]
    payload = {
        "links": [
            {"name": "Steam", "url": "https://store.steampowered.com/app/570/"},
            {"name": "Again", "url": "https://example.org/fjords"},
        ]
    }
    assert _fill_metadata(cfg, payload) is True
    assert cfg.metadata.links == [
        {"name": "My Page", "url": "https://example.org/fjords"},
        {"name": "Steam", "url": "https://store.steampowered.com/app/570/"},
    ]
    # A second download finds nothing new to append.
    assert _fill_metadata(cfg, payload) is False


def test_stale_metadata_batch_rows_are_dropped(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    model._batch_gen = 2
    rows: list[int] = []
    finished: list[int] = []
    model.metadataBatchRow.connect(rows.append)
    model.metadataBatchFinished.connect(finished.append)
    monkeypatch.setattr(model, "_metadata_batch_row", lambda appid, source: {"id": appid})
    model._metadata_batch_worker(["local-a"], "vndb", 1)
    assert rows == [] and finished == []
    model._metadata_batch_worker(["local-a"], "vndb", 2)
    assert rows == [0] and finished == [1]


def test_open_protondb_rejects_local(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    assert GameListModel().openProtonDB("local-doom") is False


def test_open_protondb_handoff(qgui_app, xdg_env, monkeypatch):
    from PySide6.QtGui import QDesktopServices

    from tkarcade.gui.model import GameListModel

    opened = []
    monkeypatch.setattr(
        QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True
    )
    assert GameListModel().openProtonDB("42") is True
    assert opened == ["https://www.protondb.com/app/42"]


def test_metadata_suffix_and_name_split(qgui_app, xdg_env):
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    C.save(cfg)
    model = GameListModel()
    out = dict(model.loadGame("local-doom"))
    out["name"] = "Doom [v1.2]"
    out["tag"] = "Beta"
    assert model.saveGame("local-doom", out) == "local-doom"
    saved = C.load("local-doom")
    assert saved.general.name == "Doom"
    assert saved.metadata.version == "v1.2"
    assert saved.metadata.tag == "Beta"
    proxy = GameFilterModel()
    proxy.setSourceModel(model)
    assert proxy.rowData(0)["gameName"] == "Doom [v1.2] (Beta)"
    # A trailing state label moves into the tag; a year stays in the name.
    out["name"] = "Doom (Completed)"
    out["tag"] = ""
    assert model.saveGame("local-doom", out) == "local-doom"
    saved = C.load("local-doom")
    assert saved.general.name == "Doom"
    assert saved.metadata.tag == "Completed"
    out["name"] = "DOOM (1993)"
    assert model.saveGame("local-doom", out) == "local-doom-1993"
    assert C.load("local-doom-1993").general.name == "DOOM (1993)"
    assert model.metadataDateValid("2026-10") is True
    assert model.metadataDateValid("2026-13") is False


def test_metadata_fields_and_status_role(qgui_app, xdg_env):
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    cfg.metadata.description = "A synopsis."
    cfg.metadata.developer = "id Software"
    cfg.metadata.publisher = "Bethesda"
    cfg.metadata.genre = "Action, Shooter"
    cfg.metadata.series = "Doom"
    cfg.metadata.age_ratings = ["PEGI 12", "ESRB T"]
    cfg.metadata.region = "world"
    cfg.metadata.status = "completed"
    C.save(cfg)
    model = GameListModel()
    fields = model.loadGame("local-doom")
    assert fields["description"] == "A synopsis."
    assert fields["developer"] == "id Software"
    assert fields["age_ratings"] == ["PEGI 12", "ESRB T"]
    assert fields["region"] == "world"
    assert fields["status"] == "completed"
    out = dict(fields)
    out["status"] = "playing"
    assert model.saveGame("local-doom", out) == "local-doom"
    assert C.load("local-doom").metadata.status == "playing"
    model.refresh()
    proxy = GameFilterModel()
    proxy.setSourceModel(model)
    assert proxy.rowData(0)["gameStatus"] == "playing"
    assert proxy.rowData(0)["gameStatusBg"] == "#81C784"
    assert proxy.rowData(0)["gameStatusFg"] == "#000000"
    assert model.data(model.index(0, 0), GameListModel.StatusRole) == "playing"
    groups = model.ageRatingGroups()
    assert [group["name"] for group in groups] == [
        "ACB",
        "CERO",
        "ClassInd",
        "ESRB",
        "GRAC",
        "IARC",
        "PEGI",
        "USK",
    ]
    assert [group["default"] for group in groups] == [
        False,
        True,
        True,
        True,
        False,
        False,
        True,
        False,
    ]
    assert "PEGI 12" in groups[6]["ratings"]
    assert isinstance(model.symbolFontFamily(), str)


def test_protondb_info_reads_the_cache(qgui_app, xdg_env):

    from tkarcade import protondb as P
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "620"
    C.save(cfg)
    path = P.cache_path("steam-620")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"saved": int(time.time()), "data": {"tier": "gold"}}),
        encoding="utf-8",
    )
    model = GameListModel()
    info = model.protonDBInfo("steam-620")
    assert info["tier"] == "Gold"
    assert info["bg"] == "#FFC107"
    assert model.protonDBInfo("local-doom") == {}


def test_fetch_metadata_targets_the_store_link(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import model as M

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.metadata.steam_appid = "620"
    C.save(cfg)
    model = M.GameListModel()
    got = []
    model.metadataFetched.connect(lambda appid, data: got.append((appid, data)))
    calls = []
    monkeypatch.setattr(
        metamod,
        "download",
        lambda provider, appid, target="", release="": (
            calls.append((provider, appid, target, release))
            or {"description": "Portal", "developer": "Valve"}
        ),
    )
    model._metadata_worker("local-doom", "steam", model._steam_target("local-doom"))
    assert calls == [("steam", "local-doom", "620", "")]
    assert got == [("local-doom", {"description": "Portal", "developer": "Valve"})]

    # No Steam AppID: the dialog is told at once, without a worker.
    got.clear()
    model.fetchMetadata("local-other", "steam", "")
    assert got == [("local-other", {})]


def test_metadata_provider_workers(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import model as M

    model = M.GameListModel()
    choices = []
    got = []
    model.metadataChoices.connect(lambda appid, rows: choices.append((appid, rows)))
    model.metadataFetched.connect(lambda appid, data: got.append((appid, data)))
    monkeypatch.setattr(
        metamod,
        "search",
        lambda provider, query: [{"id": "v2002", "name": query}] if provider == "vndb" else [],
    )
    model._metadata_search_worker("local-sg", "vndb", "Steins;Gate")
    assert choices == [("local-sg", [{"id": "v2002", "name": "Steins;Gate"}])]

    calls = []
    monkeypatch.setattr(
        metamod,
        "download",
        lambda provider, appid, target="", release="": (
            calls.append((provider, appid, target, release)) or {"description": "Syn"}
        ),
    )
    model._metadata_worker("local-sg", "vndb", "v2002", "r1")
    model._metadata_worker("local-hades", "igdb", "1145360")
    assert calls == [
        ("vndb", "local-sg", "v2002", "r1"),
        ("igdb", "local-hades", "1145360", ""),
    ]
    assert got == [
        ("local-sg", {"description": "Syn"}),
        ("local-hades", {"description": "Syn"}),
    ]

    releases = []
    model.metadataReleases.connect(
        lambda appid, target, rows: releases.append((appid, target, rows))
    )
    monkeypatch.setattr(
        metamod,
        "releases",
        lambda provider, target: [{"id": "r1", "name": target, "detail": "", "langs": ["ja"]}],
    )
    model._metadata_releases_worker("local-sg", "vndb", "v2002")
    assert releases == [
        (
            "local-sg",
            "v2002",
            [{"id": "r1", "name": "v2002", "detail": "", "langs": ["ja"]}],
        )
    ]
    releases.clear()
    model.fetchReleases("local-sg", "vndb", "  ")
    assert releases == [("local-sg", "  ", [])]

    # An unknown provider and an empty title answer at once, no worker.
    got.clear()
    model.fetchMetadata("local-sg", "nope", "")
    assert got == [("local-sg", {})]
    choices.clear()
    model.searchMetadata("local-sg", "vndb", "  ")
    assert choices == [("local-sg", [])]


def test_metadata_batch_uses_the_stored_identity(qgui_app, xdg_env, monkeypatch):
    """A stored id wins over the source; only a bare game is searched."""
    from tkarcade.gui import model as M

    steam = C.GameConfig()
    steam.general.appid = "steam-620"
    C.save(steam)
    vndb = C.GameConfig()
    vndb.general.appid = "local-sg"
    vndb.metadata.vndb_id = "v2002"
    C.save(vndb)
    igdb = C.GameConfig()
    igdb.general.appid = "local-hades"
    igdb.metadata.igdb_id = "1145360"
    C.save(igdb)
    linked = C.GameConfig()
    linked.general.appid = "local-doom"
    linked.metadata.steam_appid = "2280"
    C.save(linked)
    bare = C.GameConfig()
    bare.general.appid = "local-bare"
    C.save(bare)

    model = M.GameListModel()
    searches = []
    monkeypatch.setattr(
        metamod,
        "search",
        lambda provider, query: (
            searches.append((provider, query)) or [{"id": "999", "name": query}]
        ),
    )
    calls = []
    monkeypatch.setattr(
        metamod,
        "download",
        lambda provider, appid, target="", release="": (
            calls.append((provider, appid, target)) or {"description": "Syn"}
        ),
    )
    row = model._metadata_batch_row("steam-620", "vndb")
    assert (row["provider"], row["target"], row["searched"]) == ("steam", "620", False)
    row = model._metadata_batch_row("local-sg", "steam")
    assert (row["provider"], row["target"]) == ("vndb", "v2002")
    row = model._metadata_batch_row("local-hades", "steam")
    assert (row["provider"], row["target"]) == ("igdb", "1145360")
    row = model._metadata_batch_row("local-doom", "vndb")
    assert (row["provider"], row["target"]) == ("steam", "2280")
    assert row["state"] == "ok"
    assert row["fields"] == "Description"
    assert searches == []
    assert ("steam", "steam-620", "620") in calls


def test_metadata_batch_searches_and_flags_only_the_exact_title(qgui_app, xdg_env, monkeypatch):
    """A title search fills the row; only the game's own title is pre-checked."""
    from tkarcade.gui import model as M

    exact = C.GameConfig()
    exact.general.appid = "local-doom"
    exact.general.name = "DOOM"
    exact.metadata.date = "1993-12-10"
    C.save(exact)
    near = C.GameConfig()
    near.general.appid = "local-doom2"
    near.general.name = "Doom Eternal"
    C.save(near)
    empty = C.GameConfig()
    empty.general.appid = "local-filled"
    empty.general.name = "Other Game"
    empty.metadata.description = "Typed"
    C.save(empty)

    model = M.GameListModel()
    monkeypatch.setattr(
        metamod,
        "search",
        lambda provider, query: (
            [{"id": "2280", "name": "DOOM (1993)"}] if query in ("DOOM", "Doom Eternal") else []
        ),
    )
    monkeypatch.setattr(
        metamod,
        "download",
        lambda provider, appid, target="", release="": {"description": "Store"},
    )
    row = model._metadata_batch_row("local-doom", "steam")
    assert (row["state"], row["exact"], row["searched"]) == ("ok", True, True)
    assert row["match"] == "DOOM (1993)"
    assert row["target"] == "2280"
    assert model._same_title("DOOM", "DOOM (2016)", "1993") is False
    assert model._same_title("DOOM", "DOOM (1993)", "1993") is True
    assert model._same_title("DOOM", "DOOM (1993)", "") is False
    row = model._metadata_batch_row("local-doom2", "steam")
    assert (row["state"], row["exact"]) == ("ok", False)
    row = model._metadata_batch_row("local-filled", "steam")
    assert row["state"] == "no-match"
    monkeypatch.setattr(metamod, "search", lambda provider, query: [{"id": "1", "name": "Typed"}])
    monkeypatch.setattr(metamod, "download", lambda *a, **k: None)
    assert model._metadata_batch_row("local-filled", "steam")["state"] == "no-data"

    # Nothing to fill on a game that already carries every field and an id.
    monkeypatch.setattr(metamod, "search", lambda provider, query: [{"id": "620", "name": "All"}])
    monkeypatch.setattr(
        metamod,
        "download",
        lambda *a, **k: {
            "description": "Store",
            "developer": "Dev",
            "publisher": "Pub",
            "genre": "Action",
            "series": "S",
            "date": "1993-12-10",
            "tags": ["Action"],
            "age_ratings": ["PEGI 12"],
        },
    )
    filled = C.GameConfig()
    filled.general.appid = "local-all"
    filled.general.name = "All"
    filled.metadata.steam_appid = "620"
    for name in ("description", "developer", "publisher", "genre", "series"):
        setattr(filled.metadata, name, "x")
    filled.metadata.date = "1993-12-10"
    filled.metadata.tags = ["Action"]
    filled.metadata.age_ratings = ["PEGI 12"]
    C.save(filled)
    assert model._metadata_batch_row("local-all", "steam")["state"] == "empty"


def test_metadata_batch_worker_reports_rows_and_stops(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import model as M

    one = C.GameConfig()
    one.general.appid = "steam-620"
    C.save(one)
    two = C.GameConfig()
    two.general.appid = "steam-70"
    C.save(two)
    model = M.GameListModel()
    monkeypatch.setattr(metamod, "download", lambda *a, **k: {"description": "Syn"})
    rows = []
    finished = []
    model.metadataBatchRow.connect(
        lambda index: rows.append((index, model.batchMetadataRow(index)["id"]))
    )
    model.metadataBatchFinished.connect(finished.append)
    model._metadata_batch_worker(["steam-620", "steam-70"], "vndb", model._batch_gen)
    assert rows == [(0, "steam-620"), (1, "steam-70")]
    assert finished == [2]

    rows.clear()
    finished.clear()
    model._batch_cancel = True
    model._metadata_batch_worker(["steam-620", "steam-70"], "vndb", model._batch_gen)
    assert rows == []
    assert finished == [2]


def test_apply_metadata_batch_fills_and_stores_the_identity(qgui_app, xdg_env, monkeypatch):
    """Apply writes empty fields, stores a searched id, and never merges."""
    from tkarcade.gui import model as M

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.metadata.locked = "developer"
    C.save(cfg)
    broken = C.GameConfig()
    broken.general.appid = "local-broken"
    C.save(broken)
    model = M.GameListModel()
    monkeypatch.setattr(
        metamod,
        "cached",
        lambda provider, appid, target="", release="": (
            {"description": "Store", "developer": "Dev", "tags": ["Action"]},
            True,
        ),
    )
    entry = {"id": "local-doom", "provider": "vndb", "target": "v2002", "searched": True}
    assert model.applyMetadataBatch([entry]) == "Filled 1 Game(s); 0 Skipped, 0 Failed."
    saved = C.load("local-doom")
    assert saved.metadata.description == "Store"
    assert saved.metadata.developer == ""
    assert saved.metadata.tags == ["Action"]
    assert saved.metadata.vndb_id == "v2002"
    # A second pass has nothing left to write.
    assert model.applyMetadataBatch([entry]) == "Nothing to Fill."
    # The list fields never merge into a game that carries its own.
    saved.metadata.tags = ["Manual"]
    C.save(saved)
    assert model.applyMetadataBatch([entry]) == "Nothing to Fill."
    assert C.load("local-doom").metadata.tags == ["Manual"]
    # An entry without a known provider is skipped, not written.
    assert model.applyMetadataBatch([{"id": "gone", "provider": "nope", "target": "1"}]) == (
        "Nothing to Fill."
    )
    # A save that fails counts as failed and leaves that config alone.
    real_save = M.cfgmod.save
    monkeypatch.setattr(
        M.cfgmod,
        "save",
        lambda cfg: (
            real_save(cfg)
            if cfg.general.appid != "local-broken"
            else (_ for _ in ()).throw(OSError("x"))
        ),
    )
    assert (
        model.applyMetadataBatch(
            [{"id": "local-broken", "provider": "steam", "target": "999", "searched": False}]
        )
        == "Filled 0 Game(s); 0 Skipped, 1 Failed."
    )
    assert C.load("local-broken").metadata.description == ""


def test_igdb_configured_needs_both_parts(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.igdbConfigured() is False
    prefs = C.Preferences()
    prefs.igdb_client_id = "cid"
    C.save_preferences(prefs)
    assert model.igdbConfigured() is False
    prefs.igdb_client_secret = "sec"
    C.save_preferences(prefs)
    assert model.igdbConfigured() is True


def test_igdb_id_survives_the_form_map(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    appid = model.saveGame(
        "",
        {
            "name": "Hades",
            "custom_executable": "/bin/true",
            "runtime_type": "native",
            "igdb_id": " 1145360 ",
        },
    )
    assert C.load(appid).metadata.igdb_id == "1145360"
    assert model.loadGame(appid)["igdb_id"] == "1145360"


def test_vndb_id_survives_the_form_map(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    appid = model.saveGame(
        "",
        {
            "name": "Steins;Gate",
            "custom_executable": "/bin/true",
            "runtime_type": "native",
            "vndb_id": "V2002",
        },
    )
    assert C.load(appid).metadata.vndb_id == "v2002"
    assert model.loadGame(appid)["vndb_id"] == "v2002"


def test_metadata_locks_survive_the_form_map(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    appid = model.saveGame(
        "",
        {
            "name": "Doom",
            "custom_executable": "/bin/true",
            "runtime_type": "native",
            "locked": "developer, bogus, description",
        },
    )
    assert C.load(appid).metadata.locked == "description,developer"
    assert model.loadGame(appid)["locked"] == "description,developer"


def test_row_skips_protondb_for_local_games(qgui_app, xdg_env, monkeypatch):
    """A local game without a Steam store link keeps the column blank."""
    from tkarcade.gui import model as M

    for appid in ("local-doom", "steam-620"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        C.save(cfg)
    model = M.GameListModel()
    calls = []
    monkeypatch.setattr(
        M.pdbmod, "cached", lambda appid, target="": calls.append(appid) or ({}, False)
    )
    local = model._row("local-doom", {}, {})
    assert calls == []
    assert local[4] == ""
    steam = model._row("steam-620", {}, {})
    assert calls == ["steam-620"]
    assert steam[4] == ""


def test_metadata_batch_passes_the_stored_vndb_release(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import model as M

    cfg = C.GameConfig()
    cfg.general.appid = "local-vn"
    cfg.metadata.vndb_id = "v2002"
    cfg.metadata.vndb_release = "r1234"
    C.save(cfg)
    calls = []
    monkeypatch.setattr(
        metamod,
        "download",
        lambda provider, appid, target="", release="": (
            calls.append((provider, target, release)) or {"description": "Syn"}
        ),
    )
    row = M.GameListModel()._metadata_batch_row("local-vn", "vndb")
    assert row["searched"] is False
    assert calls == [("vndb", "v2002", "r1234")]


def test_apply_metadata_batch_passes_the_stored_vndb_release(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import model as M

    cfg = C.GameConfig()
    cfg.general.appid = "local-vn"
    cfg.metadata.vndb_id = "v2002"
    cfg.metadata.vndb_release = "r1234"
    C.save(cfg)
    calls = []
    monkeypatch.setattr(
        metamod,
        "cached",
        lambda provider, appid, target="", release="": (
            calls.append(release) or {"description": "Syn"},
            True,
        ),
    )
    message = M.GameListModel().applyMetadataBatch(
        [{"id": "local-vn", "provider": "vndb", "target": "v2002", "searched": False}]
    )
    assert calls == ["r1234"]
    assert "Filled 1" in message


def test_apply_metadata_batch_never_downloads_when_cache_is_missing(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import model as M

    cfg = C.GameConfig()
    cfg.general.appid = "local-vn"
    cfg.metadata.vndb_id = "v2002"
    C.save(cfg)
    calls = []
    monkeypatch.setattr(metamod, "cached", lambda *args, **kwargs: (None, False))
    monkeypatch.setattr(metamod, "download", lambda *args, **kwargs: calls.append(args))
    message = M.GameListModel().applyMetadataBatch(
        [{"id": "local-vn", "provider": "vndb", "target": "v2002", "searched": False}]
    )
    assert message == "Preview Expired; Resolve the Rows Again."
    assert calls == []


def test_apply_metadata_batch_uses_the_preview_cache(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import model as M

    cfg = C.GameConfig()
    cfg.general.appid = "local-vn"
    cfg.metadata.vndb_id = "v2002"
    C.save(cfg)
    calls = []
    monkeypatch.setattr(
        metamod,
        "cached",
        lambda provider, appid, target="", release="": ({"description": "Cached"}, True),
    )
    monkeypatch.setattr(metamod, "download", lambda *args, **kwargs: calls.append(args) or None)
    message = M.GameListModel().applyMetadataBatch(
        [{"id": "local-vn", "provider": "vndb", "target": "v2002", "searched": False}]
    )
    assert "Filled 1" in message
    assert calls == []
