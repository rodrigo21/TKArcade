"""Kirigami game list model (QtCore only, no widgets)."""

import json
import os
import time
from pathlib import Path

import pytest

from tkarcade import config as C
from tkarcade import metadata as metamod
from tkarcade import runtime_archives as archivesmod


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


def test_save_game_keeps_link_rows(qgui_app, xdg_env):
    """The form map's links persist cleaned; a map without the key keeps them."""
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    C.save(cfg)
    model = GameListModel()
    values = model.templateGame("local-doom")
    values["links"] = [{"name": "", "url": "https://example.org/x"}]
    assert model.saveGame("local-doom", values) == "local-doom"
    kept = [{"name": "example.org", "url": "https://example.org/x"}]
    assert C.load("local-doom").metadata.links == kept
    # An older form map without the key must not clear the rows.
    values = model.templateGame("local-doom")
    del values["links"]
    assert model.saveGame("local-doom", values) == "local-doom"
    assert C.load("local-doom").metadata.links == kept


def _model(qgui_app):
    from tkarcade.gui.model import GameListModel

    return GameListModel()


def _rows(model):
    return [
        (
            model.data(model.index(i, 0), model.IdRole),
            model.data(model.index(i, 0), model.NameRole),
            model.data(model.index(i, 0), model.OriginRole),
            model.data(model.index(i, 0), model.PlayedRole),
            model.data(model.index(i, 0), model.TierRole),
        )
        for i in range(model.rowCount())
    ]


def test_role_names_match_role_ids(qgui_app):
    """ROLE_NAMES mirrors roleNames() in id order (both from the one table)."""
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    names = [bytes(value).decode() for value in model.roleNames().values()]
    assert names == list(GameListModel.ROLE_NAMES)


def test_restart_app_checks_the_spawn_result(qgui_app, monkeypatch):
    """A failed detached start must not quit; a successful one does."""
    from PySide6.QtCore import QCoreApplication, QProcess

    from tkarcade.gui.model import GameListModel

    quit_calls: list[bool] = []
    monkeypatch.setattr(QProcess, "startDetached", staticmethod(lambda *args: (False, 0)))
    monkeypatch.setattr(QCoreApplication, "quit", staticmethod(lambda: quit_calls.append(True)))
    model = GameListModel()
    model.restartApp()
    assert quit_calls == []
    monkeypatch.setattr(QProcess, "startDetached", staticmethod(lambda *args: (True, 123)))
    model.restartApp()
    assert quit_calls == [True]


def test_log_tail_and_diagnostics(qgui_app, xdg_env):
    """The viewer reads bounded tails and diagnostics avoid secrets."""
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-log"
    cfg.general.name = "Log Test"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    log_path = xdg.game_log_file("local-log")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("\n".join(f"line {i}" for i in range(1, 701)) + "\n")
    model = GameListModel()
    assert model.logPath("local-log", "game") == str(log_path)
    tail = model.logTail("local-log", "game").splitlines()
    assert len(tail) == 500
    assert tail[-1] == "line 700"
    assert tail[0] == "line 201"
    assert model.logTail("local-missing", "game") == ""
    launcher_log = xdg.log_file()
    launcher_log.parent.mkdir(parents=True, exist_ok=True)
    launcher_log.write_text("launcher line\n")
    assert model.logTail("", "launcher") == "launcher line"
    diagnostics = model.diagnostics("local-log")
    assert diagnostics.startswith("TKArcade ")
    assert "local-log" in diagnostics and "Validation" in diagnostics
    assert "sgdb" not in diagnostics.lower()


def test_shortcut_choices_write_only_checked_targets(qgui_app, xdg_env):
    """The shortcut dialog can write the menu, the desktop or both."""
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-short"
    cfg.general.name = "Shortcut Test"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    desktop = xdg_env["home"] / "Desktop"
    desktop.mkdir()
    model = GameListModel()
    assert model.desktopDir() == str(desktop)
    menu = xdg.data_home() / "applications" / "tkarcade-local-short.desktop"
    desk = desktop / menu.name

    assert model.createShortcut("local-short", True, False).startswith("Shortcut Created:")
    assert menu.is_file() and not desk.exists()
    menu.unlink()
    assert model.createShortcut("local-short", False, True).startswith("Shortcut Created:")
    assert desk.is_file() and not menu.exists()
    assert desk.stat().st_mode & 0o111
    desk.unlink()
    assert model.createShortcut("local-short", True, True).startswith("Shortcut Created:")
    assert menu.is_file() and desk.is_file()
    text = menu.read_text(encoding="utf-8")
    assert "Name=Shortcut Test" in text
    assert "--game-id local-short" in text
    assert "Categories=Game;" in text
    state = model.shortcutState("local-short")
    assert state["menu"] is True and state["desktop"] is True
    assert model.removeShortcut("local-short", True, False) == "Shortcut Removed."
    assert not menu.exists() and desk.is_file()
    state = model.shortcutState("local-short")
    assert state["menu"] is False and state["desktop"] is True
    assert model.removeShortcut("local-short", False, True) == "Shortcut Removed."
    assert not desk.exists()
    assert model.removeShortcut("local-short", True, True) == "No Shortcut to Remove."
    assert model.createShortcut("local-short", False, False) == (
        "Choose Application Menu, Desktop or Both."
    )
    assert model.createShortcut("steam-570", True, True) == (
        "Desktop Shortcuts Are for Local Games."
    )


def test_shortcut_remove_reports_missing_targets(qgui_app, xdg_env):
    """Removing both targets reports the one that did not exist."""
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-short"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    (xdg_env["home"] / "Desktop").mkdir()
    model = GameListModel()
    assert model.createShortcut("local-short", True, False).startswith("Shortcut Created:")
    assert model.removeShortcut("local-short", True, True) == (
        "Removed 1 Shortcut Target(s); 1 Not Found."
    )


def test_shortcuts_apply_to_a_local_selection(qgui_app, xdg_env):
    """Batch shortcut actions skip Steam and cover every selected local game."""
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    for appid in ("local-a", "local-b"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.runtime.type = "native"
        C.save(cfg)
    (xdg_env["home"] / "Desktop").mkdir()
    model = GameListModel()
    ids = ["local-a", "local-b", "steam-570"]
    assert model.localGameIds(ids) == ["local-a", "local-b"]
    assert model.createShortcuts(ids, True, False) == "Created 2 Shortcut(s)."
    menu = xdg.data_home() / "applications"
    assert (menu / "tkarcade-local-a.desktop").is_file()
    assert (menu / "tkarcade-local-b.desktop").is_file()
    assert not (menu / "tkarcade-steam-570.desktop").exists()
    assert model.shortcutStateMany(ids) == {"local": 2, "menu": 2, "desktop": 0}
    assert model.removeShortcuts(ids, True, False) == "Removed 2 Shortcut(s)."
    assert not (menu / "tkarcade-local-a.desktop").exists()
    assert not (menu / "tkarcade-local-b.desktop").exists()


def test_shortcuts_follow_rename_and_removal(qgui_app, xdg_env):
    """A renamed game's entries move; removing the game removes them."""
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-old"
    cfg.general.name = "Old Name"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    desktop = xdg_env["home"] / "Desktop"
    desktop.mkdir()
    model = GameListModel()
    assert model.createShortcut("local-old", True, True).startswith("Shortcut Created:")
    old_menu = xdg.data_home() / "applications" / "tkarcade-local-old.desktop"
    old_desk = desktop / old_menu.name
    assert old_menu.is_file() and old_desk.is_file()
    result = model.renameGameId("local-old", "local-new")
    assert result == {"id": "local-new", "error": ""}
    new_menu = xdg.data_home() / "applications" / "tkarcade-local-new.desktop"
    new_desk = desktop / new_menu.name
    assert new_menu.is_file() and new_desk.is_file()
    assert not old_menu.exists() and not old_desk.exists()
    assert "--game-id local-new" in new_menu.read_text(encoding="utf-8")
    assert model.removeGames(["local-new"]) == ""
    assert not new_menu.exists() and not new_desk.exists()


def test_shortcut_name_follows_a_fixed_id_rename(qgui_app, xdg_env):
    """A hand-picked ID keeps its .desktop path but gets the new label."""
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-kept"
    cfg.general.name = "Old Name"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    model = GameListModel()
    assert model.createShortcut("local-kept", True, False).startswith("Shortcut Created:")
    menu = xdg.data_home() / "applications" / "tkarcade-local-kept.desktop"
    assert "Name=Old Name" in menu.read_text(encoding="utf-8")

    assert (
        model.saveGame(
            "local-kept",
            {
                "name": "New Name",
                "custom_executable": "/bin/true",
                "runtime_type": "native",
            },
        )
        == "local-kept"
    )
    text = menu.read_text(encoding="utf-8")
    assert "Name=New Name" in text
    assert "--game-id local-kept" in text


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


def test_prefix_name_state_reuses_the_index(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui.model import GameListModel

    for appid in ("local-a", "local-b"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        C.save(cfg)
    model = GameListModel()
    calls = []
    real = C.load
    monkeypatch.setattr(C, "load", lambda appid: calls.append(appid) or real(appid))
    model.prefixNameState("local-a", "A", "", "A", False)
    first = len(calls)
    assert first > 0
    model.prefixNameState("local-a", "Ab", "", "Ab", False)
    assert len(calls) == first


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


def test_library_candidates_busy_is_per_source(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    seen = []
    monkeypatch.setattr(
        model,
        "_library_candidates_data",
        lambda source: seen.append(source) or {"rows": [], "hint": ""},
    )
    ready = []
    model.libraryCandidatesReady.connect(lambda source, data: ready.append(source))
    model._library_busy = {"lutris"}
    model.startLibraryCandidates("faugus")
    for _ in range(100):
        if ready:
            break
        qgui_app.processEvents()
        time.sleep(0.01)
    assert seen == ["faugus"]
    assert ready == ["faugus"]
    assert "faugus" not in model._library_busy


def test_model_lists_steam_and_local_sorted(qgui_app, xdg_env):
    steam = C.GameConfig()
    steam.general.appid = "steam-213"
    C.save(steam)
    local = C.GameConfig()
    local.general.appid = "local-zebra"
    local.general.name = "Zebra"
    local.general.custom_executable = "/bin/true"
    local.runtime.type = "native"
    C.save(local)
    rows = _rows(_model(qgui_app))
    assert rows == [
        ("steam-213", "steam-213", "Steam", "—", ""),
        ("local-zebra", "Zebra", "Local", "—", ""),
    ]


def test_reload_drops_the_steam_games_cache(qgui_app, xdg_env, monkeypatch, tmp_path):
    from tkarcade import steam

    root = tmp_path / "steamapps"
    root.mkdir()
    (root / "appmanifest_10.acf").write_text('"AppState"\n{\n"appid" "10"\n}\n')
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path))
    model = _model(qgui_app)
    assert [a for a, _n in steam.list_games()] == ["steam-10"]
    (root / "appmanifest_11.acf").write_text('"AppState"\n{\n"appid" "11"\n}\n')
    model.refresh()
    assert [a for a, _n in steam.list_games()] == ["steam-10"]  # cached
    model.reload()
    assert [a for a, _n in steam.list_games()] == ["steam-10", "steam-11"]
    model._stop_timers()
    model.deleteLater()
    qgui_app.processEvents()


def test_steam_tools_are_not_games(qgui_app, xdg_env, monkeypatch, tmp_path):
    from tkarcade import steam

    root = tmp_path / "steamapps"
    root.mkdir()
    (root / "appmanifest_10.acf").write_text(
        '"AppState"\n{\n"appid" "10"\n"name" "Doom"\n"installdir" "DOOM"\n}\n'
    )
    (root / "appmanifest_20.acf").write_text(
        '"AppState"\n{\n"appid" "20"\n"name" "Steam Linux Runtime 3.0"\n'
        '"installdir" "SteamLinuxRuntime_sniper"\n}\n'
    )
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path))
    steam.clear_games_cache()
    assert steam.list_games() == [("steam-10", "Doom")]


def test_suggest_game_name_from_executable(qgui_app, xdg_env, tmp_path):
    """A picked executable yields a clean name, folders for wrappers."""
    from tkarcade.gui.editor_service import suggest_name_from_path as suggest_game_name

    assert suggest_game_name("") == ""
    assert suggest_game_name("/usr/bin/doom") == "doom"
    assert suggest_game_name("/games/Doom.x86_64") == "Doom"
    assert suggest_game_name("/games/Celeste.AppImage") == "Celeste"
    assert suggest_game_name("/games/MyGame.sh") == "MyGame"

    dist = tmp_path / "MyGame-linux"
    dist.mkdir()
    starter = dist / "start.sh"
    starter.write_text("#!/bin/sh\n")
    assert suggest_game_name(str(starter)) == "MyGame"

    renpy = tmp_path / "RenPy-linux"
    renpy.mkdir()
    (renpy / "start.sh").write_text("")
    (renpy / "start.exe").write_text("")
    assert suggest_game_name(str(renpy / "start.sh")) == "RenPy"


def test_model_add_local_validation(qgui_app, xdg_env, tmp_path):
    model = _model(qgui_app)
    assert model.addLocal("", "/bin/true") == ""
    assert model.addLocal("Doom", "/nonexistent/doom") == ""
    exe = tmp_path / "doom"
    exe.write_text("#!/bin/sh\n")
    first = model.addLocal("Doom", str(exe))
    assert first == "local-doom"
    assert model.addLocal("Doom", str(exe)) == "local-doom-2"
    saved = C.load("local-doom")
    assert (saved.general.name, saved.runtime.type) == ("Doom", "native")
    assert saved.general.custom_executable == str(exe)


def test_model_play_routes(qgui_app, xdg_env, monkeypatch, tmp_path):
    from PySide6.QtGui import QDesktopServices

    from tkarcade import launcher as L
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    opened = []
    monkeypatch.setattr(
        QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True
    )
    assert model.play("213") is True
    assert opened == ["steam://rungameid/213"]
    assert L.menu_skip_path("213").exists()
    calls = []
    monkeypatch.setattr(L, "launch_local_detached", lambda appid: calls.append(appid))
    assert model.play("local-doom") is True
    assert calls == ["local-doom"]


def test_launch_local_detached_spawns(xdg_env, monkeypatch):
    import subprocess
    import sys

    from tkarcade import launcher as L

    calls = []
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: calls.append((a, k)) or None)
    # A stale system package on PATH must never be the child: the spawn
    # goes through the interpreter that owns this install.
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/tkarcade")
    monkeypatch.setattr(sys, "executable", "/opt/venv/bin/python")
    L.launch_local_detached("local-doom")
    assert L.menu_skip_path("local-doom").exists()  # one-shot skip planted
    (args, kwargs) = calls[0]
    assert args[0] == [
        "/opt/venv/bin/python",
        "-m",
        "tkarcade.launcher",
        "--game-id",
        "local-doom",
    ]
    assert kwargs.get("start_new_session") is True


def test_model_role_names_are_game_prefixed(qgui_app):
    from tkarcade.gui.model import GameListModel

    roles = GameListModel().roleNames()
    assert sorted(roles.values()) == [
        b"gameBanner",
        b"gameCategory",
        b"gameCover",
        b"gameIcon",
        b"gameId",
        b"gameInstallDir",
        b"gameInstalledAt",
        b"gameIssueLevel",
        b"gameIssuesTip",
        b"gameLastPlayed",
        b"gameLastSecs",
        b"gameName",
        b"gameOrigin",
        b"gamePlatform",
        b"gamePlayed",
        b"gamePlayedSecs",
        b"gamePlayedTip",
        b"gameReleaseDate",
        b"gameRunning",
        b"gameRuntime",
        b"gameStatus",
        b"gameStatusBg",
        b"gameStatusFg",
        b"gameTags",
        b"gameTier",
        b"gameTierBg",
        b"gameTierFg",
        b"gameWine",
    ]


def test_model_counts(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    for appid in ("213", "local-a", "local-b"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        C.save(cfg)
    model = GameListModel()
    assert (model.totalCount, model.steamCount, model.localCount) == (3, 1, 2)


def test_model_counts_visible_to_qml(qgui_app, xdg_env):
    """Count properties must live on the QMetaObject (post-hoc fails QML)."""
    from tkarcade.gui.model import GameListModel

    meta = GameListModel.staticMetaObject
    names = {meta.property(i).name() for i in range(meta.propertyCount())}
    assert {"totalCount", "steamCount", "localCount", "steamDetectedCount"} <= names


def test_model_play_failure_consumes_skip(qgui_app, xdg_env, monkeypatch):
    from PySide6.QtGui import QDesktopServices

    from tkarcade import launcher as L
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: False)
    assert model.play("213") is False
    assert not L.menu_skip_path("213").exists()


def test_model_play_reports_launch(qgui_app, xdg_env, monkeypatch):
    """play() reports (ok, kind, name, detail) so the UI can speak.

    The widgets wrote the status line and the handoff warnings in the
    same code path the tray used; the QML shell gets the same events.
    """
    from PySide6.QtGui import QDesktopServices

    from tkarcade import launcher as L
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    reports = []
    model.launchReported.connect(lambda *args: reports.append(args))

    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: False)
    assert model.play("213") is False
    assert reports[-1][0] is False
    assert reports[-1][1] == "steam"

    monkeypatch.setattr(L, "launch_local_detached", lambda appid: None)
    assert model.play("local-doom") is True
    ok, kind, name, detail = reports[-1]
    assert (ok, kind, detail) == (True, "local", "")
    assert name != ""

    def boom(appid):
        raise OSError("spawn failed")

    monkeypatch.setattr(L, "launch_local_detached", boom)
    assert model.play("local-doom") is False
    assert reports[-1][0] is False
    assert reports[-1][3] == "spawn failed"


