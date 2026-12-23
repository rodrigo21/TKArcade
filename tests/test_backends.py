"""Backend unit tests with fake PATH binaries where needed."""

import os
from pathlib import Path

import pytest

from tkarcade import config as C
from tkarcade import steam as S
from tkarcade.backends import audio as au
from tkarcade.backends import gamemode as gm
from tkarcade.backends import ludusavi as lu
from tkarcade.backends import nightlight as nl
from tkarcade.backends import overlay as ov
from tkarcade.backends import prepost as pp
from tkarcade.launcher import (
    GameExecutableMissingError,
    PrefixNotFoundError,
    RuntimeNotFoundError,
    RuntimeNotSetError,
    build_final_command,
    runtime_problem,
    swap_native_executable,
    swap_proton_executable,
)


def test_swap_proton_run_marker():
    assert swap_proton_executable(["/p/proton", "run", "/g/old.exe", "-x"], "/g/new.exe") == [
        "/p/proton",
        "run",
        "/g/new.exe",
        "-x",
    ]


def test_swap_proton_waitforexitandrun_marker():
    assert swap_proton_executable(
        ["/p/proton", "waitforexitandrun", "/g/old.exe", "-x"], "/g/new.exe"
    ) == ["/p/proton", "waitforexitandrun", "/g/new.exe", "-x"]


def test_swap_proton_dashdash_marker():
    assert swap_proton_executable(["a", "--", "old"], "new") == [
        "a",
        "--",
        "old".replace("old", "new"),
    ]


def test_swap_native_argv0():
    assert swap_native_executable(["/g/old", "-x"], "/g/new") == ["/g/new", "-x"]
    assert swap_native_executable([], "/g/new") == ["/g/new"]


def test_environment_is_never_inferred():
    cfg = C.GameConfig()
    with pytest.raises(RuntimeNotSetError):
        build_final_command(cfg, ["/bin/true"])
    assert runtime_problem("123", "") != ""
    assert runtime_problem("123", "proton") == ""
    assert runtime_problem("123", "native") == ""
    # Non-Steam games cannot borrow the Steam Proton runtime.
    assert runtime_problem("local-x", "proton") != ""
    assert runtime_problem("local-x", "native") == ""


