"""Kirigami model settings/profile cases (split from test_kirigami_model.py)."""

import time

from tkarcade import config as C
from tkarcade import running


def test_prefix_name_state_reuses_the_index(qgui_app, xdg_env, monkeypatch):
    from tkarcade.gui.model import GameListModel

    for appid in ("local-a", "local-b"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        C.save(cfg)
    model = GameListModel()
    for _ in range(200):  # let the validation warming worker drain first
        qgui_app.processEvents()
        if not model._issues_busy:
            break
        time.sleep(0.02)
    calls = []
    real = C.load
    monkeypatch.setattr(C, "load", lambda appid: calls.append(appid) or real(appid))
    model.prefixNameState("local-a", "A", "", "A", False)
    first = len(calls)
    assert first > 0
    model.prefixNameState("local-a", "Ab", "", "Ab", False)
    assert len(calls) == first


def test_model_role_names_are_game_prefixed(qgui_app):
    from tkarcade.gui.model import GameListModel

    roles = GameListModel().roleNames()
    assert sorted(roles.values()) == [
        b"gameBanner",
        b"gameCategory",
        b"gameCover",
        b"gameFavorite",
        b"gameHidden",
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


def test_clean_prefixes_worker_skips_a_live_game(qgui_app, xdg_env, tmp_path):
    """A game restored after queueing keeps its prefix."""
    from tkarcade.gui import runtime_service
    from tkarcade.gui.model import GameListModel

    prefix = tmp_path / "pfx"
    (prefix / "drive_c").mkdir(parents=True)
    (prefix / "save.dat").write_text("saves", encoding="utf-8")
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    C.save(cfg)
    model = GameListModel()
    runtime_service.clean_prefixes_worker(model, set(), [("local-doom", str(prefix))])
    assert (prefix / "save.dat").is_file()


def test_clean_prefixes_worker_holds_the_game_lock(qgui_app, xdg_env, tmp_path, monkeypatch):
    """The delete runs under the per-game lock a restore also takes."""
    import fcntl
    import shutil

    from tkarcade import xdg
    from tkarcade.gui import runtime_service
    from tkarcade.gui.model import GameListModel

    prefix = tmp_path / "pfx"
    (prefix / "drive_c").mkdir(parents=True)
    (prefix / "save.dat").write_text("saves", encoding="utf-8")
    seen = []
    real_rmtree = shutil.rmtree

    def fake_rmtree(path):
        lock_path = xdg.app_state_dir() / "locks" / f"{xdg.safe_stem('local-doom')}.lock"
        with lock_path.open("a", encoding="utf-8") as handle:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                seen.append("acquired")
            except BlockingIOError:
                seen.append("blocked")
        real_rmtree(path)

    monkeypatch.setattr(runtime_service.shutil, "rmtree", fake_rmtree)
    model = GameListModel()
    runtime_service.clean_prefixes_worker(model, set(), [("local-doom", str(prefix))])
    assert seen == ["blocked"]
    assert not prefix.exists()


def test_cache_usage_totals(xdg_env):
    from tkarcade import xdg
    from tkarcade.gui import cleanup_service

    def write(rel, size):
        path = xdg.app_cache_dir() / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)

    write("grids/a.png", 100)
    write("artwork/local-doom/icon.png", 50)
    write("protondb/local-doom.json", 10)
    write("steam-release/local-doom.json", 5)
    write("igdb-meta/local-doom.json", 7)
    assert cleanup_service.cache_usage() == {"artwork": 100, "manual": 50, "providers": 22}


def test_leftover_row_reports_artwork_size_and_date(qgui_app, xdg_env, tmp_path):
    import os

    from tkarcade import artwork as art
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    C.save(cfg)
    cached = art.grid_path("local-doom", "cover")
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(b"x" * 10)
    stamp = 1767225600  # 2026-01-01
    os.utime(cached, (stamp, stamp))
    model = GameListModel()
    model.removeGames(["local-doom"])
    rows = model.leftoverData(["local-doom"])
    assert rows
    assert rows[0]["artwork_bytes"] == 10
    assert int(rows[0]["artwork_latest"]) == stamp


def test_cache_info_refreshes_on_each_request(qgui_app, xdg_env):
    """Reopening Preferences re-walks instead of serving session-old totals."""
    from tkarcade import xdg
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.cacheInfo() == {"artwork": 0, "manual": 0, "providers": 0}
    for _ in range(200):
        qgui_app.processEvents()
        if model._cache_info is not None and not model._cache_info_busy:
            break
        time.sleep(0.01)
    assert model._cache_info == {"artwork": 0, "manual": 0, "providers": 0}
    path = xdg.app_cache_dir() / "grids" / "x.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * 100)
    assert model.cacheInfo() == {
        "artwork": 0,
        "manual": 0,
        "providers": 0,
    }  # last known, re-walk kicked
    for _ in range(200):
        qgui_app.processEvents()
        if model._cache_info["artwork"] == 100:
            break
        time.sleep(0.01)
    assert model._cache_info["artwork"] == 100


def test_prefix_overview_groups_shared_and_sizes(qgui_app, xdg_env, tmp_path):
    import os

    from tkarcade.gui import status_service
    from tkarcade.gui.model import GameListModel

    base = tmp_path / "prefixes"
    prefs = C.load_preferences()
    prefs.prefix_base = str(base)
    C.save_preferences(prefs)
    for appid, name, prefix_name in (
        ("local-a", "Doom", "Doom"),
        ("local-b", "Doom Two", "Doom"),
        ("local-c", "Quake", "Quake"),
    ):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = name
        cfg.runtime.type = "wine"
        cfg.runtime.prefix_name = prefix_name
        C.save(cfg)
    shared = base / "local" / "Doom"
    (shared / "drive_c").mkdir(parents=True)
    (shared / "save.dat").write_bytes(b"x" * 10)
    model = GameListModel()
    rows = status_service.prefix_overview(model)
    by_path = {str(row["path"]): row for row in rows}
    doom = by_path[str(shared.resolve())]
    assert doom["count"] == 2 and doom["shared"] is True and doom["exists"] is True
    assert set(doom["appids"]) == {"local-a", "local-b"}
    assert str(doom["size"]) != ""
    quake = by_path[os.path.abspath(str(base / "local" / "Quake"))]
    assert quake["exists"] is False and quake["shared"] is False and quake["size"] == ""
    model._stop_timers()


def test_save_game_and_restore_use_config_history(qgui_app, xdg_env):
    from tkarcade import config_history as H
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    C.save(cfg)
    model = GameListModel()
    assert model.saveGame("local-doom", {"name": "Doom", "menu_timeout": 7}) == "local-doom"
    versions = model.configHistory("local-doom")
    assert versions and versions[0]["reason"] == "before-save"
    first = str(versions[0]["name"])
    assert "menu_timeout = 7" in model.configHistoryDiff("local-doom", first)
    assert model.restoreConfigVersion("local-doom", first) == ""
    assert C.load("local-doom").general.menu_timeout != 7
    assert any(v["reason"] == "before-restore" for v in H.list_versions("local-doom"))
    # Following the name to a new ID moves the history archive too.
    assert model.saveGame("local-doom", {"name": "Doom II"}) == "local-doom-ii"
    assert H.list_versions("local-doom-ii")
    assert not H.history_path("local-doom").exists()
    model._stop_timers()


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


def test_web_browser_preference_roundtrip(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.savePrefs({"webBrowser": "  /usr/bin/firefox  "}) is True
    assert C.load_preferences().web_browser == "/usr/bin/firefox"
    model = GameListModel()
    assert model.loadPrefs()["webBrowser"] == "/usr/bin/firefox"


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


def test_invalid_defaults_and_global_profile_show_a_warning(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    defaults = C.xdg.defaults_file()
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text("[general]\nbroken = [\n", encoding="utf-8")
    assert "Could Not Be Read" in str(model.loadDefaults()["load_warning"])
    profile = C.global_profile_file("Broken")
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text("[general]\nbroken = [\n", encoding="utf-8")
    assert "Could Not Be Read" in str(model.loadProfileEditor("Broken")["load_warning"])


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


def test_settings_steam_create(qgui_app, xdg_env):
    from tkarcade.gui.model import GameListModel

    model = GameListModel()
    assert model.saveGame("99", {"runtime_type": "proton"}) == "99"
    assert C.game_file("99").is_file()
    assert C.load("99").runtime.type == "proton"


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


def test_clear_prefix_refuses_a_running_game(qgui_app, xdg_env, tmp_path):
    from tkarcade.gui.model import GameListModel

    prefs = C.load_preferences()
    prefs.prefix_base = str(tmp_path / "prefixes")
    C.save_preferences(prefs)
    prefix = tmp_path / "prefixes" / "local" / "Doom"
    (prefix / "drive_c").mkdir(parents=True)
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.runtime.type = "wine"
    cfg.runtime.prefix_name = "Doom"
    C.save(cfg)
    model = GameListModel()
    with running.Record("local-doom"):
        assert model.clearCustomPrefix("local-doom") == "Close the Game First."
        assert prefix.is_dir()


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


def test_profile_details_group_for_model(xdg_env):
    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    cfg = C.GameConfig()
    cfg.general.appid = "local-details"
    cfg.general.categories = ["Retro"]
    cfg.metadata.region = "us"
    C.save(cfg)
    profile = C.GameConfig()
    profile.general.categories = ["Puzzle"]
    profile.metadata.age_ratings = ["CERO Z"]
    profile.metadata.region = "jp"
    C.save_global_profile("Rated", profile)
    model = GameListModel()
    rows = {row["key"]: row for row in model.profileDiff("local-details", "Rated")}
    assert rows["general.categories"]["changed"] is True
    assert rows["metadata.region"]["changed"] is True
    assert rows["metadata.age_ratings"]["changed"] is True
    default_keys = {row["key"] for row in model.profileDiff("local-details", "Default")}
    assert not any(
        key.startswith("metadata.") or key == "general.categories" for key in default_keys
    )
    model.applyProfileToGames(
        ["local-details"],
        "Rated",
        ["general.categories", "metadata.age_ratings", "metadata.region"],
    )
    saved = C.load("local-details")
    assert saved.general.categories == ["Puzzle"]
    assert saved.metadata.age_ratings == ["CERO Z"]
    assert saved.metadata.region == "jp"
    # Default never clears details, even if their keys are requested.
    report = model.applyProfileToGames(
        ["local-details"], "Default", ["general.categories", "metadata.region"]
    )
    assert "Applied" in report
    saved = C.load("local-details")
    assert saved.general.categories == ["Puzzle"]
    assert saved.metadata.region == "jp"


def test_install_size_cache_version_and_refresh(qgui_app, xdg_env, tmp_path):
    import time

    from tkarcade import config as C
    from tkarcade.gui.model import GameListModel

    size_dir = tmp_path / "size-game"
    size_dir.mkdir()
    size_exe = size_dir / "run.sh"
    size_exe.write_bytes(b"x" * 1024)
    cfg = C.GameConfig()
    cfg.general.appid = "local-size"
    cfg.general.name = "Size Game"
    cfg.general.custom_executable = str(size_exe)
    cfg.metadata.version = "1.0"
    C.save(cfg)
    model = GameListModel()
    assert model.installSize("local-size") == ""
    for _ in range(200):
        if model.installSize("local-size") != "":
            break
        time.sleep(0.01)
    assert model.installSize("local-size") == "1.0 KB"
    size_exe.write_bytes(b"x" * 4096)
    assert model.installSize("local-size") == "1.0 KB"
    assert model.installSize("local-size", True) == ""
    for _ in range(200):
        if model.installSize("local-size") != "":
            break
        time.sleep(0.01)
    assert model.installSize("local-size") == "4.0 KB"
    cfg.metadata.version = "2.0"
    C.save(cfg)
    size_exe.write_bytes(b"x" * 2048)
    assert model.installSize("local-size") == ""
    for _ in range(200):
        if model.installSize("local-size") != "":
            break
        time.sleep(0.01)
    assert model.installSize("local-size") == "2.0 KB"
    model._stop_timers()


def test_bulk_edit_and_prefix_size(qgui_app, xdg_env, tmp_path):
    import time

    from tkarcade import config as C
    from tkarcade.gui import artwork_service as arts
    from tkarcade.gui.model import GameListModel

    for appid in ("local-a", "local-b"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        C.save(cfg)
    model = GameListModel()
    report = model.bulkEdit(
        ["local-a", "local-b"],
        {
            "status": "playing",
            "region": "jp",
            "age_ratings": ["PEGI 18"],
            "developer": "Dev",
            "publisher": "Pub",
        },
    )
    assert "Edited 2 Game(s)" in report
    saved = C.load("local-a")
    assert saved.metadata.status == "playing"
    assert saved.metadata.region == "jp"
    assert saved.metadata.age_ratings == ["PEGI 18"]
    assert saved.metadata.developer == "Dev"
    model.bulkEdit(["local-a", "local-b"], {"developer": "", "age_ratings": []})
    saved = C.load("local-a")
    assert saved.metadata.developer == "" and saved.metadata.age_ratings == []

    prefs = C.load_preferences()
    prefs.prefix_base = str(tmp_path / "prefixes")
    C.save_preferences(prefs)
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    exe = game_dir / "start.sh"
    exe.write_text("#!/bin/sh\n")
    cfg = C.GameConfig()
    cfg.general.appid = "local-prefix"
    cfg.general.name = "Prefix Game"
    cfg.general.custom_executable = str(exe)
    cfg.runtime.type = "wine"
    cfg.runtime.prefix_name = "PrefixGame"
    C.save(cfg)
    prefix = tmp_path / "prefixes" / "local" / "PrefixGame"
    (prefix / "drive_c").mkdir(parents=True)
    (prefix / "drive_c" / "save.bin").write_bytes(b"x" * 2048)
    assert model.prefixSize("local-prefix") == ""
    for _ in range(200):
        if model.prefixSize("local-prefix") != "":
            break
        time.sleep(0.01)
    size = model.prefixSize("local-prefix")
    assert size != ""
    assert model.prefixSize("local-prefix", True) == ""
    for _ in range(200):
        if model.prefixSize("local-prefix") != "":
            break
        time.sleep(0.01)
    assert model.prefixSize("local-prefix") != ""

    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QImage

    image = QImage(8, 8, QImage.Format.Format_ARGB32)
    image.fill(0xFF336699)
    blob = QByteArray()
    buffer = QBuffer(blob)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, "PNG")
    buffer.close()
    png = bytes(blob)
    (game_dir / "cover.png").write_bytes(png)
    (game_dir / "sub").mkdir()
    (game_dir / "sub" / "banner.jpg").write_bytes(b"jpg")
    (game_dir / "icon.ico").write_bytes(b"ico")
    cfg = C.GameConfig()
    cfg.general.appid = "local-art"
    cfg.general.custom_executable = str(exe)
    C.save(cfg)
    cands = arts.local_folder_candidates("local-art")
    assert set(cands) == {"cover", "banner", "icon"}
    assert cands["cover"][0]["label"] == "cover.png"
    assert cands["banner"][0]["label"] == "sub/banner.jpg"
    stored, offered = arts.store_gallery_picks(
        "local-art",
        [{"kind": "cover", "url": (game_dir / "cover.png").as_uri(), "provider": "steam"}],
        "steam",
        appid="local-art",
    )
    assert "cover" in stored and offered == {"cover"}
    saved = C.load("local-art")
    assert saved.artwork.cover != ""
    from pathlib import Path

    assert Path(saved.artwork.cover).is_file()


def test_bulk_runtime_and_steam_launch_options(qgui_app, xdg_env, tmp_path, monkeypatch):
    from tkarcade import config as C
    from tkarcade import steam as S
    from tkarcade.gui.model import GameListModel

    for appid in ("local-a", "local-b"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.runtime.type = "native"
        C.save(cfg)
    steam_cfg = C.GameConfig()
    steam_cfg.general.appid = "steam-570"
    steam_cfg.runtime.type = "proton"
    C.save(steam_cfg)
    model = GameListModel()
    assert model.runtimeBulkKind(["local-a", "local-b"]) == "local"
    assert model.runtimeBulkKind(["steam-570"]) == "steam"
    assert model.runtimeBulkKind(["local-a", "steam-570"]) == "mixed"
    assert "Only Steam or Only Local" in model.applyRuntimeToGames(
        ["local-a", "steam-570"], "native"
    )
    report = model.applyRuntimeToGames(["local-a", "local-b"], "wine", "/opt/wine/bin/wine")
    assert "2 Game(s)" in report
    saved = C.load("local-a")
    assert saved.runtime.type == "wine" and saved.runtime.tool == "/opt/wine/bin/wine"
    report = model.applyRuntimeToGames(["steam-570"], "native", steam_runtime="soldier")
    assert "1 Game(s)" in report
    saved = C.load("steam-570")
    assert saved.runtime.type == "native" and saved.runtime.steam_runtime == "soldier"

    # Steam Launch Options write/backup/remove against a fake userdata tree.
    root = tmp_path / "steam-root"
    localconfig = root / "userdata" / "12345" / "config" / "localconfig.vdf"
    localconfig.parent.mkdir(parents=True)
    localconfig.write_text(
        '"UserLocalConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n'
        '\t\t\t"Steam"\n\t\t\t{\n\t\t\t\t"apps"\n\t\t\t\t{\n'
        '\t\t\t\t\t"570"\n\t\t\t\t\t{\n\t\t\t\t\t\t"LaunchOptions" "old"\n'
        "\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(S, "steam_roots", lambda: [root])
    monkeypatch.setattr(model, "steamRunning", lambda: True)
    assert "Quit Steam" in model.installSteamLaunchOptions("steam-570")
    monkeypatch.setattr(model, "steamRunning", lambda: False)
    assert model.steamLaunchOptions("steam-570") == "old"
    msg = model.installSteamLaunchOptions("steam-570")
    assert "Steam Launch Options Set" in msg
    assert model.steamLaunchOptions("steam-570") == S.TKARCADE_LAUNCH_OPTIONS
    backups = list((C.xdg.app_state_dir() / "backups" / "steam").rglob("*localconfig.vdf"))
    assert backups and '"old"' in backups[0].read_text(encoding="utf-8")
    msg = model.removeSteamLaunchOptions("steam-570")
    assert "Removed" in msg
    assert model.steamLaunchOptions("steam-570") == ""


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
    # Let the background warming worker drain, then count from a warm cache.
    import time

    for _ in range(200):
        qgui_app.processEvents()
        if not model._issues_busy and "local-doom" in model._issues_cache:
            break
        time.sleep(0.02)
    calls.clear()
    model.gameIssues("local-doom")
    assert calls == []
    prefs = C.load_preferences()
    prefs.show_dependency_status = not prefs.show_dependency_status
    C.save_preferences(prefs)
    model.gameIssues("local-doom")
    assert calls == ["local-doom"]