def test_proxy_sort_by_role(qgui_app, xdg_env):
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    for appid in ("b-game", "a-game"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        C.save(cfg)
    model = GameListModel()
    proxy = GameFilterModel()
    proxy.setSourceModel(model)

    def ids():
        return [
            proxy.data(proxy.index(r, 0), GameListModel.IdRole) for r in range(proxy.rowCount())
        ]

    assert ids() == ["a-game", "b-game"]  # source order (name-sorted)
    proxy.sortBy("gameId", False)
    assert ids() == ["a-game", "b-game"]
    proxy.sortBy("gameId", True)
    assert ids() == ["b-game", "a-game"]
    proxy.sortBy("nope", False)  # unknown role falls back to name
    assert ids() == ["a-game", "b-game"]


def test_sort_persists_across_models(qgui_app, xdg_env):
    """Sort role and direction are restored with the library view."""
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    for appid in ("b-game", "a-game"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        C.save(cfg)
    model = GameListModel()
    proxy = GameFilterModel()
    proxy.setSourceModel(model)
    proxy.sortBy("gameId", True)
    prefs = C.load_preferences()
    assert prefs.sort_role == "gameId"
    assert prefs.sort_descending is True

    restored = GameFilterModel()
    restored.setSourceModel(model)
    assert restored.librarySortRole == "gameId"
    assert restored.librarySortDescending is True
    ids = [
        restored.data(restored.index(row, 0), GameListModel.IdRole)
        for row in range(restored.rowCount())
    ]
    assert ids == ["b-game", "a-game"]


def test_filter_model_source_and_text(qgui_app, xdg_env):
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    for appid, name in (
        ("steam-213", ""),
        ("local-doom", "Doom"),
        ("local-quake", "Quake"),
        ("itch-fjords", "Fjords"),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        C.save(cfg)
    source = GameListModel()
    proxy = GameFilterModel()
    proxy.setSourceModel(source)

    def shown():
        return sorted(
            proxy.data(proxy.index(i, 0), GameListModel.IdRole) for i in range(proxy.rowCount())
        )

    assert shown() == ["itch-fjords", "local-doom", "local-quake", "steam-213"]
    proxy.sourceKey = "local"
    assert shown() == ["local-doom", "local-quake"]
    proxy.sourceKey = "itch"
    assert shown() == ["itch-fjords"]
    proxy.sourceKey = "steam"
    assert shown() == ["steam-213"]
    proxy.sourceKey = "all"
    proxy.textQuery = "doom"
    assert shown() == ["local-doom"]
    proxy.textQuery = "LOCAL-"
    assert shown() == ["local-doom", "local-quake"]
    proxy.textQuery = ""
    assert shown() == ["itch-fjords", "local-doom", "local-quake", "steam-213"]


def test_tags_store_and_filter(qgui_app, xdg_env):
    """Tags join the global store and the filter matches all selected."""
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    for appid, tags in (
        ("local-coop", ["Co-op", "Completed"]),
        ("local-coop2", ["Co-op"]),
        ("local-rpg", ["RPG", "Completed"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.metadata.tags = tags
        C.save(cfg)

    source = GameListModel()
    assert source.allTags() == ["Co-op", "Completed", "RPG"]
    assert source.tagCounts() == {"Co-op": 2, "Completed": 2, "RPG": 1}
    assert C.load_tags() == ["Co-op", "Completed", "RPG"]
    assert source.hasTags is True

    proxy = GameFilterModel()
    proxy.setSourceModel(source)

    def shown():
        return sorted(
            proxy.data(proxy.index(i, 0), GameListModel.IdRole) for i in range(proxy.rowCount())
        )

    proxy.tagKeys = ["Co-op"]
    assert shown() == ["local-coop", "local-coop2"]
    proxy.tagKeys = ["Co-op", "Completed"]
    assert shown() == ["local-coop"]
    proxy.tagKeys = ["RPG", "Completed"]
    assert shown() == ["local-rpg"]
    proxy.tagKeys = ["RPG", "Co-op"]
    assert shown() == []
    proxy.textQuery = "coop"
    proxy.tagKeys = ["Co-op"]
    assert shown() == ["local-coop", "local-coop2"]
    proxy.textQuery = ""
    proxy.tagKeys = []
    assert shown() == ["local-coop", "local-coop2", "local-rpg"]
    proxy.tagKeys = ["co-op"]
    assert shown() == ["local-coop", "local-coop2"]

    # Match-any mode: a game with either name passes.
    proxy.tagMatchAny = True
    proxy.tagKeys = ["RPG", "Completed"]
    assert shown() == ["local-coop", "local-rpg"]

    # The mode and the selection persist with the preferences.
    again = GameFilterModel()
    again.setSourceModel(source)
    assert again.tagKeys == ["Completed", "RPG"]
    assert again.tagMatchAny is True

    # A name that leaves the store is dropped from the selection.
    proxy.tagMatchAny = False
    proxy.tagKeys = ["RPG", "Ghost"]
    source.refresh()
    assert proxy.tagKeys == ["RPG"]


def test_tag_filter_counts_follow_the_selection(qgui_app, xdg_env):
    """Per-tag counts narrow with the filters, in both match modes."""
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    games = (
        ("local-a", "Alpha", ["Action", "RPG"], ["Genre"]),
        ("local-b", "Beta", ["Action"], ["Genre"]),
        ("local-c", "Gamma", ["RPG"], []),
        ("local-d", "Delta", ["Puzzle"], []),
    )
    for appid, name, tags, cats in games:
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        cfg.general.categories = cats
        cfg.metadata.tags = tags
        C.save(cfg)

    proxy = GameFilterModel()
    proxy.setSourceModel(GameListModel())
    assert proxy.tagCountsForFilter() == {"action": 2, "rpg": 2, "puzzle": 1}
    proxy.tagKeys = ["Action"]
    assert proxy.tagCountsForFilter() == {"action": 2, "rpg": 1}
    proxy.tagKeys = ["Action", "RPG"]
    assert proxy.tagCountsForFilter() == {"action": 1, "rpg": 1}
    # Match Any: a checked name can only widen, so it never narrows counts.
    proxy.tagMatchAny = True
    assert proxy.tagCountsForFilter() == {"action": 2, "rpg": 2, "puzzle": 1}
    proxy.tagKeys = []
    proxy.tagMatchAny = False
    # The other filters narrow every count.
    proxy.categoryKey = "genre"
    assert proxy.tagCountsForFilter() == {"action": 2, "rpg": 1}
    proxy.categoryKey = ""
    proxy.textQuery = "be"
    assert proxy.tagCountsForFilter() == {"action": 1}


def test_bulk_tags_set_and_presence(qgui_app, xdg_env):
    """Bulk apply patches the list and reports how many games carry a tag."""
    from tkarcade.gui.model import GameListModel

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

    source = GameListModel()
    assert source.tagPresence(["local-a", "local-b"]) == {
        "Co-op": 2,
        "Indie": 1,
        "RPG": 0,
    }
    assert (
        source.applyTags(
            ["local-a", "local-b"],
            [{"name": "Co-op", "state": 2}, {"name": "New", "state": 2}],
        )
        == "Updated 2 Game(s)."
    )
    assert C.load("local-a").metadata.tags == ["Co-op", "Indie", "New"]
    assert C.load("local-b").metadata.tags == ["Co-op", "New"]
    assert C.load("local-c").metadata.tags == ["RPG"]
    assert "New" in source.allTags()

    assert source.applyTags([], []) == "Select Games First."
    assert (
        source.applyTags(
            ["local-a", "local-b"],
            [
                {"name": "Co-op", "state": 0},
                {"name": "New", "state": 0},
                {"name": "Indie", "state": 0},
            ],
        )
        == "Updated 2 Game(s)."
    )
    assert C.load("local-a").metadata.tags == []
    assert C.load("local-b").metadata.tags == []
    assert C.load("local-c").metadata.tags == ["RPG"]


def test_tag_manager_rename_merge_delete_and_prune(qgui_app, xdg_env):
    """The manager rewrites every game, merges names, deletes and prunes."""
    from tkarcade.gui.model import GameListModel

    for appid, tags in (
        ("local-a", ["Co-op", "Indie"]),
        ("local-b", ["Co-op", "Completed"]),
        ("local-c", ["Indie"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.metadata.tags = tags
        C.save(cfg)

    source = GameListModel()
    assert source.renameTag("Co-op", "Multiplayer") == ("Renamed Co-op to Multiplayer (2 Game(s)).")
    assert C.load("local-a").metadata.tags == ["Indie", "Multiplayer"]
    assert C.load("local-b").metadata.tags == ["Completed", "Multiplayer"]
    assert "Multiplayer" in C.load_tags()

    # A target already on record keeps its casing and merges the names;
    # the game carrying both ends up with it once.
    assert source.renameTag("Multiplayer", "Completed") == (
        "Merged Multiplayer into Completed (2 Game(s))."
    )
    assert C.load("local-a").metadata.tags == ["Completed", "Indie"]
    assert C.load("local-b").metadata.tags == ["Completed"]
    assert source.allTags() == ["Completed", "Indie"]

    # An unused store name prunes; a used one stays.
    C.save_tags(C.load_tags() + ["Ghost"])
    source.refresh()
    assert source.allTags() == ["Completed", "Ghost", "Indie"]
    assert source.pruneTags() == "Removed 1 Unused Tag(s)."
    assert source.allTags() == ["Completed", "Indie"]

    # Delete strips the name from every game, not only from the store.
    assert source.deleteTag("Completed") == "Deleted Completed (2 Game(s))."
    assert C.load("local-a").metadata.tags == ["Indie"]
    assert C.load("local-b").metadata.tags == []
    assert C.load("local-c").metadata.tags == ["Indie"]
    assert source.allTags() == ["Indie"]


def test_tag_colors_store_and_lifecycle(qgui_app, xdg_env):
    """Colors ride in tags.toml and follow rename, merge, delete and prune."""
    from tkarcade.gui.model import GameListModel

    for appid, tags in (
        ("local-a", ["Co-op", "Indie"]),
        ("local-b", ["Co-op", "Completed"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.metadata.tags = tags
        C.save(cfg)

    source = GameListModel()
    assert C.load_tag_colors() == {}
    assert source.setTagColor("co-op", "#DA4453") == "Color Set."
    assert C.load_tag_colors() == {"Co-op": "#da4453"}
    # Every other save_tags caller keeps the table.
    C.save_tags(C.load_tags() + ["Ghost"])
    assert C.load_tag_colors() == {"Co-op": "#da4453"}

    assert source.setTagColor("Co-op", "red") == "Color Cleared."
    assert C.load_tag_colors() == {}
    assert source.setTagColor("Ghost", "#7f8c8d") == "Color Set."
    assert source.setTagColor("Ghost", "") == "Color Cleared."
    assert source.setTagColor("Missing", "#1d99f3") == "Tag Not Found."
    assert source.setTagColor("", "#1d99f3") == "Pick a Tag First."

    # A rename carries the color; a merge keeps the target's; a merge into
    # an uncolored target inherits the old one.
    assert source.setTagColor("Co-op", "#1d99f3") == "Color Set."
    assert source.renameTag("Co-op", "Multiplayer") == ("Renamed Co-op to Multiplayer (2 Game(s)).")
    assert C.load_tag_colors() == {"Multiplayer": "#1d99f3"}
    assert source.setTagColor("Completed", "#fdbc4b") == "Color Set."
    assert source.renameTag("Multiplayer", "Completed") == (
        "Merged Multiplayer into Completed (2 Game(s))."
    )
    assert C.load_tag_colors() == {"Completed": "#fdbc4b"}
    assert source.renameTag("Completed", "Indie") == ("Merged Completed into Indie (2 Game(s)).")
    assert C.load_tag_colors() == {"Indie": "#fdbc4b"}

    assert source.deleteTag("Indie") == "Deleted Indie (2 Game(s))."
    assert C.load_tag_colors() == {}

    # Prune drops the colors of the names it removes.
    C.save_tags(["Ghost"])
    source.refresh()
    assert source.setTagColor("Ghost", "#9b59b6") == "Color Set."
    assert source.pruneTags() == "Removed 1 Unused Tag(s)."
    assert C.load_tag_colors() == {}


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


def test_played_tip_role(qgui_app, xdg_env):
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    C.save(cfg)
    model = GameListModel()
    proxy = GameFilterModel()
    proxy.setSourceModel(model)
    tip = proxy.data(proxy.index(0, 0), GameListModel.PlayedTipRole)
    assert tip == "No Recorded Sessions"


def test_ludusavi_open_reports(qgui_app, xdg_env, monkeypatch):
    import shutil
    import subprocess

    from tkarcade.gui.model import GameListModel

    monkeypatch.setattr(shutil, "which", lambda _name: None)
    assert GameListModel().openLudusavi() == "Ludusavi Was Not Found in PATH."
    monkeypatch.setattr(shutil, "which", lambda _name: "/var/lib/flatpak/exports/bin/ludusavi")
    assert GameListModel().openLudusavi().startswith("Flatpak Ludusavi Detected")
    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/ludusavi")
    calls = []
    monkeypatch.setattr(subprocess, "Popen", lambda args: calls.append(args))
    assert GameListModel().openLudusavi() == ""
    assert calls == [["/usr/bin/ludusavi"]]


def test_about_text_names_program(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    body = GameListModel().aboutText()
    assert "TKArcade" in body and "GPL-3.0-or-later" in body
    assert "Steam, itch.io and Local Game Launch Wrapper" in body


def test_steam_running_falls_back_to_the_flatpak_process(qgui_app, xdg_env, monkeypatch):
    import subprocess

    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    calls = []
    returns = [1, 0]

    def fake_run(argv, **kwargs):
        calls.append(list(argv))
        return subprocess.CompletedProcess(argv, returns[len(calls) - 1])

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert model.steamRunning() is True
    assert calls == [
        ["pgrep", "-x", "steam"],
        ["pgrep", "-f", "[c]om.valvesoftware.Steam"],
    ]
    calls.clear()
    returns[:] = [1, 1]
    assert model.steamRunning() is False
    calls.clear()
    returns[:] = [2]
    assert model.steamRunning() is True


def test_history_summary_empty_without_log(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    assert GameListModel().historySummary() == []


def test_copy_text_roundtrip(qgui_app, xdg_env):
    from PySide6.QtGui import QGuiApplication

    from tkarcade.gui.model import GameListModel

    clipboard = QGuiApplication.clipboard()
    if clipboard is None:
        assert "unavailable" in GameListModel().copyText("x").lower()
    else:
        assert GameListModel().copyText("tkarcade %command%").startswith("Copied")
        assert clipboard.text() == "tkarcade %command%"


def test_fetch_missing_killswitch(qgui_app, xdg_env, monkeypatch):
    import os
    import threading

    from tkarcade.gui.model import GameListModel

    calls = []
    monkeypatch.setattr(threading, "Thread", lambda **kw: calls.append(kw) or FakeThread())
    os.environ.pop("TKARCADE_NO_BG_FETCH", None)

    class FakeThread:
        def start(self):
            pass

    GameListModel().fetchMissing()
    assert len(calls) == 1


def test_added_steam_game_fetches_its_tier_at_once(qgui_app, xdg_env, monkeypatch):
    """Adding a Steam game looks up ProtonDB now, not on the next start."""
    import tkarcade.gui.model as modelmod
    from tkarcade import protondb as pdb
    from tkarcade.gui.model import GameListModel

    class FakeThread:
        def __init__(self, target=None, args=(), **kwargs):
            self._target, self._args = target, args

        def start(self):
            self._target(*self._args)

    monkeypatch.delenv("TKARCADE_NO_BG_FETCH", raising=False)
    monkeypatch.setattr(modelmod.threading, "Thread", FakeThread)
    monkeypatch.setattr(modelmod.rdmod, "refresh", lambda appid: {})
    art_calls = []
    monkeypatch.setattr(
        modelmod.artmod,
        "fetch_best",
        lambda target, *a, **k: (
            art_calls.append(target) or {"art": {}, "provider": "", "error": ""}
        ),
    )
    fetched = []
    monkeypatch.setattr(pdb, "refresh", lambda appid, target="": fetched.append(appid) or {})
    model = GameListModel()

    assert model.saveGame("steam-620", {"name": "Portal 2"}) == "steam-620"
    assert fetched == ["steam-620"]

    fetched.clear()
    assert model.saveGame("steam-440", {"name": "Team Fortress 2"}) == "steam-440"
    assert fetched == ["steam-440"]

    # Every save re-runs the cache-aware pass, so a missing kind does not
    # wait for the next start and an existing game is refreshed too.
    fetched.clear()
    assert model.saveGame("steam-620", {}) == "steam-620"
    assert fetched == ["steam-620"]

    # A new local game gets its name-based art lookup as well.
    local = model.addLocal("Zebra", "/bin/true")
    assert local.startswith("local-")
    assert art_calls[-1] == local

    # An existing local save repeats the lookup: the same guard covers
    # Search Data's metadata writes and a game that was saved before.
    before = len(art_calls)
    out = dict(model.loadGame(local))
    out["notes"] = "again"
    assert model.saveGame(local, out) == local
    assert len(art_calls) == before + 1
    assert art_calls[-1] == local


def test_detected_runtime_kind_follows_steam_mapping(qgui_app, xdg_env, monkeypatch):
    """The Runtime kind comes from Steam's own compat mapping."""
    from tkarcade import proton as P
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    monkeypatch.setattr(P, "default_compat_tool", lambda: "proton_experimental")
    monkeypatch.setattr(P, "compat_tool_name", lambda appid: "proton_9")
    assert model.detectedRuntimeKind("steam-620") == "proton"
    monkeypatch.setattr(P, "compat_tool_name", lambda appid: "steamlinuxruntime_sniper")
    assert model.detectedRuntimeKind("steam-620") == "native"
    # No per-game entry: Steam applies its default tool.
    monkeypatch.setattr(P, "compat_tool_name", lambda appid: None)
    assert model.detectedRuntimeKind("steam-620") == "proton"
    monkeypatch.setattr(P, "default_compat_tool", lambda: None)
    assert model.detectedRuntimeKind("steam-620") == ""
    assert model.detectedRuntimeKind("local-zebra") == ""


def test_detected_runtime_keeps_the_tool_version(qgui_app, xdg_env, monkeypatch):
    """The game dialog shows the compat tool and its version."""
    from tkarcade import proton as P
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    monkeypatch.setattr(P, "default_compat_tool", lambda: "proton_9")
    monkeypatch.setattr(P, "compat_tool_name", lambda appid: None)
    monkeypatch.setattr(P, "tool_version", lambda tool: "9.0-4")
    assert model.detectedRuntime("steam-620") == "proton_9 (9.0-4)"


def test_download_latest_graphics_runs_worker(qgui_app, xdg_env, monkeypatch):

    from tkarcade.gui import model as M

    class FakeThread:
        def __init__(self, target=None, args=(), **kwargs):
            self._target = target
            self._args = args

        def start(self):
            self._target(*self._args)

    monkeypatch.setattr(M.threading, "Thread", FakeThread)
    monkeypatch.setattr(
        archivesmod,
        "download_latest",
        lambda kind, progress=None, repo="": (progress("Halfway."), "")[1],
    )
    model = M.GameListModel()
    progress: list[tuple[str, str]] = []
    finished: list[tuple[str, str]] = []
    changed: list[bool] = []
    model.archiveProgress.connect(lambda kind, text: progress.append((kind, text)))
    model.archiveFinished.connect(lambda kind, text: finished.append((kind, text)))
    model.archivesChanged.connect(lambda: changed.append(True))
    model.downloadLatestGraphics("dxvk")
    assert ("dxvk", "Halfway.") in progress
    assert finished == [("dxvk", "")]
    assert changed == [True]
    assert model._archive_busy == set()
    model.downloadLatestGraphics("wine")
    assert finished[-1] == ("wine", "Unknown Runtime Layer.")


def test_download_latest_reports_helper_errors(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import model as M

    class FakeThread:
        def __init__(self, target=None, args=(), **kwargs):
            self._target = target
            self._args = args

        def start(self):
            self._target(*self._args)

    def fail(kind, progress=None, repo=""):
        raise RuntimeError("boom")

    monkeypatch.setattr(M.threading, "Thread", FakeThread)
    monkeypatch.setattr(archivesmod, "download_latest", fail)
    model = M.GameListModel()
    finished: list[tuple[str, str]] = []
    changed: list[bool] = []
    model.archiveFinished.connect(lambda kind, text: finished.append((kind, text)))
    model.archivesChanged.connect(lambda: changed.append(True))
    model.downloadLatestGraphics("vkd3d")
    assert finished == [("vkd3d", "vkd3d download failed: boom")]
    assert changed == []


def test_graphics_state_extracts_pending_archives(qgui_app, xdg_env, monkeypatch):
    from tkarcade import xdg
    from tkarcade.gui import model as M

    class FakeThread:
        def __init__(self, target=None, args=(), **kwargs):
            self._target = target
            self._args = args

        def start(self):
            self._target(*self._args)

    cache = xdg.archives_cache_dir()
    cache.mkdir(parents=True)
    (cache / "dxvk-2.7.1.tar.gz").write_bytes(b"x")
    monkeypatch.setattr(M.threading, "Thread", FakeThread)
    monkeypatch.setattr(archivesmod, "sync_archives", lambda progress=None: ["dxvk-2.7.1"])
    model = M.GameListModel()
    changed: list[bool] = []
    model.archivesChanged.connect(lambda: changed.append(True))
    model.graphicsState("")
    assert changed == [True]
    assert model._archive_sync_running is False


def test_remove_game(qgui_app, xdg_env):
    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    C.save(cfg)
    model = GameListModel()
    assert model.removeGames(["local-doom"]) == ""
    assert not C.game_file("local-doom").exists()


def test_uninstalled_games_lists_missing_installs(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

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
    missing = GameListModel().uninstalledGames()
    assert sorted(missing) == ["local-gone", "steam-41"]


def test_leftovers_include_logs_history_and_prefix(qgui_app, xdg_env, tmp_path):
    from tkarcade import config as C
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    base = tmp_path / "pfx"
    prefix = C.prefix_dir("local-doom", str(base), "", "", "Doom")
    prefix.mkdir(parents=True)
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.runtime.prefix = str(base)
    C.save(cfg)
    profiles = C.xdg.app_config_dir() / "profiles" / "local-doom"
    profiles.mkdir(parents=True)
    (profiles / "default.toml").write_text("[general]\n")
    logs = xdg.games_log_dir()
    logs.mkdir(parents=True, exist_ok=True)
    xdg.game_log_file("local-doom").write_text("log\n", encoding="utf-8")
    (logs / "local-doom" / "proton").mkdir(parents=True)
    xdg.log_file().parent.mkdir(parents=True, exist_ok=True)
    xdg.log_file().write_text(
        "2026-01-02T10:00:00 appid=local-doom exit=0 dur=60 cmd=tkarcade\n", encoding="utf-8"
    )
    model = GameListModel()
    assert model.orphanedLeftovers() == []  # live config holds it
    model.removeGames(["local-doom"])
    rows = model.leftoverData(["local-doom"])
    assert len(rows) == 1
    row = rows[0]
    assert row["name"] == "Doom"
    assert row["profiles"] == 1
    assert row["session_log"] is True
    assert row["proton_log"] is True
    assert row["history"] == 1
    assert row["prefix"] == str(prefix.resolve())
    assert model.cleanLeftovers(["local-doom"], False) == 1
    assert not profiles.exists()
    assert not xdg.game_log_file("local-doom").exists()
    assert not (logs / "local-doom").exists()
    assert "local-doom" not in xdg.log_file().read_text(encoding="utf-8")
    assert prefix.is_dir()  # unchecked option keeps the prefix


def test_leftover_prefix_option_deletes_owned_prefix(qgui_app, xdg_env, tmp_path):
    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    base = tmp_path / "pfx"
    prefix = C.prefix_dir("local-quake", str(base), "", "", "Quake")
    prefix.mkdir(parents=True)
    cfg = C.GameConfig()
    cfg.general.appid = "local-quake"
    cfg.general.name = "Quake"
    cfg.runtime.prefix = str(base)
    C.save(cfg)
    model = GameListModel()
    model.removeGames(["local-quake"])
    rows = model.orphanedLeftovers()  # nothing left: prefix not discoverable
    assert rows == []
    rows = model.leftoverData(["local-quake"])
    assert len(rows) == 1
    assert rows[0]["prefix"] == str(prefix.resolve())
    done = []
    model.leftoversCleaned.connect(done.append)
    assert model.cleanLeftovers(["local-quake"], True) == -1
    for _ in range(200):
        if done:
            break
        qgui_app.processEvents()
        time.sleep(0.01)
    assert done == [1]
    assert not prefix.exists()


def test_orphaned_leftovers_finds_unconfigured_logs(qgui_app, xdg_env):
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    logs = xdg.games_log_dir()
    logs.mkdir(parents=True)
    xdg.game_log_file("gone-game").write_text("log\n", encoding="utf-8")
    (logs / "gone-game" / "proton").mkdir(parents=True)
    xdg.log_file().parent.mkdir(parents=True, exist_ok=True)
    xdg.log_file().write_text(
        "2026-01-02T10:00:00 appid=gone-game exit=1 dur=10 cmd=tkarcade\n", encoding="utf-8"
    )
    model = GameListModel()
    rows = model.orphanedLeftovers()
    assert [r["appid"] for r in rows] == ["gone-game"]
    assert rows[0]["session_log"] is True
    assert rows[0]["proton_log"] is True
    assert rows[0]["history"] == 1
    assert model.cleanLeftovers(["gone-game"], False) == 1
    assert model.orphanedLeftovers() == []


def test_validate_report_uses_the_game_name(qgui_app, xdg_env, monkeypatch):
    from tkarcade import config as C
    from tkarcade import launcher
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    C.save(cfg)
    monkeypatch.setattr(
        launcher, "validate_game", lambda appid: [f"{appid}: custom_executable not found"]
    )
    report = GameListModel().validateReport("local-doom")
    assert report["name"] == "Doom"
    assert report["issues"] == ["custom_executable not found"]


def test_clear_history_removes_log_lines(qgui_app, xdg_env):
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    log = xdg.log_file()
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(
        "2026-01-01T10:00:00 appid=42 exit=0 dur=60\n2026-01-01T11:00:00 appid=43 exit=0 dur=30\n",
        encoding="utf-8",
    )
    assert GameListModel().clearHistory("42") == 1
    assert "appid=42" not in log.read_text(encoding="utf-8")
    assert "appid=43" in log.read_text(encoding="utf-8")


def test_column_prefs_roundtrip(qgui_app, xdg_env):
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    source = GameListModel()
    proxy = GameFilterModel()
    proxy.setSourceModel(source)
    assert proxy.columnLogical(0) == 0
    default = [0, 1, 11, 5, 7, 3, 6, 12, 8, 9, 13, 4, 2, 10]
    moved = [0, 1, 5, 11, 7, 3, 6, 12, 8, 9, 13, 4, 2, 10]
    proxy.moveColumn(11, 1)
    assert [proxy.columnLogical(c) for c in range(14)] == moved
    assert C.load_preferences().column_order.split(",")[:4] == ["0", "1", "5", "11"]
    proxy.showOrigin = False
    assert "5" in C.load_preferences().hidden_columns.split(",")
    proxy.resetColumns()
    assert [proxy.columnLogical(c) for c in range(14)] == default
    assert C.load_preferences().hidden_columns == "2,4,8,9,10,13"


def test_column_width_autofit_persists(qgui_app, xdg_env):
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    proxy = _filtered(qgui_app)
    assert proxy.columnWidth(1) == 0
    width = proxy.autofitColumn(1)
    assert width >= 40  # header title alone guarantees the minimum
    assert proxy.columnWidth(1) == width
    assert f"1={width}" in C.load_preferences().column_widths.split(",")
    import json

    assert json.loads(proxy.columnWidthsJson()) == {"1": width}
    assert proxy.autofitColumn(99) == 0
    fresh = GameFilterModel()
    fresh.setSourceModel(GameListModel())
    assert fresh.columnWidth(1) == width
    fresh.fitDefaults()
    assert 40 <= fresh.columnWidth(1) <= 300
    assert 40 <= fresh.columnWidth(2) <= 300
    proxy.resetColumns()
    assert 40 <= proxy.columnWidth(1) <= 300  # reset fits, capped
    assert C.load_preferences().column_widths != ""


def test_column_width_drag_preview_then_save(qgui_app, xdg_env):

    proxy = _filtered(qgui_app)
    proxy.setColumnWidth(2, 150)
    assert proxy.columnWidth(2) == 150
    assert C.load_preferences().column_widths == ""  # preview: no save yet
    proxy.saveColumnWidths()
    assert C.load_preferences().column_widths == "2=150"
    proxy.setColumnWidth(2, 5)  # below minimum: rejected
    assert proxy.columnWidth(2) == 150
    proxy.setColumnWidth(99, 150)  # unknown column: rejected
    assert proxy.columnWidth(99) == 0


def test_role_id_maps_names(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.roleId("gameId") == GameListModel.IdRole
    assert model.roleId("gameName") == GameListModel.NameRole
    assert model.roleId("nope") == -1


def test_row_data_roundtrip(qgui_app, xdg_env):
    from tkarcade import config as C
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    C.save(cfg)
    model = GameListModel()
    proxy = GameFilterModel()
    proxy.setSourceModel(model)
    row = proxy.rowData(0)
    assert row["gameId"] == "local-doom"
    assert row["gameName"] == "Doom"
    assert proxy.rowData(99) == {}


def test_drawer_mode_roundtrip(qgui_app, xdg_env):
    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.drawerMode() == "collapsible"
    model.saveDrawerMode("overlay")
    assert C.load_preferences().drawer_mode == "overlay"
    model.saveDrawerMode("bogus")
    assert C.load_preferences().drawer_mode == "collapsible"


def test_drawer_collapsed_roundtrip(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.drawerCollapsed() is True
    model.saveDrawerCollapsed(False)
    assert C.load_preferences().drawer_collapsed is False
    assert GameListModel().drawerCollapsed() is False


def test_drawer_width_roundtrip_and_clamp(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.drawerWidth() == 0
    model.saveDrawerWidth(24)
    assert C.load_preferences().drawer_width == 24
    assert GameListModel().drawerWidth() == 24
    model.saveDrawerWidth(4)
    assert C.load_preferences().drawer_width == 10
    assert model.drawerWidth() == 10
    model.saveDrawerWidth(99)
    assert C.load_preferences().drawer_width == 25
    model.saveDrawerWidth(0)
    assert model.drawerWidth() == 0


def test_settings_load_save_roundtrip(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    model = GameListModel()
    fields = model.loadGame("local-doom")
    assert fields["name"] == "Doom"
    assert fields["runtime_type"] == "native"
    assert fields["is_steam"] is False
    out = dict(fields)
    out["name"] = "Doom II"
    out["menu_timeout"] = 30
    out["notes"] = "rip and tear"
    # A local ID that still follows the name moves with it.
    assert model.saveGame("local-doom", out) == "local-doom-ii"
    reloaded = C.load("local-doom-ii")
    assert reloaded.general.name == "Doom II"
    assert reloaded.general.menu_timeout == 30
    assert reloaded.notes.text == "rip and tear"
    assert model.saveGame("nope-missing", {}) == ""
    assert model.loadGame("nope-missing")["name"] == ""
    assert model.saveGame("", {"name": "", "custom_executable": "/bin/true"}) == ""


def test_rename_local_game_id_moves_everything(qgui_app, xdg_env, tmp_path):
    """A manual ID change moves the config, art and log."""
    from tkarcade import artwork, xdg
    from tkarcade.gui.model import GameListModel

    exe = tmp_path / "doom"
    exe.write_text("#!/bin/sh\n")
    model = GameListModel()
    appid = model.addLocal("Doom", str(exe))
    assert appid == "local-doom"
    cover = artwork.grid_path(appid, "cover")
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(b"X")
    alt = cover.with_suffix(".avif")
    alt.write_bytes(b"X")
    manifest = artwork.manifest_path(appid)
    manifest.write_text("{}", encoding="utf-8")
    exe_icon = artwork.exe_icon_path(appid, ".png")
    exe_icon.write_bytes(b"X")
    log = xdg.game_log_file(appid)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")

    assert model.renameGameId(appid, "local-doom-ii") == {
        "id": "local-doom-ii",
        "error": "",
    }
    assert not C.game_file(appid).exists()
    moved = C.load("local-doom-ii")
    assert moved.general.appid == "local-doom-ii"
    assert moved.general.name == "Doom"
    assert artwork.grid_path("local-doom-ii", "cover").is_file()
    assert artwork.grid_path("local-doom-ii", "cover").with_suffix(".avif").is_file()
    assert not artwork.grid_path(appid, "cover").exists()
    assert not alt.exists()
    assert artwork.manifest_path("local-doom-ii").is_file()
    assert not manifest.exists()
    assert artwork.exe_icon_path("local-doom-ii", ".png").is_file()
    assert not exe_icon.exists()
    assert xdg.game_log_file("local-doom-ii").is_file()

    assert model.renameGameId("local-doom-ii", "local-doom-ii")["error"] == ("That Is the Same ID.")
    assert model.renameGameId("steam-1", "local-x")["error"] == (
        "Only Local and itch.io Games Can Change Their ID."
    )
    assert model.renameGameId("local-doom-ii", "doom")["error"] == (
        "Use a local-<slug> ID (Lowercase Words and Dashes)."
    )
    other = model.addLocal("Quake", str(exe))
    assert model.renameGameId("local-doom-ii", other)["error"] == "That ID Is Already Taken."


def test_rename_pins_the_prefix_folder_in_use(qgui_app, xdg_env, tmp_path):
    """Renaming an unpinned game keeps the prefix its name had before."""
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    exe = tmp_path / "doom"
    exe.write_text("#!/bin/sh\n")
    model = GameListModel()
    appid = model.addLocal("Doom", str(exe))
    cfg = C.load(appid)
    cfg.runtime.prefix_name = ""  # a game created before the pin existed
    C.save(cfg)

    renamed = model.saveGame(appid, {"name": "Doom II"})
    assert renamed == "local-doom-ii"
    assert C.load(renamed).runtime.prefix_name == xdg.folder_stem("Doom")


def test_settings_save_keeps_a_custom_winedebug(qgui_app, xdg_env):
    """A hand-written WINEDEBUG value survives an unrelated dialog save."""
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "steam-99"
    cfg.runtime.type = "proton"
    cfg.debug.winedebug = "+d3d11"
    C.save(cfg)
    model = GameListModel()
    fields = model.loadGame("steam-99")
    assert fields["winedebug"] == "+d3d11"
    out = dict(fields)
    out["notes"] = "changed"
    assert model.saveGame("steam-99", out) == "steam-99"
    assert C.load("steam-99").debug.winedebug == "+d3d11"


def test_steam_status_probe_runs_in_the_background(qgui_app, xdg_env, monkeypatch):
    """A forced launch-options probe returns at once and reports later."""
    from PySide6.QtTest import QSignalSpy

    import tkarcade.gui.model as modelmod
    from tkarcade import __version__ as gui_version
    from tkarcade import steam as S
    from tkarcade.gui.model import GameListModel

    monkeypatch.delenv("TKARCADE_NO_BG_FETCH", raising=False)
    cfg = C.GameConfig()
    cfg.general.appid = "620"
    C.save(cfg)
    calls = []
    monkeypatch.setattr(
        S,
        "launch_options_status",
        lambda appid: calls.append(appid) or ("ok", "tkarcade %command%"),
    )
    monkeypatch.setattr(
        modelmod, "_path_tkarcade_version", lambda: ("/usr/bin/tkarcade", gui_version)
    )
    model = GameListModel()
    spy = QSignalSpy(model.steamStatusReady)
    rows = model.dependencyStatus("620", {}, check_steam=True)
    entry = next(row for row in rows if row["key"] == "steam-options")
    assert entry["msg"] == "steam-unknown"
    if not spy.count():
        spy.wait(2000)
    assert spy.count() >= 1
    rows = model.dependencyStatus("620", {}, check_steam=False)
    entry = next(row for row in rows if row["key"] == "steam-options")
    assert entry["msg"] == "steam-ok"
    assert calls == ["620"]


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
    import json
    import time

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


def test_local_steam_link_reaches_the_tier_and_the_page(qgui_app, xdg_env, monkeypatch):
    import json
    import time

    from PySide6.QtGui import QDesktopServices

    from tkarcade import protondb as P
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.metadata.steam_appid = "620"
    C.save(cfg)
    path = P.cache_path("local-doom")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"saved": int(time.time()), "target": "620", "data": {"tier": "platinum"}}),
        encoding="utf-8",
    )
    model = GameListModel()
    assert model.protonDBInfo("local-doom")["tier"] == "Platinum"
    # A draft whose link has no data yet is not rated.
    assert model.protonDBInfo("local-doom", "621")["tier"] == ""
    opened = []
    monkeypatch.setattr(
        QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True
    )
    assert model.openProtonDB("local-doom") is True
    assert opened == ["https://www.protondb.com/app/620"]
    assert model.contextActions("local-doom")["protondb_appid"] == "620"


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
        "download",
        lambda provider, appid, target="", release="": {
            "description": "Store",
            "developer": "Dev",
            "tags": ["Action"],
        },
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


def test_settings_create_game(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    created = model.saveGame(
        "", {"name": "Doom", "custom_executable": "/bin/true", "runtime_type": "native"}
    )
    assert created.startswith("local-")
    assert C.load(created).general.name == "Doom"


def test_settings_env_prepost_roundtrip(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.env.vars = {"FOO": "bar", "QUOTED": "a b"}
    cfg.pre_post.pre_command = "/bin/echo"
    cfg.pre_post.pre_args = ["a b", "c"]
    cfg.pre_post.timeout = 30
    cfg.pre_post.run_in_shell = True
    C.save(cfg)
    model = GameListModel()
    fields = model.loadGame("local-doom")
    assert {"key": "FOO", "value": "bar"} in fields["env_vars"]
    assert fields["pre_args"] == "'a b' c"
    assert fields["pp_timeout"] == 30
    assert fields["run_in_shell"] is True
    out = dict(fields)
    out["env_vars"] = [{"key": "NEW", "value": "1"}, {"key": "", "value": "x"}]
    out["pre_args"] = 'x "y z"'
    out["pp_timeout"] = 9999
    assert model.saveGame("local-doom", out) == "local-doom"
    reloaded = C.load("local-doom")
    assert reloaded.env.vars == {"NEW": "1"}
    assert reloaded.pre_post.pre_args == ["x", "y z"]
    assert reloaded.pre_post.timeout == 3600


def test_settings_gamemode_roundtrip(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.gamemode.feral_gamemode = True
    C.save(cfg)
    model = GameListModel()
    assert model.loadGame("local-doom")["gamemode_feral"] is True
    out = dict(model.loadGame("local-doom"))
    out["gamemode_feral"] = False
    out["gamemode_cachy"] = True
    assert model.saveGame("local-doom", out) == "local-doom"
    reloaded = C.load("local-doom")
    assert reloaded.gamemode.feral_gamemode is False
    assert reloaded.gamemode.cachyos_game_performance is True


def test_settings_display_roundtrip(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.display.provider = "x11"
    cfg.display.output = "DP-1"
    cfg.display.mode = "1920x1080@60"
    cfg.display.dip_seconds = 5
    cfg.gamescope.enable = True
    cfg.gamescope.args = "-f"
    cfg.mangohud.config_file = "foo.conf"
    cfg.rtupscale.enable = True
    C.save(cfg)
    model = GameListModel()
    fields = model.loadGame("local-doom")
    assert fields["display_provider"] == "x11"
    assert fields["display_mode"] == "1920x1080@60"
    assert fields["dip_seconds"] == 5
    assert fields["gamescope_args"] == "-f"
    out = dict(fields)
    out["display_provider"] = "bogus"
    out["dip_seconds"] = 99
    out["rt_args"] = "-m 4x24"
    assert model.saveGame("local-doom", out) == "local-doom"
    reloaded = C.load("local-doom")
    assert reloaded.display.provider == "auto"
    assert reloaded.display.dip_seconds == 15
    assert reloaded.rtupscale.args == "-m 4x24"
    assert model.displayModesMatch("1920x1080@60", "1920x1080@60") is True
    assert model.displayModesMatch("1920x1080@60", "1280x720@60") is False
    assert model.displayModesMatch("garbage", "1920x1080@60") is False
    assert "1080p 144Hz Fullscreen" in model.gamescopePresets()
    assert model.gamescopePreset("1080p 144Hz Fullscreen") == "-f -W 1920 -H 1080 -r 144"
    assert model.gamescopePreset("nope") == ""
    assert model.mangohudConfigs() == []
    assert model.createMangohudConfig("test-game", "minimal") != ""
    assert "test-game.conf" in model.mangohudConfigs()
    assert model.createMangohudConfig("", "minimal") == ""


def test_library_schema_slots(qgui_app, xdg_env, tmp_path):
    import os

    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    model = GameListModel()
    assert model.allCategories() == []
    assert model.applyCategories([], []) == "Select Games First."
    assert model.applyCategories(
        ["local-doom"],
        [{"name": "Action", "state": 2}, {"name": "Retro", "state": 2}],
    ) == ("Updated 1 Game(s).")
    assert C.load("local-doom").general.categories == ["Action", "Retro"]
    assert model.allCategories() == ["Action", "Retro"]
    assert model.categoryPresence(["local-doom"]) == {"Action": 1, "Retro": 1}
    assert model.categoryPresence([]) == {"Action": 0, "Retro": 0}
    assert model.categoryCounts() == {"Action": 1, "Retro": 1}
    assert model.applyCategories(
        ["local-doom"],
        [{"name": "Action", "state": 2}, {"name": "Retro", "state": 0}],
    ) == ("Updated 1 Game(s).")
    assert C.load("local-doom").general.categories == ["Action"]
    # Accepting a row that already matches writes nothing.
    assert model.applyCategories(["local-doom"], [{"name": "Action", "state": 2}]) == (
        "Updated 0 Game(s)."
    )
    # Categories outlive their tags: Retro stays on record without games.
    assert model.allCategories() == ["Action", "Retro"]
    assert model.categoryCounts() == {"Action": 1, "Retro": 0}
    assert model.categoryIcons() == {"Action": "folder", "Retro": "folder"}
    art = tmp_path / "icon.png"
    art.write_bytes(_png_payload())
    prefs = C.load_preferences()
    prefs.artwork_format = "png"
    C.save_preferences(prefs)
    seen = _artwork_events(model)
    assert model.storeArtwork("local-doom", "icon", os.fspath(art)) == ""
    assert _wait_events(qgui_app, seen) == [("local-doom", "icon", "")]
    assert C.load("local-doom").artwork.icon.endswith("icon.png")
    assert model.storeArtwork("local-doom", "icon", os.fspath(tmp_path / "nope.png")) != ""
    assert model.clearArtwork("local-doom", "icon") is True
    assert C.load("local-doom").artwork.icon == ""
    assert isinstance(model.wineTools(), list)
    assert model.applyWineVersion("local-doom", "proton_9") == (
        "Version Selection Needs a Steam Game."
    )
    local_prefix = model.prefixDir("local-doom")
    assert local_prefix.endswith("/prefixes/local/Doom")
    assert model.ensurePrefix("local-doom") == ""
    assert os.path.isdir(local_prefix)
    cleared = []
    model.prefixCleared.connect(lambda appid, message: cleared.append((appid, message)))
    assert model.clearCustomPrefix("local-doom") == ""
    for _ in range(200):
        if cleared:
            break
        qgui_app.processEvents()
        time.sleep(0.01)
    assert cleared == [("local-doom", f"Cleared {local_prefix}.")]
    assert not os.path.exists(local_prefix)


def test_source_counts_separate_itch(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    for appid, name in (("local-doom", "Doom"), ("itch-fjords", "FJORDS")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        cfg.runtime.type = "native"
        C.save(cfg)
    model = GameListModel()
    assert (model.steamCount, model.itchCount, model.localCount) == (0, 1, 1)
    row = model.rowForId("itch-fjords")
    assert model.data(model.index(row, 0), GameListModel.OriginRole) == "itch.io"


def test_itch_add_draft_and_candidates(qgui_app, xdg_env, monkeypatch):
    from tkarcade import itch as itchmod
    from tkarcade.gui.model import GameListModel

    game = itchmod.ItchGame(
        store_id="42",
        slug="test-game",
        source_name="Test Game [v1.0]",
        name="Test Game",
        version="v1.0",
        install_path="/games/test",
        target="Test/run.sh",
        target_path="/games/test/Test/run.sh",
        runtime="native",
        custom_executable="/bin/true",
        working_dir="/games/test/Test",
        kind="native",
    )
    monkeypatch.setattr(itchmod, "list_games", lambda: ([game], ""))
    model = GameListModel()
    rows = model.itchCandidates()
    assert [(row["id"], row["enabled"]) for row in rows] == [("42", True)]

    draft = model.itchDraft("42")
    assert draft["appid"].startswith("itch-test-game")
    assert draft["runtime_type"] == "native"
    assert draft["store_kind"] == "itch"
    assert draft["store_id"] == "42"
    assert draft["store_path"] == "/games/test"
    assert draft["store_target"] == "Test/run.sh"

    appid = model.saveGame("", draft)
    assert appid.startswith("itch-test-game")
    cfg = C.load(appid)
    assert cfg.store.kind == "itch"
    assert cfg.store.id == "42"
    assert cfg.general.custom_executable == "/bin/true"
    assert model.itchCandidates() == []


def test_play_repairs_missing_itch_target(qgui_app, xdg_env, tmp_path, monkeypatch):
    from tkarcade import itch as I
    from tkarcade.gui import model as M

    new_target = tmp_path / "new" / "run.sh"
    new_target.parent.mkdir(parents=True)
    new_target.write_text("")
    game = I.ItchGame(
        store_id="99",
        slug="test",
        source_name="Test",
        name="Test",
        install_path=str(new_target.parent),
        target="run.sh",
        target_path=str(new_target),
        runtime="native",
        custom_executable=str(new_target),
        working_dir=str(new_target.parent),
        kind="native",
    )
    monkeypatch.setattr(I, "list_games", lambda: ([game], ""))
    spawned = []
    monkeypatch.setattr(M.launchermod, "launch_local_detached", spawned.append)

    cfg = C.GameConfig()
    cfg.general.appid = "itch-test"
    cfg.general.name = "Test"
    cfg.general.custom_executable = str(tmp_path / "old" / "run.sh")
    cfg.runtime.type = "native"
    cfg.store.kind = "itch"
    cfg.store.id = "99"
    cfg.store.path = str(tmp_path / "old")
    cfg.store.target = "run.sh"
    C.save(cfg)

    model = M.GameListModel()
    reports = []
    model.launchReported.connect(lambda *args: reports.append(args))
    assert model.play("itch-test") is True
    assert spawned == ["itch-test"]
    assert reports == [(True, "itch", "Test", "")]
    cfg = C.load("itch-test")
    assert cfg.general.custom_executable == str(new_target)
    assert cfg.store.path == str(new_target.parent)
    assert cfg.store.target == "run.sh"


def test_play_refuses_when_itch_target_is_gone(qgui_app, xdg_env, tmp_path, monkeypatch):
    from tkarcade import itch as I
    from tkarcade.gui import model as M

    game = I.ItchGame(
        store_id="100",
        slug="test",
        source_name="Test",
        name="Test",
        install_path="",
        target="",
        target_path="",
        problem="No launch target was found.",
    )
    monkeypatch.setattr(I, "list_games", lambda: ([game], ""))
    spawned = []
    monkeypatch.setattr(M.launchermod, "launch_local_detached", spawned.append)

    cfg = C.GameConfig()
    cfg.general.appid = "itch-gone"
    cfg.general.name = "Gone"
    cfg.store.kind = "itch"
    cfg.store.id = "100"
    C.save(cfg)

    model = M.GameListModel()
    reports = []
    model.launchReported.connect(lambda *args: reports.append(args))
    assert model.play("itch-gone") is False
    assert spawned == []
    assert "Game Files Changed" in reports[0][3]


def test_category_editor_slots(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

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
    model = GameListModel()
    # The refresh sync keeps tags found on disk on record.
    assert [(c.name, c.icon) for c in C.load_categories()] == [
        ("Action", "folder"),
        ("Retro", "folder"),
    ]
    assert model.categoryGameRows("Action") == [
        {"appid": "local-doom", "name": "Doom", "state": 2},
        {"appid": "local-quake", "name": "Quake", "state": 0},
    ]
    assert model.setCategoryGames("Action", ["local-doom", "local-quake"]) == ("Updated 1 Game(s).")
    assert C.load("local-quake").general.categories == ["Retro", "Action"]
    assert model.setCategoryGames("Action", []) == "Updated 2 Game(s)."
    assert C.load("local-doom").general.categories == []
    assert C.load("local-quake").general.categories == ["Retro"]
    assert model.allCategories() == ["Action", "Retro"]
    assert model.categoryCounts() == {"Action": 0, "Retro": 1}
    model.setCategoryIcon("Action", "applications-games")
    assert model.categoryIcons() == {
        "Action": "applications-games",
        "Retro": "folder",
    }
    assert model.deleteCategory("retro") == "Deleted Retro (1 Game(s))."
    assert C.load("local-quake").general.categories == []
    assert C.load_categories()[0].name == "Action"
    assert model.allCategories() == ["Action"]
    assert model.deleteCategory("") == "Pick a Category First."


def test_bulk_assignment_patches_each_game(qgui_app, xdg_env):
    """Checked rows add, unchecked remove, partial rows stay per game."""
    from tkarcade.gui.model import GameListModel

    for appid, cats, tags in (
        ("local-doom", ["Action", "Retro"], ["Co-op", "Indie"]),
        ("local-quake", ["Retro"], ["Co-op"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.general.categories = cats
        cfg.metadata.tags = tags
        C.save(cfg)
    model = GameListModel()
    ids = ["local-doom", "local-quake"]

    # The untouched rows (Action partial, Retro checked) write nothing:
    # the partial category must not spread from Doom to Quake.
    rows = [{"name": "Action", "state": 1}, {"name": "Retro", "state": 2}]
    assert model.applyCategories(ids, rows) == "Updated 0 Game(s)."
    assert C.load("local-doom").general.categories == ["Action", "Retro"]
    assert C.load("local-quake").general.categories == ["Retro"]

    # Checking the partial row adds it to the game missing it.
    rows = [{"name": "Action", "state": 2}, {"name": "Retro", "state": 2}]
    assert model.applyCategories(ids, rows) == "Updated 1 Game(s)."
    assert C.load("local-doom").general.categories == ["Action", "Retro"]
    assert C.load("local-quake").general.categories == ["Retro", "Action"]

    # Unchecking a checked row drops it from every selected game.
    rows = [{"name": "Action", "state": 0}, {"name": "Retro", "state": 2}]
    assert model.applyCategories(ids, rows) == "Updated 2 Game(s)."
    assert C.load("local-doom").general.categories == ["Retro"]
    assert C.load("local-quake").general.categories == ["Retro"]

    # Same row contract for tags.
    rows = [{"name": "Co-op", "state": 2}, {"name": "Indie", "state": 1}]
    assert model.applyTags(ids, rows) == "Updated 0 Game(s)."
    assert C.load("local-doom").metadata.tags == ["Co-op", "Indie"]
    assert C.load("local-quake").metadata.tags == ["Co-op"]

    rows = [{"name": "Co-op", "state": 2}, {"name": "Indie", "state": 2}]
    assert model.applyTags(ids, rows) == "Updated 1 Game(s)."
    assert C.load("local-doom").metadata.tags == ["Co-op", "Indie"]
    assert C.load("local-quake").metadata.tags == ["Co-op", "Indie"]

    rows = [{"name": "Co-op", "state": 0}, {"name": "Indie", "state": 2}]
    assert model.applyTags(ids, rows) == "Updated 2 Game(s)."
    assert C.load("local-doom").metadata.tags == ["Indie"]
    assert C.load("local-quake").metadata.tags == ["Indie"]
    assert model.applyTags([], []) == "Select Games First."


def test_category_rename_merge_and_delete_count(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    for appid, name, cats in (
        ("local-doom", "Doom", ["Action", "Retro"]),
        ("local-quake", "Quake", ["Retro"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        cfg.general.categories = cats
        C.save(cfg)
    model = GameListModel()
    model.setCategoryIcon("Action", "applications-games")

    # A plain rename keeps the icon and rewrites every game carrying it.
    assert model.renameCategory("action", "Adventure") == (
        "Renamed Action to Adventure (1 Game(s))."
    )
    assert C.load("local-doom").general.categories == ["Adventure", "Retro"]
    icons = {cat.name: cat.icon for cat in C.load_categories()}
    assert icons["Adventure"] == "applications-games"
    assert "Action" not in icons
    assert model.categoryCounts() == {"Adventure": 1, "Retro": 2}

    # An existing target wins: casing and icon stay, a game carrying both
    # names ends up with it once.
    assert model.renameCategory("Adventure", "retro") == (
        "Merged Adventure into Retro (1 Game(s))."
    )
    assert C.load("local-doom").general.categories == ["Retro"]
    icons = {cat.name: cat.icon for cat in C.load_categories()}
    assert icons == {"Retro": "folder"}
    assert model.allCategories() == ["Retro"]

    assert model.renameCategory("", "X") == "Pick a Category First."
    assert model.renameCategory("Retro", "  ") == "Type a New Category Name."
    assert model.renameCategory("Ghost", "X") == "Category Not Found."
    assert model.renameCategory("retro", "RETRO") == "That Is the Same Category."

    # Delete answers the count it stripped the name from.
    assert model.deleteCategory("Retro") == "Deleted Retro (2 Game(s))."
    assert C.load("local-doom").general.categories == []
    assert C.load("local-quake").general.categories == []
    assert C.load_categories() == []


def test_library_columns_roles(qgui_app, xdg_env):
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.categories = ["Action"]
    cfg.runtime.type = "native"
    C.save(cfg)
    model = GameListModel()
    assert model.columnCount() == 14
    row = model.rowData(0)
    assert row["gamePlatform"] == "Linux"
    assert row["gameCategory"] == "Action"
    assert row["gameRuntime"] == "Native"
    assert row["gameReleaseDate"] == "—"
    assert row["gameLastPlayed"] == "—"
    assert row["gameLastSecs"] == -1
    assert row["gameInstalledAt"][:2] == "20"
    game_filter = GameFilterModel()
    game_filter.setSourceModel(model)
    assert game_filter.columnCount() == 14
    assert game_filter._order == [0, 1, 11, 5, 7, 3, 6, 12, 8, 9, 13, 4, 2, 10]
    assert game_filter._hidden == {2, 4, 8, 9, 10, 13}
    assert game_filter.showLastPlayed is True
    assert game_filter.showReleaseDate is True
    assert game_filter.showTags is False
    game_filter.sortBy("gameLastSecs", True)


def test_tags_column_display_and_sort(qgui_app, xdg_env):
    """Tags render joined in their stored order and sort by that text."""
    for appid, name, tags in (
        ("local-a", "Alpha", ["RPG", "Action"]),
        ("local-b", "Beta", ["Puzzle"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        cfg.metadata.tags = tags
        C.save(cfg)

    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    proxy = GameFilterModel()
    proxy.setSourceModel(GameListModel())
    section = next(c for c in range(proxy.columnCount()) if proxy.columnLogical(c) == 13)
    shown = {
        proxy.data(proxy.index(row, 1)): proxy.data(proxy.index(row, section))
        for row in range(proxy.rowCount())
    }
    assert shown == {"Alpha": "Action, RPG", "Beta": "Puzzle"}
    proxy.sortBy("gameTags", False)
    assert [proxy.data(proxy.index(row, 1)) for row in range(proxy.rowCount())] == [
        "Alpha",
        "Beta",
    ]


def test_release_date_manual_wins_over_steam_cache(qgui_app, xdg_env):
    import json

    from tkarcade import releasedate as rd
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "steam-213"
    C.save(cfg)
    path = rd.cache_path("steam-213")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"saved": int(time.time()), "date": "2025-08-28"}), encoding="utf-8")

    def dates():
        model = GameListModel()
        return {
            model.data(model.index(i, 0), model.IdRole): model.rowData(i)["gameReleaseDate"]
            for i in range(model.rowCount())
        }

    assert dates()["steam-213"] == "2025-08-28"
    cfg.metadata.date = "1993-12-10"
    C.save(cfg)
    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    C.save(local)
    cells = dates()
    assert cells["steam-213"] == "1993-12-10"
    assert cells["local-doom"] == "—"


def test_installed_cell_prefers_stamp_then_birth_time(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    C.save(cfg)
    stamp = C.load("local-doom").general.installed_at
    expected = stamp.replace("T", " ")[:16]
    assert expected != ""
    assert GameListModel().rowData(0)["gameInstalledAt"] == expected
    path = C.game_file("local-doom")
    path.write_text(
        path.read_text(encoding="utf-8").replace(stamp, ""),
        encoding="utf-8",
    )
    fallback = C.installed_stamp(path).replace("T", " ")[:16]
    assert fallback != ""
    assert GameListModel().rowData(0)["gameInstalledAt"] == fallback


def test_wine_column_dash_and_proton_names(qgui_app, xdg_env, monkeypatch):
    from tkarcade import proton as pmod
    from tkarcade.gui.model import GameListModel

    for appid, name, kind, tool in (
        ("steam-214", "", "native", ""),
        ("steam-213", "", "proton", ""),
        ("local-doom", "Doom", "umu", "/opt/GE-Proton9-1"),
        ("local-quake", "Quake", "native", "/usr/bin/wine"),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.runtime.type = kind
        cfg.runtime.tool = tool
        C.save(cfg)

    def wine_cells():
        model = GameListModel()
        return {
            model.data(model.index(i, 0), model.IdRole): model.rowData(i)["gameWine"]
            for i in range(model.rowCount())
        }

    monkeypatch.setattr(pmod, "compat_tool_name", lambda appid: "steamlinuxruntime_sniper")
    cells = wine_cells()
    assert cells["steam-214"] == "—"  # Steam native: no Wine
    assert cells["steam-213"] == "—"  # Steam Linux Runtime tool, not Wine
    assert cells["local-doom"] == "GE-Proton9-1"  # basename, not PROTONPATH
    assert cells["local-quake"] == "—"  # stale tool on a native game
    monkeypatch.setattr(pmod, "compat_tool_name", lambda appid: "proton_9")
    assert wine_cells()["steam-213"] == "proton_9"


def test_runtime_column_short_labels(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    for appid, name, kind, steam_runtime in (
        ("steam-213", "", "native", ""),
        ("local-a", "A", "native", "sniper"),
        ("local-b", "B", "native", ""),
        ("local-c", "C", "umu", ""),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.runtime.type = kind
        cfg.runtime.steam_runtime = steam_runtime
        cfg.runtime.tool = "/opt/GE-Proton9-1" if kind == "umu" else ""
        C.save(cfg)
    model = GameListModel()
    cells = {
        model.data(model.index(i, 0), model.IdRole): model.rowData(i)["gameRuntime"]
        for i in range(model.rowCount())
    }
    assert cells["steam-213"] == "SLR"
    assert cells["local-a"] == "SLR 3.0"
    assert cells["local-b"] == "Native"
    assert cells["local-c"] == "UMU"


def test_history_summary_carries_installed(qgui_app, xdg_env):
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "steam-42"
    cfg.general.name = "Doom"
    C.save(cfg)
    log = xdg.log_file()
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("2026-01-01T10:00:00 appid=steam-42 exit=0 dur=60 cmd=doom\n", encoding="utf-8")
    summary = GameListModel().historySummary()
    assert summary[0]["appid"] == "steam-42"
    stamp = C.load("steam-42").general.installed_at
    assert summary[0]["installed"] == stamp.replace("T", " ")[:16]


def test_finished_session_refreshes_played_columns(qgui_app, xdg_env):
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.runtime.type = "native"
    C.save(cfg)
    model = GameListModel()
    assert model.rowData(0)["gameLastPlayed"] == "—"
    xdg.log_file().parent.mkdir(parents=True, exist_ok=True)
    xdg.log_file().write_text(
        "2026-01-02T10:00:00 appid=local-doom exit=0 dur=60 cmd=tkarcade\n",
        encoding="utf-8",
    )
    model._poll_history()
    row = model.rowData(0)
    assert row["gamePlayed"] == "1m 00s"
    assert row["gamePlayedSecs"] == 60
    assert row["gameLastPlayed"] == "2026-01-02 10:00"
    resets = []
    model.modelReset.connect(lambda: resets.append(True))
    model._poll_history()
    assert resets == []


def test_settings_preview_diff(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    model = GameListModel()
    res = model.previewCommand(
        "local-doom", {"custom_executable": "/bin/true", "runtime_type": "native"}
    )
    assert "/bin/true" in res["command"]
    assert isinstance(res["warnings"], list)
    assert res["wrappers"] == ""
    assert model.diffDefaults("", {}) == ""
    diff = model.diffDefaults(
        "local-doom", {"custom_executable": "/bin/true", "runtime_type": "native"}
    )
    assert "custom_executable" in diff


def test_settings_load_warning(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    C.save(cfg)
    assert GameListModel().loadGame("local-doom")["load_warning"] == ""
    C.game_file("local-doom").write_text("general = [broken\n")
    assert "invalid TOML" in GameListModel().loadGame("local-doom")["load_warning"]


def test_settings_tool_availability(qgui_app, xdg_env, monkeypatch):
    import shutil

    from tkarcade.gui.model import GameListModel

    assert GameListModel().toolAvailable("sh") is True
    assert GameListModel().toolAvailable("tkarcade-no-such-tool-xyz") is False
    monkeypatch.setattr(shutil, "which", lambda *a, **k: None)
    assert GameListModel().toolAvailable("sh") is False


def test_settings_dependency_status(qgui_app, xdg_env, monkeypatch):
    import shutil as shutilmod

    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    C.save(cfg)
    model = GameListModel()
    existing = lambda name, *a, **k: f"/usr/bin/{name}"  # noqa: E731

    # A clean local game: no prefix, every probed tool present but off.
    monkeypatch.setattr(shutilmod, "which", existing)
    rows = model.dependencyStatus("local-doom", {})
    by_key = {row["key"]: row for row in rows}
    assert by_key["custom_prefix"]["msg"] == "prefix-none"
    assert by_key["mangohud"]["kind"] == "ok"
    assert by_key["mangohud"]["msg"] == "binary-off"
    assert by_key["mangohud"]["args"] == ["mangohud", "/usr/bin/mangohud"]
    # The wording is QML's business (GameSettings.statusText).
    assert "text" not in by_key["mangohud"]
    # Steam options only exist for Steam games.
    assert "steam-options" not in by_key
    # Both wheels are listed while neither is enabled.
    assert "gamemoderun" in by_key and "game-performance" in by_key

    # Cachy's wheel sidelines Feral's (and vice versa).
    keys = [row["key"] for row in model.dependencyStatus("local-doom", {"gamemode_cachy": True})]
    assert "game-performance" in keys and "gamemoderun" not in keys
    keys = [row["key"] for row in model.dependencyStatus("local-doom", {"gamemode_feral": True})]
    assert "gamemoderun" in keys and "game-performance" not in keys

    # Missing binaries: a warning when enabled, a note when off.
    monkeypatch.setattr(shutilmod, "which", lambda name, *a, **k: None)
    by_key = {
        row["key"]: row for row in model.dependencyStatus("local-doom", {"mangohud_enable": True})
    }
    assert by_key["mangohud"]["kind"] == "warn"
    assert by_key["mangohud"]["msg"] == "binary-missing"
    assert by_key["gamescope"]["kind"] == "note"
    assert by_key["rt-upscale"]["msg"] == "binary-absent"

    # Empty hook paths stay hidden; a broken one warns and links to its folder.
    monkeypatch.setattr(shutilmod, "which", lambda name, *a, **k: None)
    sibling = C.game_file("local-doom").parent
    rows = model.dependencyStatus(
        "local-doom", {"pre_command": str(sibling / "gone.sh"), "post_command": ""}
    )
    by_key = {row["key"]: row for row in rows}
    assert "post_hook" not in by_key
    assert by_key["pre_hook"]["kind"] == "warn"
    assert by_key["pre_hook"]["msg"] == "hook-missing"
    assert by_key["pre_hook"]["args"] == ["pre-hook", str(sibling / "gone.sh")]
    assert by_key["pre_hook"]["link"] == str(sibling)

    # The prefix probe reports the wrapper it would run ('' when missing).
    monkeypatch.setattr(shutilmod, "which", existing)
    rows = model.dependencyStatus("local-doom", {"custom_prefix": "zink-run"})
    entry = next(r for r in rows if r["key"] == "custom_prefix")
    assert entry["msg"] == "binary-ok"
    assert entry["args"] == ["zink-run", "/usr/bin/zink-run"]


def test_dep_path_entries_skips_a_shell_hook(xdg_env):
    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.pre_post.run_in_shell = True
    cfg.pre_post.pre_command = "cd /tmp && ./fix.sh"
    rows = GameListModel._dep_path_entries(cfg)
    assert [(row["key"], row["kind"]) for row in rows] == [("pre_hook", "ok")]


def test_settings_dependency_steam_options_cached(qgui_app, xdg_env, monkeypatch):
    from tkarcade import steam as S
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "620"
    C.save(cfg)
    calls = []

    def probe(appid):
        calls.append(appid)
        return "ok", "tkarcade %command%"

    monkeypatch.setattr(S, "launch_options_status", probe)
    # The row compares the `tkarcade` on PATH with this build: pin the
    # probe so the test never spawns an installed binary.
    import tkarcade.gui.model as modelmod
    from tkarcade import __version__ as gui_version

    monkeypatch.setattr(
        modelmod, "_path_tkarcade_version", lambda: ("/usr/bin/tkarcade", gui_version)
    )
    model = GameListModel()
    rows = model.dependencyStatus("620", {}, check_steam=True)
    assert [row["key"] for row in rows].count("steam-options") == 1
    entry = next(row for row in rows if row["key"] == "steam-options")
    # The raw options travel to QML, which words and translates the line.
    assert entry["msg"] == "steam-ok"
    assert entry["args"] == ["tkarcade %command%"]
    # Keystroke refreshes reuse the probe; the dialog asks again explicitly.
    model.dependencyStatus("620", {"mangohud_enable": True})
    model.dependencyStatus("620", {"mangohud_enable": True})
    assert calls == ["620"]
    model.dependencyStatus("620", {}, check_steam=True)
    assert calls == ["620", "620"]

    # A stale system package is named instead of silently launching it.
    monkeypatch.setattr(
        modelmod, "_path_tkarcade_version", lambda: ("/usr/bin/tkarcade", "0.0.0.old")
    )
    entry = next(
        row for row in model.dependencyStatus("620", {}, True) if row["key"] == "steam-options"
    )
    assert entry["kind"] == "warn"
    assert entry["msg"] == "steam-stale"
    assert entry["args"] == ["/usr/bin/tkarcade", "0.0.0.old", gui_version]
    # Not on PATH at all: Steam would fail to expand the options.
    monkeypatch.setattr(modelmod, "_path_tkarcade_version", lambda: ("", ""))
    entry = next(
        row for row in model.dependencyStatus("620", {}, True) if row["key"] == "steam-options"
    )
    assert entry["msg"] == "steam-no-binary"


def test_settings_env_bulk_preset(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.envToText([{"key": "A", "value": "1"}, {"key": "", "value": "x"}]) == "A=1"
    assert model.textToEnv("# c\n\nA=1\nB = x y\nBAD\n=novalue\n") == [
        {"key": "A", "value": "1"},
        {"key": "B", "value": " x y"},
    ]
    labels = model.envPresetLabels()
    assert len(labels) > 0
    name = model.envPresetName(labels[0])
    assert name != ""
    assert model.envPresetName("no such preset") == ""
    assert isinstance(model.envPresetMismatch(name, ""), str)
    res = model.applyEnvPreset([], name)
    assert res["added"] > 0
    again = model.applyEnvPreset(res["rows"], name)
    assert again["added"] == 0
    assert len(again["rows"]) == len(res["rows"])


def test_env_preset_checks_the_local_proton(qgui_app, xdg_env, tmp_path, monkeypatch):
    """Proton-only presets match the runtime a local game launches with."""
    from tkarcade.gui.model import GameListModel

    proton = tmp_path / "GE-Proton9-20"
    proton.mkdir()
    (proton / "proton").write_text("#!/bin/sh\n")
    for appid, kind, tool in (
        ("local-umu", "umu", str(proton)),
        ("local-wine", "wine", ""),
        ("local-native", "native", ""),
        ("steam-620", "proton", ""),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.runtime.type = kind
        cfg.runtime.tool = tool
        C.save(cfg)

    model = GameListModel()
    name = "Proton Wayland"
    assert model.envPresetMismatch(name, "local-umu") == ""
    # No Proton at all: the preset's tuple cannot match.
    assert model.envPresetMismatch(name, "local-wine") == "ge/cachyos/dw Proton"
    assert model.envPresetMismatch(name, "local-native") == "ge/cachyos/dw Proton"
    # A Steam game with no compat-tool mapping stays unknown (offered).
    monkeypatch.setattr("tkarcade.proton.compat_tool_name", lambda appid: None)
    assert model.envPresetMismatch(name, "steam-620") == ""
    monkeypatch.setattr("tkarcade.proton.compat_tool_name", lambda appid: "proton_9")
    assert model.envPresetMismatch(name, "steam-620") == "ge/cachyos/dw Proton"

    cachy = tmp_path / "proton-cachyos-slr"
    cachy.mkdir()
    (cachy / "proton").write_text("#!/bin/sh\n")
    cfg = C.load("local-umu")
    cfg.runtime.tool = str(cachy)
    C.save(cfg)
    assert model.envPresetMismatch(name, "local-umu") == ""
    # umu without a Proton install is as unusable as no Proton at all.
    cfg.runtime.tool = ""
    C.save(cfg)
    assert model.envPresetMismatch(name, "local-umu") == "ge/cachyos/dw Proton"


def test_clone_reset_games(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    for appid in ("local-doom", "local-quake"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.runtime.prefix_name = f"{appid}-prefix"
        if appid == "local-doom":
            cfg.general.custom_executable = "/bin/true"
            cfg.runtime.type = "wine"
            cfg.runtime.tool = "/opt/wine/bin/wine"
            cfg.runtime.prefix = "/tmp/doom-prefix"
        C.save(cfg)
    template = C.load_defaults()
    template.general.menu_timeout = 7
    C.save_defaults(template)
    model = GameListModel()
    targets = model.cloneTargets("local-doom")
    assert targets == [["local-quake", "local-quake"]]
    assert model.cloneGameTo("local-doom", "???", False) == "Invalid game ID: ???"
    assert model.cloneGameTo("local-doom", "local-doom", False) == "Source and Target Are the Same."
    assert model.cloneGameTo("local-doom", "local-quake", False) == "OVERWRITE"
    assert model.cloneGameTo("local-doom", "local-new", False) == "Cloned local-doom to local-new."
    assert C.game_file("local-new").is_file()
    assert model.cloneGameTo("local-doom", "570", False) == (
        "Cloned local-doom to steam-570. Review the Runtime for the New Origin."
    )
    assert C.game_file("steam-570").is_file()
    assert model.cloneGameTo("local-doom", "Doom2", False) == "Cloned local-doom to local-doom2."
    assert C.game_file("local-doom2").is_file()
    assert model.cloneGameTo("local-doom", "local-quake", True).startswith("Cloned")
    itch = C.GameConfig()
    itch.general.appid = "itch-fjords"
    itch.general.name = "Fjords"
    itch.general.custom_executable = "/games/fjords/fjords.x86_64"
    itch.runtime.type = "wine"
    itch.runtime.tool = "/opt/wine/bin/wine"
    itch.runtime.prefix = "/tmp/fjords-prefix"
    itch.runtime.prefix_name = "itch-fjords-prefix"
    C.save(itch)
    # The template carries the game's identity; every other field is the
    # Global Defaults template.
    tpl = model.templateGame("local-doom")
    assert tpl["name"] == "local-doom"
    assert tpl["custom_executable"] == "/bin/true"
    assert tpl["runtime_type"] == "wine"
    assert tpl["runtime_tool"] == "/opt/wine/bin/wine"
    assert tpl["runtime_prefix"] == "/tmp/doom-prefix"
    assert tpl["runtime_prefix_name"] == "local-doom-prefix"
    assert tpl["menu_timeout"] == 7
    assert model.resetGames([]) == "Select Games First."
    assert model.resetGames(["local-doom"]) == "Reset 1 Game(s) to the Global Defaults Template."
    reset = C.load("local-doom")
    assert reset.general.name == "local-doom"
    assert reset.general.custom_executable == "/bin/true"
    assert reset.runtime.type == "wine"
    assert reset.runtime.tool == "/opt/wine/bin/wine"
    assert reset.runtime.prefix == "/tmp/doom-prefix"
    assert reset.runtime.prefix_name == "local-doom-prefix"
    assert reset.general.menu_timeout == 7
    assert model.resetGames(["steam-570"]) == "Reset 1 Game(s) to the Global Defaults Template."
    assert C.load("steam-570").general.name == ""
    # itch.io games are local-family: Reset keeps their identity too.
    tpl = model.templateGame("itch-fjords")
    assert tpl["name"] == "Fjords"
    assert tpl["custom_executable"] == "/games/fjords/fjords.x86_64"
    assert tpl["runtime_prefix"] == "/tmp/fjords-prefix"
    assert model.resetGames(["itch-fjords"]) == "Reset 1 Game(s) to the Global Defaults Template."
    reset = C.load("itch-fjords")
    assert reset.general.name == "Fjords"
    assert reset.general.custom_executable == "/games/fjords/fjords.x86_64"
    assert reset.runtime.type == "wine"
    assert reset.runtime.tool == "/opt/wine/bin/wine"
    assert reset.runtime.prefix == "/tmp/fjords-prefix"
    assert reset.runtime.prefix_name == "itch-fjords-prefix"
    assert reset.general.menu_timeout == 7


def test_settings_steam_create(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.saveGame("99", {"runtime_type": "proton"}) == "99"
    assert C.game_file("99").is_file()
    assert C.load("99").runtime.type == "proton"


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


def test_settings_ludusavi_system_roundtrip(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.ludusavi.enable = True
    cfg.ludusavi.name_override = "Doom 3"
    cfg.session.inhibit_idle = True
    cfg.network.block_internet = True
    cfg.nightlight.disable_during_game = True
    cfg.nightlight.provider = "plasma"
    C.save(cfg)
    model = GameListModel()
    fields = model.loadGame("local-doom")
    assert fields["ludusavi_enable"] is True
    assert fields["ludusavi_restore"] is True
    assert fields["ludusavi_name"] == "Doom 3"
    assert fields["inhibit_idle"] is True
    assert fields["block_internet"] is True
    assert fields["nl_provider"] == "plasma"
    assert model.gameLogFile("local-doom").endswith("local-doom.log")
    out = dict(fields)
    out["ludusavi_backup"] = False
    out["notify_on_launch"] = False
    out["nl_provider"] = "bogus"
    assert model.saveGame("local-doom", out) == "local-doom"
    reloaded = C.load("local-doom")
    assert reloaded.ludusavi.backup is False
    assert reloaded.notifications.notify_on_launch is False
    assert reloaded.nightlight.provider == "auto"


def test_settings_wine_roundtrip(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "steam-99"
    cfg.runtime.fresh_prefix = True
    cfg.runtime.winetricks_verbs = ["dotnet48"]
    cfg.runtime.tool = "GE-Proton9-1"
    cfg.runtime.prefix = "/tmp/opencode/pfx"
    cfg.debug.proton_log = True
    cfg.debug.winedebug = "+err"
    C.save(cfg)
    model = GameListModel()
    fields = model.loadGame("steam-99")
    assert fields["fresh_prefix"] is True
    assert fields["winetricks_verbs"] == "dotnet48"
    assert fields["runtime_tool"] == "GE-Proton9-1"
    assert fields["runtime_prefix"] == "/tmp/opencode/pfx"
    assert fields["proton_log"] is True
    assert fields["winedebug"] == "+err"
    assert model.protonLogDir("steam-99").endswith("steam-99/proton")
    out = dict(fields)
    out["winedebug"] = "+d3d11"
    out["winetricks_verbs"] = "vcrun2022 dotnet48"
    out["runtime_tool"] = "wine-9.0"
    assert model.saveGame("steam-99", out) == "steam-99"
    reloaded = C.load("steam-99")
    assert reloaded.debug.winedebug == "+d3d11"
    assert reloaded.runtime.winetricks_verbs == ["vcrun2022", "dotnet48"]
    assert reloaded.runtime.tool == "wine-9.0"


def test_prefix_name_state_and_choices(qgui_app, xdg_env, tmp_path):
    from tkarcade.gui.model import GameListModel

    prefs = C.load_preferences()
    prefs.prefix_base = str(tmp_path / "prefixes")
    C.save_preferences(prefs)
    base = tmp_path / "prefixes"
    (base / "local" / "Doom" / "drive_c").mkdir(parents=True)
    (base / "local" / "Doom" / "system.reg").write_text("")
    (base / "NotAPrefix").mkdir()

    for appid, name in (("local-a", "Doom"), ("local-b", "Doom")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.runtime.prefix_name = name
        C.save(cfg)

    model = GameListModel()
    fields = model.loadGame("local-a")
    assert fields["runtime_prefix_name"] == "Doom"
    out = dict(fields)
    out["runtime_prefix_name"] = "Doom Eternal"
    assert model.saveGame("local-a", out) == "local-a"
    assert C.load("local-a").runtime.prefix_name == "Doom Eternal"

    state = model.prefixNameState("local-a", "Doom")
    assert state["target"] == str(base / "local" / "Doom")
    assert state["sanitized"] == "Doom"
    assert state["renamed"] is False
    assert state["exists"] is True
    assert state["is_prefix"] is True
    assert len(state["shared"]) == 1

    renamed = model.prefixNameState("local-a", "My Doom")
    assert renamed["sanitized"] == "MyDoom"
    assert renamed["renamed"] is True
    assert renamed["exists"] is False

    # A typed dir is the base: the prefix is always a subfolder of it.
    custom = tmp_path / "elsewhere" / "base"
    state = model.prefixNameState("local-a", "Doom", str(custom))
    assert state["target"] == str(custom / "local" / "Doom")
    assert state["exists"] is False
    # With no explicit name the game name derives the folder.
    derived = model.prefixNameState("local-a", "", "", "TK's good-game_1")
    assert derived["target"] == str(base / "local" / "TKsGoodGame1")
    assert derived["renamed"] is False

    choices = model.prefixChoices("local-a")
    assert [c["name"] for c in choices] == ["Doom"]
    assert choices[0]["path"] == str(base / "local" / "Doom")

    # A per-game base wins over the Preferences base for the picker.
    other_base = tmp_path / "other"
    other_prefix = other_base / "Styled"
    (other_prefix / "drive_c").mkdir(parents=True)
    (other_prefix / "system.reg").write_text("")
    custom_choices = model.prefixChoices("local-a", str(other_base))
    assert [c["name"] for c in custom_choices] == ["Styled"]
    assert custom_choices[0]["path"] == str(other_prefix)


def test_prefix_name_state_steam_uses_the_custom_dir(qgui_app, xdg_env, tmp_path):
    """A Steam field is the compatdata dir itself, never <base>/<stem>."""
    from tkarcade.gui.model import GameListModel

    custom = tmp_path / "custom-compatdata"
    (custom / "pfx").mkdir(parents=True)
    for appid in ("steam-99", "steam-100"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.runtime.type = "proton"
        cfg.runtime.prefix = str(custom)
        C.save(cfg)

    model = GameListModel()
    state = model.prefixNameState("steam-99", "", str(custom), "")
    assert state["steam"] is True
    assert state["target"] == str(custom)
    assert state["exists"] is True
    assert state["renamed"] is False
    assert state["shared"] == ["steam-100"]

    # An empty field means Steam's default dir: no target to report.
    default = model.prefixNameState("steam-99", "", "", "")
    assert default["target"] == ""
    assert default["exists"] is False
    assert default["shared"] == []

    local = model.prefixNameState("local-x", "", "", "")
    assert local["steam"] is False
    assert local["target"] != ""


def test_resolved_prefix_keeps_local_compatdata_dirs(qgui_app, xdg_env, tmp_path):
    """Only a Steam game's compatdata dir is Steam-owned."""
    from tkarcade.gui.model import GameListModel

    prefs = C.load_preferences()
    prefs.prefix_base = str(tmp_path / "compatdata" / "custom")
    C.save_preferences(prefs)
    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.runtime.type = "wine"
    C.save(local)
    prefix = tmp_path / "compatdata" / "custom" / "local" / "local-doom"
    prefix.mkdir(parents=True)

    steam_dir = tmp_path / "steam" / "compatdata" / "77"
    steam_dir.mkdir(parents=True)
    steam = C.GameConfig()
    steam.general.appid = "steam-77"
    steam.runtime.prefix = str(steam_dir)
    C.save(steam)

    model = GameListModel()
    assert model._resolved_prefix("local-doom") == prefix.resolve()
    assert model._resolved_prefix("steam-77") is None


def test_prefix_users_skip_steam_default(qgui_app, xdg_env, tmp_path, monkeypatch):
    """Sharing counts local and custom prefixes; Steam's compatdata is Steam's."""
    from tkarcade.gui.model import GameListModel

    compatdata = tmp_path / "steamapps" / "compatdata" / "77"
    compatdata.mkdir(parents=True)
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path))
    custom = tmp_path / "custom"
    base = tmp_path / "base"
    for appid, kind, prefix in (
        ("steam-77", "proton", ""),
        ("steam-78", "proton", str(custom)),
        ("local-doom", "wine", str(base)),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.runtime.type = kind
        cfg.runtime.prefix = prefix
        C.save(cfg)

    model = GameListModel()
    users = model._prefix_users(C.load_preferences())
    assert users[str(custom)] == ["steam-78"]
    assert str(compatdata) not in users
    assert users[str(base / "local" / "local-doom")] == ["local-doom"]


def test_launch_runtime_label_names_the_runtime(qgui_app, xdg_env, tmp_path, monkeypatch):
    """The pre-launch line follows the config instead of assuming Proton."""
    from tkarcade import proton as P
    from tkarcade.gui.model import GameListModel

    proton = tmp_path / "GE-Proton9-20"
    proton.mkdir()
    (proton / "proton").write_text("#!/bin/sh\n")
    wine = tmp_path / "wine"
    wine.write_text("#!/bin/sh\n")
    wine.chmod(0o755)
    for appid, kind, tool in (
        ("steam-620", "proton", ""),
        ("local-umu", "umu", str(proton)),
        ("local-wine", "wine", str(wine)),
        ("local-native", "native", ""),
        ("steam-730", "native", ""),
        ("local-broken", "proton", ""),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.runtime.type = kind
        cfg.runtime.tool = tool
        C.save(cfg)

    monkeypatch.setattr(P, "tool_display", lambda appid: "GE-Proton9-20 (build 1)")
    model = GameListModel()
    assert model.launchRuntimeLabel("") == "—"
    assert model.launchRuntimeLabel("steam-620") == "Proton: GE-Proton9-20 (build 1)"
    assert model.launchRuntimeLabel("local-umu") == "UMU: GE-Proton9-20"
    assert model.launchRuntimeLabel("local-wine") == "Wine: wine"
    assert model.launchRuntimeLabel("local-native") == "Native"
    assert model.launchRuntimeLabel("steam-730") == "Steam Runtime"
    # Proton is Steam's own: an invalid local pairing labels nothing.
    assert model.launchRuntimeLabel("local-broken") == "Runtime Not Set"
    assert model.launchRuntimeLabel("missing") == "Runtime Not Set"

    native = C.load("local-native")
    native.runtime.steam_runtime = "sniper"
    C.save(native)
    assert model.launchRuntimeLabel("local-native") == "Steam Runtime (sniper)"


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


def test_row_uses_the_local_steam_link(qgui_app, xdg_env, monkeypatch):
    """A local game with a Steam store link shows the cached tier."""
    from tkarcade.gui import model as M

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.metadata.steam_appid = "620"
    C.save(cfg)
    model = M.GameListModel()
    calls = []

    def fake_cached(appid, target=""):
        calls.append((appid, target))
        return {"tier": "gold"}, True

    monkeypatch.setattr(M.pdbmod, "cached", fake_cached)
    row = model._row("local-doom", {}, {})
    assert calls == [("local-doom", "620")]
    assert row[4] == "Gold"


def test_row_styles_a_pending_tier(qgui_app, xdg_env, monkeypatch):
    """A tier without its own style left the badge a black bar."""
    from tkarcade.gui import model as M

    cfg = C.GameConfig()
    cfg.general.appid = "steam-620"
    C.save(cfg)
    model = M.GameListModel()
    monkeypatch.setattr(M.pdbmod, "cached", lambda appid, target="": ({"tier": "pending"}, True))
    row = model._row("steam-620", {}, {})
    assert row[4] == "Pending"
    assert row[5] == "#757575"
    assert row[6] == "#000000"


def test_save_game_pins_the_prefix_folder(qgui_app, xdg_env, tmp_path):
    """The name-derived folder is stored, so a rename never moves it."""
    from tkarcade.gui.model import GameListModel

    prefs = C.load_preferences()
    prefs.prefix_base = str(tmp_path / "prefixes")
    C.save_preferences(prefs)
    model = GameListModel()
    fields = model.factoryGame("")
    fields.update(
        {
            "name": "TK's good-game_1",
            "custom_executable": "/bin/true",
            "runtime_type": "wine",
        }
    )
    appid = model.saveGame("", fields)
    assert appid
    cfg = C.load(appid)
    assert cfg.runtime.prefix_name == "TKsGoodGame1"
    pinned = C.prefix_dir(appid, cfg.runtime.prefix, prefs.prefix_base, cfg.runtime.prefix_name)
    assert pinned == tmp_path / "prefixes" / "local" / "TKsGoodGame1"

    # Renaming the game keeps both the stored name and the path; the ID
    # follows the name because it still matches the old slug.
    out = dict(model.loadGame(appid))
    out["name"] = "Renamed"
    appid = model.saveGame(appid, out)
    assert appid == "local-renamed"
    cfg = C.load(appid)
    assert cfg.runtime.prefix_name == "TKsGoodGame1"
    assert (
        C.prefix_dir(appid, cfg.runtime.prefix, prefs.prefix_base, cfg.runtime.prefix_name)
        == pinned
    )


def test_ensure_and_clear_the_local_prefix(qgui_app, xdg_env, tmp_path):
    from tkarcade.gui.model import GameListModel

    prefs = C.load_preferences()
    prefs.prefix_base = str(tmp_path / "prefixes")
    C.save_preferences(prefs)
    base = tmp_path / "prefixes"
    for appid, name in (("local-a", "Doom"), ("local-b", "Doom")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.runtime.type = "wine"
        cfg.runtime.prefix_name = "Doom"  # both share the same prefix
        C.save(cfg)
    model = GameListModel()
    assert model.ensurePrefix("local-a") == ""
    assert (base / "local" / "Doom").is_dir()
    # The base itself is never the target, and a shared prefix is refused.
    assert model.clearCustomPrefix("local-a").startswith("Shared Prefix")
    assert (base / "local" / "Doom").is_dir()
    (C.game_file("local-b")).unlink()
    cleared = []
    model.prefixCleared.connect(lambda appid, message: cleared.append((appid, message)))
    assert model.clearCustomPrefix("local-a") == ""
    for _ in range(200):
        if cleared:
            break
        qgui_app.processEvents()
        time.sleep(0.01)
    assert cleared == [("local-a", f"Cleared {base / 'local' / 'Doom'}.")]
    assert not (base / "local" / "Doom").exists()
    assert base.is_dir()


def test_clear_prefix_refuses_a_non_prefix_directory(qgui_app, xdg_env, tmp_path):
    from tkarcade.gui.model import GameListModel

    prefs = C.load_preferences()
    prefs.prefix_base = str(tmp_path / "prefixes")
    C.save_preferences(prefs)
    prefix = tmp_path / "prefixes" / "local" / "Doom"
    prefix.mkdir(parents=True)
    (prefix / "save.dat").write_text("saves", encoding="utf-8")
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.runtime.type = "wine"
    cfg.runtime.prefix_name = "Doom"
    C.save(cfg)
    model = GameListModel()
    assert model.clearCustomPrefix("local-doom").startswith("Refusing to Delete")
    assert (prefix / "save.dat").is_file()


def test_clear_prefix_deletes_a_real_wine_prefix(qgui_app, xdg_env, tmp_path):
    from tkarcade.gui.model import GameListModel

    prefs = C.load_preferences()
    prefs.prefix_base = str(tmp_path / "prefixes")
    C.save_preferences(prefs)
    prefix = tmp_path / "prefixes" / "local" / "Doom"
    (prefix / "drive_c").mkdir(parents=True)
    (prefix / "system.reg").write_text("", encoding="utf-8")
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.runtime.type = "wine"
    cfg.runtime.prefix_name = "Doom"
    C.save(cfg)
    model = GameListModel()
    cleared = []
    model.prefixCleared.connect(lambda appid, message: cleared.append((appid, message)))
    assert model.clearCustomPrefix("local-doom") == ""
    for _ in range(200):
        if cleared:
            break
        qgui_app.processEvents()
        time.sleep(0.01)
    assert cleared == [("local-doom", f"Cleared {prefix}.")]
    assert not prefix.exists()


def test_cleanup_keeps_a_non_prefix_directory(qgui_app, xdg_env, tmp_path):
    from tkarcade.gui.model import GameListModel

    base = tmp_path / "pfx"
    prefix = base / "local" / "Doom"
    prefix.mkdir(parents=True)
    (prefix / "save.dat").write_text("saves", encoding="utf-8")
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.runtime.prefix = str(base)
    C.save(cfg)
    model = GameListModel()
    model.removeGames(["local-doom"])
    assert model.cleanLeftovers(["local-doom"], True) == 0
    assert (prefix / "save.dat").is_file()


def test_apply_wine_version_keeps_config_vdf_on_dump_failure(
    qgui_app, xdg_env, monkeypatch, tmp_path
):
    import vdf

    from tkarcade.gui.model import GameListModel

    root = tmp_path / "steam"
    (root / "config").mkdir(parents=True)
    config_vdf = root / "config" / "config.vdf"
    original = (
        '"InstallConfigStore"\n'
        "{\n"
        '  "Software"\n'
        "  {\n"
        '    "Valve"\n'
        "    {\n"
        '      "Steam"\n'
        "      {\n"
        '        "CompatToolMapping"\n'
        "        {\n"
        "        }\n"
        "      }\n"
        "    }\n"
        "  }\n"
        "}\n"
    )
    config_vdf.write_text(original, encoding="utf-8")
    monkeypatch.setenv("STEAM_ROOT", str(root))
    model = GameListModel()
    monkeypatch.setattr(model, "steamRunning", lambda: False)

    def boom(*_args, **_kwargs):
        raise RuntimeError("dump failed")

    monkeypatch.setattr(vdf, "dump", boom)
    assert model.applyWineVersion("steam-570", "proton_9").startswith("Could Not Update")
    assert config_vdf.read_text(encoding="utf-8") == original


def test_context_actions_follow_origin_and_runtime(qgui_app, xdg_env, tmp_path, monkeypatch):
    import os

    from tkarcade import steam as S
    from tkarcade.gui.model import GameListModel

    steam_install = tmp_path / "steam" / "common" / "Game"
    steam_install.mkdir(parents=True)
    compat = tmp_path / "steam" / "compatdata" / "77"
    shader = tmp_path / "steam" / "shadercache" / "77"
    shader.mkdir(parents=True)
    (shader / "cache.bin").write_bytes(b"\0" * 2048)
    monkeypatch.setattr(S, "install_dir", lambda appid: steam_install)
    monkeypatch.setattr(S, "prefix_dir", lambda appid: compat)
    monkeypatch.setattr(S, "shader_dir", lambda appid: shader)

    for appid, runtime in (("steam-77", "proton"), ("steam-78", "native")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = runtime
        cfg.runtime.type = runtime
        C.save(cfg)

    prefs = C.load_preferences()
    prefs.prefix_base = os.fspath(tmp_path / "prefixes")
    C.save_preferences(prefs)

    exe = tmp_path / "games" / "doom" / "doom"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.general.custom_executable = os.fspath(exe)
    local.runtime.type = "native"
    C.save(local)

    wine = C.GameConfig()
    wine.general.appid = "local-wine"
    wine.general.name = "Wine Game"
    wine.runtime.type = "wine"
    wine.runtime.prefix_name = "WineGame"
    C.save(wine)

    umu = C.GameConfig()
    umu.general.appid = "local-umu"
    umu.general.name = "Umu Game"
    umu.runtime.type = "umu"
    umu.runtime.prefix_name = "UmuGame"
    C.save(umu)
    (tmp_path / "prefixes" / "local" / "UmuGame").mkdir(parents=True)

    model = GameListModel()

    proton = model.contextActions("steam-77")
    assert proton["is_steam"] is True
    assert proton["steam_appid"] == "77"
    assert proton["install"] == os.fspath(steam_install)
    assert proton["prefix"] == ""  # compatdata not created yet
    assert proton["prefix_applicable"] is True
    assert proton["shader"] == os.fspath(shader)
    # The size is walked off the GUI thread; the context menu fills in.
    assert proton["shader_size"] == ""
    deadline = time.time() + 5
    while "steam-77" not in model._shader_sizes and time.time() < deadline:
        time.sleep(0.01)
    assert model.shaderSize("steam-77") == "2.0 KB"

    native_steam = model.contextActions("steam-78")
    assert native_steam["install"] == os.fspath(steam_install)
    assert native_steam["prefix"] == ""
    assert native_steam["prefix_applicable"] is False
    assert native_steam["shader"] == os.fspath(shader)

    compat.mkdir(parents=True)
    assert model.contextActions("steam-77")["prefix"] == os.fspath(compat)

    native = model.contextActions("local-doom")
    assert native["is_steam"] is False
    assert native["steam_appid"] == ""
    assert native["install"] == os.fspath(exe.parent)
    assert native["prefix"] == ""
    assert native["prefix_applicable"] is False
    assert native["shader"] == ""
    assert native["shader_size"] == ""

    override = tmp_path / "cwd"
    override.mkdir()
    local.general.launch_cwd = os.fspath(override)
    C.save(local)
    assert model.contextActions("local-doom")["install"] == os.fspath(override)

    wine_actions = model.contextActions("local-wine")
    assert wine_actions["prefix"] == ""  # WINEPREFIX not created yet
    assert wine_actions["prefix_applicable"] is True
    wine_prefix = tmp_path / "prefixes" / "local" / "WineGame"
    wine_prefix.mkdir(parents=True)
    assert model.contextActions("local-wine")["prefix"] == os.fspath(wine_prefix)

    umu_actions = model.contextActions("local-umu")
    assert umu_actions["prefix"] == os.fspath(tmp_path / "prefixes" / "local" / "UmuGame")
    assert umu_actions["prefix_applicable"] is True
    assert umu_actions["install"] == ""  # no executable configured


def test_settings_defaults_roundtrip(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    fields = model.loadDefaults()
    assert fields["gamemode_feral"] is False
    out = dict(fields)
    out["gamemode_feral"] = True
    out["menu_timeout"] = 11
    assert model.saveDefaults(out) is True
    assert C.load_defaults().gamemode.feral_gamemode is True
    assert C.load_defaults().general.menu_timeout == 11
    assert model.factoryGame("local-doom")["name"] == ""
    # Reset applies the template (menu_timeout 11 above), not factory values.
    assert model.templateGame("local-doom")["menu_timeout"] == 11
    assert model.templateGame("local-doom")["appid"] == "local-doom"
    # Downgrade gate: template and live file here are current, the last one
    # stamps a future version.
    assert model.needsNewerApp("local-doom", "") is False
    assert model.needsNewerApp("", "") is False
    C.game_file("local-new").parent.mkdir(parents=True, exist_ok=True)
    C.game_file("local-new").write_text(
        '[general]\nappid = "local-new"\nconfig_version = 999\n', encoding="utf-8"
    )
    assert model.needsNewerApp("local-new", "") is True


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


def test_export_import_tarball_roundtrip(qgui_app, xdg_env, tmp_path):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "steam-99"
    C.save(cfg)
    model = GameListModel()
    dest = tmp_path / "out.tar.gz"
    assert "Exported to" in model.exportTarball(str(dest))
    assert dest.is_file()
    assert model.exportTarball("") == ""
    assert model.exportTarball(str(tmp_path / "missing" / "x.tar.gz")).startswith("Export Failed")
    C.game_file("steam-99").unlink()
    assert model.importTarball(str(dest)) == "Imported 1 Game(s)"
    assert C.game_file("steam-99").is_file()
    assert model.importTarball("") == ""
    assert model.importTarball(str(tmp_path / "nope.tar.gz")).startswith("Import Failed")


def test_stl_import_flow(qgui_app, xdg_env, monkeypatch):
    import os
    from pathlib import Path

    import tkarcade.steam as steammod
    from tkarcade.gui.model import GameListModel

    monkeypatch.setattr(steammod, "list_games", lambda: [("steam-99", "Doom 3")])
    cfg = C.GameConfig()
    cfg.general.appid = "steam-99"
    cfg.general.name = "Doom 3"
    cfg.metadata.tags = ["Classic"]
    C.save(cfg)
    stl_id = Path(os.environ["XDG_CONFIG_HOME"]) / "steamtinkerlaunch" / "gamecfgs" / "id"
    stl_id.mkdir(parents=True)
    (stl_id / "99.conf").write_text('USE_GAMEMODE="1"\n')
    model = GameListModel()
    assert model.stlCandidates() == [["steam-99", "Doom 3"]]
    assert "Applied the SteamTinkerLaunch Settings" in model.importStl(["steam-99"])
    imported = C.load("steam-99")
    assert imported.general.appid == "steam-99"
    assert imported.general.name == "Doom 3"
    assert imported.metadata.tags == ["Classic"]
    assert "Skipped" in model.importStl(["steam-100"])
    assert model.importStl([]) == "Nothing Selected."


def test_import_predecessor_without_source(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    assert GameListModel().importPredecessor().startswith("Import Failed")


def test_library_candidates_and_import_report(qgui_app, xdg_env, monkeypatch):
    from tkarcade import library_import as libmod
    from tkarcade.gui.model import GameListModel

    game = libmod.LibraryGame(
        source="faugus",
        source_id="new",
        name="New Game",
        source_name="New Game [v1] (Completed)",
    )
    monkeypatch.setattr(
        libmod,
        "candidates",
        lambda source: ([libmod.Candidate(game, state="new", detail="/games/new.exe")], ""),
    )
    model = GameListModel()
    data = model.libraryCandidates("faugus")
    assert data == {
        "rows": [["new", "New Game [v1] (Completed)", "/games/new.exe", "new", ""]],
        "hint": "",
    }

    monkeypatch.setattr(
        libmod,
        "import_games",
        lambda source, keys, **kwargs: libmod.ImportResult(
            created=["local-new-game"],
            skipped=[("Bad", "no runner")],
            notes={"New Game": ["no executable recorded"]},
        ),
    )
    monkeypatch.setattr(model, "refresh", lambda: None)
    report = model.importLibrary("faugus", ["new"])
    assert "Imported 1 New Game(s) from Faugus." in report
    assert "Skipped 1 Game(s):" in report
    assert "New Game: no executable recorded" in report


def test_library_import_nothing_selected(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.importLibrary("faugus", []) == "Nothing Selected."


def test_library_workers_emit(qgui_app, xdg_env, monkeypatch):
    from PySide6.QtTest import QSignalSpy

    from tkarcade import library_import as libmod
    from tkarcade.gui.model import GameListModel

    game = libmod.LibraryGame(source="faugus", source_id="x", name="X")
    monkeypatch.setattr(libmod, "candidates", lambda source: ([libmod.Candidate(game)], ""))
    model = GameListModel()
    spy = QSignalSpy(model.libraryCandidatesReady)
    model.startLibraryCandidates("faugus")
    assert spy.wait(2000) or spy.count() > 0
    assert spy.at(0)[0] == "faugus"
    data = spy.at(0)[1]
    data = data.toVariant() if hasattr(data, "toVariant") else data
    assert data["rows"] == [["x", "X", "", "new", ""]]

    monkeypatch.setattr(
        libmod,
        "import_games",
        lambda source, keys, **kwargs: libmod.ImportResult(created=["local-x"]),
    )
    done = QSignalSpy(model.libraryImportFinished)
    model.startLibraryImport("faugus", ["x"])
    assert done.wait(2000) or done.count() > 0
    assert "Imported 1 New Game(s) from Faugus." in str(done.at(0)[0])
    assert list(done.at(0)[1]) == ["local-x"]


def test_global_profile_editor_slots(qgui_app, xdg_env):
    """The Profiles window reads, writes, renames and deletes presets."""
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.globalProfiles() == ["Default"]

    values = model.loadDefaults()
    values.update(
        {
            "name": "ignored",
            "runtime_type": "wine",
            "runtime_tool": "/usr/bin/wine",
            "graphics_dxvk": True,
            "audio_sink": "hdmi",
        }
    )
    assert model.saveProfileEditor("RPG", values) is True
    assert model.globalProfiles() == ["Default", "RPG"]

    loaded = model.loadProfileEditor("RPG")
    assert loaded["runtime_type"] == "wine"
    assert loaded["runtime_tool"] == "/usr/bin/wine"
    assert loaded["graphics_dxvk"] is True
    assert loaded["audio_sink"] == "hdmi"
    assert loaded["name"] == ""

    assert model.globalProfileExists("RPG") is True
    assert model.renameGlobalProfile("RPG", "Story") is True
    assert model.globalProfiles() == ["Default", "Story"]
    assert model.deleteGlobalProfile("Story") is True
    assert model.globalProfiles() == ["Default"]


def test_profile_diff_and_field_apply(qgui_app, xdg_env):
    """Only the chosen profile fields are written to a game."""
    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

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

    model = GameListModel()
    rows = {row["key"]: row for row in model.profileDiff("local-apply", "Wine")}
    assert rows["runtime.tool"]["changed"] is True
    assert rows["runtime.tool"]["profile"] == "/usr/bin/wine"
    assert rows["graphics.dxvk"]["changed"] is True

    report = model.applyProfileToGames(["local-apply"], "Wine", ["runtime.tool", "audio.sink"])
    assert "Applied" in report
    saved = C.load("local-apply")
    assert saved.runtime.type == "native"
    assert saved.runtime.tool == "/usr/bin/wine"
    assert saved.audio.sink == "hdmi"
    assert saved.graphics.dxvk is False
    assert saved.env.vars == {"KEEP": "1"}
    assert saved.general.profile == "Wine"


def test_profile_apply_skips_runtime_for_steam(qgui_app, xdg_env):
    """A Steam game never takes a local runtime from a profile."""
    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "steam-570"
    cfg.runtime.type = "proton"
    C.save(cfg)
    profile = C.GameConfig()
    profile.runtime.type = "wine"
    profile.runtime.tool = "/usr/bin/wine"
    profile.audio.sink = "hdmi"
    C.save_global_profile("Wine", profile)
    model = GameListModel()
    rows = model.profileDiff("steam-570", "Wine")
    assert rows and all(row["group"] != "runtime" for row in rows)
    assert model.appidsAllSteam(["steam-570"]) is True
    assert model.appidsAllSteam(["steam-570", "local-x"]) is False
    model.applyProfileToGames(["steam-570"], "Wine", ["runtime.type", "runtime.tool", "audio.sink"])
    saved = C.load("steam-570")
    assert saved.runtime.type == "proton"
    assert saved.runtime.tool == ""
    assert saved.audio.sink == "hdmi"


def test_profile_editor_flags_a_newer_profile(qgui_app, xdg_env):
    """A profile from a newer app opens with a downgrade warning."""
    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    profile = C.GameConfig()
    profile.runtime.type = "wine"
    C.save_global_profile("Future", profile)
    path = C.global_profile_file("Future")
    path.write_text(
        path.read_text().replace("config_version = 1", "config_version = 99"),
        encoding="utf-8",
    )
    fields = GameListModel().loadProfileEditor("Future")
    assert fields.get("newer") is True
    assert "Newer TKArcade" in fields.get("load_warning", "")


def test_apply_profile_is_all_or_nothing_before_saving(qgui_app, xdg_env, monkeypatch):
    """A failing field on one game leaves every game untouched."""
    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    for appid in ("local-a", "local-b"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.env.vars = {"BASE": "1"}
        C.save(cfg)
    profile = C.GameConfig()
    profile.env.vars = {"PROFILE": "2"}
    C.save_global_profile("Env", profile)
    model = GameListModel()
    original = C.apply_profile_fields
    calls = {"n": 0}

    def flaky(cfg, wanted, keys, name=""):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("boom")
        return original(cfg, wanted, keys, name)

    monkeypatch.setattr(C, "apply_profile_fields", flaky)
    report = model.applyProfileToGames(["local-a", "local-b"], "Env", ["env.vars"])
    assert "Could Not Apply" in report
    assert C.load("local-a").env.vars == {"BASE": "1"}
    assert C.load("local-b").env.vars == {"BASE": "1"}


def test_prefix_name_state_exact(qgui_app, xdg_env, tmp_path):
    from tkarcade.gui.model import GameListModel

    external = tmp_path / "lutris" / "prefix"
    state = GameListModel().prefixNameState("local-a", "", str(external), "", True)
    assert state["target"] == str(external)
    assert state["renamed"] is False
    assert state["steam"] is False


def _filtered(qgui_app, appids=("steam-213", "local-doom")):
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    for appid in appids:
        cfg = C.GameConfig()
        cfg.general.appid = appid
        if appid == "local-doom":
            cfg.general.name = "Doom"
        C.save(cfg)
    source = GameListModel()
    proxy = GameFilterModel()
    proxy.setSourceModel(source)
    return proxy


def test_proxy_is_fourteen_column_table(qgui_app, xdg_env):
    from PySide6.QtCore import Qt

    proxy = _filtered(qgui_app)
    assert proxy.columnCount() == 14
    assert proxy.columnCount(proxy.index(0, 0)) == 0
    assert [proxy.headerData(c, Qt.Orientation.Horizontal) for c in range(14)] == [
        "#",
        "Game",
        "Release Date",
        "Origin",
        "Platform",
        "Played",
        "Last Played",
        "Installed",
        "Runtime",
        "Wine",
        "Tags",
        "ProtonDB",
        "Game ID",
        "Install Dir",
    ]
    assert proxy.data(proxy.index(0, 0)) == "1"
    # Sorted by name: the local game ("Doom") comes before "steam-213".
    assert proxy.data(proxy.index(0, 1)) == "Doom"
    assert proxy.data(proxy.index(1, 12)) == "steam-213"
    assert proxy.data(proxy.index(1, 3)) == "Steam"
    assert proxy.data(proxy.index(9, 0)) is None
    # custom roles stay row-based: delegates keep working per column
    from tkarcade.gui.model import GameListModel

    assert proxy.data(proxy.index(1, 4), GameListModel.IdRole) == "steam-213"


def test_proxy_move_hide_reset_columns(qgui_app, xdg_env):
    proxy = _filtered(qgui_app)
    proxy.moveColumn(11, 1)
    assert proxy.columnCount() == 14
    assert (
        proxy.headerData(2, __import__("PySide6.QtCore", fromlist=["x"]).Qt.Orientation.Horizontal)
        == "Origin"
    )
    assert C.load_preferences().column_order.split(",")[:4] == ["0", "1", "5", "11"]
    proxy.showOrigin = False
    assert proxy.columnCount() == 14  # hidden columns keep mapped slots
    assert "5" in C.load_preferences().hidden_columns.split(",")
    proxy.resetColumns()
    assert proxy.columnCount() == 14
    assert C.load_preferences().hidden_columns == "2,4,8,9,10,13"
    proxy.moveColumn(0, -1)  # edge: no-op, stays valid
    assert proxy.columnCount() == 14


def test_proxy_columns_reset_pre_defaults_layout_once(qgui_app, xdg_env):
    prefs = C.load_preferences()
    prefs.column_order = "0,1,2,3,4,5,6,7,8,9,10,11,12"
    prefs.hidden_columns = "2,9"
    C.save_preferences(prefs)  # no column_layout_version: pre-defaults
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    proxy = GameFilterModel()
    proxy.setSourceModel(GameListModel())
    assert proxy._order == [0, 1, 11, 5, 7, 3, 6, 12, 8, 9, 13, 4, 2, 10]
    assert proxy._hidden == {2, 4, 8, 9, 10, 13}
    prefs = C.load_preferences()
    assert prefs.column_layout_version == C.COLUMN_LAYOUT_VERSION
    assert prefs.column_order == "0,1,11,5,7,3,6,12,8,9,13,4,2,10"
    assert prefs.hidden_columns == "2,4,8,9,10,13"
    # Once versioned, a custom layout survives the next load.
    prefs.column_order = "0,1,2,3,4,5,6,7,8,9,10,11,12,13"
    prefs.hidden_columns = ""
    C.save_preferences(prefs)
    again = GameFilterModel()
    again.setSourceModel(GameListModel())
    assert again._order == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]
    assert again._hidden == set()


def test_proxy_columns_append_new_column_once(qgui_app, xdg_env):
    """A layout one version back keeps order/widths; Tags lands before ProtonDB."""
    prefs = C.load_preferences()
    prefs.column_order = "1,0,5,6,3,12,2,10,11,7,8,9,4"
    prefs.hidden_columns = "9"
    prefs.column_widths = "1=210,6=130"
    prefs.column_layout_version = C.COLUMN_LAYOUT_VERSION - 1
    C.save_preferences(prefs)
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    proxy = GameFilterModel()
    proxy.setSourceModel(GameListModel())
    assert proxy._order == [1, 0, 5, 6, 3, 12, 2, 10, 11, 7, 8, 9, 13, 4]
    assert proxy._hidden == {9, 13}
    assert proxy.columnWidth(1) == 210 and proxy.columnWidth(6) == 130
    prefs = C.load_preferences()
    assert prefs.column_layout_version == C.COLUMN_LAYOUT_VERSION
    assert prefs.column_order == "1,0,5,6,3,12,2,10,11,7,8,9,13,4"
    assert prefs.hidden_columns == "9,13"


def test_refresh_counts_only_steam_detected(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    C.save(cfg)
    model = GameListModel()
    model.refresh()
    assert model.steamDetectedCount == 0  # local games must not inflate it


def test_game_issues_cache_invalidated_on_refresh(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-broken"
    cfg.general.name = "Broken"
    cfg.general.custom_executable = "/nonexistent/doom"
    cfg.runtime.type = "native"
    C.save(cfg)  # missing executable -> validation issue
    model = GameListModel()
    assert model.gameIssues("local-broken") != []
    fixed = C.load("local-broken")
    fixed.general.custom_executable = "/bin/true"
    C.save(fixed)
    model.refresh()
    assert model.gameIssues("local-broken") == []


def test_issue_roles_expose_level_and_tip(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    for appid, exe, post in (
        ("local-bad", "/nonexistent/game", ""),
        ("local-warn", "/bin/true", "/nonexistent/post"),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.custom_executable = exe
        cfg.pre_post.post_command = post
        cfg.runtime.type = "native"
        C.save(cfg)
    model = GameListModel()
    model.refresh()
    rows = {
        model.data(model.index(row, 0), GameListModel.IdRole): model.index(row, 0)
        for row in range(model.rowCount())
    }
    assert model.data(rows["local-bad"], GameListModel.IssueLevelRole) == "error"
    assert model.data(rows["local-warn"], GameListModel.IssueLevelRole) == "warning"
    tip = model.data(rows["local-bad"], GameListModel.IssuesTipRole)
    assert "Error: custom_executable not found" in tip
    assert "local-bad:" not in tip


def test_tray_recents_rows(qgui_app, xdg_env, monkeypatch):
    """Tray recents: [appid, label], gated by the quick-launch prefs."""
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    monkeypatch.setattr(
        model,
        "historySummary",
        lambda: [
            {"appid": "99", "name": "Doom 3", "total": "1h"},
            {"appid": "local-doom", "name": "Doom", "total": "30m"},
        ],
    )
    prefs = C.load_preferences()
    prefs.tray_quick_launch = False
    C.save_preferences(prefs)
    assert model.trayRecentGames() == []
    prefs.tray_quick_launch = True
    prefs.tray_quick_count = 1
    C.save_preferences(prefs)
    assert model.trayRecentGames() == [["99", "Doom 3 (1h)"]]


def test_tray_action_dispatch(qgui_app, xdg_env, monkeypatch):
    """trayAction: registered entries run, "play:<appid>" plays."""
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    played = []
    monkeypatch.setattr(model, "play", lambda appid: played.append(appid) or True)
    ran = []
    model._tray_actions = {"prefs": lambda: ran.append("prefs")}
    assert model.trayDefaultsAvailable() is False
    model.trayAction("prefs")
    model.trayAction("play:local-doom")
    model.trayAction("")  # unknown entries are ignored
    model.trayAction("nope")
    assert ran == ["prefs"]
    assert played == ["local-doom"]
    model._tray_actions["defaults"] = lambda: None
    assert model.trayDefaultsAvailable() is True


def test_audio_sinks_pair_name_and_label(qgui_app, xdg_env, monkeypatch):
    """audioSinks keeps the node name for config and the label for the UI."""
    from tkarcade.backends import audio as aubackend
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    monkeypatch.setattr(
        aubackend,
        "list_sinks",
        lambda: [("alsa_hdmi", "HDMI Estéreo"), ("alsa_usb", "")],
    )
    assert model.audioSinks() == [["alsa_hdmi", "HDMI Estéreo"], ["alsa_usb", "alsa_usb"]]
    monkeypatch.setattr(aubackend, "list_sinks", lambda: [])
    assert model.audioSinks() == []


def test_model_running_role_and_terminate(qgui_app, xdg_env):
    import json
    import signal
    import subprocess
    import sys

    from tkarcade import running
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-run"
    cfg.general.name = "Runtime"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True
    )
    try:
        path = running.record_path("local-run")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "appid": "local-run",
                    "pid": child.pid,
                    "start": running.process_start_time(child.pid),
                    "started": 0,
                }
            )
        )
        model = GameListModel()
        model._refresh_running()
        assert model.isRunning("local-run") is True
        assert model.runningIds == ["local-run"]
        row = next(
            i
            for i in range(model.rowCount())
            if model.data(model.index(i, 0), model.IdRole) == "local-run"
        )
        assert model.data(model.index(row, 0), model.RunningRole) is True
        assert model.rowData(row)["gameRunning"] is True
        reported = []
        model.terminateReported.connect(lambda *args: reported.append(args))
        assert model.terminate("local-run") is True
        assert child.wait(timeout=10) == -signal.SIGTERM
        assert reported == [(True, "Runtime", "")]
        model._refresh_running()
        assert model.isRunning("local-run") is False
        assert model.runningIds == []
        assert model.data(model.index(row, 0), model.RunningRole) is False
        # Stop the model's timers before the next test: its 10 s kill
        # timer would otherwise fire mid-QML-suite, in a process that no
        # longer owns the C++ object (pytestqt processes events there).
        model._stop_timers()
        model.deleteLater()
        qgui_app.processEvents()
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
        running.record_path("local-run").unlink(missing_ok=True)


def test_terminate_escalation_stops_when_the_record_goes(qgui_app, xdg_env, monkeypatch):
    """A game that exits inside the grace period cancels the pending SIGKILL."""
    from tkarcade import running
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-run"
    cfg.general.name = "Running"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    model = GameListModel()
    record = {"appid": "local-run", "pid": 4242, "start": 7, "started": 0}
    monkeypatch.setattr(model, "_load_running", lambda: {"local-run": record})
    monkeypatch.setattr(running, "terminate", lambda appid: record)
    model._refresh_running()
    assert model.terminate("local-run") is True
    assert model._kill_timer.isActive() is True
    # The game exits: the record disappears while the launcher's post-hook
    # may still be running, so the escalation must not fire.
    monkeypatch.setattr(model, "_load_running", lambda: {})
    model._refresh_running()
    assert model._kill_timer.isActive() is False
    assert model._kill_record is None
    model._stop_timers()
    model.deleteLater()
    qgui_app.processEvents()


def test_force_kill_requires_the_same_live_record(qgui_app, xdg_env, monkeypatch):
    """SIGKILL only goes out while the very launcher that was signalled lives."""
    from tkarcade import running
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    stale = {"appid": "local-run", "pid": 4242, "start": 7, "started": 0}
    fresh = {"appid": "local-run", "pid": 5252, "start": 9, "started": 0}
    killed = []
    monkeypatch.setattr(running, "kill", lambda record: killed.append(record) or True)
    monkeypatch.setattr(model, "_load_running", lambda: {})
    # The game exited and the launcher is in its post-hook: no record file.
    monkeypatch.setattr(running, "read", lambda appid: None)
    model._kill_record = stale
    model._force_kill()
    assert killed == []
    # A relaunch replaced the record: never kill the new launcher.
    monkeypatch.setattr(running, "read", lambda appid: fresh)
    model._kill_record = stale
    model._force_kill()
    assert killed == []
    # Same launcher still alive: escalate.
    monkeypatch.setattr(running, "read", lambda appid: stale)
    model._kill_record = stale
    model._force_kill()
    assert killed == [stale]
    model._stop_timers()
    model.deleteLater()
    qgui_app.processEvents()


def test_refresh_emits_running_changed(qgui_app, xdg_env, monkeypatch):
    """refresh() notifies runningIds bindings when the running set changes."""
    from PySide6.QtTest import QSignalSpy

    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-run"
    cfg.general.name = "Running"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    model = GameListModel()
    spy = QSignalSpy(model.runningChanged)
    record = {"appid": "local-run", "pid": 4242, "start": 7, "started": 0}
    monkeypatch.setattr(model, "_load_running", lambda: {"local-run": record})
    model.refresh()
    assert spy.count() == 1
    model.refresh()
    assert spy.count() == 1
    monkeypatch.setattr(model, "_load_running", lambda: {})
    model.refresh()
    assert spy.count() == 2
    model._stop_timers()
    model.deleteLater()
    qgui_app.processEvents()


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
    picked.write_bytes(b"P")
    manual = artwork.store_manual("local-doom", "icon", str(picked))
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
    assert artwork.store_manual("local-doom", "icon", str(picked)) is not None
    cover = artwork.grid_path("local-doom", "cover")
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(_png_payload())
    artwork._write_manifest("local-doom", "cover", "sgdb")
    model = _model(qgui_app)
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


def _png_payload(width=4, height=4):
    """A real PNG the Qt decoder accepts, for the artwork pipeline."""
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage

    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(0xFF3366AA)
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(out, "PNG")
    return bytes(out.data())


def _artwork_events(model):
    """Collect `artworkStored` outcomes; connect before starting the work."""
    seen = []
    model.artworkStored.connect(lambda appid, kind, error: seen.append((appid, kind, error)))
    return seen


def _wait_events(app, seen, expected=1):
    for _ in range(200):
        if len(seen) >= expected:
            break
        app.processEvents()
        time.sleep(0.02)
    return seen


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


def _ico_payload(sizes=(16, 64)):
    """A multi-size ICO whose frames are PNGs, like Windows icons."""
    import struct

    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage

    frames = []
    for size in sizes:
        image = QImage(size, size, QImage.Format.Format_ARGB32)
        image.fill(0xFFAA3366)
        out = QBuffer()
        out.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(out, "PNG")
        frames.append((size, bytes(out.data())))
    head = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries = b""
    blobs = b""
    for size, data in frames:
        side = 0 if size == 256 else size
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    return head + entries + blobs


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


def test_storage_format_chain_uses_the_available_writers(qgui_app, xdg_env, monkeypatch):
    """Auto falls AVIF -> WebP -> JPEG -> PNG, and JPEG never takes an icon."""
    from tkarcade import config as C
    from tkarcade.gui import artwork_io as io

    prefs = C.load_preferences()
    prefs.artwork_format = "auto"
    prefs.artwork_quality = 80
    C.save_preferences(prefs)
    monkeypatch.setattr(io, "_WRITERS", {"png", "jpeg"})
    assert io.target("cover") == ("jpeg", 90, ".jpg")
    assert io.target("icon") == ("png", 0, ".png")
    assert io.describe("auto", 80) == "JPEG, Quality 90"
    monkeypatch.setattr(io, "_WRITERS", {"png", "jpeg", "webp"})
    assert io.target("cover") == ("webp", 90, ".webp")
    prefs.artwork_format = "avif"
    prefs.artwork_quality = 70
    C.save_preferences(prefs)
    assert io.target("cover") == ("webp", 90, ".webp")
    prefs.artwork_format = "png"
    C.save_preferences(prefs)
    assert io.target("cover") == ("png", 0, ".png")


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
    manual = artwork.store_manual("local-doom", "cover", str(source))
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
    assert model.fetchArtwork("local-doom", "sgdb", "", "", "", "7") == ""
    for _ in range(50):
        if calls:
            break
        qgui_app.processEvents()
        time.sleep(0.05)
    assert calls == ["7"], calls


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


def test_settings_winetricks_verbs_pending(qgui_app, xdg_env, tmp_path, monkeypatch):
    from tkarcade import steam as S
    from tkarcade.gui.model import GameListModel

    model = GameListModel()

    # Local game: the WINEPREFIX holds the log directly.
    base = tmp_path / "base"
    prefix = C.prefix_dir("local-doom", str(base), "", "", "Doom")
    (prefix / "drive_c").mkdir(parents=True)
    (prefix / "winetricks.log").write_text("corefonts\n", encoding="utf-8")
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.runtime.type = "wine"
    cfg.runtime.prefix = str(base)
    C.save(cfg)
    state = model.installedVerbs("local-doom", "corefonts vcrun2022")
    assert state["installed"] == ["corefonts"]
    assert state["pending"] == ["vcrun2022"]
    assert model.installedVerbs("local-doom", "") == {"installed": ["corefonts"], "pending": []}

    # Steam game: Steam's compatdata container, log inside its pfx.
    container = tmp_path / "compatdata" / "620"
    (container / "pfx").mkdir(parents=True)
    (container / "pfx" / "winetricks.log").write_text("dotnet48\n", encoding="utf-8")
    cfg = C.GameConfig()
    cfg.general.appid = "620"
    C.save(cfg)
    monkeypatch.setattr(S, "prefix_dir", lambda appid: container)
    assert model.installedVerbs("620", "")["installed"] == ["dotnet48"]
    # A custom prefix wins over Steam's own compatdata dir.
    cfg.runtime.prefix = str(container)
    C.save(cfg)
    monkeypatch.setattr(S, "prefix_dir", lambda appid: tmp_path / "gone")
    assert model.installedVerbs("620", "")["installed"] == ["dotnet48"]


def test_settings_winetricks_gui_refusals(qgui_app, xdg_env, tmp_path, monkeypatch):
    from tkarcade import steam as S
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    cfg = C.GameConfig()
    cfg.general.appid = "620"
    cfg.runtime.prefix = str(tmp_path / "pfx")
    C.save(cfg)
    # A custom prefix takes winetricks, which needs the game's Proton.
    from tkarcade import proton as P

    monkeypatch.setattr(P, "compat_tool_name", lambda appid: None)
    assert "Proton" in model.openWinetricksGui("620")
    cfg.runtime.prefix = ""
    C.save(cfg)
    # protontricks refuses games that never ran: it needs their compatdata.
    monkeypatch.setattr(S, "prefix_dir", lambda appid: None)
    assert "Launched Once" in model.openWinetricksGui("620")
    # With a compatdata prefix present the missing binary is the refusal.
    monkeypatch.setattr(S, "prefix_dir", lambda appid: tmp_path / "compatdata" / "620")
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    assert "Protontricks Was Not Found" in model.openWinetricksGui("620")
    # A native local game has nothing to install into.
    local = C.GameConfig()
    local.general.appid = "local-native"
    local.runtime.type = "native"
    C.save(local)
    assert "Wine or Proton" in model.openWinetricksGui("local-native")


def test_settings_winetricks_gui_custom_prefix(qgui_app, xdg_env, fake_bin, tmp_path, monkeypatch):
    """A Steam game with a custom prefix runs winetricks against its pfx."""
    import time

    from tkarcade import proton as P
    from tkarcade.gui.model import GameListModel

    calls = tmp_path / "calls.log"
    fake_bin("winetricks", f'#!/bin/sh\necho "$WINEPREFIX|$WINE|$@" >> "{calls}"\n')
    proton = tmp_path / "GE-Proton9-1"
    (proton / "files" / "bin").mkdir(parents=True)
    (proton / "proton").write_text("#!/bin/sh\n")
    wine = proton / "files" / "bin" / "wine"
    wine.write_text("#!/bin/sh\n")
    wine.chmod(0o755)
    container = tmp_path / "custom-compatdata"
    (container / "pfx" / "drive_c").mkdir(parents=True)
    cfg = C.GameConfig()
    cfg.general.appid = "steam-620"
    cfg.runtime.prefix = str(container)
    cfg.runtime.tool = str(proton)  # an explicit tool wins over the mapping
    C.save(cfg)
    monkeypatch.setattr(P, "compat_tool_name", lambda appid: None)
    model = GameListModel()
    assert model.openWinetricksGui("steam-620") == ""
    deadline = time.time() + 5
    while not calls.exists() and time.time() < deadline:
        time.sleep(0.02)
    assert calls.read_text().strip() == f"{container / 'pfx'}|{wine}|--gui"


def test_steam_runtime_state(qgui_app, xdg_env):
    """The dialog hint reads umu's own layout; a missing one is not an error."""
    from pathlib import Path

    model = _model(qgui_app)
    assert model.steamRuntimeState("") == {"installed": False, "label": "", "path": ""}
    assert model.steamRuntimeState("bogus")["label"] == ""
    state = model.steamRuntimeState("sniper")
    assert state["label"] == "Steam Linux Runtime 3.0 (sniper)"
    assert state["path"].endswith("umu/steamrt3")
    assert state["installed"] is False
    Path(state["path"]).mkdir(parents=True)
    assert model.steamRuntimeState("sniper")["installed"] is True


def test_settings_winetricks_gui_launch(qgui_app, xdg_env, fake_bin, tmp_path):
    import time

    from tkarcade.gui.model import GameListModel

    calls = tmp_path / "calls.log"
    fake_bin("winetricks", f'#!/bin/sh\necho "$WINEPREFIX|$WINE|$@" >> "{calls}"\n')
    wine = fake_bin("wine")
    base = tmp_path / "base"
    prefix = C.prefix_dir("local-doom", str(base), "", "", "Doom")
    (prefix / "drive_c").mkdir(parents=True)
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.runtime.type = "wine"
    cfg.runtime.prefix = str(base)
    cfg.runtime.tool = str(wine)
    C.save(cfg)
    model = GameListModel()
    assert model.openWinetricksGui("local-doom") == ""
    deadline = time.time() + 5
    while not calls.exists() and time.time() < deadline:
        time.sleep(0.02)
    assert calls.read_text().strip() == f"{prefix}|{wine}|--gui"


def test_settings_winetricks_gui_reports_failure(qgui_app, xdg_env, fake_bin, tmp_path):
    """A tool that dies leaves its output in a log and the exit is news."""
    import time

    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    fake_bin("winetricks", "#!/bin/sh\necho 'no such verb' >&2\nexit 3\n")
    wine = fake_bin("wine")
    base = tmp_path / "base"
    prefix = C.prefix_dir("local-doom", str(base), "", "", "Doom")
    (prefix / "drive_c").mkdir(parents=True)
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.runtime.type = "wine"
    cfg.runtime.prefix = str(base)
    cfg.runtime.tool = str(wine)
    C.save(cfg)
    model = GameListModel()
    seen: list[tuple[str, str]] = []
    model.verbToolClosed.connect(lambda status, detail: seen.append((status, detail)))
    assert model.openWinetricksGui("local-doom") == ""
    deadline = time.time() + 5
    while not seen and time.time() < deadline:
        qgui_app.processEvents()
        time.sleep(0.02)
    log_path = xdg.games_log_dir() / "local-doom-winetricks.log"
    assert seen == [("failed", str(log_path))]
    assert "no such verb" in log_path.read_text(encoding="utf-8")


def _fake_threads(monkeypatch):
    from tkarcade.gui import model as M

    class FakeThread:
        def __init__(self, target=None, args=(), **kwargs):
            self._target = target
            self._args = args

        def start(self):
            self._target(*self._args)

    monkeypatch.setattr(M.threading, "Thread", FakeThread)


def test_fetch_runtime_releases_emits_rows(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import model as M

    _fake_threads(monkeypatch)
    monkeypatch.setattr(
        archivesmod,
        "releases",
        lambda kind, opener=None, repo="": [
            {
                "tag": "v2.7.1",
                "name": "dxvk-2.7.1.tar.gz",
                "url": "https://x/a.tar.gz",
                "size": 5,
                "digest": "sha256:aa",
                "prerelease": False,
            }
        ],
    )
    model = M.GameListModel()
    rows: list = []
    errors: list[str] = []
    model.runtimeReleases.connect(
        lambda kind, items, message: (rows.append((kind, items)), errors.append(message))
    )
    model.fetchRuntimeReleases("dxvk")
    assert rows[0][0] == "dxvk" and rows[0][1][0]["tag"] == "v2.7.1"
    assert errors == [""]
    model.fetchRuntimeReleases("wine")
    assert rows[-1] == ("wine", []) and errors[-1] == "Unknown Runtime Layer."


def test_fetch_runtime_releases_reports_api_errors(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import model as M

    _fake_threads(monkeypatch)

    def fail(kind, opener=None, repo=""):
        raise archivesmod.ArchiveError("HTTP 403")

    monkeypatch.setattr(archivesmod, "releases", fail)
    model = M.GameListModel()
    rows: list = []
    errors: list[str] = []
    model.runtimeReleases.connect(
        lambda kind, items, message: (rows.append(items), errors.append(message))
    )
    model.fetchRuntimeReleases("vkd3d")
    assert rows == [[]] and errors == ["HTTP 403"]


def test_install_runtime_release_passes_the_asset(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import model as M

    _fake_threads(monkeypatch)
    seen: list[tuple] = []

    def install(kind, asset, progress=None, repo=""):
        seen.append((kind, dict(asset), repo))
        return ""

    monkeypatch.setattr(archivesmod, "download_release", install)
    model = M.GameListModel()
    finished: list[tuple[str, str]] = []
    changed: list[bool] = []
    model.archiveFinished.connect(lambda kind, text: finished.append((kind, text)))
    model.archivesChanged.connect(lambda: changed.append(True))
    asset = {
        "name": "dxvk-2.6.0.tar.gz",
        "url": "https://x/d.tar.gz",
        "size": 5,
        "digest": "",
        "tag": "v2.6.0",
    }
    model.installRuntimeRelease("dxvk", asset)
    assert seen[0][0] == "dxvk" and seen[0][1]["tag"] == "v2.6.0"
    assert finished == [("dxvk", "")] and changed == [True]
    model.installRuntimeRelease("dxvk", {"url": ""})
    assert finished[-1] == ("dxvk", "Choose a Release First.")


def test_install_runtime_from_url_rejects_an_empty_url(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui import model as M

    _fake_threads(monkeypatch)
    seen: list[tuple] = []
    monkeypatch.setattr(
        archivesmod,
        "install_from_url",
        lambda kind, url, progress=None: (seen.append((kind, url)), "")[1],
    )
    model = M.GameListModel()
    finished: list[tuple[str, str]] = []
    model.archiveFinished.connect(lambda kind, text: finished.append((kind, text)))
    model.installRuntimeFromUrl("vkd3d", "  ")
    assert finished == [("vkd3d", "Enter an Archive URL First.")]
    assert seen == []
    model.installRuntimeFromUrl("vkd3d", "https://x/sarek.tar.gz")
    assert seen == [("vkd3d", "https://x/sarek.tar.gz")]


def test_install_runtime_from_file(qgui_app, xdg_env, monkeypatch, tmp_path):
    """A local archive installs through the same safe extractor as a URL."""
    from tkarcade.gui import model as M

    _fake_threads(monkeypatch)
    archive = tmp_path / "dxvk-local.tar.gz"
    archive.write_bytes(b"archive")
    seen: list[tuple[str, str]] = []

    def extract(path, kind=""):
        seen.append((str(path), kind))
        return tmp_path / "dxvk-local"

    monkeypatch.setattr(archivesmod, "extract_archive", extract)
    model = M.GameListModel()
    finished: list[tuple[str, str]] = []
    changed: list[bool] = []
    model.archiveFinished.connect(lambda kind, text: finished.append((kind, text)))
    model.archivesChanged.connect(lambda: changed.append(True))
    model.installRuntimeFromFile("dxvk", str(archive))
    assert seen == [(str(archive), "dxvk")]
    assert finished == [("dxvk", "")] and changed == [True]

    model.installRuntimeFromFile("dxvk", "")
    assert finished[-1] == ("dxvk", "Choose an Archive File First.")
    model.installRuntimeFromFile("dxvk", str(tmp_path / "missing.tar.gz"))
    assert finished[-1][1].startswith("Archive not found:")
    text = tmp_path / "notes.txt"
    text.write_text("x")
    model.installRuntimeFromFile("dxvk", str(text))
    assert finished[-1] == ("dxvk", "Use a .tar.gz, .tar.zst or .zip archive.")
    assert len(seen) == 1


def test_runtime_versions_lists_managed_versions_with_sources(qgui_app, xdg_env):
    from tkarcade import xdg
    from tkarcade.gui import model as M

    managed = xdg.runtimes_dir() / "dxvk" / "dxvk-sarek-2.4.1"
    (managed / "x64").mkdir(parents=True)
    (managed / "x64" / "d3d11.dll").write_bytes(b"dll")
    archivesmod._record_source("dxvk", managed, "url", "", "", "https://x/sarek.tar.gz")
    model = M.GameListModel()
    rows = model.runtimeVersions("dxvk")
    assert rows[0]["name"] == "dxvk-sarek-2.4.1"
    assert rows[0]["origin"] == "url"
    assert model.runtimeVersions("wine") == []


def test_remove_runtime_version_reports_and_refreshes(qgui_app, xdg_env, monkeypatch):
    from tkarcade import xdg
    from tkarcade.gui import model as M

    managed = xdg.runtimes_dir() / "vkd3d" / "vkd3d-proton-3.1"
    (managed / "x64").mkdir(parents=True)
    (managed / "x64" / "d3d12.dll").write_bytes(b"dll")
    model = M.GameListModel()
    changed: list[bool] = []
    model.archivesChanged.connect(lambda: changed.append(True))
    assert model.removeRuntimeVersion("vkd3d", "vkd3d-proton-3.1") == ""
    assert changed == [True]
    assert not managed.exists()
    assert "not a managed version" in model.removeRuntimeVersion("vkd3d", "gone")


def test_wine_manager_slots(qgui_app, xdg_env, fake_bin):
    from tkarcade import config as C
    from tkarcade.gui import model as M

    wine_a = fake_bin("wine-a")
    wine_b = fake_bin("wine-b")
    model = M.GameListModel()
    assert [(r["name"], r["default"]) for r in model.wineVersionRows()] == [("", True)]

    assert model.addWineVersion(str(wine_a)) == ""
    assert "Already" in model.addWineVersion(str(wine_a))
    assert model.addWineVersion("/does/not/exist") != ""
    assert [r["name"] for r in model.wineVersionRows()] == ["", "wine-a"]

    assert model.setWineDefault("wine-a") == ""
    assert [r["default"] for r in model.wineVersionRows()] == [False, True]
    assert model.setWineDefault("gone") != ""

    cfg = C.load("local-wine")
    cfg.general.appid = "local-wine"
    cfg.general.name = "Local Wine"
    cfg.runtime.type = "wine"
    cfg.runtime.tool = "wine-a"
    C.save(cfg)
    assert model.renameWineVersion("wine-a", "dev") == ""
    assert C.load("local-wine").runtime.tool == "dev"
    assert C.load_preferences().wine_default == "dev"

    assert model.addWineVersion(str(wine_b)) == ""
    assert C.load_preferences().wine_default == "dev"
    assert model.removeWineVersion("dev") == ""
    assert C.load_preferences().wine_default == ""
    assert [r["name"] for r in model.wineVersionRows()] == ["", "wine-b"]


def test_proton_manager_slots(qgui_app, xdg_env, fake_bin, monkeypatch):
    from tkarcade import config as C
    from tkarcade import runtimes as R
    from tkarcade.gui import model as M

    system = xdg_env["home"] / "system-steam"
    for name in ("proton-cachyos-slr", "GE-Proton9-1"):
        (system / "compatibilitytools.d" / name).mkdir(parents=True)
        (system / "compatibilitytools.d" / name / "proton").write_text("x\n")
    monkeypatch.setattr(R, "SYSTEM_STEAM_ROOT", system)
    model = M.GameListModel()
    rows = model.protonVersionRows()
    # The system tree comes first; inside it the scanner sorts by name.
    assert [r["name"] for r in rows] == ["GE-Proton9-1", "proton-cachyos-slr"]
    assert [r["default"] for r in rows] == [True, False]

    assert model.setProtonDefault("proton-cachyos-slr") == ""
    assert C.load_preferences().proton_default == "proton-cachyos-slr"
    assert [r["default"] for r in model.protonVersionRows()] == [False, True]
    assert model.setProtonDefault("gone") != ""
    assert model.setProtonDefault("") == ""
    assert [r["default"] for r in model.protonVersionRows()] == [True, False]

    launched: list[list[str]] = []
    monkeypatch.setattr(M.subprocess, "Popen", lambda cmd, **kw: launched.append(cmd))
    fake_bin("protonplus")
    fake_bin("protonup-qt")
    assert model.openProtonManager() == ""
    assert launched and launched[0][0].endswith("protonplus")
    monkeypatch.setattr(M.shutil, "which", lambda name: None)
    assert "Not Found" in model.openProtonManager()


def test_graphics_manager_slots(qgui_app, xdg_env, tmp_path):
    from tkarcade import config as C
    from tkarcade import xdg
    from tkarcade.gui import model as M

    managed = xdg.runtimes_dir() / "dxvk" / "dxvk-2.7.1"
    (managed / "x64").mkdir(parents=True)
    (managed / "x64" / "d3d11.dll").write_bytes(b"dll")
    root = tmp_path / "dxvk-old"
    external = root / "dxvk-2.6.2"
    (external / "x64").mkdir(parents=True)
    (external / "x64" / "d3d11.dll").write_bytes(b"dll")
    model = M.GameListModel()
    assert model.addGraphicsFolder("dxvk", str(root)) == ""
    assert model.addGraphicsFolder("dxvk", str(root)) != ""
    rows = model.runtimeVersions("dxvk")
    assert [r["name"] for r in rows] == ["dxvk-2.7.1", "dxvk-2.6.2"]
    assert [r["external"] for r in rows] == [False, True]

    assert model.setGraphicsDefault("dxvk", "dxvk-2.6.2") == ""
    assert C.load_preferences().dxvk_default == "dxvk-2.6.2"
    assert [r["default"] for r in model.runtimeVersions("dxvk")] == [False, True]
    assert model.setGraphicsDefault("dxvk", "gone") != ""
    assert model.setGraphicsDefault("dxvk", "") == ""

    assert model.graphicsSource("dxvk") == "official"
    assert model.setGraphicsSource("dxvk", "sarek") == ""
    assert model.graphicsSource("dxvk") == "sarek"
    assert model.setGraphicsSource("dxvk", "custom", "not a repo") != ""
    assert model.setGraphicsSource("dxvk", "custom", "Someone/DXVK") == ""
    assert model.graphicsSource("dxvk") == "custom:Someone/DXVK"
    assert model.setGraphicsSource("nope", "official") != ""

    assert model.graphicsFolders("dxvk") == [str(root)]
    assert model.removeGraphicsFolder("dxvk", str(root)) == ""
    assert model.graphicsFolders("dxvk") == []
    assert [r["name"] for r in model.runtimeVersions("dxvk")] == ["dxvk-2.7.1"]


def test_graphics_rows_flag_system_builds(qgui_app, xdg_env, monkeypatch):
    from tkarcade import runtimes as R
    from tkarcade.gui import model as M

    system = xdg_env["home"] / "usr-dxvk"
    (system / "x64").mkdir(parents=True)
    (system / "x64" / "d3d11.dll").write_bytes(b"dll")
    monkeypatch.setattr(R, "SYSTEM_GRAPHICS_DIRS", {"dxvk": (system,)})
    rows = M.GameListModel().runtimeVersions("dxvk")
    assert [(r["name"], r["origin"], r["system"], r["external"]) for r in rows] == [
        ("usr-dxvk", "system", True, True)
    ]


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


def test_issue_cache_survives_a_background_refresh(qgui_app, xdg_env, monkeypatch):
    """backgroundDone refreshes the rows, not the evidence behind the badges."""
    from tkarcade import launcher
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    calls: list[str] = []
    real = launcher.validate_issues

    def counted(appid):
        calls.append(appid)
        return real(appid)

    monkeypatch.setattr(launcher, "validate_issues", counted)
    model = GameListModel()
    assert model.gameIssues("local-doom") == []
    assert calls == ["local-doom"]
    model.refresh()  # the slot backgroundDone is connected to
    assert model.gameIssues("local-doom") == []
    assert calls == ["local-doom"]
    model.reload()  # explicit Reload forgets everything
    assert model.gameIssues("local-doom") == []
    assert calls == ["local-doom", "local-doom"]


def test_issue_cache_follows_a_preferences_change(qgui_app, xdg_env, monkeypatch):
    """Validation depends on prefs too: a change must revalidate."""
    from tkarcade import launcher
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    calls: list[str] = []
    real = launcher.validate_issues
    monkeypatch.setattr(
        launcher,
        "validate_issues",
        lambda appid: calls.append(appid) or real(appid),
    )
    model = GameListModel()
    model.gameIssues("local-doom")
    assert calls == ["local-doom"]
    prefs = C.load_preferences()
    prefs.show_dependency_status = not prefs.show_dependency_status
    C.save_preferences(prefs)
    model.gameIssues("local-doom")
    assert calls == ["local-doom", "local-doom"]


def test_category_slots_reuse_the_refresh_pass(qgui_app, xdg_env, monkeypatch):
    """The sidebar reads the summary, not one config per slot."""
    from tkarcade import config as cfgmod
    from tkarcade.gui.model import GameListModel

    for index in range(4):
        cfg = C.GameConfig()
        cfg.general.appid = f"local-g{index}"
        cfg.general.name = f"Game {index}"
        cfg.general.custom_executable = "/bin/true"
        cfg.general.categories = ["Action"] if index % 2 else ["Retro"]
        C.save(cfg)
    loads: list[str] = []
    appids_calls: list[int] = []
    real_load = cfgmod.load
    real_list = cfgmod.list_appids

    def counted_load(appid, *args, **kwargs):
        loads.append(str(appid))
        return real_load(appid, *args, **kwargs)

    def counted_list():
        appids_calls.append(1)
        return real_list()

    monkeypatch.setattr(cfgmod, "load", counted_load)
    monkeypatch.setattr(cfgmod, "list_appids", counted_list)
    model = GameListModel()
    assert model.categoryCounts() == {"Action": 2, "Retro": 2}
    loads.clear()
    appids_calls.clear()
    assert model.allCategories() == ["Action", "Retro"]
    assert model.categoryCounts() == {"Action": 2, "Retro": 2}
    assert model.categoryIcons() == {"Action": "folder", "Retro": "folder"}
    assert loads == []
    assert appids_calls == []


def test_indexof_maps_through_the_source_rows(qgui_app, xdg_env):
    """Selection lookups follow the proxy order without a table scan."""
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    for name in ("Alpha", "Beta", "Gamma"):
        cfg = C.GameConfig()
        cfg.general.appid = f"local-{name.lower()}"
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        C.save(cfg)
    model = GameListModel()
    model.refresh()
    proxy = GameFilterModel()
    proxy.setSourceModel(model)
    assert proxy.indexOf("local-beta") == 1
    assert proxy.indexOf("local-nope") == -1
    proxy.textQuery = "bet"
    assert proxy.indexOf("local-beta") == 0  # the only visible row
    proxy.textQuery = "zzz"
    assert proxy.indexOf("local-beta") == -1
    proxy.textQuery = ""
    proxy.sortBy("gameName", True)
    assert proxy.indexOf("local-alpha") == 2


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
        "download",
        lambda provider, appid, target="", release="": (
            calls.append(release) or {"description": "Syn"}
        ),
    )
    message = M.GameListModel().applyMetadataBatch(
        [{"id": "local-vn", "provider": "vndb", "target": "v2002", "searched": False}]
    )
    assert calls == ["r1234"]
    assert "Filled 1" in message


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


def test_background_done_refreshes_on_the_gui_thread(qgui_app, xdg_env):
    """A worker's backgroundDone lands in the model's own thread."""
    import threading

    from tkarcade.gui.model import GameListModel

    class Probe(GameListModel):
        def __init__(self):
            self.threads = []
            super().__init__()

        def refresh(self):
            self.threads.append(threading.get_ident())
            super().refresh()

    model = Probe()
    model.threads.clear()
    worker = threading.Thread(target=model.backgroundDone.emit)
    worker.start()
    worker.join()
    for _ in range(100):
        if model.threads:
            break
        qgui_app.processEvents()
        time.sleep(0.01)
    assert model.threads == [threading.get_ident()]