def test_legacy_auto_loads_as_unset(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    path = tmp_path / "config" / "tkarcade" / "games" / "1.toml"
    path.parent.mkdir(parents=True)
    path.write_text('[general]\nappid = "1"\nenvironment = "auto"\n')
    assert C.load("1").runtime.type == ""
    path.write_text('[general]\nappid = "1"\nenvironment = "bogus"\n')
    assert C.load("1").runtime.type == ""


def test_gamemode_tiebreak_feral_wins(fake_bin):
    fake_bin("gamemoderun")
    cmd, warnings = gm.prefix(["/bin/true"], feral=True, cachy=True)
    assert cmd == ["gamemoderun", "/bin/true"]
    assert any("mutually exclusive" in w for w in warnings)


def test_gamemode_missing_binary_warns(xdg_env):
    cmd, warnings = gm.prefix(["/bin/true"], feral=True, cachy=False)
    assert cmd == ["/bin/true"] or "gamemoderun" in cmd[0]
    if cmd == ["/bin/true"]:
        assert warnings


def test_overlay_missing_binaries_warn(xdg_env, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    cmd, warnings = ov.apply_mangohud(["/bin/true"], True, "")
    assert cmd == ["/bin/true"] and warnings
    cmd, warnings = ov.apply_gamescope(["/bin/true"], True, "")
    assert cmd == ["/bin/true"] and warnings


def test_overlay_disabled_passthrough():
    assert ov.apply_mangohud(["/bin/true"], False, "")[0] == ["/bin/true"]
    assert ov.apply_gamescope(["/bin/true"], False, "")[0] == ["/bin/true"]


def test_ludusavi_off_passthrough():
    assert lu.wrap_command(["/bin/true"], enabled=False) == (["/bin/true"], [])


def test_ludusavi_find_paths(fake_bin, monkeypatch, tmp_path):
    path, warning = lu.find()
    if path and "flatpak" not in path:
        assert warning is None
    flatdir = tmp_path / "flatpak" / "bin"
    flatdir.mkdir(parents=True)
    script = flatdir / "ludusavi"
    script.write_text("#!/bin/sh\nexit 0\n")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", str(flatdir))
    path, warning = lu.find()
    assert path is not None and warning is not None


def test_ludusavi_missing_binary_warns(xdg_env, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    cmd, warnings = lu.wrap_command(["/bin/true"], enabled=True)
    assert cmd == ["/bin/true"] and warnings


_FAKE_LUDUSAVI = """#!/bin/sh
if [ "$1" = "find" ]; then
  case "$*" in
    *"Empty Game"*)
      echo '{"games": {"Empty Game": {"score": 1.0}}}'; exit 0;;
    *"Known Game"*|*"--steam-id 42"*)
      echo '{"games": {"Known Game": {"score": 1.0}}}'; exit 0;;
    *) echo '{"games": {}}'; exit 1;;
  esac
elif [ "$1" = "backup" ]; then
  case "$*" in
    *"Empty Game"*)
      echo '{"games": {"Empty Game": {"decision": "Processed", "files": {}, "registry": {}}}}'; exit 0;;
    *) echo '{"games": {"Known Game": {"decision": "Processed", "files": {"/s/save.dat": {"bytes": 10}}, "registry": {}}}}'; exit 0;;
  esac
fi
exit 2
"""


def test_check_coverage_states(fake_bin, monkeypatch, tmp_path):
    bindir = tmp_path / "covbin"
    bindir.mkdir()
    script = bindir / "ludusavi"
    script.write_text(_FAKE_LUDUSAVI)
    script.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir))
    assert lu.check_coverage("42")[0] == "covered"
    assert lu.check_coverage("43")[0] == "no-entry"
    assert lu.check_coverage("9", "Empty Game")[0] == "no-local-saves"


def test_check_coverage_no_binary(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert lu.check_coverage("42")[0] == "unavailable"


def test_ludusavi_wrap_shape(fake_bin):
    fake_bin("ludusavi")
    cmd, warnings = lu.wrap_command(
        ["/bin/true"], enabled=True, restore=False, backup=True, use_gui=True
    )
    assert not warnings
    assert cmd[0].endswith("ludusavi") and cmd[1] == "wrap"
    assert "--infer" in cmd and "steam" in cmd
    assert "--no-restore" in cmd and "--gui" in cmd
    assert cmd[-2:] == ["--", "/bin/true"]
    assert "sh" not in cmd  # no sentinel shim without rc_file


def test_ludusavi_no_gui_forces_the_wrap(fake_bin):
    fake_bin("ludusavi")
    cmd, warnings = lu.wrap_command(
        ["/bin/true"], enabled=True, restore=True, backup=True, use_gui=False
    )
    assert not warnings
    assert "--gui" not in cmd
    # --force covers the sides and any cloud-sync conflict prompt.
    assert "--force" in cmd
    assert "--force-restore" not in cmd and "--force-backup" not in cmd
    assert "--no-restore" not in cmd and "--no-backup" not in cmd


def test_ludusavi_no_gui_skips_the_disabled_side(fake_bin):
    fake_bin("ludusavi")
    cmd, _warnings = lu.wrap_command(
        ["/bin/true"], enabled=True, restore=False, backup=True, use_gui=False
    )
    assert "--force" in cmd
    assert "--no-restore" in cmd and "--no-backup" not in cmd


def test_nightlight_holder_dies_with_the_launcher(monkeypatch):
    """The Plasma holder must not outlive a SIGKILLed launcher."""
    calls: dict[str, object] = {}

    def fake_popen(*args, **kwargs):
        calls.update(kwargs)
        return object()

    monkeypatch.setattr(nl.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(nl.NightlightSession, "_await_cookie", lambda self: [])
    session = nl.NightlightSession("plasma")
    assert session.start() == []
    assert calls.get("preexec_fn") is nl._die_with_parent
    session._holder = None


def test_ludusavi_cloud_sync_detection(xdg_env):
    cfgdir = Path(os.environ["XDG_CONFIG_HOME"]) / "ludusavi"
    cfgdir.mkdir(parents=True)
    cfg = cfgdir / "config.yaml"
    assert lu.cloud_sync_active() is False  # missing file
    cfg.write_text("cloud:\n  remote: ~\n  synchronize: true\n")
    assert lu.cloud_sync_active() is False
    cfg.write_text('cloud:\n  remote: "myremote"\n  synchronize: true\n')
    assert lu.cloud_sync_active() is True
    cfg.write_text("backup:\n  remote: myremote\n")
    assert lu.cloud_sync_active() is False


def test_ludusavi_wrap_sentinel(fake_bin, tmp_path):
    fake_bin("ludusavi")
    rc = str(tmp_path / "game.rc")
    cmd, warnings = lu.wrap_command(["/bin/false"], enabled=True, rc_file=rc)
    assert not warnings
    assert cmd[cmd.index("--") + 1 : cmd.index("--") + 4] == ["sh", "-c", lu._SH_EXIT_SENTINEL]
    assert cmd[-2] == rc and cmd[-1] == "/bin/false"


def test_ludusavi_sentinel_writes_a_signal_code(tmp_path):
    """A group SIGTERM is recorded as 143, not the wrapper's 0."""
    import signal
    import subprocess
    import time

    rc = tmp_path / "game.rc"
    proc = subprocess.Popen(
        ["sh", "-c", lu._SH_EXIT_SENTINEL, str(rc), "sleep", "30"],
        start_new_session=True,
    )
    time.sleep(0.2)
    os.killpg(proc.pid, signal.SIGTERM)
    proc.wait(timeout=5)
    for _ in range(100):
        if rc.is_file() and rc.read_text().strip():
            break
        time.sleep(0.02)
    assert rc.read_text().strip() == "143"


def test_hook_command_expands_tilde(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert pp.build_cmd("~/bin/fix.sh", [], False) == [str(tmp_path / "bin" / "fix.sh")]
    assert pp.build_cmd("~/bin/fix.sh", [], True) == "~/bin/fix.sh"


def test_ludusavi_local_game_wraps_by_name(xdg_env, fake_bin):
    fake_bin("wine")
    fake_bin("ludusavi")
    cfg = _local_cfg("wine")
    cfg.ludusavi.enable = True
    cmd, _env, _warnings = build_final_command(cfg, [])
    # A local game has no Steam id to infer: empty resolves saves by name.
    assert "--name" in cmd and "Doom" in cmd
    assert "--infer" not in cmd


def test_ludusavi_override_beats_the_game_name(xdg_env, fake_bin):
    fake_bin("wine")
    fake_bin("ludusavi")
    cfg = _local_cfg("wine")
    cfg.ludusavi.enable = True
    cfg.ludusavi.name_override = "Other"
    cmd, _env, _warnings = build_final_command(cfg, [])
    assert "--name" in cmd and "Other" in cmd


def test_ludusavi_steam_game_keeps_infer(xdg_env, fake_bin):
    fake_bin("ludusavi")
    cfg = C.GameConfig()
    cfg.general.appid = "12345"
    cfg.general.name = "Portal 2"
    cfg.runtime.type = "native"
    cfg.general.custom_executable = "/bin/true"
    cfg.ludusavi.enable = True
    cmd, _env, _warnings = build_final_command(cfg, [])
    assert "--infer" in cmd and "steam" in cmd
    assert "--name" not in cmd
    # The rule itself: override, Steam inference, local fallback, blank.
    assert lu.effective_name("12345", "", "Portal 2") == ""
    assert lu.effective_name("12345", "Mine", "Portal 2") == "Mine"
    assert lu.effective_name("local-x", "  ", "Doom") == "Doom"
    assert lu.effective_name("local-x", "  ", "") == ""


def test_prepost_echo_and_failure():
    assert pp.run_hook("t", "/bin/echo", ["hi"], timeout=10) == 0
    assert pp.run_hook("t", "/bin/false", [], timeout=10) == 1
    assert pp.run_hook("t", "", [], timeout=10) == -1


def test_prepost_timeout_kills_the_hook_process_group(tmp_path):
    import time

    marker = tmp_path / "child.pid"
    script = f"sleep 30 & echo $! > {marker}; wait"
    assert pp.run_hook("t", script, [], timeout=1, run_in_shell=True) == -2
    pid = int(marker.read_text(encoding="utf-8").strip())
    for _ in range(100):
        proc_stat = Path(f"/proc/{pid}/stat")
        if not proc_stat.exists():
            return
        state = proc_stat.read_text(encoding="utf-8").rsplit(")", 1)[1].split()[0]
        if state == "Z":
            return
        time.sleep(0.02)
    raise AssertionError(f"hook child {pid} survived the timeout")


def test_prepost_interrupt_stops_the_hook_group(monkeypatch):
    stopped = []

    class FakeProc:
        pid = 12345

        def wait(self, timeout=None):
            raise KeyboardInterrupt

    monkeypatch.setattr(pp.subprocess, "Popen", lambda *a, **k: FakeProc())
    monkeypatch.setattr(pp, "_stop_group", lambda proc: stopped.append(proc.pid))
    with pytest.raises(KeyboardInterrupt):
        pp.run_hook("t", "/bin/true", [])
    assert stopped == [12345]


def test_prepost_shell_receives_env():
    rc = pp.run_hook(
        "t",
        "/bin/sh",
        ["-c", 'test "$TK_TEST" = hello'],
        timeout=10,
        run_in_shell=False,
        extra_env={"TK_TEST": "hello"},
    )
    assert rc == 0
    rc = pp.run_hook(
        "t",
        'test "$TK_TEST" = hello',
        [],
        timeout=10,
        run_in_shell=True,
        extra_env={"TK_TEST": "hello"},
    )
    assert rc == 0


def test_nightlight_detect_matrix(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    assert nl.detect_provider("auto") == "plasma"
    assert type(nl.detect_provider("auto")) is str
    assert nl.detect_provider("plasma") == "plasma"
    assert nl.detect_provider("off") == "off"
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "")
    monkeypatch.delenv("DESKTOP_SESSION", raising=False)
    assert nl.detect_provider("auto") == "off"
    assert nl.detect_provider("kde") == "off"  # unknown value falls back


def test_resolve_appid(monkeypatch):
    assert S.resolve_appid("42") == "steam-42"
    assert S.resolve_appid("steam-42") == "steam-42"
    assert S.resolve_appid("local-doom") == "local-doom"
    monkeypatch.setenv("STEAMAPPID", "99")
    assert S.resolve_appid("") == "steam-99"
    monkeypatch.delenv("STEAMAPPID")
    monkeypatch.setenv("STEAM_COMPAT_DATA_PATH", "/x/123")
    assert S.resolve_appid("") == "steam-123"


def test_list_games_fake_root(monkeypatch, tmp_path, xdg_env):
    root = tmp_path / "steamapps"
    root.mkdir()
    (root / "appmanifest_10.acf").write_text('"AppState"\n{\n"appid" "10"\n"name" "B Game"\n}\n')
    (root / "appmanifest_9.acf").write_text('"AppState"\n{\n"appid" "9"\n"name" "A Game"\n}\n')
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path))
    assert S.list_games() == [("steam-9", "A Game"), ("steam-10", "B Game")]


def test_games_cache_refresh(monkeypatch, tmp_path, xdg_env):
    root = tmp_path / "steamapps"
    root.mkdir()
    (root / "appmanifest_10.acf").write_text('"AppState"\n{\n"appid" "10"\n}\n')
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path))
    assert [a for a, _ in S.list_games()] == ["steam-10"]
    (root / "appmanifest_11.acf").write_text('"AppState"\n{\n"appid" "11"\n}\n')
    assert [a for a, _ in S.list_games()] == ["steam-10"]  # stale until cleared
    S.clear_games_cache()
    assert [a for a, _ in S.list_games()] == ["steam-10", "steam-11"]


