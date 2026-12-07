"""SteamTinkerLaunch importer: parsing, mapping, AppID matching."""

from tkarcade import config as cfgmod
from tkarcade import stl_import as sti


def _write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def test_parse_shell_assignments(tmp_path):
    conf = tmp_path / "1.conf"
    _write(
        conf,
        '## comment\n\nUSEGAMEMODERUN="1"\n'
        "CUSTOMCMD_ARGS='--hidraw --emulate-xpad'\n"
        "PLAIN=bare\n"
        'BAD="unbalanced\n'
        "not-an-assignment\n",
    )
    data = sti.parse_stl_conf(conf)
    assert data["USEGAMEMODERUN"] == "1"
    assert data["CUSTOMCMD_ARGS"] == "--hidraw --emulate-xpad"
    assert data["PLAIN"] == "bare"
    assert data["BAD"] == '"unbalanced'
    assert "" not in data
    assert sti.parse_stl_conf(tmp_path / "missing.conf") == {}


def test_list_stl_appids(tmp_path, monkeypatch):
    d = tmp_path / "steamtinkerlaunch" / "gamecfgs" / "id"
    d.mkdir(parents=True)
    (d / "60.conf").write_text("A=1\n")
    (d / "notes.txt").write_text("x\n")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert sti.list_stl_appids() == ["steam-60"]
    assert sti.stl_config_dir() == tmp_path / "steamtinkerlaunch"


def test_map_full_game():
    stl = {
        "USEGAMEMODERUN": "1",
        "USEGAMESCOPE": "1",
        "GAMESCOPE_ARGS": "-f -e --",
        "USEMANGOHUD": "1",
        "USECUSTOMCMD": "1",
        "ONLY_CUSTOMCMD": "1",
        "CUSTOMCMD": "/games/launcher.exe",
        "USERSTART": "/s/pre.sh",
        "USERSTOP": "/s/post.sh",
        "WINETRICKSPAKS": "dotnet48 vcrun2022",
        "PROTON_LOG": "1",
        "STLWINEDEBUG": "-all",
        "PROTON_FORCE_LARGE_ADDRESS_AWARE": "1",
        "PROTON_LOG_DIR": "STLCFGDIR/logs",
        "USEPROTON": "GE-Proton9-1",
        "SOMETHING_ELSE": "0",
    }
    cfg, report = sti.map_to_gameconfig("steam-60", stl)
    assert cfg.general.appid == "steam-60"
    assert cfg.gamemode.feral_gamemode is True
    assert cfg.gamescope.enable and cfg.gamescope.args == "-f -e"
    assert cfg.mangohud.enable is True
    assert cfg.general.custom_executable == "/games/launcher.exe"
    assert cfg.pre_post.pre_command == "/s/pre.sh"
    assert cfg.pre_post.post_command == "/s/post.sh"
    assert cfg.runtime.winetricks_verbs == ["dotnet48", "vcrun2022"]
    assert cfg.debug.proton_log is True
    assert cfg.debug.winedebug == "-all"
    assert cfg.env.vars == {"PROTON_FORCE_LARGE_ADDRESS_AWARE": "1"}
    assert cfg.notes.text == "Imported from SteamTinkerLaunch config for AppID 60."
    text = " ".join(report)
    assert "STL paths" in text and "STL-only" in text


def test_map_customcmd_as_pre_with_args():
    stl = {"USECUSTOMCMD": "1", "CUSTOMCMD": "/s/helper", "CUSTOMCMD_ARGS": "--a --b"}
    cfg, report = sti.map_to_gameconfig("61", stl)
    assert cfg.general.custom_executable == ""
    assert cfg.pre_post.pre_command == "/s/helper"
    assert cfg.pre_post.pre_args == ["--a", "--b"]
    assert any("alongside" in note for note in report)


def test_map_keeps_fields_the_stl_file_does_not_set():
    base = cfgmod.GameConfig()
    base.general.appid = "steam-64"
    base.general.name = "Doom 3"
    base.metadata.tags = ["classic"]
    base.notes.text = "Hand-written note."
    cfg, _ = sti.map_to_gameconfig("steam-64", {"USEGAMEMODERUN": "1"}, base=base)
    assert cfg.general.name == "Doom 3"
    assert cfg.metadata.tags == ["classic"]
    assert cfg.notes.text == "Hand-written note."
    assert cfg.gamemode.feral_gamemode is True


def test_map_empty_and_unknown_winedebug():
    cfg, _ = sti.map_to_gameconfig("62", {})
    assert cfg.general.custom_executable == ""
    assert cfg.pre_post.pre_command == ""
    assert cfg.env.vars == {}
    cfg2, report = sti.map_to_gameconfig("62", {"STLWINEDEBUG": "+trace"})
    assert cfg2.debug.winedebug == ""
    assert any("no equivalent" in note for note in report)


def test_map_prunes_default_off_values():
    cfg, report = sti.map_to_gameconfig(
        "63",
        {
            "DXVK_HUD": "0",
            "DXVK_LOG_LEVEL": "none",
            "PROTON_NO_ESYNC": "0",
            "WINE_FULLSCREEN_FSR_STRENGTH": "0",
            "PROTON_SOME_FUTURE_FLAG": "0",
            "PROTON_FORCE_LARGE_ADDRESS_AWARE": "1",
        },
    )
    assert "DXVK_HUD" not in cfg.env.vars
    assert "DXVK_LOG_LEVEL" not in cfg.env.vars
    assert "PROTON_NO_ESYNC" not in cfg.env.vars
    # numeric scales and unknown keys are never pruned
    assert cfg.env.vars["WINE_FULLSCREEN_FSR_STRENGTH"] == "0"
    assert cfg.env.vars["PROTON_SOME_FUTURE_FLAG"] == "0"
    assert cfg.env.vars["PROTON_FORCE_LARGE_ADDRESS_AWARE"] == "1"
    assert any("dropped" in note for note in report)


def test_map_does_not_count_stl_internals_as_dropped():
    cfg, report = sti.map_to_gameconfig(
        "64",
        {"USEGAMEMODERUN": "1", "USEMANGOHUD": "1", "DXVK_HUD": "0"},
    )
    assert cfg.gamemode.feral_gamemode is True
    assert cfg.mangohud.enable is True
    assert "1 default-off value(s) dropped" in " ".join(report)


def test_map_warns_on_missing_hook_paths(tmp_path):
    real = tmp_path / "hook.sh"
    real.write_text("#!/bin/sh\n")
    cfg, report = sti.map_to_gameconfig(
        "64",
        {"USERSTART": str(real), "USERSTOP": "/nope/missing.sh"},
    )
    assert cfg.pre_post.pre_command == str(real)
    assert not any("pre-launch hook not found" in note for note in report)
    assert any("post-exit hook not found" in note for note in report)
    cfg2, report2 = sti.map_to_gameconfig(
        "65",
        {"USECUSTOMCMD": "1", "ONLY_CUSTOMCMD": "1", "CUSTOMCMD": "/nope/game.exe"},
    )
    assert any("custom executable not found" in note for note in report2)
