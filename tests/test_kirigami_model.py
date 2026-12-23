"""Kirigami game list model (QtCore only, no widgets)."""

import json
import os
import time
from pathlib import Path

from kirigami_model_helpers import (
    _artwork_events,
    _fake_threads,
    _filtered,
    _model,
    _png_payload,
    _rows,
    _wait_events,
)

from tkarcade import config as C
from tkarcade import running
from tkarcade import runtime_archives as archivesmod


def test_model_del_stops_the_polling_timers(qgui_app, xdg_env):
    """Python teardown stops the child QTimers before freeing the wrapper."""
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model._running_timer.isActive()
    model.__del__()
    assert model._closing is True
    assert model._running_timer.isActive() is False
    assert model._kill_timer.isActive() is False


def test_warming_timer_is_model_owned_and_stopped_before_delete(qgui_app, xdg_env):
    """Validation warming uses a child QTimer that dies with the model."""
    from PySide6.QtCore import QCoreApplication, QEvent

    from tkarcade.gui.model import GameListModel

    for index in range(8):
        cfg = C.GameConfig()
        cfg.general.appid = f"local-warm-{index}"
        cfg.general.name = f"Warm {index}"
        cfg.general.custom_executable = "/bin/true"
        C.save(cfg)

    model = GameListModel()
    assert model._warm_timer.parent() == model
    assert model._warm_timer.isSingleShot() is True
    assert model._warm_timer.isActive() is True  # 8 games: another chunk queued
    assert model._issues_busy is True
    model._stop_timers()
    assert model._warm_timer.isActive() is False
    model.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qgui_app.processEvents()

    # A pending chunk must not fire into a model deleted from the C++ side.
    model2 = GameListModel()
    assert model2._warm_timer.isActive() is True
    model2.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qgui_app.processEvents()