def test_loads_kv1_without_vdf(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "vdf", None)
    assert S.loads_kv1('"a" { "b" "c" }') is None
    assert S.loads_kv1("not vdf {{{") is None


def test_find_game_icon_layouts(monkeypatch, tmp_path, xdg_env):
    root = tmp_path / "steam"
    modern = root / "appcache" / "librarycache" / "11"
    modern.mkdir(parents=True)
    hashed = modern / ("a" * 40 + ".jpg")
    hashed.write_bytes(b"x")
    (modern / "logo.png").write_bytes(b"y")
    legacy = root / "appcache" / "librarycache"
    (legacy / "12_icon.jpg").write_bytes(b"z")
    monkeypatch.setenv("STEAM_ROOT", str(root))
    assert S.find_game_icon("11") == hashed
    assert S.find_game_icon("steam-11") == hashed
    assert S.find_game_icon("12") == legacy / "12_icon.jpg"
    assert S.find_game_icon("13") is None
    assert S.find_game_icon("local-doom") is None


def test_build_prefix_order(fake_bin):
    fake_bin("gamemoderun")
    fake_bin("gamescope")
    fake_bin("mangohud")
    cfg = C.GameConfig()
    cfg.runtime.type = "native"
    cfg.general.appid = "1"
    cfg.gamemode.feral_gamemode = True
    cfg.mangohud.enable = True
    cfg.gamescope.enable = True
    cfg.gamescope.args = "-f"
    cmd, _env, _ = build_final_command(cfg, ["/bin/true"])
    assert cmd == ["gamescope", "-f", "--", "gamemoderun", "mangohud", "/bin/true"]


def test_build_prefix_missing_raises(xdg_env, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    cfg = C.GameConfig()
    cfg.runtime.type = "native"
    cfg.general.appid = "1"
    cfg.general.custom_prefix = "nope-bin --flag"
    with pytest.raises(PrefixNotFoundError):
        build_final_command(cfg, ["/bin/true"])


def test_notify_noop_without_server(xdg_env, monkeypatch, tmp_path):
    from tkarcade.backends import notify as ntf

    monkeypatch.setenv("PATH", str(tmp_path))
    assert not ntf.available()
    ntf.send("hi")  # must not raise


def test_suite_silences_notifications_by_default(xdg_env, monkeypatch, tmp_path):
    """The autouse fixture keeps real notifications out of test runs."""
    import os
    import stat

    from tkarcade.backends import notify as ntf

    assert os.environ.get("TKARCADE_NO_NOTIFY") == "1"
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake = bindir / "notify-send"
    fake.write_text("#!/bin/sh\nexit 0\n")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(bindir))
    monkeypatch.setenv("DISPLAY", ":0")
    assert not ntf.available()  # kill-switch wins over binary + server


def test_notify_calls_server(monkeypatch, tmp_path):
    from tkarcade.backends import notify as ntf

    bindir = tmp_path / "bin"
    bindir.mkdir()
    logged = tmp_path / "notify.log"
    script = bindir / "notify-send"
    script.write_text(f'#!/bin/sh\necho "$@" >> "{logged}"\n')
    script.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir))
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.delenv("TKARCADE_NO_NOTIFY", raising=False)  # opt out of suite silence
    ntf.send("summary", "body", "critical")
    for _ in range(100):
        if logged.exists():
            break
        import time

        time.sleep(0.02)
    assert "summary" in logged.read_text()


def test_launch_summary_shapes():
    from tkarcade.backends import notify as ntf

    title, body = ntf.launch_summary(
        appid="1",
        name="Some Game",
        runtime_type="proton",
        wrappers=["GameMode", "MangoHud"],
        custom_executable="/g/dir/game.exe",
        proton_display="Proton 9.0-2",
    )
    assert title == "TKArcade — Some Game"
    assert body.splitlines() == [
        "Proton 9.0-2 · GameMode · MangoHud",
        "Exe: game.exe",
    ]
    title, body = ntf.launch_summary(appid="2", runtime_type="native")
    assert (title, body) == ("TKArcade — 2", "Native")
    title, body = ntf.launch_summary(appid="3", runtime_type="proton")
    assert body == "Proton"
    title, body = ntf.launch_summary(appid="4", runtime_type="native", runtime="soldier")
    assert body == "Native · soldier"
    title, body = ntf.launch_summary(appid="5", runtime_type="proton", wrappers=["A", "", "B"])
    assert body == "Proton · A · B"
    title, body = ntf.launch_summary(appid="6", runtime_type="umu")
    assert body == "UMU"
    title, body = ntf.launch_summary(
        appid="7", runtime_type="umu", proton_display="Proton via umu (GE-Proton10-1)"
    )
    assert body == "Proton via umu (GE-Proton10-1)"
    title, body = ntf.launch_summary(appid="8")
    assert body == "Unknown Runtime"
    title, body = ntf.launch_summary(appid="9", runtime="Mystery")
    assert body == "Mystery"
    assert all(not line.endswith((" ", "·")) for line in body.splitlines())


def test_launch_summary_proton_log_warning():
    from tkarcade.backends import notify as ntf

    _, body = ntf.launch_summary(appid="5", proton_log=True)
    assert "Proton logging on" in body
    _, body = ntf.launch_summary(appid="5", proton_log=False)
    assert "Proton logging" not in body


def test_proton_log_env(xdg_env):
    cfg = C.GameConfig()
    cfg.runtime.type = "proton"
    cfg.general.appid = "51"
    cfg.debug.proton_log = True
    _cmd, env, _ = build_final_command(cfg, ["/bin/true"])
    assert env.get("PROTON_LOG") == "1"
    assert env.get("PROTON_LOG_DIR", "").endswith("51/proton")
    cfg.debug.proton_log = False
    _cmd, env, _ = build_final_command(cfg, ["/bin/true"])
    assert "PROTON_LOG" not in env and "PROTON_LOG_DIR" not in env


def test_winedebug_env(xdg_env):
    cfg = C.GameConfig()
    cfg.runtime.type = "native"
    cfg.general.appid = "53"
    cfg.debug.winedebug = "+err"
    _cmd, env, _ = build_final_command(cfg, ["/bin/true"])
    assert env.get("WINEDEBUG") == "+err"
    cfg.debug.winedebug = ""
    _cmd, env, _ = build_final_command(cfg, ["/bin/true"])
    assert "WINEDEBUG" not in env


def test_debug_section_roundtrip(xdg_env):
    cfg = C.GameConfig()
    cfg.runtime.type = "native"
    cfg.general.appid = "54"
    cfg.debug.proton_log = True
    cfg.debug.winedebug = "-all"
    C.save(cfg)
    back = C.load("54")
    assert back.debug.proton_log is True and back.debug.winedebug == "-all"


def test_format_duration():
    from tkarcade.backends import notify as ntf

    assert ntf.format_duration(0) == "0s"
    assert ntf.format_duration(38) == "38s"
    assert ntf.format_duration(60) == "1m 00s"
    assert ntf.format_duration(45 * 60 + 12) == "45m 12s"
    assert ntf.format_duration(2 * 3600 + 13 * 60) == "2h 13m"
    assert ntf.format_duration(-5) == "0s"


def test_native_runtime_sniffing():
    from tkarcade import proton as pm

    soldier = [
        "/home/u/.steam/steam/steamapps/common/SteamLinuxRuntime_soldier/_v2-entry-point",
        "--verb=waitforexitandrun",
        "--",
        "/game/run.sh",
    ]
    assert pm.native_runtime(soldier) == "soldier"
    assert pm.native_runtime(["/x/SteamLinuxRuntime_sniper/run", "--", "/g"]) == "sniper"
    assert pm.native_runtime(["/usr/bin/game"]) is None
    # game path mentioning scout without a runtime marker: no false positive
    assert pm.native_runtime(["/games/scout-adventure/run.sh"]) is None


def test_send_icon_and_expiry(monkeypatch, tmp_path):
    from tkarcade.backends import notify as ntf

    bindir = tmp_path / "bin"
    bindir.mkdir()
    logged = tmp_path / "notify.log"
    script = bindir / "notify-send"
    script.write_text(f'#!/bin/sh\necho "$@" >> "{logged}"\n')
    script.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir))
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.delenv("TKARCADE_NO_NOTIFY", raising=False)  # opt out of suite silence
    ntf.send("t", "b", icon="/i.png", expire_ms=5000)
    for _ in range(100):
        if logged.exists():
            break
        import time

        time.sleep(0.02)
    out = logged.read_text()
    assert "--icon=/i.png" in out and "--expire-time=5000" in out


def test_proton_version_lookup(monkeypatch, tmp_path, xdg_env):
    from tkarcade import proton as pm

    root = tmp_path / "steam"
    (root / "config").mkdir(parents=True)
    (root / "config" / "config.vdf").write_text(
        '"InstallConfigStore"\n{\n"Software"\n{\n"Valve"\n{\n"Steam"\n'
        '{\n"CompatToolMapping"\n{\n"42"\n{\n"name" "GE-Proton9-15"\n}\n}\n}\n}\n}\n}\n'
    )
    tooldir = root / "compatibilitytools.d" / "GE-Proton9-15"
    tooldir.mkdir(parents=True)
    (tooldir / "version").write_text("GE-Proton9-15\n")
    monkeypatch.setenv("STEAM_ROOT", str(root))
    assert pm.tool_display("42") == "GE-Proton9-15 (GE-Proton9-15)"
    assert pm.tool_display("43") == "Proton"


def test_mangohud_create_templates(xdg_env):
    from tkarcade.backends import overlay as ov

    for key in ("minimal", "fps-cap", "full", "empty"):
        path, source, error = ov.create_mangohud_config(f"t-{key}", template=key)
        assert (source, error) == (key, ""), (key, source, error)
        text = path.read_text()
        assert text == ov.MANGOHUD_TEMPLATES.get(key, "# MangoHud configuration\n")
    assert ov.create_mangohud_config("t-minimal", template="minimal")[1] == "exists"
    assert "fps_limit=60" in ov.MANGOHUD_TEMPLATES["fps-cap"]


def test_gamescope_presets():
    from tkarcade.backends import overlay as ov

    assert set(ov.GAMESCOPE_PRESETS) == {
        "1080p 144Hz Fullscreen",
        "1440p 165Hz Fullscreen",
        "4K 60Hz Fullscreen",
        "Borderless Windowed",
        "Steam Deck 1280x800",
    }
    for args in ov.GAMESCOPE_PRESETS.values():
        assert args.startswith("-")


def test_mangohud_config_env(xdg_env):
    os.makedirs(os.path.join(os.environ["XDG_CONFIG_HOME"], "MangoHud"), exist_ok=True)
    with open(os.path.join(os.environ["XDG_CONFIG_HOME"], "MangoHud", "custom.conf"), "w") as f:
        f.write("fps_limit=60\n")
    cfg = C.GameConfig()
    cfg.runtime.type = "native"
    cfg.general.appid = "1"
    cfg.mangohud.config_file = "custom.conf"
    _cmd, env, _ = build_final_command(cfg, ["/bin/true"])
    assert env["MANGOHUD_CONFIGFILE"].endswith("custom.conf")


def _write_localconfig(root, uid, apps_body):
    confdir = root / "userdata" / uid / "config"
    confdir.mkdir(parents=True)
    (confdir / "localconfig.vdf").write_text(
        '"UserLocalConfigStore"\n{\n"Software"\n{\n"Valve"\n{\n"Steam"\n'
        '{\n"Apps"\n{\n' + apps_body + "\n}\n}\n}\n}\n}\n"
    )


def test_launch_options_status(monkeypatch, tmp_path, xdg_env):
    root = tmp_path / "steam"
    _write_localconfig(root, "u1", '"60"\n{\n"LaunchOptions" "tkarcade %command%"\n}')
    _write_localconfig(root, "u2", '"61"\n{\n"LaunchOptions" "gamemoderun %command%"\n}')
    monkeypatch.setenv("STEAM_ROOT", str(root))
    assert S.launch_options_status("60")[0] == "ok"
    assert S.launch_options_status("61")[0] == "missing"
    assert S.launch_options_status("62")[0] == "missing"