def test_palette_search_returns_actions_and_matching_games(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    for appid, name in (("local-doom", "Doom"), ("local-other", "Other")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        C.save(cfg)
    model = GameListModel()
    rows = model.paletteSearch("doom")
    kinds = [row["kind"] for row in rows]
    assert kinds.count("action") >= 8
    games = [row for row in rows if row["kind"] == "game"]
    assert [row["id"] for row in games] == ["local-doom"]
    assert {row["id"] for row in model.paletteSearch("") if row["kind"] == "action"} >= {
        "preferences",
        "copyDiagnostics",
        "infoPanel",
    }


def test_import_truncated_archive_reports_a_failure(qgui_app, xdg_env, tmp_path):
    import io
    import tarfile

    from tkarcade.gui import import_service
    from tkarcade.gui.model import GameListModel

    archive = tmp_path / "broken.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name in ("games/local-a.toml", "games/local-b.toml"):
            data = b"x" * 1000
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    raw = archive.read_bytes()
    archive.write_bytes(raw[: len(raw) // 2])
    model = GameListModel()
    messages = []
    model.importFinished.connect(messages.append)
    import_service.import_worker(model, str(archive))
    assert messages and messages[0].startswith("Import Failed: invalid archive")
    model.deleteLater()


def test_export_worker_reports_unexpected_failure(qgui_app, xdg_env, tmp_path, monkeypatch):
    from tkarcade.gui import import_service
    from tkarcade.gui.model import GameListModel

    def boom(*args, **kwargs):
        raise RuntimeError("disk error")

    monkeypatch.setattr(import_service.cfgmod, "export_configs", boom)
    model = GameListModel()
    messages = []
    model.exportFinished.connect(messages.append)
    import_service.export_worker(model, str(tmp_path / "out.tar.gz"), False, None)
    assert messages == ["Export Failed: disk error"]
    model.deleteLater()


def test_refresh_loads_each_local_config_once(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui.model import GameListModel

    for appid in ("local-a", "local-b"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        C.save(cfg)
    original = C.load
    counts: dict[str, int] = {}

    def counting(appid):
        counts[appid] = counts.get(appid, 0) + 1
        return original(appid)

    monkeypatch.setattr(C, "load", counting)
    GameListModel()
    assert counts.get("local-a") == 1
    assert counts.get("local-b") == 1


def test_diagnostics_text_and_launch_preview(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-diag"
    cfg.general.name = "Diag"
    cfg.general.custom_executable = "/bin/true"
    cfg.runtime.type = "native"
    C.save(cfg)
    model = GameListModel()
    text = model.diagnosticsText("local-diag")
    assert text.startswith("TKArcade ")
    assert "Tools:" in text
    assert "Validate: ok" in text
    preview = model.launchPreview("local-diag")
    assert preview["code"] == 0
    assert "/bin/true" in str(preview["final"])


def test_remove_games_refuses_a_running_game(qgui_app, xdg_env):
    """Removing a live game would orphan its prefix for the cleanup pass."""
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-live"
    cfg.general.name = "Live"
    C.save(cfg)
    model = GameListModel()
    with running.Record("local-live"):
        assert model.removeGames(["local-live"]) == "Close the Game First."
        assert C.game_file("local-live").is_file()
    assert model.removeGames(["local-live"]) == ""
    assert not C.game_file("local-live").exists()


def test_removed_game_goes_to_trash_and_restores(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-trash"
    cfg.general.name = "Trash Me"
    C.save(cfg)
    model = GameListModel()
    assert model.removeGames(["local-trash"]) == ""
    assert not C.game_file("local-trash").exists()
    rows = model.trashedGames()
    assert len(rows) == 1 and rows[0]["appid"] == "local-trash"
    assert model.restoreTrashedGame(str(rows[0]["file"])) == ""
    assert C.load("local-trash").general.name == "Trash Me"
    assert model.trashedGames() == []
    assert model.removeGames(["local-trash"]) == ""
    assert model.emptyTrash() == 1
    assert model.trashedGames() == []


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


def test_appimage_path_is_used_for_restart_and_shortcuts(qgui_app, xdg_env, monkeypatch):
    from PySide6.QtCore import QProcess

    from tkarcade.gui.model import GameListModel

    monkeypatch.setenv("APPIMAGE", "/opt/TKArcade.AppImage")
    calls = []

    def fake_start(*args):
        calls.append(args)
        return (False, 0)

    monkeypatch.setattr(QProcess, "startDetached", staticmethod(fake_start))
    model = GameListModel()
    model.restartApp()
    assert calls
    assert "/opt/TKArcade.AppImage --gui" in " ".join(calls[0][1])
    cfg = C.GameConfig()
    cfg.general.appid = "local-short"
    cfg.general.name = "Shortcut Test"
    from tkarcade.gui import cleanup_service

    text = cleanup_service.shortcut_text(cfg, "local-short")
    assert "Exec=/opt/TKArcade.AppImage --game-id local-short" in text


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


def test_model_play_refuses_already_running_local(qgui_app, xdg_env, monkeypatch):
    from tkarcade import launcher as L
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    calls = []
    monkeypatch.setattr(L, "launch_local_detached", lambda appid: calls.append(appid))
    with running.Record("local-doom"):
        assert model.play("local-doom") is False
    assert calls == []


def test_failed_launch_log_clears_the_starting_window(qgui_app, xdg_env, monkeypatch):
    """A launcher that exits early writes a log line; retry is unblocked."""
    from tkarcade import xdg
    from tkarcade.gui import launch_service
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    monkeypatch.setattr(model, "refresh", lambda: None)
    model._starting["local-doom"] = time.monotonic()
    xdg.log_file().parent.mkdir(parents=True, exist_ok=True)
    xdg.log_file().write_text(
        "2026-01-02T10:00:00 appid=local-doom exit=13 cmd=tkarcade\n", encoding="utf-8"
    )
    launch_service.poll_history(model)
    assert "local-doom" not in model._starting
    model._starting["local-doom"] = time.monotonic()
    with xdg.log_file().open("a", encoding="utf-8") as handle:
        handle.write("2026-01-02T10:00:05 appid=local-quake exit=0 dur=1 cmd=tkarcade\n")
    launch_service.poll_history(model)
    assert "local-doom" in model._starting


def test_model_play_refuses_while_starting(qgui_app, xdg_env, monkeypatch):
    """A second Play before the launcher record exists is still refused."""
    from tkarcade import launcher as L
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    calls = []
    monkeypatch.setattr(L, "launch_local_detached", lambda appid: calls.append(appid))
    assert model.play("local-doom") is True
    assert model.play("local-doom") is False
    assert calls == ["local-doom"]
    model._starting["local-doom"] = time.monotonic() - 61  # expired startup window
    assert model.play("local-doom") is True
    assert calls == ["local-doom", "local-doom"]


def test_save_game_keeps_concurrent_writer_change(qgui_app, xdg_env, monkeypatch):
    """A background update landing during the dialog save must survive it."""
    import threading

    from tkarcade.gui import editor_service
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "steam-213"
    cfg.general.name = "Portal"
    C.save(cfg)
    model = GameListModel()
    started = threading.Event()
    workers = []

    def mutate(cfg):
        cfg.metadata.tags = ["worker-tag"]
        return True

    def worker():
        started.set()
        C.update("steam-213", mutate)

    real_apply = editor_service.apply_map

    def slow_apply(cfg, data, previous_name=""):
        real_apply(cfg, data, previous_name)
        thread = threading.Thread(target=worker)
        workers.append(thread)
        thread.start()
        assert started.wait(5)
        time.sleep(0.2)  # the worker now waits on the per-game lock

    monkeypatch.setattr(editor_service, "apply_map", slow_apply)
    assert model.saveGame("steam-213", {"menu_timeout": 7}) == "steam-213"
    for thread in workers:
        thread.join(5)
    saved = C.load("steam-213")
    assert saved.general.menu_timeout == 7
    assert saved.metadata.tags == ["Worker-tag"]  # canonicalized on save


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
    model._starting["local-doom"] = time.monotonic() - 61  # startup window expired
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


def test_filter_query_operators(qgui_app, xdg_env):
    from tkarcade import xdg
    from tkarcade.gui.filter import GameFilterModel, parse_query
    from tkarcade.gui.model import GameListModel

    parsed = parse_query("tag:rpg played:>10h nonsense")
    assert parsed.tags == ("rpg",)
    assert parsed.played == (">", 36000)
    assert parsed.text == "nonsense"
    for appid, name, tags, cats, status, favorite in (
        ("local-doom", "Doom", ["RPG", "Co-op"], ["Action"], "completed", True),
        ("local-quake", "Quake", ["RPG"], ["Action"], "playing", False),
        ("itch-fjords", "Fjords", ["Puzzle"], ["Casual"], "completed", False),
        ("steam-570", "Dota", [], [], "completed", False),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.categories = cats
        cfg.general.favorite = favorite
        cfg.metadata.tags = tags
        cfg.metadata.status = status
        cfg.runtime.type = "proton" if appid == "steam-570" else "native"
        C.save(cfg)
    xdg.log_file().parent.mkdir(parents=True, exist_ok=True)
    xdg.log_file().write_text(
        "2026-01-01T10:00:00 appid=local-doom exit=0 dur=36000 cmd=x\n"
        "2026-01-02T10:00:00 appid=local-quake exit=0 dur=1800 cmd=x\n"
        "2026-01-03T10:00:00 appid=itch-fjords exit=0 dur=72000 cmd=x\n",
        encoding="utf-8",
    )
    source = GameListModel()
    proxy = GameFilterModel()
    proxy.setSourceModel(source)

    def shown(query: str):
        proxy.textQuery = query
        return sorted(
            proxy.data(proxy.index(i, 0), GameListModel.IdRole) for i in range(proxy.rowCount())
        )

    assert shown("tag:rpg") == ["local-doom", "local-quake"]
    assert shown("tag:rpg tag:co-op") == ["local-doom"]
    assert shown("category:action") == ["local-doom", "local-quake"]
    assert shown("status:completed") == ["itch-fjords", "local-doom", "steam-570"]
    assert shown("origin:local status:completed") == ["local-doom"]
    assert shown("origin:itch status:completed") == ["itch-fjords"]
    assert shown("favorite:yes") == ["local-doom"]
    assert shown("favorite:no") == ["itch-fjords", "local-quake", "steam-570"]
    assert shown("runtime:proton") == ["steam-570"]
    assert shown("runtime:native") == ["itch-fjords", "local-doom", "local-quake"]
    assert shown("played:>10h") == ["itch-fjords"]
    assert shown("played:>=10h") == ["itch-fjords", "local-doom"]
    assert shown("played:<=30m") == ["local-quake", "steam-570"]
    assert shown("played:>=10h") == ["itch-fjords", "local-doom"]
    assert shown("tag:rpg doom") == ["local-doom"]
    assert shown("status:bogus") == []
    assert shown("tier:gold") == []
    assert shown("") == ["itch-fjords", "local-doom", "local-quake", "steam-570"]
    palette = [row["id"] for row in source.paletteSearch("favorite:yes") if row["kind"] == "game"]
    assert palette == ["local-doom"]
    source._stop_timers()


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


def test_delete_tag_and_category_keep_store_when_a_game_fails(qgui_app, xdg_env, monkeypatch):
    """A failed game write must not remove the store entry before retrying."""
    from tkarcade.gui.model import GameListModel

    for appid, tags, cats in (
        ("local-a", ["Retro"], ["Action"]),
        ("local-b", ["Retro"], ["Action"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.metadata.tags = tags
        cfg.general.categories = cats
        C.save(cfg)
    C.save_tags(["Retro"])
    C.save_categories([C.Category("Action")])
    model = GameListModel()
    original = C.update

    def flaky(appid, mutate):
        if appid == "local-b":
            raise OSError("read-only")
        return original(appid, mutate)

    monkeypatch.setattr(C, "update", flaky)
    tag_report = model.deleteTag("Retro")
    assert "Tag Kept" in tag_report
    assert "Retro" in C.load_tags()
    assert "Retro" in C.load("local-b").metadata.tags
    cat_report = model.deleteCategory("Action")
    assert "Category Kept" in cat_report
    assert [c.name for c in C.load_categories()] == ["Action"]
    assert "Action" in C.load("local-b").general.categories


def test_rename_tag_and_category_keep_store_when_a_game_fails(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui.model import GameListModel

    for appid, tags, cats in (
        ("local-a", ["Retro"], ["Action"]),
        ("local-b", ["Retro"], ["Action"]),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        cfg.general.custom_executable = "/bin/true"
        cfg.metadata.tags = tags
        cfg.general.categories = cats
        C.save(cfg)
    C.save_tags(["Retro"])
    C.save_categories([C.Category("Action")])
    model = GameListModel()
    original = C.update

    def flaky(appid, mutate):
        if appid == "local-b":
            raise OSError("read-only")
        return original(appid, mutate)

    monkeypatch.setattr(C, "update", flaky)
    tag_report = model.renameTag("Retro", "Classic")
    assert "Tag Kept" in tag_report
    assert "Retro" in C.load_tags()
    assert "Retro" in C.load("local-b").metadata.tags
    cat_report = model.renameCategory("Action", "Adventure")
    assert "Category Kept" in cat_report
    assert [c.name for c in C.load_categories()].count("Action") == 1
    model.deleteLater()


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


def test_add_scanned_games_and_worker(qgui_app, xdg_env, monkeypatch, tmp_path):
    from tkarcade import folder_scan as F
    from tkarcade.gui.model import GameListModel

    alpha = tmp_path / "Alpha" / "run.sh"
    beta = tmp_path / "Beta" / "game.exe"
    bad = tmp_path / "Gamma" / "Bad.jar"
    for path in (alpha, beta, bad):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    alpha.chmod(0o755)
    rows = [
        {
            "path": str(alpha),
            "name": "Alpha",
            "kind": "native",
            "runtime": "native",
            "custom_executable": str(alpha),
            "launch_args": "",
            "launch_cwd": str(alpha.parent),
            "problem": "",
            "already_added": False,
        },
        {
            "path": str(beta),
            "name": "Beta",
            "kind": "windows",
            "runtime": "wine",
            "custom_executable": str(beta),
            "launch_args": "",
            "launch_cwd": str(beta.parent),
            "problem": "Wine or UMU is not installed.",
            "already_added": False,
        },
        {
            "path": str(bad),
            "name": "Gamma",
            "kind": "java",
            "runtime": "native",
            "custom_executable": "",
            "launch_args": "",
            "launch_cwd": str(bad.parent),
            "problem": "Java is not installed.",
            "already_added": False,
        },
    ]
    model = GameListModel()
    profile = C.GameConfig()
    profile.general.launch_args = "--profile-arg"
    profile.mangohud.enable = True
    C.save_global_profile("Cozy", profile)
    assert model.addScannedGames(rows, "Cozy") == "Added 2 Game(s)."
    alpha_cfg = C.load("local-alpha")
    assert alpha_cfg.general.custom_executable == str(alpha)
    assert alpha_cfg.runtime.type == "native"
    assert alpha_cfg.general.launch_args == ""
    assert alpha_cfg.mangohud.enable is True
    assert alpha_cfg.general.profile == "Cozy"
    beta_cfg = C.load("local-beta")
    assert beta_cfg.runtime.type == "wine" and beta_cfg.general.launch_cwd == str(beta.parent)
    assert beta_cfg.general.profile == "Cozy"
    assert not C.game_file("local-gamma").exists()
    assert model.addScannedGames(rows) == "No Games Added."
    assert model.addScannedGames([]) == "No Games Selected."
    draft = model.newLocalDraft("Cozy")
    assert draft["mangohud_enable"] is True and draft["profile"] == "Cozy"
    seen = []
    model.folderScanReady.connect(lambda found, hint: seen.append((found, hint)))
    monkeypatch.setattr(F, "scan_folder", lambda folder, depth, browser="", kinds=None: [])
    model._folder_scan_worker(str(tmp_path), 2)
    assert seen == [([], "No Games Found in This Folder.")]
    assert model.scanFolder(str(tmp_path), 2, []) == "Choose at Least One Game Type."
    model._stop_timers()


def test_add_steam_games_batch(qgui_app, xdg_env, monkeypatch):
    from tkarcade import steam as S
    from tkarcade.gui.model import GameListModel

    games = [("steam-10", "Game A"), ("steam-20", "Game B")]
    monkeypatch.setattr(S, "list_games", lambda: list(games))
    monkeypatch.setattr(
        S,
        "unconfigured_games",
        lambda configured: [(a, n) for a, n in games if a not in configured],
    )
    model = GameListModel()
    assert model.unconfiguredSteamCount == 2
    assert model.addSteamGames([]) == "Select a Game First."
    assert model.addSteamGames(["10", "30"]) == "Added 1 Steam Game(s)."
    assert C.game_file("steam-10").is_file()
    assert model.unconfiguredSteamCount == 1
    assert model.addSteamGames(["steam-10", "steam-20"]) == "Added 1 Steam Game(s)."
    assert model.addSteamGames(["20"]) == "No Games Added."
    model._stop_timers()


def test_saves_action_workers_emit_signals(qgui_app, xdg_env, monkeypatch):
    from tkarcade.backends import ludusavi as lu
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    actions = []
    model.savesActionFinished.connect(lambda action, message: actions.append((action, message)))
    previews = []
    model.savesRestorePreview.connect(
        lambda count, total, error: previews.append((count, total, error))
    )
    monkeypatch.setattr(lu, "backup_game", lambda appid, name: "")
    model._saves_worker("backup", "steam-570", "", "")
    assert actions == [("backup", "")]
    monkeypatch.setattr(lu, "restore_preview", lambda appid, name: (2, 100, ""))
    model._restore_preview_worker("steam-570", "", "")
    assert previews == [(2, 100, "")]
    monkeypatch.setattr(lu, "restore_game", lambda appid, name: "boom")
    model._saves_worker("restore", "steam-570", "", "")
    assert actions[-1] == ("restore", "boom")
    model._stop_timers()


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


def test_column_width_autofit_persists(qgui_app, xdg_env):
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    proxy = _filtered(qgui_app)
    assert proxy.columnWidth(1) == 0
    width = proxy.autofitColumn(1)
    assert width >= 40  # header title alone guarantees the minimum
    assert proxy.columnWidth(1) == width
    assert f"1={width}" in C.load_preferences().column_widths.split(",")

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


def test_local_steam_link_reaches_the_tier_and_the_page(qgui_app, xdg_env, monkeypatch):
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


def test_library_schema_slots(qgui_app, xdg_env, tmp_path):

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


def test_dep_path_entries_skips_a_shell_hook(xdg_env):
    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.pre_post.run_in_shell = True
    cfg.pre_post.pre_command = "cd /tmp && ./fix.sh"
    rows = GameListModel._dep_path_entries(cfg)
    assert [(row["key"], row["kind"]) for row in rows] == [("pre_hook", "ok")]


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


def test_export_import_tarball_roundtrip(qgui_app, xdg_env, tmp_path, monkeypatch):
    from tkarcade.gui import import_service
    from tkarcade.gui.model import GameListModel

    class ImmediateThread:
        def __init__(self, target=None, args=(), **kwargs):
            self.target = target
            self.args = args

        def start(self):
            self.target(*self.args)

    monkeypatch.setattr(import_service.threading, "Thread", ImmediateThread)
    cfg = C.GameConfig()
    cfg.general.appid = "steam-99"
    C.save(cfg)
    model = GameListModel()
    dest = tmp_path / "out.tar.gz"
    assert "Exported to" in model.exportTarball(str(dest))
    assert dest.is_file()
    assert model.exportTarball("") == ""
    assert model.exportTarball(str(tmp_path / "missing" / "x.tar.gz")).startswith("Export Failed")
    done: list[str] = []
    model.exportFinished.connect(done.append)
    async_dest = tmp_path / "async.tar.gz"
    assert model.startExportTarball(str(async_dest)) == ""
    assert done and done[0].startswith("Exported to") and async_dest.is_file()
    C.game_file("steam-99").unlink()
    assert model.importTarball(str(dest)) == "Imported 1 Game(s)"
    assert C.game_file("steam-99").is_file()
    assert model.importTarball("") == ""
    assert model.importTarball(str(tmp_path / "nope.tar.gz")).startswith("Import Failed")


def test_stl_import_flow(qgui_app, xdg_env, monkeypatch):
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
    # Role reads never block on a cold cache; wait for the worker to land.
    for _ in range(200):
        qgui_app.processEvents()
        if {"local-bad", "local-warn"} <= model._issues_cache.keys():
            break
        time.sleep(0.02)
    rows = {
        model.data(model.index(row, 0), GameListModel.IdRole): model.index(row, 0)
        for row in range(model.rowCount())
    }
    assert model.data(rows["local-bad"], GameListModel.IssueLevelRole) == "error"
    assert model.data(rows["local-warn"], GameListModel.IssueLevelRole) == "warning"
    tip = model.data(rows["local-bad"], GameListModel.IssuesTipRole)
    assert "Error: custom_executable not found" in tip
    assert "local-bad:" not in tip


def _wait_issue_cache(app, model, appid):
    for _ in range(200):
        app.processEvents()
        if appid in model._issues_cache:
            return
        time.sleep(0.02)
    raise AssertionError(f"issue cache never filled for {appid}")


def test_issue_roles_do_not_block_on_a_cold_cache(qgui_app, xdg_env):
    """Cold-cache role reads return empty at once; the worker fills them in."""
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-bad"
    cfg.general.custom_executable = "/nonexistent/game"
    cfg.runtime.type = "native"
    C.save(cfg)
    model = GameListModel()
    _wait_issue_cache(qgui_app, model, "local-bad")
    index = model.index(0, 0)
    assert model.data(index, GameListModel.IssueLevelRole) == "error"

    model._issues_cache.clear()
    model._issues_busy = True  # hold the worker off: reads must not block
    assert model.data(index, GameListModel.IssueLevelRole) == ""
    assert model.cached_issue_report("local-bad") == []
    model._issues_busy = False
    model._kick_issues_worker()
    _wait_issue_cache(qgui_app, model, "local-bad")
    assert model.data(index, GameListModel.IssueLevelRole) == "error"

    model._issues_cache.clear()
    assert model.gameIssues("local-bad") != []  # the sync path still computes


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
    model.tray_actions = {"prefs": lambda: ran.append("prefs")}
    assert model.trayDefaultsAvailable() is False
    model.trayAction("prefs")
    model.trayAction("play:local-doom")
    model.trayAction("")  # unknown entries are ignored
    model.trayAction("nope")
    assert ran == ["prefs"]
    assert played == ["local-doom"]
    model.tray_actions["defaults"] = lambda: None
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


def test_app_version_and_running_names(qgui_app, xdg_env, monkeypatch):
    """The title helpers expose the package version and running display names."""
    from tkarcade import __version__
    from tkarcade.gui.model import GameListModel

    for appid, name in (("local-b", "Beta"), ("local-a", "Alpha")):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.custom_executable = "/bin/true"
        C.save(cfg)
    model = GameListModel()
    assert model.appVersion() == __version__
    assert model.runningNames == []
    record = {"appid": "local-a", "pid": 4242, "start": 7, "started": 0}
    record_b = {"appid": "local-b", "pid": 4243, "start": 8, "started": 0}
    monkeypatch.setattr(model, "_load_running", lambda: {"local-b": record_b, "local-a": record})
    model.refresh()
    assert model.runningNames == ["Alpha", "Beta"]
    monkeypatch.setattr(model, "_load_running", lambda: {})
    model.refresh()
    assert model.runningNames == []
    model._stop_timers()
    model.deleteLater()
    qgui_app.processEvents()


def test_storage_format_chain_uses_the_available_writers(qgui_app, xdg_env, monkeypatch):
    """Auto falls AVIF -> WebP -> JPEG -> PNG, and JPEG never takes an icon."""
    from tkarcade import config as C
    from tkarcade.gui import artwork_io as io

    prefs = C.load_preferences()
    prefs.artwork_format = "auto"
    prefs.artwork_quality = 80
    C.save_preferences(prefs)
    monkeypatch.setattr(io, "_writers_cache", {"png", "jpeg"})
    assert io.target("cover") == ("jpeg", 90, ".jpg")
    assert io.target("icon") == ("png", 0, ".png")
    assert io.describe("auto", 80) == "JPEG, Quality 90"
    monkeypatch.setattr(io, "_writers_cache", {"png", "jpeg", "webp"})
    assert io.target("cover") == ("webp", 90, ".webp")
    prefs.artwork_format = "avif"
    prefs.artwork_quality = 70
    C.save_preferences(prefs)
    assert io.target("cover") == ("webp", 90, ".webp")
    prefs.artwork_format = "png"
    C.save_preferences(prefs)
    assert io.target("cover") == ("png", 0, ".png")


def test_steam_runtime_state(qgui_app, xdg_env):
    """The dialog hint reads umu's own layout; a missing one is not an error."""

    model = _model(qgui_app)
    assert model.steamRuntimeState("") == {"installed": False, "label": "", "path": ""}
    assert model.steamRuntimeState("bogus")["label"] == ""
    state = model.steamRuntimeState("sniper")
    assert state["label"] == "Steam Linux Runtime 3.0 (sniper)"
    assert state["path"].endswith("umu/steamrt3")
    assert state["installed"] is False
    Path(state["path"]).mkdir(parents=True)
    assert model.steamRuntimeState("sniper")["installed"] is True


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

    def drain():
        for _ in range(200):
            qgui_app.processEvents()
            if not model._issues_busy:
                break
            time.sleep(0.02)

    drain()
    calls.clear()
    assert model.gameIssues("local-doom") == []
    assert calls == []
    model.refresh()  # the slot backgroundDone is connected to
    drain()
    assert model.gameIssues("local-doom") == []
    assert calls == []
    model.reload()  # explicit Reload forgets everything
    drain()
    assert model.gameIssues("local-doom") == []
    assert calls == ["local-doom"]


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


def test_favorite_flag_filter_and_saved_view(qgui_app, xdg_env):
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    for appid, name, favorite in (
        ("local-alpha", "Alpha", False),
        ("local-beta", "Beta", True),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.favorite = favorite
        C.save(cfg)
    model = GameListModel()
    assert model.favoriteIds == ["local-beta"]
    assert model.favoriteCount == 1
    row = model.rowData(model.rowForId("local-beta"))
    assert row["gameFavorite"] is True
    proxy = GameFilterModel()
    proxy.setSourceModel(model)
    proxy.favoritesOnly = True
    assert proxy.rowCount() == 1
    assert proxy.idAt(0) == "local-beta"
    proxy.favoritesOnly = False
    assert proxy.rowCount() == 2
    assert model.setFavorites(["local-alpha"], True) == "Favorited 1 Game(s)."
    assert sorted(model.favoriteIds) == ["local-alpha", "local-beta"]
    assert model.favoriteCount == 2
    assert model.setFavorites(["local-alpha"], False) == "Unfavorited 1 Game(s)."
    assert model.favoriteIds == ["local-beta"]
    assert model.favoriteCount == 1
    assert model.setHiddenGames(["local-beta"], True) == "Hidden 1 Game(s)."
    assert model.favoriteCount == 0
    assert model.setHiddenGames(["local-beta"], False) == "Unhidden 1 Game(s)."
    assert model.favoriteCount == 1
    assert model.saveView("Favs", {"favorites": True}) is True
    assert model.savedViews()[0]["favorites"] is True
    model._stop_timers()


def test_saved_views_crud_and_palette(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.savedViews() == []
    assert (
        model.saveView(
            "Favorites",
            {
                "origin": "local",
                "category": "RPG",
                "tags": ["Co-op"],
                "tag_match_any": True,
                "issues": False,
                "status": "playing",
                "runtime": "wine",
                "history": True,
            },
        )
        is True
    )
    rows = model.savedViews()
    assert len(rows) == 1
    assert rows[0]["name"] == "Favorites"
    assert rows[0]["tags"] == ["Co-op"] and rows[0]["runtime"] == "wine"
    assert any(
        row["id"] == "view:Favorites" for row in model.paletteSearch("") if row["kind"] == "action"
    )
    assert model.saveView("favorites", {"origin": "steam"}) is True
    assert [row["name"] for row in model.savedViews()] == ["favorites"]
    assert model.renameView("favorites", "Steam Picks") is True
    assert [row["name"] for row in model.savedViews()] == ["Steam Picks"]
    assert model.saveView("Other", {}) is True
    assert model.renameView("Steam Picks", "other") is False
    assert model.deleteView("Other") is True
    assert model.deleteView("Missing") is False
    assert [row["name"] for row in model.savedViews()] == ["Steam Picks"]
    model._stop_timers()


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


def test_hidden_games_modes_filter_everywhere(qgui_app, xdg_env, monkeypatch):
    from tkarcade import xdg
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    cases = (
        ("local-visible", "Zulu", False, ["Action"]),
        ("local-hidden", "Alpha", True, ["BetaCat"]),
    )
    for appid, name, hidden, cats in cases:
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.general.hidden = hidden
        cfg.general.categories = cats
        cfg.general.custom_executable = "/nonexistent/hidden-missing"
        C.save(cfg)
    xdg.log_file().parent.mkdir(parents=True, exist_ok=True)
    xdg.log_file().write_text(
        "2026-01-02T10:00:00 appid=local-visible exit=0 dur=10 cmd=tkarcade\n"
        "2026-01-03T10:00:00 appid=local-hidden exit=0 dur=10 cmd=tkarcade\n",
        encoding="utf-8",
    )

    model = GameListModel()
    monkeypatch.setattr(model, "_issue_report", lambda appid: [("error", "bad")])
    monkeypatch.setattr(model, "_kick_issues_worker", lambda: None)
    qgui_app.processEvents()

    def game_ids():
        return [
            model.data(model.index(r, 0), GameListModel.IdRole) for r in range(model.rowCount())
        ]

    assert model.hiddenGamesMode == "hide"
    assert model.hiddenIds == ["local-hidden"]
    assert game_ids() == ["local-visible"]
    assert model._is_app_visible("local-hidden") is False
    assert [row["appid"] for row in model.historySummary()] == ["local-visible"]
    assert [row[0] for row in model.trayRecentGames()] == ["local-visible"]
    assert not [row for row in model.paletteSearch("alpha") if row["kind"] == "game"]
    assert model.uninstalledGames() == ["local-visible"]
    assert [row["id"] for row in model.validateAllReports()] == ["local-visible"]

    model.hiddenGamesMode = "separate"
    assert C.load_preferences().hidden_games_mode == "separate"
    assert sorted(game_ids()) == ["local-hidden", "local-visible"]
    assert {row["appid"] for row in model.historySummary()} == {
        "local-visible",
        "local-hidden",
    }
    assert sorted(row[0] for row in model.trayRecentGames()) == [
        "local-hidden",
        "local-visible",
    ]
    assert model._is_app_visible("local-hidden") is True
    assert "local-hidden" in [row["id"] for row in model.paletteSearch("alpha")]
    assert sorted(model.uninstalledGames()) == ["local-hidden", "local-visible"]
    assert sorted(row["id"] for row in model.validateAllReports()) == [
        "local-hidden",
        "local-visible",
    ]
    hidden_row = game_ids().index("local-hidden")
    assert model.data(model.index(hidden_row, 0), GameListModel.HiddenRole) is True

    proxy = GameFilterModel()
    proxy.setSourceModel(model)
    view = proxy.property("viewModel")
    assert view is not None
    assert view.rowCount() == 3
    assert [view.idAt(r) for r in range(view.rowCount())] == [
        "local-visible",
        "",
        "local-hidden",
    ]
    assert view.separateHidden is True
    assert view.headerRow == 1
    assert view.hiddenStart == 2
    assert view.hiddenCount == 1
    role_ids = {bytes(v.data()).decode(): k for k, v in view.roleNames().items()}
    assert "gameSection" in role_ids and "gameRowNumber" in role_ids
    row_number_role = role_ids["gameRowNumber"]
    section_role = role_ids["gameSection"]
    assert [view.data(view.index(r, 0), row_number_role) for r in range(view.rowCount())] == [
        1,
        0,
        2,
    ]
    assert [view.data(view.index(r, 0), section_role) for r in range(view.rowCount())] == [0, 1, 0]
    view.columns = 2
    assert view.columns == 2
    assert [view.idAt(r) for r in range(view.rowCount())] == [
        "local-visible",
        "",
        "local-hidden",
    ]
    assert view.hiddenStart == 2
    assert [view.data(view.index(r, 0), row_number_role) for r in range(view.rowCount())] == [
        1,
        0,
        2,
    ]
    assert model.setHiddenGames(["local-hidden"], False) == "Unhidden 1 Game(s)."
    assert view.separateHidden is False
    assert view.hiddenCount == 0
    assert [view.idAt(r) for r in range(view.rowCount())] == [
        "local-hidden",
        "local-visible",
    ]
    assert [view.data(view.index(r, 0), row_number_role) for r in range(view.rowCount())] == [1, 2]
    assert model.setHiddenGames(["local-hidden"], True) == "Hidden 1 Game(s)."
    assert view.separateHidden is True
    assert view.hiddenCount == 1

    model.hiddenGamesMode = "only"
    assert C.load_preferences().hidden_games_mode == "only"
    assert model.hiddenIds == ["local-hidden"]
    assert game_ids() == ["local-hidden"]
    assert model._is_app_visible("local-hidden") is True
    assert model._is_app_visible("local-visible") is False
    assert [row["appid"] for row in model.historySummary()] == ["local-hidden"]
    assert [row[0] for row in model.trayRecentGames()] == ["local-hidden"]
    assert [row["id"] for row in model.paletteSearch("alpha") if row["kind"] == "game"] == [
        "local-hidden"
    ]
    assert not [row for row in model.paletteSearch("zulu") if row["kind"] == "game"]
    assert model.uninstalledGames() == ["local-hidden"]
    assert [row["id"] for row in model.validateAllReports()] == ["local-hidden"]
    proxy.sortBy("gameName", True)
    assert proxy.rowCount() == 1
    assert proxy.idAt(0) == "local-hidden"
    assert view.rowCount() == 1
    assert view.separateHidden is False
    assert view.idAt(0) == "local-hidden"

    assert model.setHiddenGames(["local-hidden"], False) == "Unhidden 1 Game(s)."
    assert model.hiddenIds == []
    assert model.rowCount() == 0
    model.hiddenGamesMode = "hide"
    assert sorted(game_ids()) == ["local-hidden", "local-visible"]
    assert model._is_app_visible("local-visible") is True
    assert model.setHiddenGames(["local-hidden"], True) == "Hidden 1 Game(s)."
    assert game_ids() == ["local-visible"]
    assert model.hiddenIds == ["local-hidden"]
    model.hiddenGamesMode = "only"
    assert game_ids() == ["local-hidden"]
    model._stop_timers()