def test_launch_options_unknown_without_userdata(monkeypatch, tmp_path, xdg_env):
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path / "empty"))
    assert S.launch_options_status("60")[0] == "unknown"


def test_nightlight_start_idempotent(monkeypatch):
    calls = []

    class FakeProc:
        def __init__(self, *a, **k):
            calls.append((a, k))
            self.stdout = object()  # select() raises immediately: no 5s wait

        def poll(self):
            return None

    monkeypatch.setattr(nl.subprocess, "Popen", FakeProc)
    session = nl.NightlightSession("plasma")
    session.start()
    assert len(calls) == 1
    assert session.start() == []
    assert len(calls) == 1


def test_nightlight_gnome_reports_a_failed_set(fake_bin):
    fake_bin("gsettings", "#!/bin/sh\necho boom >&2\nexit 1\n")
    session = nl.NightlightSession("gnome")
    warnings = session.start()
    assert any("failed to disable" in warning for warning in warnings)
    assert "boom" in warnings[0]
    session.stop()


def test_split_args_never_raises():
    from tkarcade.backends import split_args

    assert split_args('foo "bar') == ["foo", '"bar']
    assert split_args("") == []
    assert split_args("--dlsym -x") == ["--dlsym", "-x"]


def test_coverage_bytes_coercion(monkeypatch):
    from tkarcade.backends import ludusavi as lu

    monkeypatch.setattr(lu, "find", lambda: ("/bin/ludusavi", None))

    def fake_run(cmd, **kw):
        class R:
            returncode = 0

        if "find" in cmd:
            R.stdout = '{"games": {"G": {}}}'
        else:
            R.stdout = '{"games": {"G": {"files": {"/s": {"bytes": "7"}, "/t": {}}}}}'
        return R()

    monkeypatch.setattr(lu.subprocess, "run", fake_run)
    assert lu.check_coverage("1") == ("covered", "Entry 'G': 2 file(s), 0 bytes")


def test_ludusavi_manual_backup_restore_commands(monkeypatch):
    from tkarcade.backends import ludusavi as lu

    monkeypatch.setattr(lu, "find", lambda: ("/bin/ludusavi", None))
    calls = []
    state = {"fail": False}

    class Resp:
        def __init__(self, code, out, err=""):
            self.returncode = code
            self.stdout = out
            self.stderr = err

    def fake_run(cmd, **kw):
        calls.append(cmd)
        if "find" in cmd:
            return Resp(0, '{"games": {"G": {}}}')
        if state["fail"]:
            return Resp(1, "", "boom")
        if "restore" in cmd:
            return Resp(0, '{"games": {"G": {"files": {"/a": {"bytes": 4}}}}}')
        return Resp(0, '{"games": {"G": {"files": {"/a": {"bytes": 4}, "/b": {}}}}}')

    monkeypatch.setattr(lu.subprocess, "run", fake_run)
    assert lu.backup_game("1") == ""
    assert calls[-1][1:3] == ["backup", "--api"] and "--force" in calls[-1]
    assert calls[-1][-1] == "G"
    assert lu.restore_preview("1") == (1, 4, "")
    assert calls[-1][1:4] == ["restore", "--preview", "--api"]
    assert lu.restore_game("1") == ""
    assert calls[-1][1:3] == ["restore", "--api"] and "--force" in calls[-1]
    monkeypatch.setattr(lu, "find", lambda: (None, None))
    assert lu.backup_game("1") == "Ludusavi was not found in PATH."
    monkeypatch.setattr(lu, "find", lambda: ("/bin/ludusavi", None))
    state["fail"] = True
    assert "exit 1" in lu.backup_game("1")


def test_list_games_cached_per_process(monkeypatch, tmp_path):
    root = tmp_path / "steamapps"
    root.mkdir()
    (root / "appmanifest_1.acf").write_text('"AppState"\n{\n"appid" "1"\n"name" "Solo"\n}\n')
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    first = S.list_games()
    assert first == [("steam-1", "Solo")]
    (root / "appmanifest_2.acf").write_text('"AppState"\n{\n"appid" "2"\n"name" "Duo"\n}\n')
    assert S.list_games() is first  # cached: no rescan
    S._GAMES_CACHE.clear()
    assert S.list_games() == [("steam-2", "Duo"), ("steam-1", "Solo")]


def test_launch_options_real_world_shape(monkeypatch, tmp_path, xdg_env):
    # Faithful to real localconfig.vdf: lowercase "apps" node and a nested
    # "cloud" block between the AppID and its LaunchOptions.
    from tkarcade.steam import _all_launch_options_from_text, steam_appid

    body = (
        '"UserLocalConfigStore"\n{\n"Software"\n{\n"Valve"\n{\n"Steam"\n'
        '{\n"apps"\n{\n"63"\n{\n"LastPlayed" "1"\n"cloud"\n{\n"last_sync_state"'
        ' "synchronized"\n}\n"LaunchOptions" "/opt/tkarcade --menu %command%"\n'
        '}\n"64"\n{\n"LastPlayed" "2"\n}\n}\n}\n}\n}\n}\n'
    )
    options = _all_launch_options_from_text(body)
    assert options.get(steam_appid("63")) == "/opt/tkarcade --menu %command%"
    assert options.get(steam_appid("steam-63")) == "/opt/tkarcade --menu %command%"
    assert options.get("64") is None
    assert options.get("65") is None
    assert steam_appid("local-doom") == ""


def test_launch_options_lowercase_apps_status(monkeypatch, tmp_path, xdg_env):
    root = tmp_path / "steam"
    confdir = root / "userdata" / "u9" / "config"
    confdir.mkdir(parents=True)
    (confdir / "localconfig.vdf").write_text(
        '"UserLocalConfigStore"\n{\n"Software"\n{\n"Valve"\n{\n"Steam"\n'
        '{\n"apps"\n{\n"66"\n{\n"cloud"\n{\n"x" "y"\n}\n"LaunchOptions"'
        ' "tkarcade --menu %command%"\n}\n}\n}\n}\n}\n}\n'
    )
    monkeypatch.setenv("STEAM_ROOT", str(root))
    assert S.launch_options_status("66")[0] == "ok"
    assert S.launch_options_status("steam-66")[0] == "ok"


def test_inhibit_idle_prefix(fake_bin):
    fake_bin("systemd-inhibit")
    cfg = C.GameConfig()
    cfg.runtime.type = "native"
    cfg.general.appid = "67"
    cfg.session.inhibit_idle = True
    cmd, _env, warnings = build_final_command(cfg, ["/bin/true"])
    assert not warnings
    assert cmd[:5] == [
        "systemd-inhibit",
        "--what=idle",
        "--who=TKArcade",
        "--why=67",
        "--",
    ]
    assert cmd[-1] == "/bin/true"


def test_inhibit_idle_missing_binary(xdg_env, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    cfg = C.GameConfig()
    cfg.runtime.type = "native"
    cfg.general.appid = "68"
    cfg.session.inhibit_idle = True
    cmd, _env, warnings = build_final_command(cfg, ["/bin/true"])
    assert cmd == ["/bin/true"]
    assert any("systemd-inhibit" in w for w in warnings)


def test_rtupscale_wrap_and_xwayland(fake_bin):
    fake_bin("upscale")
    cfg = C.GameConfig()
    cfg.runtime.type = "native"
    cfg.general.appid = "81"
    cfg.rtupscale.enable = True
    cfg.rtupscale.args = "-m 4x24"
    cmd, env, warnings = build_final_command(cfg, ["/bin/true"])
    assert not warnings
    assert cmd[:5] == ["upscale", "-m", "4x24", "--", "/bin/true"]
    assert env.get("PROTON_ENABLE_WAYLAND") == "0"


def test_rtupscale_conflict_warns(fake_bin):
    fake_bin("upscale")
    cfg = C.GameConfig()
    cfg.runtime.type = "native"
    cfg.general.appid = "82"
    cfg.rtupscale.enable = True
    cfg.env.vars = {"PROTON_ENABLE_WAYLAND": "1"}
    _cmd, env, warnings = build_final_command(cfg, ["/bin/true"])
    assert env["PROTON_ENABLE_WAYLAND"] == "0"
    assert any("XWayland" in w for w in warnings)


def test_rtupscale_missing_binary(xdg_env, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    cfg = C.GameConfig()
    cfg.runtime.type = "native"
    cfg.general.appid = "83"
    cfg.rtupscale.enable = True
    cmd, _env, warnings = build_final_command(cfg, ["/bin/true"])
    assert cmd == ["/bin/true"]
    assert any("upscale" in w for w in warnings)


def test_active_wrappers_lists_enabled():
    from tkarcade import config as C
    from tkarcade.launcher import active_wrappers

    assert active_wrappers(C.GameConfig()) == []
    cfg = C.GameConfig()
    cfg.runtime.type = "native"
    cfg.mangohud.enable = True
    cfg.ludusavi.enable = True
    assert active_wrappers(cfg) == ["MangoHud", "Ludusavi"]
    cfg.gamemode.feral_gamemode = True
    cfg.gamemode.cachyos_game_performance = True
    assert active_wrappers(cfg) == ["GameMode", "game-performance", "MangoHud", "Ludusavi"]


def test_find_game_icon_landscape_pref(monkeypatch, tmp_path, xdg_env):
    from tkarcade import steam as S

    root = tmp_path / "steam" / "appcache" / "librarycache" / "76"
    root.mkdir(parents=True)
    hashed = "b" * 40 + ".jpg"
    (root / hashed).write_bytes(b"tiny")
    (root / "header.jpg").write_bytes(b"wide")
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path / "steam"))
    assert S.find_game_icon("76").name == hashed
    assert S.find_game_icon("76", landscape=True).name == "header.jpg"
    (root / "header.jpg").unlink()
    assert S.find_game_icon("76", landscape=True).name == hashed


def _fake_lib(tmp_path, appid, installdir=None):
    sap = tmp_path / "steamapps"
    (sap / "common").mkdir(parents=True, exist_ok=True)
    acf = f'"AppState"\n{{\n"appid" "{appid}"\n"name" "T Game"'
    if installdir is not None:
        acf += f'\n"installdir" "{installdir}"'
        (sap / "common" / installdir).mkdir(exist_ok=True)
    acf += "\n}\n"
    (sap / f"appmanifest_{appid}.acf").write_text(acf)
    return sap


def test_install_and_prefix_dirs(monkeypatch, tmp_path, xdg_env):
    from tkarcade import steam as S

    _fake_lib(tmp_path, "77", "TGame")
    (tmp_path / "steamapps" / "compatdata" / "77").mkdir(parents=True)
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path))
    assert S.install_dir("77") == tmp_path / "steamapps" / "common" / "TGame"
    assert S.prefix_dir("77") == tmp_path / "steamapps" / "compatdata" / "77"


def test_install_and_prefix_missing(monkeypatch, tmp_path, xdg_env):
    from tkarcade import steam as S

    _fake_lib(tmp_path, "78")
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path))
    assert S.install_dir("78") is None  # no installdir key
    assert S.prefix_dir("78") is None  # never launched
    assert S.install_dir("nope") is None
    assert S.prefix_dir("../evil") is None  # no path escape


def test_unconfigured_games(monkeypatch, tmp_path, xdg_env):
    from tkarcade import steam as S

    root = tmp_path / "steamapps"
    root.mkdir()
    (root / "appmanifest_10.acf").write_text('"AppState"\n{\n"appid" "10"\n"name" "B Game"\n}\n')
    (root / "appmanifest_9.acf").write_text('"AppState"\n{\n"appid" "9"\n"name" "A Game"\n}\n')
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path))
    assert S.unconfigured_games({"steam-9"}) == [("steam-10", "B Game")]
    assert S.unconfigured_games({"steam-9", "steam-10"}) == []


def test_shader_dir_and_size(monkeypatch, tmp_path, xdg_env):
    from tkarcade import steam as S

    sap = tmp_path / "steamapps"
    (sap / "shadercache" / "77").mkdir(parents=True)
    (sap / "shadercache" / "77" / "foz.db").write_bytes(b"x" * 2048)
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path))
    assert S.shader_dir("77") == sap / "shadercache" / "77"
    assert S.dir_size(sap / "shadercache" / "77") == 2048
    assert S.shader_dir("78") is None
    assert S.shader_dir("../evil") is None
    assert S.format_size(0) == "0 B"
    assert S.format_size(2048) == "2.0 KB"
    assert S.format_size(3 * 1024**3) == "3.0 GB"


def test_tool_mapping_cached_by_mtime(monkeypatch, tmp_path, xdg_env):
    from tkarcade import proton as pm

    pm.clear_tool_cache()
    root = tmp_path / "steam"
    cfgdir = root / "config"
    cfgdir.mkdir(parents=True)
    vdf = cfgdir / "config.vdf"
    vdf.write_text(
        '"InstallConfigStore"\n{\n"Software"\n{\n"Valve"\n{\n"Steam"\n{\n'
        '"CompatToolMapping"\n{\n"42"\n{\n"name" "GE-Proton9-15"\n}\n}\n}\n}\n}\n}\n'
    )
    monkeypatch.setenv("STEAM_ROOT", str(root))
    assert pm.compat_tool_name("42") == "GE-Proton9-15"
    vdf.write_text(
        '"InstallConfigStore"\n{\n"Software"\n{\n"Valve"\n{\n"Steam"\n{\n'
        '"CompatToolMapping"\n{\n"42"\n{\n"name" "proton_9"\n}\n}\n}\n}\n}\n}\n'
    )
    import os
    import time

    stamp = time.time() + 5
    os.utime(vdf, (stamp, stamp))  # force a newer mtime: cache must miss
    assert pm.compat_tool_name("42") == "proton_9"
    assert pm.compat_tool_name("43") is None
    pm.clear_tool_cache()


def test_tool_display_falls_back_to_steam_default(monkeypatch, tmp_path, xdg_env):
    """A game without its own mapping shows Steam's default compat tool."""
    from tkarcade import proton as pm

    pm.clear_tool_cache()
    root = tmp_path / "steam"
    (root / "config").mkdir(parents=True)
    (root / "config" / "config.vdf").write_text(
        '"InstallConfigStore"\n{\n"Software"\n{\n"Valve"\n{\n"Steam"\n{\n'
        '"CompatToolMapping"\n{\n"0"\n{\n"name" "proton_9"\n}\n}\n}\n}\n}\n}\n'
    )
    monkeypatch.setenv("STEAM_ROOT", str(root))
    assert pm.compat_tool_name("43") is None
    assert pm.default_compat_tool() == "proton_9"
    tool = root / "compatibilitytools.d" / "proton_9"
    tool.mkdir(parents=True)
    (tool / "version").write_text("1792530497 cachyos-11.0-20261015-slr\n")
    assert pm.tool_display("43") == "proton_9 (1792530497 cachyos-11.0-20261015-slr)"
    assert pm.tool_display("43", with_version=False) == "proton_9"
    pm.clear_tool_cache()


def test_list_compat_tools_keeps_only_proton_builds(monkeypatch, tmp_path, xdg_env):
    from tkarcade import proton as pm

    root = tmp_path / "steam"
    common = root / "steamapps" / "common"
    for name in (
        "Proton EasyAntiCheat Runtime",
        "Proton BattlEye Runtime",
        "SteamLinuxRuntime_sniper",
    ):
        (common / name).mkdir(parents=True)
    (common / "Proton - Experimental").mkdir()
    (common / "Proton - Experimental" / "proton").write_text("")
    ge = root / "compatibilitytools.d" / "GE-Proton9-20"
    ge.mkdir(parents=True)
    (ge / "proton").write_text("")
    monkeypatch.setenv("STEAM_ROOT", str(root))
    assert pm.list_compat_tools() == ["GE-Proton9-20", "Proton - Experimental"]


def test_list_compat_tools_reads_the_system_tree(monkeypatch, tmp_path, xdg_env):
    from tkarcade import proton as pm
    from tkarcade import runtimes as rm

    system = tmp_path / "usr-share-steam"
    tool = system / "compatibilitytools.d" / "proton-cachyos-slr"
    tool.mkdir(parents=True)
    (tool / "proton").write_text("")
    (tool / "version").write_text("cachyos-11.0-slr\n")
    monkeypatch.setattr(rm, "SYSTEM_STEAM_ROOT", system)
    assert pm.list_compat_tools() == ["proton-cachyos-slr"]
    assert pm.tool_version("proton-cachyos-slr") == "cachyos-11.0-slr"


def test_audio_session_switches_and_restores(monkeypatch):
    calls = []

    class Proc:
        def __init__(self, out="", rc=0):
            self.stdout = out
            self.returncode = rc

    def fake_run(cmd, **kwargs):
        calls.append(cmd[-1] if cmd[0].endswith("pactl") else cmd[0])
        if cmd[1] == "list":
            return Proc(
                "Sink #1\n\tName: alsa_hdmi\n\tDescription: HDMI Estéreo\n"
                "Sink #2\n\tName: alsa_usb\n\tDescription: USB Headset\n"
            )
        if cmd[1] == "get-default-sink":
            return Proc("alsa_hdmi\n")
        return Proc("", 0)

    monkeypatch.setattr("tkarcade.backends.audio.shutil.which", lambda *a: "/bin/pactl")
    monkeypatch.setattr("tkarcade.backends.audio.subprocess.run", fake_run)
    assert au.list_sinks() == [("alsa_hdmi", "HDMI Estéreo"), ("alsa_usb", "USB Headset")]
    assert au.default_sink() == "alsa_hdmi"
    session = au.AudioSession("alsa_usb")
    with session:
        assert calls[-1] == "alsa_usb"
    assert calls[-1] == "alsa_hdmi"  # restored on exit
    assert au.AudioSession("").start() == []  # empty sink: no-op
    monkeypatch.setattr("tkarcade.backends.audio.shutil.which", lambda *a: None)
    assert au.list_sinks() == []
    assert au.AudioSession("alsa_usb").start() != []  # missing pactl warns


def test_parse_sinks_reads_the_description(monkeypatch):
    """`pactl list sinks` pairs each Name with its Description.

    The short form reported the node name only, so the picker listed
    `alsa_output.pci-…analog-stereo`; a sink without a Description still
    falls back to its name.
    """
    sample = (
        "Sink #47\n"
        "\tState: SUSPENDED\n"
        "\tName: alsa_output.pci-0000_00_1b.0.analog-stereo\n"
        "\tDescription: Áudio interno Estéreo analógico\n"
        "\tDriver: PipeWire\n"
        "\tProperties:\n"
        '\t\tdevice.description = "Áudio interno Estéreo analógico"\n'
        "Sink #48\n"
        "\tName: alsa_output.usb-headset\n"
        "\tState: RUNNING\n"
    )
    assert au._parse_sinks(sample) == [
        ("alsa_output.pci-0000_00_1b.0.analog-stereo", "Áudio interno Estéreo analógico"),
        ("alsa_output.usb-headset", "alsa_output.usb-headset"),
    ]
    assert au._parse_sinks("") == []


def test_fps_limit_strangle_fallback(monkeypatch, tmp_path):
    from tkarcade.launcher import build_final_command

    cfg = C.GameConfig()
    cfg.runtime.type = "native"
    cfg.general.custom_executable = "/bin/true"
    cfg.mangohud.fps_limit = 60
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "strangle").write_text('#!/bin/sh\nexec "$@"\n')
    (bindir / "strangle").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}/usr/bin:/bin")
    cmd, _env, warns = build_final_command(cfg, ["/bin/true"])
    assert cmd[:2] == ["strangle", "60"]
    assert any("libstrangle" in w for w in warns)
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setattr("tkarcade.launcher.shutil.which", lambda *a: None)
    _cmd, _env, warns = build_final_command(cfg, ["/bin/true"])
    assert any("ignoring" in w for w in warns)


def _local_cfg(environment, exe="/games/doom.exe"):
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.runtime.type = environment
    cfg.general.custom_executable = exe
    return cfg


def test_environment_origin_rules():
    assert runtime_problem("123", "proton") == ""
    assert runtime_problem("123", "native") == ""
    assert runtime_problem("123", "wine") != ""
    assert runtime_problem("123", "umu") != ""
    assert runtime_problem("local-x", "native") == ""
    assert runtime_problem("local-x", "wine") == ""
    assert runtime_problem("local-x", "umu") == ""
    assert runtime_problem("local-x", "proton") != ""
    assert runtime_problem("itch-x", "native") == ""
    assert runtime_problem("itch-x", "wine") == ""
    assert runtime_problem("itch-x", "umu") == ""
    assert runtime_problem("itch-x", "proton") != ""


def test_wine_local_command(xdg_env, fake_bin):
    wine = fake_bin("wine")
    cfg = _local_cfg("wine")
    cfg.general.launch_args = "-windowed"
    cmd, env, warnings = build_final_command(cfg, [])
    assert cmd == [str(wine), "/games/doom.exe", "-windowed"]
    # The prefix is a subfolder of the base, named after the game.
    assert env["WINEPREFIX"] == str(xdg_env["data"] / "tkarcade" / "prefixes" / "local" / "Doom")
    assert "PROTONPATH" not in env
    assert not warnings


def test_umu_local_command(xdg_env, fake_bin, tmp_path):
    umu = fake_bin("umu-run")
    proton = tmp_path / "GE-Proton9-1"
    proton.mkdir()
    (proton / "proton").write_text("#!/bin/sh\n")
    cfg = _local_cfg("umu")
    cfg.runtime.tool = str(proton)
    cmd, env, _warnings = build_final_command(cfg, [])
    assert cmd == [str(umu), "/games/doom.exe"]
    assert env["PROTONPATH"] == str(proton.resolve())
    assert env["WINEPREFIX"] == str(xdg_env["data"] / "tkarcade" / "prefixes" / "local" / "Doom")


def test_prefix_overrides(xdg_env, fake_bin, tmp_path):
    fake_bin("wine")
    cfg = _local_cfg("wine")
    # The per-game dir is the base: the prefix is always a subfolder.
    cfg.runtime.prefix = str(tmp_path / "custom-prefix")
    _cmd, env, _warnings = build_final_command(cfg, [])
    assert env["WINEPREFIX"] == str(tmp_path / "custom-prefix" / "local" / "Doom")
    cfg.runtime.prefix = ""
    cfg.runtime.prefix_name = "Friendly Doom"
    _cmd, env, _warnings = build_final_command(cfg, [])
    assert env["WINEPREFIX"] == str(
        xdg_env["data"] / "tkarcade" / "prefixes" / "local" / "FriendlyDoom"
    )
    cfg.runtime.prefix = str(tmp_path / "named-override")
    cfg.runtime.prefix_name = "ignored"
    _cmd, env, _warnings = build_final_command(cfg, [])
    assert env["WINEPREFIX"] == str(tmp_path / "named-override" / "local" / "Ignored")
    cfg.runtime.prefix = ""
    cfg.runtime.prefix_name = ""
    prefs = C.load_preferences()
    prefs.prefix_base = str(tmp_path / "bases")
    C.save_preferences(prefs)
    _cmd, env, _warnings = build_final_command(cfg, [])
    # The game name derives the folder; the AppID is only the fallback.
    assert env["WINEPREFIX"] == str(tmp_path / "bases" / "local" / "Doom")


def test_wine_binary_override(xdg_env, fake_bin):
    fake_bin("wine")
    custom = fake_bin("custom-wine")
    cfg = _local_cfg("wine")
    cfg.runtime.tool = str(custom)
    cmd, _env, _warnings = build_final_command(cfg, [])
    assert cmd[0] == str(custom)


def test_wine_missing_binary_raises(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    cfg = _local_cfg("wine")
    with pytest.raises(RuntimeNotFoundError):
        build_final_command(cfg, [])


def test_native_steam_runtime_wraps_with_umu(xdg_env, fake_bin):
    umu = fake_bin("umu-run")
    cfg = _local_cfg("native", exe="/games/doom")
    cfg.runtime.steam_runtime = "sniper"
    cmd, env, _warnings = build_final_command(cfg, [])
    # A native game keeps its argv: umu only adds the passthrough runtime.
    assert cmd == [str(umu), "/games/doom"]
    assert env["PROTONPATH"] == "umu-sniper"
    assert env["GAMEID"] == "tkarcade-local-doom"
    # Nothing runs under Wine: no prefix and no graphics layer.
    assert "WINEPREFIX" not in env
    assert "STEAM_COMPAT_DATA_PATH" not in env


def test_native_steam_runtime_is_ignored_where_it_cannot_apply(xdg_env, fake_bin):
    fake_bin("umu-run")
    fake_bin("wine")
    # Steam picks the runtime of its own native games.
    steam = C.GameConfig()
    steam.general.appid = "12345"
    steam.runtime.type = "native"
    steam.general.custom_executable = "/bin/true"
    steam.runtime.steam_runtime = "sniper"
    cmd, env, _warnings = build_final_command(steam, [])
    assert "umu-run" not in " ".join(cmd)
    assert "PROTONPATH" not in env
    # A Windows build runs under its Wine/umu runtime instead.
    wine = _local_cfg("wine")
    wine.runtime.steam_runtime = "sniper"
    _cmd, env, _warnings = build_final_command(wine, [])
    assert "PROTONPATH" not in env


def test_native_steam_runtime_needs_umu(xdg_env, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    cfg = _local_cfg("native", exe="/games/doom")
    cfg.runtime.steam_runtime = "steamrt4"
    with pytest.raises(RuntimeNotFoundError):
        build_final_command(cfg, [])


def test_umu_missing_pieces_raise(fake_bin, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    cfg = _local_cfg("umu")
    with pytest.raises(RuntimeNotFoundError):  # no umu-run in PATH
        build_final_command(cfg, [])
    fake_bin("umu-run")
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    with pytest.raises(RuntimeNotFoundError):  # no Proton selected
        build_final_command(cfg, [])
    proton = tmp_path / "GE-Proton9-1"
    proton.mkdir()
    (proton / "proton").write_text("#!/bin/sh\n")
    cfg.runtime.tool = str(proton)
    cmd, _env, _warnings = build_final_command(cfg, [])
    assert cmd[0].endswith("umu-run")


def test_wine_needs_an_executable():
    cfg = _local_cfg("wine", exe="")
    with pytest.raises(GameExecutableMissingError):
        build_final_command(cfg, [])


def test_block_internet_wraps_with_unshare(monkeypatch):
    from tkarcade.backends import network

    monkeypatch.setattr(network.shutil, "which", lambda name: "/usr/bin/unshare")
    monkeypatch.setattr(
        network.subprocess,
        "run",
        lambda *a, **k: type("P", (), {"returncode": 0, "stderr": b""})(),
    )
    network.available.cache_clear()
    try:
        cmd, warnings = network.wrap_command(["/bin/true"], True)
    finally:
        network.available.cache_clear()
    assert cmd == ["unshare", "-Urn", "--", "/bin/true"]
    assert warnings == []


def test_block_internet_off_does_not_wrap(monkeypatch):
    from tkarcade.backends import network

    network.available.cache_clear()
    cmd, warnings = network.wrap_command(["/bin/true"], False)
    assert cmd == ["/bin/true"]
    assert warnings == []


def test_block_internet_unavailable_keeps_command(monkeypatch):
    from tkarcade.backends import network

    monkeypatch.setattr(network.shutil, "which", lambda name: None)
    network.available.cache_clear()
    try:
        cmd, warnings = network.wrap_command(["/bin/true"], True)
    finally:
        network.available.cache_clear()
    assert cmd == ["/bin/true"]
    assert any("Block Internet" in w for w in warnings)
