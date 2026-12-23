# pyright: strict
"""tkarcade CLI: Steam -> tkarcade %command% -> game.

Pipeline:
  resolve AppID -> load game snapshot (unconfigured games use the defaults
  template) -> nightlight disable -> pre hook -> build prefix (exe swap
  honoring environment + custom prefix + mangohud + cachy/gamemode +
  gamescope, ludusavi wrap outermost with exit-code recovery) -> run game
  -> post hook -> nightlight restore -> log (per-game <appid>.log plus a
  one-line global entry)
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import json
import logging
import logging.handlers
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import FrameType

from . import config as cfgmod
from . import graphics as graphicsmod
from . import history as histmod
from . import proton as protonmod
from . import running as runmod
from . import runtimes, xdg
from . import steam as steammod
from . import winetricks as wtmod
from .backends import audio as au_backend
from .backends import display as disp_backend
from .backends import gamemode as gm_backend
from .backends import ludusavi as lu_backend
from .backends import network as net_backend
from .backends import nightlight as nl_backend
from .backends import notify as notify_backend
from .backends import overlay as ov_backend
from .backends import prepost as pp_backend
from .backends import rtupscale as rtu_backend
from .backends import split_args
from .config import RuntimeType

log = logging.getLogger("tkarcade")


class PrefixNotFoundError(ValueError):
    """Raised when custom_prefix names a binary missing from PATH."""


class RuntimeNotSetError(ValueError):
    """Raised when a launch has no explicit (and valid) runtime type."""


class RuntimeNotFoundError(ValueError):
    """Raised when a Wine/UMU runtime or Proton install is missing."""


class GameExecutableMissingError(ValueError):
    """Raised when a Wine/UMU game has no executable configured."""


def runtime_problem(appid: str, runtime: str) -> str:
    """Explain why this runtime type cannot launch the game ("" = fine).

    The origin decides the allowed values: Steam games are proton|native,
    non-Steam (local) games are native|wine|umu. A non-Steam game never
    borrows the Steam Proton runtime; it runs through umu-run instead.
    """
    if not runtime:
        return "runtime not set: choose one in the game settings"
    steam = steammod.is_steam_id(appid)
    allowed = ("proton", "native") if steam else ("native", "wine", "umu")
    if runtime not in allowed:
        if steam:
            return f"runtime {runtime!r} is for local games; Steam games run proton or native"
        return f"runtime {runtime!r} needs a Steam AppID; local games run native, wine or umu"
    return ""


def infer_runtime(appid: str, game_cmd: list[str]) -> str:
    """Guess proton|native from a Steam %command% ("" when it cannot).

    Only numeric Steam AppIDs are inferred; local games need an explicit
    type. The standalone waitforexitandrun token is Proton's verb: the
    Steam Linux Runtime's --verb=waitforexitandrun must stay native.
    """
    if not steammod.is_steam_id(appid) or not game_cmd:
        return ""
    for token in game_cmd:
        low = token.lower()
        if low == "waitforexitandrun" or os.path.basename(low) == "proton":
            return str(RuntimeType.PROTON)
    return str(RuntimeType.NATIVE)


def effective_runtime(appid: str, cfg: cfgmod.GameConfig, game_cmd: list[str]) -> str:
    """Explicit [runtime] type, else the %command% inference ("" = unknown)."""
    return cfgmod.normalize_runtime(cfg.runtime.type) or infer_runtime(appid, game_cmd)


_GUI_ENV_KEYS = (
    "QT_QPA_PLATFORM",
    "QT_QPA_PLATFORMTHEME",
    "QT_STYLE_OVERRIDE",
    "XDG_CURRENT_DESKTOP",
    "DESKTOP_SESSION",
)


def _log_gui_env() -> None:
    """Log Qt/desktop env keys to help diagnose GUI theming issues."""
    try:
        shown = {k: os.environ.get(k, "") for k in _GUI_ENV_KEYS}
        ld = os.environ.get("LD_LIBRARY_PATH", "")
        if len(ld) > 200:
            ld = ld[:200] + "..."
        shown["LD_LIBRARY_PATH"] = ld
        log.info("gui env: %r", shown)
    except Exception:
        pass


def setup_logging(appid: str = "", verbose: bool = False) -> Path:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(name)s %(levelname)s: %(message)s",
    )
    if not appid:
        return xdg.log_file()
    try:
        target = xdg.game_log_file(appid)
        target.parent.mkdir(parents=True, exist_ok=True)
        root = logging.getLogger()
        for h in root.handlers:
            name = getattr(h, "baseFilename", "")
            if name and os.path.abspath(name) == os.path.abspath(target):
                # Already attached (e.g. --edit/--menu calls this twice):
                # don't stack a second handler writing the same file.
                h.setLevel(level)
                return target
        fh = logging.handlers.RotatingFileHandler(
            target,
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        fh.setLevel(level)
        fh.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s: %(message)s"))
        root.addHandler(fh)
        return target
    except Exception:
        return Path(f"{xdg.safe_stem(appid)}.log")


def write_global_log(
    appid: str, exit_code: int, cmd: list[str], duration: float | None = None
) -> None:
    """Append a one-line summary to the global launcher.log."""
    try:
        path = xdg.log_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        shown = shlex.join(cmd)
        if len(shown) > 300:
            shown = shown[:300] + "..."
        line = f"{stamp} appid={xdg.safe_stem(appid)} exit={exit_code}"
        if duration is not None:
            line += f" dur={max(0, int(duration))}"
        line += f" cmd={shown}\n"
        histmod.append_line(path, line)
    except Exception as e:
        log.error("cannot write global log: %s", e)


def local_run_cwd(appid: str, cfg: cfgmod.GameConfig) -> str | None:
    """Working directory for local games: the executable's own folder.

    A valid launch_cwd override wins. None means inherit (all Steam
    launches and path-less commands).
    """
    if steammod.is_steam_id(appid):
        return None
    override = os.path.expanduser((cfg.general.launch_cwd or "").strip())
    if override:
        if Path(override).is_dir():
            return override
        log.warning("launch_cwd is not a directory, ignoring: %r", override)
    exe = os.path.expanduser((cfg.general.custom_executable or "").strip())
    if exe and Path(exe).is_file():
        return str(Path(exe).parent) or None
    return None


def proton_log_dir(appid: str) -> Path:
    """Directory for PROTON_LOG output of one game (created at launch)."""
    safe = xdg.safe_stem((appid or "").strip())
    return xdg.games_log_dir() / safe / "proton"


#: A planted skip file suppresses the pre-launch menu once (Play button,
#: tray and context menu launch straight through Steam).
MENU_SKIP_TTL = 300


def menu_skip_path(appid: str) -> Path:
    """Sentinel file consumed by the next launch of this game."""
    return xdg.app_state_dir() / f"skip-menu-{xdg.safe_stem(appid)}.once"


def plant_menu_skip(appid: str) -> None:
    """Ask the next launch to skip the pre-launch menu (best effort)."""
    try:
        path = menu_skip_path(appid)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("1", encoding="utf-8")
    except OSError as e:
        log.warning("cannot plant menu skip: %s", e)


def consume_menu_skip(appid: str) -> bool:
    """Use up a planted menu skip; False when absent or stale."""
    path = menu_skip_path(appid)
    try:
        fresh = time.time() - path.stat().st_mtime < MENU_SKIP_TTL
    except OSError:
        return False
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass
    return fresh


def swap_proton_executable(game_cmd: list[str], custom: str) -> list[str]:
    """Swap exe inside Proton prefix. Keeps the Proton verb.

    - if 'waitforexitandrun' (Steam's real verb) or 'run' is found,
      replace the next token
    - elif '--' found, replace token after '--'
    - elif empty game_cmd, return [custom]
    - else return game_cmd unchanged + warning handled by caller
    """
    custom = (custom or "").strip()
    if not custom:
        return game_cmd
    if not game_cmd:
        return [custom]
    out = list(game_cmd)
    for marker in ("waitforexitandrun", "run"):
        if marker in out:
            i = out.index(marker)
            if i + 1 < len(out):
                out[i + 1] = custom
                return out
    if "--" in out:
        i = out.index("--")
        if i + 1 < len(out):
            out[i + 1] = custom
            return out
    return out


def swap_native_executable(game_cmd: list[str], custom: str) -> list[str]:
    """Replace argv[0], keeping arguments. Used for native Linux games."""
    custom = (custom or "").strip()
    if not custom:
        return game_cmd
    if not game_cmd:
        return [custom]
    return [custom, *game_cmd[1:]]


class _RuntimePaths(TypedDict):
    prefix: Path | None
    wine: str | None
    proton: runtimes.ProtonInstall | None
    prefs: cfgmod.Preferences


def _runtime_paths(
    cfg: cfgmod.GameConfig, environment: str = "", prepare: bool = True
) -> _RuntimePaths:
    """Resolved Wine/UMU paths: prefix, wine binary, Proton install, prefs.

    ``runtime.tool`` is one key whose meaning depends on the environment:
    the Wine executable for ``wine``, the umu ``PROTONPATH`` for ``umu``
    (both fall back to the preferences) and a Steam compat tool name for
    ``proton`` (read by Steam, not here). ``prepare=False`` keeps the
    lookup read-only (no prefix migration).
    """
    prefs = cfgmod.load_preferences()
    appid = cfg.general.appid.strip()
    tool = cfg.runtime.tool.strip()
    wine = None
    proton = None
    if environment == "wine":
        wine = runtimes.wine_binary(tool or prefs.wine_default, prefs.wine_versions)
    elif environment == "umu":
        proton = runtimes.find_proton(tool)
    target = cfgmod.prefix_target(appid, cfg, prefs, migrate=prepare)
    return {
        "prefix": target.container if target is not None else None,
        "wine": wine,
        "proton": proton,
        "prefs": prefs,
    }


def _local_argv(cfg: cfgmod.GameConfig, game_cmd: list[str]) -> list[str]:
    """Local Windows argv: [runtime, exe, %command% args, launch args]."""
    custom = os.path.expanduser(cfg.general.custom_executable.strip())
    exe = custom or (game_cmd[0] if game_cmd else "")
    if not exe:
        raise GameExecutableMissingError("no executable configured for this game")
    tail = list(game_cmd[1:]) if game_cmd and not custom else []
    return [exe, *tail]


def _wrap_local_runtime(cmd: list[str], environment: str, runtime: _RuntimePaths) -> list[str]:
    """Prefix a local Windows argv with wine or umu-run, or abort loudly."""
    if environment == "wine":
        wine = runtime.get("wine") or ""
        if not wine:
            raise RuntimeNotFoundError(
                "wine binary not found: set it in Preferences or pick a wine path"
            )
        return [wine, *cmd]
    umu = shutil.which("umu-run")
    if not umu:
        raise RuntimeNotFoundError("umu-run not found in PATH: install umu-launcher (or pick wine)")
    if runtime.get("proton") is None:
        raise RuntimeNotFoundError("umu needs a Proton install: choose one in the game settings")
    return [umu, *cmd]


def _wrap_steam_runtime(cmd: list[str], steam_runtime: str) -> list[str]:
    """Run a local native game inside its Steam Linux Runtime, or abort loudly.

    umu builds a passthrough compatibility tool for native apps, so the game
    keeps its own argv; the runtime itself is downloaded by umu on first use.
    """
    if not steam_runtime:
        return cmd
    umu = shutil.which("umu-run")
    if not umu:
        raise RuntimeNotFoundError(
            "umu-run not found in PATH: install umu-launcher (needed for the Steam Linux Runtime)"
        )
    return [umu, *cmd]


def _game_argv(
    cfg: cfgmod.GameConfig,
    game_cmd: list[str],
    environment: str,
    runtime: _RuntimePaths | None = None,
    steam_runtime: str = "",
) -> tuple[list[str], list[str]]:
    """Game argv: custom executable swapped in, plus configured launch args."""
    warnings: list[str] = []
    custom = os.path.expanduser(cfg.general.custom_executable.strip())
    if environment == "native":
        cmd = swap_native_executable(list(game_cmd), custom)
        cmd = _wrap_steam_runtime(cmd, steam_runtime)
    elif environment == "proton":
        cmd = swap_proton_executable(list(game_cmd), custom)
        if custom and game_cmd and custom not in cmd:
            warnings.append(
                "custom_executable set but no 'run'/'--' marker found; keeping original command"
            )
    else:
        cmd = _local_argv(cfg, game_cmd)
        assert runtime is not None  # build_final_command sets it for wine/umu
        cmd = _wrap_local_runtime(cmd, environment, runtime)
    extra_args = (cfg.general.launch_args or "").strip()
    if extra_args:
        # split_args never raises: unbalanced quotes fall back to plain
        # whitespace splitting, so a config typo cannot abort the launch.
        cmd = [*cmd, *split_args(extra_args)]
    return cmd, warnings


def _apply_custom_prefix(cmd: list[str], prefix: str) -> list[str]:
    """Wrap the command with the custom prefix, or abort loudly.

    Innermost wrapper: it holds the executable directly (e.g. zink-run),
    inside mangohud/gamemode/gamescope/wrap. Unlike the others this one
    cannot be skipped.
    """
    if not prefix:
        return cmd
    parts = split_args(prefix)
    if parts and not shutil.which(parts[0]):
        raise PrefixNotFoundError(f"custom_prefix binary not found in PATH: {parts[0]!r}")
    return parts + cmd


def _apply_fps_cap(cmd: list[str], cfg: cfgmod.GameConfig) -> tuple[list[str], list[str]]:
    """Cap FPS through libstrangle when MangoHud (which caps itself) is off."""
    fps = max(0, int(cfg.mangohud.fps_limit or 0))
    if fps <= 0 or cfg.mangohud.enable:
        return cmd, []
    if shutil.which("strangle"):
        return ["strangle", str(fps), *cmd], ["MangoHud disabled: FPS capped via libstrangle"]
    return cmd, ["fps_limit set but MangoHud is disabled; ignoring"]


def _apply_idle_inhibit(cmd: list[str], cfg: cfgmod.GameConfig) -> tuple[list[str], list[str]]:
    """Wrap with systemd-inhibit (idle only: logind grants no sleep lock)."""
    if not cfg.session.inhibit_idle:
        return cmd, []
    if not shutil.which("systemd-inhibit"):
        return cmd, ["systemd-inhibit not found, skipping idle inhibitor"]
    why = cfg.general.appid.strip() or "game"
    wrapped = ["systemd-inhibit", "--what=idle", "--who=TKArcade", f"--why={why}", "--", *cmd]
    return wrapped, []


def _apply_wrappers(
    cmd: list[str], cfg: cfgmod.GameConfig, wrap_rc_file: str
) -> tuple[list[str], list[str]]:
    """Layer the enabled wrappers inner (mangohud) to outer (ludusavi)."""
    warnings: list[str] = []
    # Network isolation is innermost: the game loses the network, while
    # the Ludusavi wrap (outermost) keeps its own for cloud backup.
    cmd, w = net_backend.wrap_command(cmd, cfg.network.block_internet)
    warnings += w
    cmd, w = ov_backend.apply_mangohud(cmd, cfg.mangohud.enable, cfg.mangohud.args)
    warnings += w
    cmd, w = rtu_backend.apply(cmd, cfg.rtupscale.enable, cfg.rtupscale.args)
    warnings += w
    cmd, w = gm_backend.prefix(
        cmd, cfg.gamemode.feral_gamemode, cfg.gamemode.cachyos_game_performance
    )
    warnings += w
    cmd, w = ov_backend.apply_gamescope(cmd, cfg.gamescope.enable, cfg.gamescope.args)
    warnings += w
    cmd, w = _apply_idle_inhibit(cmd, cfg)
    warnings += w
    # ludusavi wrap outermost: restore runs before everything, backup --gui
    # after the whole stack (e.g. gamescope) exits so dialogs stay visible.
    # wrap_rc_file recovers the real game exit code that wrap masks with 0.
    cmd, w = lu_backend.wrap_command(
        cmd,
        name_override=lu_backend.effective_name(
            cfg.appid, cfg.ludusavi.name_override, cfg.general.name
        ),
        enabled=cfg.ludusavi.enable,
        restore=cfg.ludusavi.restore,
        backup=cfg.ludusavi.backup,
        use_gui=cfg.ludusavi.use_gui,
        rc_file=wrap_rc_file,
    )
    warnings += w
    return cmd, warnings


def _force_xwayland(env: dict[str, str]) -> list[str]:
    """Force XWayland for rt-upscaler (it only handles X11/XWayland windows)."""
    was_wayland = env.get("PROTON_ENABLE_WAYLAND", "").strip() == "1"
    env["PROTON_ENABLE_WAYLAND"] = "0"
    if was_wayland:
        return ["rt-upscaler needs XWayland: overriding PROTON_ENABLE_WAYLAND=1 with 0"]
    return []


def _debug_env(env: dict[str, str], cfg: cfgmod.GameConfig, environment: str) -> None:
    """PROTON_LOG / PROTON_LOG_DIR / WINEDEBUG toggles."""
    if cfg.debug.proton_log and environment in ("proton", "umu"):
        env["PROTON_LOG"] = "1"
        env["PROTON_LOG_DIR"] = os.fspath(proton_log_dir(cfg.general.appid))
    winedebug = cfg.debug.winedebug.strip()
    if winedebug:
        env["WINEDEBUG"] = winedebug


def _steam_runtime_for(cfg: cfgmod.GameConfig, environment: str) -> str:
    """Configured Steam Linux Runtime, only where it applies (else "").

    Steam brings its own runtime for Steam games, and a Windows build runs
    under Wine/umu: the field only means something for a local native game.
    """
    if environment != "native":
        return ""
    appid = cfg.general.appid.strip()
    if appid and steammod.is_steam_id(appid):
        return ""
    return cfgmod.normalize_steam_runtime(cfg.runtime.steam_runtime)


def _steam_runtime_env(env: dict[str, str], cfg: cfgmod.GameConfig, steam_runtime: str) -> None:
    """PROTONPATH/GAMEID for a local native game inside a Steam Linux Runtime.

    umu's passthrough tool takes the runtime name from PROTONPATH and GAMEID
    only names the dir umu keeps for the run: no WINEPREFIX, and no graphics
    layer, because the game itself is native.
    """
    if not steam_runtime:
        return
    env["PROTONPATH"] = f"umu-{steam_runtime}"
    env["GAMEID"] = f"tkarcade-{cfg.general.appid.strip() or 'native'}"


def _local_runtime_env(
    env: dict[str, str],
    cfg: cfgmod.GameConfig,
    environment: str,
    runtime: _RuntimePaths,
    prepare: bool = True,
) -> list[str]:
    """WINEPREFIX, PROTONPATH and graphics-layer env for a Wine/umu run."""
    warnings: list[str] = []
    # WINEPREFIX: per-game base, else <prefix_base>/<stem>.
    prefix_path = runtime["prefix"]
    if prefix_path is not None:
        env["WINEPREFIX"] = str(prefix_path)
    proton = runtime.get("proton")
    if environment == "umu" and proton is not None:
        env["PROTONPATH"] = str(proton.path)
    # umu runs a Proton that already ships DXVK and vkd3d: [graphics]
    # is ignored there, and the all-off call only neutralizes a layer
    # an earlier install copied into that prefix.
    if prefix_path is not None:
        layer_env, w = graphicsmod.launch_env(
            prefix_path,
            cfg.graphics.dxvk if environment == "wine" else False,
            cfg.graphics.vkd3d if environment == "wine" else "",
            runtime.get("prefs"),
            cfg.graphics.dxvk_version if environment == "wine" else "",
            cfg.graphics.vkd3d_version if environment == "wine" else "",
            prepare=prepare,
        )
        warnings += w
        for key, value in layer_env.items():
            if key in env:
                warnings.append(
                    f"{key} is set by the game environment; graphics layer override skipped"
                )
                continue
            env[key] = value
    return warnings


def _build_env(
    cfg: cfgmod.GameConfig,
    environment: str,
    runtime: _RuntimePaths | None = None,
    steam_runtime: str = "",
    prepare: bool = True,
) -> tuple[dict[str, str], list[str]]:
    """Environment for the game: config vars, wrapper bits, debug toggles."""
    warnings: list[str] = []
    env = dict(cfg.env.vars)
    mh_env, w = ov_backend.mangohud_env(cfg.mangohud.config_file)
    warnings += w
    env.update(mh_env)
    if cfg.rtupscale.enable:
        warnings += _force_xwayland(env)
    _debug_env(env, cfg, environment)
    _steam_runtime_env(env, cfg, steam_runtime)
    if environment == "proton":
        target = (
            cfgmod.prefix_target(cfg.general.appid, cfg) if cfg.runtime.prefix.strip() else None
        )
        if target is not None and "STEAM_COMPAT_DATA_PATH" not in env:
            env["STEAM_COMPAT_DATA_PATH"] = str(target.container)
    elif environment in ("wine", "umu") and runtime:
        warnings += _local_runtime_env(env, cfg, environment, runtime, prepare=prepare)
    fps = max(0, int(cfg.mangohud.fps_limit or 0))
    if cfg.mangohud.enable and fps > 0:
        prior = env.get("MANGOHUD_CONFIG", "").strip()
        env["MANGOHUD_CONFIG"] = f"{prior},fps_limit={fps}" if prior else f"fps_limit={fps}"
    return env, warnings


def build_final_command(
    cfg: cfgmod.GameConfig,
    game_cmd: list[str],
    wrap_rc_file: str = "",
    runtime_type: str = "",
    prepare: bool = True,
) -> tuple[list[str], dict[str, str], list[str]]:
    """Assemble the launch argv and extra environment for one game.

    `runtime_type` overrides the config type (the launcher passes the
    inferred Steam runtime); raises RuntimeNotSetError when both are empty.
    With `prepare=False` the result is read-only: no prefix migration and
    no graphics layer files are installed (Preview Launch / --dry-run).
    """
    environment = runtime_type or cfgmod.normalize_runtime(cfg.runtime.type)
    if not environment:
        raise RuntimeNotSetError("runtime not set")
    runtime = (
        _runtime_paths(cfg, environment, prepare=prepare)
        if environment in ("wine", "umu")
        else None
    )
    steam_runtime = _steam_runtime_for(cfg, environment)
    cmd, warnings = _game_argv(cfg, game_cmd, environment, runtime, steam_runtime)
    cmd = _apply_custom_prefix(cmd, cfg.general.custom_prefix.strip())
    cmd, w = _apply_fps_cap(cmd, cfg)
    warnings += w
    cmd, w = _apply_wrappers(cmd, cfg, wrap_rc_file)
    warnings += w
    env, w = _build_env(cfg, environment, runtime, steam_runtime, prepare=prepare)
    warnings += w
    return cmd, env, warnings


def _new_wrap_rc_file(appid: str) -> str:
    """Reserve a sentinel path where the wrap shim writes the game exit code."""
    d = xdg.app_state_dir()
    d.mkdir(parents=True, exist_ok=True)
    fd, path = tempfile.mkstemp(
        prefix=f"tkarcade-{xdg.safe_stem(appid)}-", suffix=".rc", dir=str(d)
    )
    os.close(fd)
    return path


def _wrap_sentinel(appid: str, cfg: cfgmod.GameConfig, dry_run: bool) -> str:
    """The wrap exit-code path; read-only modes never create a file."""
    active = bool(cfg.ludusavi.enable and (cfg.ludusavi.restore or cfg.ludusavi.backup))
    if not active:
        return ""
    if dry_run:
        return str(xdg.app_state_dir() / f"preview-{xdg.safe_stem(appid)}.rc")
    return _new_wrap_rc_file(appid)


def _remove_wrap_rc_file(path: str) -> None:
    if path:
        try:
            Path(path).unlink(missing_ok=True)
        except Exception:
            pass


def _read_wrap_rc_file(path: str, fallback: int) -> int:
    """Read the game exit code captured by the wrap shim, else fallback."""
    try:
        code = int(Path(path).read_text(encoding="utf-8").strip().split()[0])
        if 0 <= code <= 255:
            return code
        log.warning("wrap exit-code file out of range: %r", code)
    except Exception as e:
        log.warning("could not read wrap exit-code file, using wrap code: %s", e)
    return fallback


def active_wrappers(cfg: cfgmod.GameConfig) -> list[str]:
    """Enabled wrappers/add-ons, innermost first, for summaries and menus."""
    rules = (
        ("GameMode", cfg.gamemode.feral_gamemode),
        ("game-performance", cfg.gamemode.cachyos_game_performance),
        ("Gamescope", cfg.gamescope.enable),
        ("MangoHud", cfg.mangohud.enable),
        ("RT Upscaler", cfg.rtupscale.enable),
        ("Ludusavi", cfg.ludusavi.enable and (cfg.ludusavi.restore or cfg.ludusavi.backup)),
        ("Night Light", cfg.nightlight.disable_during_game),
        ("Block Internet", cfg.network.block_internet),
        ("Idle Inhibit", cfg.session.inhibit_idle),
        ("Fresh Prefix", cfg.runtime.fresh_prefix),
    )
    return [label for label, enabled in rules if enabled]


def notify_launch(appid: str, cfg: cfgmod.GameConfig, game_cmd: list[str]) -> tuple[str, str]:
    """Send the transient game-start summary. Returns (name, icon) for reuse."""
    environment = effective_runtime(appid, cfg, game_cmd) or str(RuntimeType.PROTON)
    wrappers = active_wrappers(cfg)
    names = {a: n for a, n in steammod.list_games()}
    names.update(steammod.local_names())
    proton_display = ""
    runtime = None
    if environment == "proton":
        proton_display = protonmod.tool_display(appid)
    elif environment == "native":
        # Our own runtime choice first (a local game inside umu); Steam's
        # wrapper is only visible in the argv it builds.
        steam_runtime = _steam_runtime_for(cfg, environment)
        if steam_runtime:
            runtime = cfgmod.steam_runtime_label(steam_runtime)
        else:
            runtime = protonmod.native_runtime(game_cmd)
    elif environment == "wine":
        wine = _runtime_paths(cfg, "wine")["wine"]
        runtime = os.path.basename(wine) if wine else "wine"
    elif environment == "umu":
        install = _runtime_paths(cfg, "umu")["proton"]
        proton_display = f"Proton via umu ({install.name})" if install else "Proton via umu"
    icon_path = steammod.find_game_icon(appid)
    icon = str(icon_path) if icon_path else ""
    name = names.get(appid, appid)
    title, body = notify_backend.launch_summary(
        appid=appid,
        name=names.get(appid, ""),
        runtime_type=environment,
        wrappers=wrappers,
        custom_executable=cfg.general.custom_executable,
        proton_display=proton_display,
        runtime=runtime,
        proton_log=cfg.debug.proton_log,
    )
    notify_backend.send(title, body, icon=icon, expire_ms=5000)
    return name, icon


def _config_prefix_issues(appid: str) -> list[tuple[str, str]]:
    """Raw-TOML read and load problems ([] when the config is fine)."""
    import tomllib

    path = cfgmod.game_file(appid)
    if path.exists():
        try:
            with path.open("rb") as f:
                tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError) as e:
            return [("error", f"{appid}: invalid TOML ({e}); built-in defaults apply")]
    try:
        cfgmod.load(appid)
    except cfgmod.ConfigVersionError as e:
        return [("error", f"{appid}: config needs a newer TKArcade ({e})")]
    return []


def _missing_exe(appid: str, label: str, command: str, run_in_shell: bool = False) -> str | None:
    """The "not found" issue for a hook/prefix command, or None when it resolves."""
    if run_in_shell:
        # The shell resolves builtins, variables and chained commands.
        return None
    parts = split_args(command)
    if not parts:
        return None
    first = parts[0]
    if shutil.which(first) or Path(first).is_file():
        return None
    return f"{appid}: {label} not found: {first}"


def _environment_issues(appid: str, eff: cfgmod.GameConfig) -> list[tuple[str, str]]:
    """Unset or origin-invalid environment (no command here to infer from)."""
    problem = runtime_problem(appid, cfgmod.normalize_runtime(eff.runtime.type))
    return [("error", f"{appid}: {problem}")] if problem else []


def _runtime_issues(appid: str, eff: cfgmod.GameConfig) -> list[tuple[str, str]]:
    """Missing Wine/UMU pieces for local Windows games (the launch would exit 14)."""
    environment = cfgmod.normalize_runtime(eff.runtime.type)
    steam_runtime = _steam_runtime_for(eff, environment)
    if steam_runtime:
        # A missing runtime is not an issue: umu downloads it on first use.
        if shutil.which("umu-run"):
            return []
        return [("error", f"{appid}: umu-run not found in PATH (the Steam Linux Runtime needs it)")]
    if environment not in ("wine", "umu"):
        return []
    prefs = cfgmod.load_preferences()
    if environment == "wine":
        wine = runtimes.wine_binary(eff.runtime.tool or prefs.wine_default, prefs.wine_versions)
        return [] if wine else [("error", f"{appid}: wine binary not found (see Preferences)")]
    issues: list[tuple[str, str]] = []
    if not shutil.which("umu-run"):
        issues.append(("error", f"{appid}: umu-run not found in PATH (install umu-launcher)"))
    if runtimes.find_proton(eff.runtime.tool) is None:
        issues.append(
            ("error", f"{appid}: umu needs a Proton install (set it in the game settings)")
        )
    return issues


def _graphics_issue(appid: str, eff: cfgmod.GameConfig) -> list[tuple[str, str]]:
    """Enabled graphics layers without an installed version to copy."""
    # Only a plain Wine prefix takes the layers: umu and Proton ship their
    # own DXVK/vkd3d, so [graphics] is ignored for those environments.
    if cfgmod.normalize_runtime(eff.runtime.type) != "wine":
        return []
    kinds = graphicsmod.enabled_kinds(eff.graphics.dxvk, eff.graphics.vkd3d)
    if not kinds:
        return []
    prefs = cfgmod.load_preferences()
    issues: list[tuple[str, str]] = []
    for kind in kinds:
        game_version = eff.graphics.dxvk_version if kind == "dxvk" else eff.graphics.vkd3d_version
        selected = graphicsmod.selected_version(kind, prefs, game_version)
        if not str(game_version or "").strip() and runtimes.pick_graphics(kind, selected) is None:
            # The layer default vanished: the launch uses the newest one.
            selected = ""
        if runtimes.pick_graphics(kind, selected) is None:
            if selected:
                issues.append(
                    (
                        "warning",
                        f"{appid}: graphics layer {kind!r} version {selected!r} is not installed",
                    )
                )
            else:
                issues.append(
                    ("warning", f"{appid}: graphics layer {kind!r} has no installed version")
                )
    return issues


def _exe_issues(appid: str, eff: cfgmod.GameConfig) -> list[tuple[str, str]]:
    """Hook, custom prefix and custom executable binaries that are missing."""
    issues: list[tuple[str, str]] = []
    # A failed pre hook aborts (exit 12); the post hook only notifies.
    for label, command, severity, shell in (
        ("pre_command", eff.pre_post.pre_command, "error", eff.pre_post.run_in_shell),
        ("post_command", eff.pre_post.post_command, "warning", eff.pre_post.run_in_shell),
        ("custom_prefix", eff.general.custom_prefix, "error", False),
    ):
        issue = _missing_exe(appid, label, command, shell)
        if issue:
            issues.append((severity, issue))
    custom = os.path.expanduser(eff.general.custom_executable.strip())
    if custom and not shutil.which(custom) and not Path(custom).is_file():
        issues.append(("error", f"{appid}: custom_executable not found: {custom}"))
    return issues


def missing_install(appid: str) -> bool:
    """True when the game's files are gone: Steam entry/folder or local binary."""
    if steammod.is_steam_id(appid):
        # Without a Steam root the install state cannot be checked.
        return bool(steammod.steam_roots()) and steammod.install_dir(appid) is None
    try:
        eff = cfgmod.load_effective(appid)
    except Exception:
        return False
    custom = os.path.expanduser(eff.general.custom_executable.strip())
    return bool(custom) and not shutil.which(custom) and not Path(custom).is_file()


def _install_issue(appid: str) -> str | None:
    """Steam game no longer present in a library (uninstalled or moved)."""
    if not steammod.is_steam_id(appid) or not missing_install(appid):
        return None
    return f"{appid}: game is not installed in Steam (appmanifest or install folder missing)"


def _display_issue(appid: str, eff: cfgmod.GameConfig) -> str | None:
    """Invalid display mode string, or None when it is absent/parsable."""
    mode = eff.display.mode.strip()
    if mode and disp_backend.parse_mode(mode) is None:
        return f"{appid}: invalid display mode {mode!r}; use WIDTHxHEIGHT[@RATE]"
    return None


def _mangohud_config_issue(appid: str, path: str) -> str | None:
    """Missing MangoHud config file, or None when it is absent/found."""
    if path and ov_backend.mangohud_config_path(path) is None:
        return f"{appid}: MangoHud config not found: {path}"
    return None


def _tool_issues(appid: str, eff: cfgmod.GameConfig) -> list[tuple[str, str]]:
    """Enabled wrappers whose binary (or MangoHud config) is missing."""
    issues: list[tuple[str, str]] = []
    checks = (
        (eff.gamemode.feral_gamemode, "gamemoderun", "gamemoderun not found (Feral GameMode on)"),
        (
            eff.gamemode.cachyos_game_performance,
            "game-performance",
            "game-performance not found (CachyOS tweak on)",
        ),
        (eff.gamescope.enable, "gamescope", "gamescope not found (enabled)"),
        (eff.mangohud.enable, "mangohud", "mangohud not found (enabled)"),
    )
    for enabled, tool, note in checks:
        if enabled and not shutil.which(tool):
            issues.append(("warning", f"{appid}: {note}"))
    mh_issue = _mangohud_config_issue(appid, eff.mangohud.config_file)
    if mh_issue:
        issues.append(("warning", mh_issue))
    if eff.ludusavi.enable and not lu_backend.find()[0]:
        issues.append(("warning", f"{appid}: ludusavi not found (enabled)"))
    if (
        eff.ludusavi.enable
        and not eff.ludusavi.use_gui
        and (eff.ludusavi.backup or eff.ludusavi.restore)
        and lu_backend.cloud_sync_active()
    ):
        issues.append(
            (
                "warning",
                f"{appid}: ludusavi cloud sync is on; with the GUI off, "
                "restore/backup conflicts will not prompt",
            )
        )
    return issues


def validate_issues(appid: str) -> list[tuple[str, str]]:
    """Validation issues with severity: error blocks or misapplies, warning degrades."""
    prefix = _config_prefix_issues(appid)
    if prefix:
        return prefix
    eff = cfgmod.load_effective(appid)  # what would actually launch
    issues: list[tuple[str, str]] = []
    install_issue = _install_issue(appid)
    if install_issue:
        issues.append(("error", install_issue))
    issues += _environment_issues(appid, eff)
    issues += _runtime_issues(appid, eff)
    issues += _graphics_issue(appid, eff)
    issues += _exe_issues(appid, eff)
    if eff.network.block_internet and not net_backend.available():
        issues.append(
            (
                "error",
                f"{appid}: block_internet is on but unprivileged network namespaces "
                "are unavailable",
            )
        )
    display_issue = _display_issue(appid, eff)
    if display_issue:
        issues.append(("warning", display_issue))
    issues += _tool_issues(appid, eff)
    return issues


def validate_game(appid: str) -> list[str]:
    """Check one game's config and helper binaries. Returns issue strings."""
    return [message for _severity, message in validate_issues(appid)]


def validate_notes(appid: str) -> list[str]:
    """Informational notes for one game: never count as issues, exit 17 stays."""
    try:
        eff = cfgmod.load_effective(appid)
    except Exception:
        return []
    steam_runtime = _steam_runtime_for(eff, cfgmod.normalize_runtime(eff.runtime.type))
    if not steam_runtime or runtimes.steam_runtime_installed(steam_runtime):
        return []
    return [
        f"{appid}: {cfgmod.steam_runtime_label(steam_runtime)} is not installed yet; "
        "umu downloads it on the first launch"
    ]


def cmd_validate(appids: list[str]) -> int:
    """Print a validation report. Returns 0 when clean, else 17."""
    if not steammod.steam_roots() and any(steammod.is_steam_id(a) for a in appids):
        print("global: no Steam installation found")
    problems = 0
    for appid in appids:
        for issue in validate_game(appid):
            print(issue)
            problems += 1
        for note in validate_notes(appid):
            print(f"{note} (note)")
    if problems:
        print(f"{problems} issue(s) found")
        return 17
    print("all clear")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="tkarcade",
        description="Steam and local game launch wrapper. Use in Steam as: tkarcade %command%",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="exit codes:\n"
        "  0   ok: game ran (its own code), or menu/editor exited\n"
        "      without launching\n"
        "  10  Game ID not resolved\n"
        "  11  empty game command\n"
        "  12  pre-launch hook failed\n"
        "  13  game executable not found\n"
        "  14  custom prefix or runtime binary not found\n"
        "  15  display needed but missing\n"
        "  16  export/import failed\n"
        "  17  validation issues found\n"
        "  18  runtime not set (local games) or invalid for this game",
    )
    p.add_argument(
        "--game-id",
        dest="appid",
        default="",
        help="Game ID, e.g. steam-570 or local-doom (else STEAMAPPID env)",
    )
    p.add_argument("--dry-run", action="store_true", help="print final command, do not run")
    p.add_argument("--list", action="store_true", help="list configured/detected games and exit")
    p.add_argument(
        "--validate",
        action="store_true",
        help="check configs and helper binaries, exit 17 on issues",
    )
    p.add_argument(
        "--export", default="", metavar="FILE", help="export configs to a tar.gz and exit"
    )
    p.add_argument(
        "--import",
        dest="import_file",
        default="",
        metavar="FILE",
        help="import configs from a tar.gz and exit",
    )
    p.add_argument(
        "--edit",
        action="store_true",
        help="open the game settings dialog (needs a display); "
        "takes an optional positional Game ID, otherwise shows a game picker",
    )
    p.add_argument(
        "--menu",
        action="store_true",
        help="show the pre-launch menu before starting the game "
        "(needs a display; launches directly without one); "
        "takes an optional positional Game ID like --edit",
    )
    p.add_argument("--verbose", action="store_true", help="debug logging to the per-game log")
    p.add_argument("--version", action="store_true", help="print the version and exit")
    p.add_argument(
        "--play",
        default="",
        metavar="ID",
        help="launch a game by ID like the GUI Play button and exit (local/itch "
        "directly, Steam via the client)",
    )
    p.add_argument(
        "--terminate",
        nargs="?",
        const="",
        default=None,
        metavar="ID",
        help="ask the running game (all running games without ID) to stop and exit",
    )
    p.add_argument(
        "--status",
        action="store_true",
        help="print running games and their launcher PIDs as JSON and exit",
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--gui", action="store_true", help="open the settings GUI and exit")
    mode.add_argument(
        "--cli",
        action="store_true",
        help="never open the GUI, even without a command (for scripts)",
    )
    p.add_argument(
        "command", nargs=argparse.REMAINDER, help="game command (after -- or %%command%%)"
    )
    return p.parse_args(argv)


def _has_display() -> bool:
    """True when a display server looks reachable for GUI work."""
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _has_cli_action(args: argparse.Namespace) -> bool:
    """True when flags already determine non-GUI behavior."""
    return bool(
        args.list
        or args.validate
        or args.export
        or args.import_file
        or args.version
        or bool(args.play)
        or args.terminate is not None
        or args.status
        or args.dry_run
        or args.edit
        or args.menu
    )


def _run_gui() -> int:
    try:
        from .gui.kirigami_app import main as gui_main
    except ImportError:
        print("tkarcade: GUI needs PySide6 installed", file=sys.stderr)
        return 15
    return gui_main()


def peel_display_appid(game_cmd: list[str], known: set[str] | None = None) -> tuple[str, list[str]]:
    """Split a lone positional AppID off an --edit/--menu command line.

    Returns (appid, remaining_cmd). A single bare token qualifies when it
    is all digits (a Steam AppID) or names a configured game (a local id
    like ``local-<slug>``, passed in ``known``); anything else stays a game
    command, so real commands are never affected.
    """
    if len(game_cmd) == 1 and (game_cmd[0].isdigit() or game_cmd[0] in (known or ())):
        return game_cmd[0], []
    return "", list(game_cmd)


# Path fragments that, when present in LD_LIBRARY_PATH or LD_PRELOAD
# entries, mark them as Steam pollution: runtime paths break Qt theme
# plugin loading, and the overlay renderer breaks Qt Quick's OpenGL
# context creation. Filtered out for GUI child processes.
_STEAM_LIB_MARKERS = (
    "steam-runtime",
    "ubuntu12_32",
    "ubuntu12_64",
    "gameoverlayrenderer",
    ".local/share/Steam",
)


def clean_gui_env(env: dict[str, str]) -> dict[str, str]:
    """Copy env minus Steam library and overlay paths (pure, testable)."""
    env = dict(env)
    ld = env.get("LD_LIBRARY_PATH", "")
    if ld:
        kept = [p for p in ld.split(":") if p and not any(m in p for m in _STEAM_LIB_MARKERS)]
        if kept:
            env["LD_LIBRARY_PATH"] = ":".join(kept)
        else:
            env.pop("LD_LIBRARY_PATH", None)
    preload = env.get("LD_PRELOAD", "")
    if preload:
        kept = [
            p
            for p in preload.replace(":", " ").split()
            if p and not any(m in p for m in _STEAM_LIB_MARKERS)
        ]
        if kept:
            env["LD_PRELOAD"] = ":".join(kept)
        else:
            env.pop("LD_PRELOAD", None)
    return env


def _editor_cmd(
    appid: str,
    for_menu: bool,
    can_launch: bool,
    first_run: bool = False,
    runtime: str = "",
) -> list[str]:
    """Command line for the child settings editor (menu or first run)."""
    cmd = [sys.executable, "-m", "tkarcade.gui.edit"]
    if (appid or "").strip():
        cmd += ["--game-id", appid.strip()]
    else:
        cmd += ["--pick"]
    cmd += ["--can-launch" if can_launch else "--no-can-launch"]
    if for_menu:
        cmd.append("--menu")
    if first_run:
        cmd.append("--first-run")
        if runtime:
            cmd += ["--runtime", runtime]
    return cmd


def _parse_editor_output(stdout: str, appid: str) -> tuple[str, str] | None:
    """Parse the child's JSON line; None means the launch is cancelled."""
    try:
        data = json.loads(stdout.strip().splitlines()[-1])
        outcome = str(data.get("outcome", "cancelled"))
        picked = str(data.get("appid", "") or appid)
    except (ValueError, IndexError, AttributeError) as e:
        log.error("settings editor sent bad output (%s); launch cancelled", e)
        return None
    if outcome not in ("launch", "saved", "cancelled"):
        log.error("settings editor sent bad outcome %r; launch cancelled", outcome)
        return None
    return outcome, picked


def run_editor_menu(
    appid: str,
    for_menu: bool = False,
    can_launch: bool = True,
    first_run: bool = False,
    runtime: str = "",
) -> tuple[str, str]:
    """Open the settings editor (menu or first-run prompt) in a child.

    Returns (outcome, appid). Outcomes: 'launch', 'saved', 'cancelled',
    'crashed' or 'unavailable' (no PySide6/display, or the child could
    not be spawned). A crash is not a user decision; callers decide
    whether it blocks the launch. `first_run` shows the not-configured
    prompt with `runtime` preselected. The child is `python -m
    tkarcade.gui.edit`, which prints the single JSON line read here (see
    that module for the protocol); it runs with a sanitized environment
    (clean_gui_env) because Steam's LD_LIBRARY_PATH and LD_PRELOAD break
    Qt theme loading and Quick's OpenGL context creation.
    """
    cmd = _editor_cmd(appid, for_menu, can_launch, first_run, runtime)
    try:
        proc = subprocess.run(
            cmd, env=clean_gui_env(dict(os.environ)), capture_output=True, text=True
        )
    except OSError as e:
        log.warning("settings editor subprocess failed to spawn (%s)", e)
        return "unavailable", appid
    for line in proc.stderr.strip().splitlines():
        log.debug("editor child stderr: %s", line)
    if proc.returncode == 2:
        return "unavailable", appid
    if proc.returncode != 0:
        tail = " | ".join(proc.stderr.strip().splitlines()[-5:])[:500]
        log.error("settings editor crashed (exit %s): %s", proc.returncode, tail or "no stderr")
        return "crashed", appid
    parsed = _parse_editor_output(proc.stdout, appid)
    if parsed is None:
        return "cancelled", appid
    return parsed


def app_command(*args: str) -> list[str]:
    """Command that starts this install; use $APPIMAGE when running one.

    Inside an AppImage ``sys.executable`` lives under the temporary mount,
    so a persistent shortcut or restart must point at the AppImage file.
    """
    image = os.environ.get("APPIMAGE", "").strip()
    if image:
        return [image, *args]
    return [sys.executable, "-m", "tkarcade", *args]


def launch_local_detached(appid: str) -> None:
    """Spawn `tkarcade --game-id ...` detached for a local game.

    Shared Play path for every toolkit: logs, history and the one-shot
    menu skip apply; only the Steam client handoff is missing.
    The child runs the interpreter that owns this install, never the
    `tkarcade` found on PATH: a system package built from `main` would
    otherwise launch a different build than the GUI in front of the user.
    Raises OSError when the spawn itself fails.
    """
    plant_menu_skip(appid)
    runner = [sys.executable, "-m", "tkarcade.launcher"]
    subprocess.Popen(
        [*runner, "--game-id", appid],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _cmd_version() -> int:
    from . import __version__

    print(__version__)
    return 0


def _cmd_list() -> int:
    """Print configured games, then detected-but-unconfigured ones."""
    names = dict(steammod.list_games())
    names.update(steammod.local_names())
    configured = cfgmod.list_appids()
    configured_set = set(configured)
    print("Configured:")
    for appid in configured:
        print(f"  {appid}\t{names.get(appid, '')}".rstrip())
    extra = [(a, n) for a, n in names.items() if a not in configured_set]
    if extra:
        print("Detected (not configured):")
        for appid, name in extra:
            print(f"  {appid}\t{name}")
    return 0


def _cmd_export(dest: str) -> int:
    try:
        path = cfgmod.export_configs(dest)
    except (OSError, ValueError) as e:
        print(f"tkarcade: export failed: {e}", file=sys.stderr)
        return 16
    print(f"Exported to {path}")
    print(
        "tkarcade: warning: export includes preferences API keys; archive saved with mode 0600",
        file=sys.stderr,
    )
    return 0


def _cmd_import(src: str) -> int:
    try:
        imported = cfgmod.import_configs(src)
    except (OSError, ValueError) as e:
        print(f"tkarcade: import failed: {e}", file=sys.stderr)
        return 16
    print(f"Imported {len(imported)} game(s): {', '.join(imported)}")
    hooked = cfgmod.games_with_hooks(imported)
    if hooked:
        print(
            "tkarcade: warning: imported game(s) carry pre/post launch "
            f"commands; review before playing: {', '.join(hooked)}",
            file=sys.stderr,
        )
    return 0


def _open_steam_game(numeric: str) -> bool:
    """Hand a rungameid URL to the desktop opener; False when none works."""
    url = f"steam://rungameid/{numeric}"
    for opener in ("xdg-open", "gio"):
        exe = shutil.which(opener)
        if not exe:
            continue
        cmd = [exe, "open", url] if opener == "gio" else [exe, url]
        try:
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return True
        except OSError:
            continue
    return False


def _cmd_play(target: str) -> int:
    """Launch one game like the GUI Play button and exit."""
    wanted = (target or "").strip()
    if not wanted:
        print("tkarcade: --play needs a Game ID", file=sys.stderr)
        return 10
    appid = steammod.resolve_appid(wanted)
    if not appid:
        print("tkarcade: cannot resolve Game ID", file=sys.stderr)
        return 10
    if steammod.origin(appid) == "steam":
        numeric = steammod.steam_appid(appid)
        if not numeric:
            print(f"tkarcade: not a Steam App ID: {appid}", file=sys.stderr)
            return 10
        plant_menu_skip(appid)
        if not _open_steam_game(numeric):
            consume_menu_skip(appid)
            print(
                "tkarcade: could not ask Steam to launch the game "
                "(xdg-open or gio missing or failed)",
                file=sys.stderr,
            )
            return 13
        print(f"Asked Steam to launch {appid}")
        return 0
    if not cfgmod.game_file(appid).is_file():
        print(f"tkarcade: no configured game: {appid}", file=sys.stderr)
        return 10
    if runmod.read(appid):
        print(f"tkarcade: already running: {appid}", file=sys.stderr)
        return 0
    try:
        launch_local_detached(appid)
    except OSError as e:
        print(f"tkarcade: could not launch {appid}: {e}", file=sys.stderr)
        return 13
    print(f"Launched {appid}")
    return 0


def _cmd_terminate(target: str | None) -> int:
    """Ask the launcher of running game(s) to stop (SIGTERM)."""
    wanted = str(target or "").strip()
    if wanted:
        appid = steammod.resolve_appid(wanted)
        if not appid:
            print("tkarcade: cannot resolve Game ID", file=sys.stderr)
            return 10
        ids = [appid]
    else:
        ids = sorted(runmod.list_running().keys())
        if not ids:
            print("No games are running.")
            return 0
    for appid in ids:
        record = runmod.terminate(appid)
        if record is None:
            if wanted:
                print(f"Not running: {appid}")
            continue
        print(f"Termination requested: {appid} (pid {record.get('pid')})")
    return 0


def _cmd_status() -> int:
    """Print running games and their launcher PIDs as JSON."""
    rows = [
        {
            "appid": appid,
            "pid": record.get("pid"),
            "started": record.get("started"),
        }
        for appid, record in sorted(runmod.list_running().items())
    ]
    print(json.dumps({"running": rows}, indent=2, sort_keys=True))
    return 0


def _run_cli_action(args: argparse.Namespace) -> int | None:
    """Non-launch subcommands. None when the launch path should continue."""
    if args.version:
        return _cmd_version()
    if args.list:
        return _cmd_list()
    if args.play:
        return _cmd_play(args.play)
    if args.terminate is not None:
        return _cmd_terminate(args.terminate)
    if args.status:
        return _cmd_status()
    if args.validate:
        appids = [steammod.resolve_appid(args.appid)] if args.appid else cfgmod.list_appids()
        return cmd_validate(appids)
    if args.export:
        return _cmd_export(args.export)
    if args.import_file:
        return _cmd_import(args.import_file)
    return None


def _strip_double_dash(command: list[str]) -> list[str]:
    """Drop the leading ``--`` Steam puts in front of %command%."""
    if command and command[0] == "--":
        return command[1:]
    return command


def _peel_lone_appid(args: argparse.Namespace, game_cmd: list[str]) -> list[str]:
    """Turn a lone `--edit/--menu` positional naming a game into the AppID."""
    if not ((args.edit or args.menu) and not args.appid):
        return game_cmd
    # --edit/--menu 588950 or local-glxgears: a lone positional naming a game
    # (Steam digits, or a configured id such as local-<slug>) is the AppID,
    # not a command. Ids are matched by existence, so a real command is never
    # mistaken for a game.
    peeled, rest = peel_display_appid(game_cmd, set(cfgmod.list_appids()))
    if peeled:
        args.appid = peeled
    return rest


def _launch_requested(args: argparse.Namespace, game_cmd: list[str]) -> bool:
    """True when the invocation asks for a CLI action or a game launch."""
    return args.cli or bool(game_cmd) or bool(args.appid) or _has_cli_action(args)


def _gui_fallback(args: argparse.Namespace, game_cmd: list[str]) -> int | None:
    """Open the settings GUI when there is nothing else to do (None: continue)."""
    if not args.gui and _launch_requested(args, game_cmd):
        return None
    # No launch to perform and no AppID given: open the settings GUI instead
    # of erroring out (bare invocation used to exit 11/10). A lone --verbose
    # still lands here; verbosity only affects per-game log files, of which a
    # bare invocation has none.
    if _has_display():
        return _run_gui()
    if args.gui:
        print("tkarcade: --gui needs a display", file=sys.stderr)
        return 15
    # Headless and bare: fall through to the classic errors below.
    return None


def _load_target(
    args: argparse.Namespace, game_cmd: list[str]
) -> tuple[int | None, str, cfgmod.GameConfig | None]:
    """Resolve the AppID, set up logging and load the effective config."""
    appid = steammod.resolve_appid(args.appid)
    if not appid and not args.edit:
        setup_logging("", args.verbose)
        log.error("cannot resolve Game ID (use --game-id or STEAMAPPID env). game_cmd=%r", game_cmd)
        print("tkarcade: cannot resolve Game ID", file=sys.stderr)
        return 10, "", None
    shortcut_of = ""
    if steammod.is_steam_id(appid) and not cfgmod.game_file(appid).exists():
        sid = steammod.steam_appid(appid)
        local = cfgmod.local_id_for_executable(steammod.shortcut_exe(sid)) if sid else ""
        if local:
            shortcut_of, appid = appid, local
    setup_logging(appid, args.verbose)
    if shortcut_of:
        log.info("shortcut %s maps to %s", shortcut_of, appid)
    cfg = cfgmod.load_effective(appid)
    log.info("appid=%s config=%s game_cmd=%r", appid, cfgmod.game_file(appid), game_cmd)
    _log_gui_env()
    return None, appid, cfg


def _explicit_editor(
    args: argparse.Namespace, appid: str, cfg: cfgmod.GameConfig, game_cmd: list[str]
) -> tuple[int | None, str, cfgmod.GameConfig]:
    """Run the requested --edit/--menu editor. Returns (exit code, appid, cfg)."""
    outcome, appid = run_editor_menu(
        appid,
        for_menu=args.menu and not args.edit,
        can_launch=bool(game_cmd or cfg.general.custom_executable.strip()),
    )
    if outcome == "crashed":
        if args.edit and not args.menu:
            log.error("--edit editor crashed")
            return 15, appid, cfg
        log.warning("--menu editor crashed; launching directly")
    elif outcome == "unavailable":
        if args.edit and not args.menu:
            log.error("--edit unavailable (needs PySide6 and a display)")
            return 15, appid, cfg
        log.warning("--menu unavailable (needs PySide6 and a display); launching directly")
    elif outcome == "cancelled":
        log.info("launch cancelled in editor")
        return 0, appid, cfg
    elif outcome == "saved" and args.edit and not args.menu:
        log.info("config saved in editor, launch skipped")
        return 0, appid, cfg
    # "launch", or "saved" from the pre-launch menu: (re)load the config and
    # continue into the pipeline.
    if not appid:
        log.error("cannot resolve Game ID (use --game-id or STEAMAPPID env)")
        print("tkarcade: cannot resolve Game ID", file=sys.stderr)
        return 10, appid, cfg
    setup_logging(appid, args.verbose)
    return None, appid, cfgmod.load_effective(appid)


def _config_menu(
    appid: str, cfg: cfgmod.GameConfig, game_cmd: list[str]
) -> tuple[int | None, str, cfgmod.GameConfig]:
    """Config-triggered pre-launch menu. Returns (exit code, appid, cfg)."""
    outcome, picked = run_editor_menu(
        appid,
        for_menu=True,
        can_launch=bool(game_cmd or cfg.general.custom_executable.strip()),
    )
    if outcome == "crashed":
        log.warning("pre-launch menu crashed; launching directly")
        return None, appid, cfg
    if outcome == "unavailable":
        log.warning("--menu unavailable (needs PySide6 and a display); launching directly")
        return None, appid, cfg
    if outcome == "cancelled":
        log.info("launch cancelled in pre-launch menu")
        return 0, appid, cfg
    # "launch" or "saved": reload the freshly saved config and continue.
    appid = picked or appid
    return None, appid, cfgmod.load_effective(appid)


def _needs_first_run(
    args: argparse.Namespace, appid: str, cfg: cfgmod.GameConfig, game_cmd: list[str]
) -> bool:
    """Unconfigured Steam game with a command: offer to configure it."""
    return bool(
        not args.dry_run
        and game_cmd
        and steammod.is_steam_id(appid)
        and not cfgmod.normalize_runtime(cfg.runtime.type)
    )


def _first_run(
    appid: str, cfg: cfgmod.GameConfig, game_cmd: list[str]
) -> tuple[int | None, str, cfgmod.GameConfig]:
    """Offer to configure an unconfigured Steam game; never blocks the launch."""
    runtime = infer_runtime(appid, game_cmd)
    outcome, picked = run_editor_menu(appid, first_run=True, runtime=runtime)
    if outcome in ("crashed", "unavailable", "cancelled"):
        log.warning("first-run prompt %s; launching directly", outcome)
        return None, appid, cfg
    # "launch" (Not now, or settings closed unsaved) and "saved": reload and play.
    appid = picked or appid
    return None, appid, cfgmod.load_effective(appid)


def _maybe_run_menus(
    args: argparse.Namespace, appid: str, cfg: cfgmod.GameConfig, game_cmd: list[str]
) -> tuple[int | None, str, cfgmod.GameConfig]:
    """Explicit --edit/--menu, the first-run prompt, then the pre-launch menu.

    --edit/--menu always skip the config-triggered menu (that is what used
    to be the `menu_shown` flag), so the check is simply "neither asked".
    The first-run prompt replaces the pre-launch menu for that launch.
    """
    if args.edit or args.menu:
        return _explicit_editor(args, appid, cfg, game_cmd)
    if _needs_first_run(args, appid, cfg, game_cmd):
        return _first_run(appid, cfg, game_cmd)
    # --dry-run prints the command only: no pre-launch menu, and the
    # one-shot skip stays armed for the next real launch.
    if args.dry_run:
        return None, appid, cfg
    if cfg.general.show_menu and not consume_menu_skip(appid):
        return _config_menu(appid, cfg, game_cmd)
    return None, appid, cfg


def _disarm_fresh_prefix(appid: str, prefix: str) -> None:
    """Wipe this game's prefix once, then disarm the one-shot toggle."""
    wiped_ok, fresh_warnings = protonmod.prepare_fresh_prefix(appid, prefix)
    for w in fresh_warnings:
        log.warning("fresh_prefix: %s", w)
    if not wiped_ok:
        return
    # The verbs lived in the prefix that was just wiped: drop the record
    # or run_winetricks would skip them on this very launch.
    protonmod.clear_winetricks_state(appid)
    try:
        cfgmod.update(appid, _disarm_fresh_prefix_cfg)
        log.info("fresh_prefix disarmed after wipe")
    except Exception as e:
        log.warning("could not disarm fresh_prefix: %s", e)


def _disarm_fresh_prefix_cfg(cfg: cfgmod.GameConfig) -> bool:
    if not cfg.runtime.fresh_prefix:
        return False
    cfg.runtime.fresh_prefix = False
    return True


def _winetricks_step(
    appid: str, cfg: cfgmod.GameConfig, environment: str, dry_run: bool
) -> list[str]:
    """Resolve and run the configured winetricks verbs; --dry-run only skips."""
    if environment == "proton":
        if cfg.runtime.prefix.strip() and cfg.runtime.winetricks_verbs:
            # protontricks always targets Steam's default compatdata dir.
            return ["winetricks skipped: custom prefix; run Winetricks from the game settings"]
        if dry_run:
            return []
        return protonmod.run_winetricks(appid, cfg.runtime.winetricks_verbs)
    if environment not in ("wine", "umu") or not cfg.runtime.winetricks_verbs or dry_run:
        return []
    prefs = cfgmod.load_preferences()
    target = cfgmod.prefix_target(appid, cfg, prefs)
    if target is None:
        return []
    prefix = target.wineprefix
    wine = runtimes.wine_binary(cfg.runtime.tool or prefs.wine_default, prefs.wine_versions)
    proton = runtimes.find_proton(cfg.runtime.tool)
    return wtmod.run_local(appid, prefix, environment, wine, proton, cfg.runtime.winetricks_verbs)


def _prepare_launch(
    appid: str, cfg: cfgmod.GameConfig, game_cmd: list[str], dry_run: bool = False
) -> int | None:
    """One-shot wipe, winetricks and pre-command before the launch.

    With --dry-run the wipe, winetricks and pre-command are skipped.
    """
    environment = effective_runtime(appid, cfg, game_cmd)
    # Before ludusavi wrap: wipe the broken prefix, Steam recreates it, then
    # restore brings the saves back into it. One-shot: disarm the toggle
    # afterwards so later launches (and winetricks state) stay consistent.
    if cfg.runtime.fresh_prefix:
        if environment == "proton":
            if not dry_run:
                _disarm_fresh_prefix(appid, cfg.runtime.prefix)
        else:
            log.warning(
                "fresh_prefix is Proton-only; ignored for runtime %s",
                environment or "not set",
            )
    run = _winetricks_step(appid, cfg, environment, dry_run)
    for w in run:
        log.warning("winetricks: %s", w)
    return None


def _launch_problem(
    appid: str,
    code: int,
    message: str,
    game_cmd: list[str],
    rc_file: str,
    quiet: bool,
    dry_run: bool = False,
) -> tuple[int, list[str], dict[str, str], list[str]]:
    """Report a failed launch build (unless quiet) and return its result tuple."""
    if not quiet:
        log.error("%s", message)
        print(f"tkarcade: {message}", file=sys.stderr)
        if not dry_run:
            notify_backend.send("TKArcade: cannot launch", message, "critical")
            write_global_log(appid, code, game_cmd)
            _remove_wrap_rc_file(rc_file)
    return code, [], {}, []


def _final_command(
    appid: str,
    cfg: cfgmod.GameConfig,
    game_cmd: list[str],
    rc_file: str,
    quiet: bool = False,
    prepare: bool = True,
    dry_run: bool = False,
) -> tuple[int, list[str], dict[str, str], list[str]]:
    """Build the launch argv/env. A non-zero code means "return it as-is".

    ``quiet`` skips the logs, notifications and global log entry: the
    GUI Launch Preview reports the failure in its dialog, not as a failed
    launch. ``prepare=False`` keeps the build read-only for preview/dry-run.
    ``dry_run`` keeps failure reporting read-only too.
    """
    runtime = effective_runtime(appid, cfg, game_cmd)
    if runtime and not cfgmod.normalize_runtime(cfg.runtime.type):
        log.info("runtime inferred from command: %s", runtime)
    problem = runtime_problem(appid, runtime)
    if problem:
        return _launch_problem(appid, 18, problem, game_cmd, rc_file, quiet, dry_run)
    try:
        final_cmd, extra_env, warnings = build_final_command(
            cfg,
            game_cmd,
            wrap_rc_file=rc_file,
            runtime_type=runtime,
            prepare=prepare,
        )
    except (PrefixNotFoundError, RuntimeNotFoundError) as e:
        return _launch_problem(appid, 14, str(e), game_cmd, rc_file, quiet, dry_run)
    except GameExecutableMissingError as e:
        return _launch_problem(appid, 13, str(e), game_cmd, rc_file, quiet, dry_run)
    if cfg.network.block_internet and not net_backend.available():
        problem = (
            "block_internet requires unprivileged user namespaces "
            "(unshare -Urn); enable them or turn the option off"
        )
        return _launch_problem(appid, 14, problem, game_cmd, rc_file, quiet, dry_run)
    return 0, final_cmd, extra_env, warnings


def preview_launch(appid: str, game_cmd: list[str] | None = None) -> dict[str, object]:
    """Final argv, env and warnings for the GUI preview; never launches."""
    resolved = steammod.resolve_appid(appid) or appid
    try:
        cfg = cfgmod.load_effective(resolved)
    except Exception as e:
        return {
            "appid": resolved,
            "name": "",
            "code": 1,
            "final": "",
            "env": {},
            "warnings": [f"config load failed: {e}"],
        }
    cmd = list(game_cmd or [])
    rc_file = _wrap_sentinel(resolved, cfg, True)
    try:
        code, final_cmd, extra_env, warnings = _final_command(
            resolved, cfg, cmd, rc_file, quiet=True, prepare=False
        )
    except Exception as e:
        code, final_cmd, extra_env, warnings = 1, [], {}, [f"preview failed: {e}"]
    return {
        "appid": resolved,
        "name": cfg.general.name,
        "code": int(code),
        "final": shlex.join(final_cmd) if final_cmd else "",
        "env": extra_env,
        "warnings": list(warnings),
    }


def _pre_hook(
    appid: str, cfg: cfgmod.GameConfig, extra_env: dict[str, str], final_cmd: list[str]
) -> int | None:
    """Run the pre-launch hook. Returns exit 12 when it fails and aborts."""
    if not cfg.pre_post.pre_command.strip():
        return None
    rc = pp_backend.run_hook(
        "pre",
        cfg.pre_post.pre_command,
        cfg.pre_post.pre_args,
        timeout=cfg.pre_post.timeout,
        run_in_shell=cfg.pre_post.run_in_shell,
        extra_env=extra_env,
    )
    if rc in (-1, 0):
        return None
    log.error("pre hook failed (rc=%s), aborting game launch", rc)
    notify_backend.send(
        "TKArcade: pre-launch hook failed",
        f"App {appid}, exit {rc}; launch aborted",
        "critical",
    )
    write_global_log(appid, 12, final_cmd)
    return 12


def _post_hook(
    appid: str,
    cfg: cfgmod.GameConfig,
    extra_env: dict[str, str],
    exit_code: int | None = None,
    duration: float | None = None,
) -> None:
    """Run the post-exit hook (never aborts, only notifies)."""
    if not cfg.pre_post.post_command.strip():
        return
    env = dict(extra_env)
    env["TKARCADE_APPID"] = str(appid)
    if exit_code is not None:
        env["TKARCADE_EXIT_CODE"] = str(int(exit_code))
    if duration is not None:
        env["TKARCADE_DURATION"] = str(max(0, int(duration)))
    post_rc = pp_backend.run_hook(
        "post",
        cfg.pre_post.post_command,
        cfg.pre_post.post_args,
        timeout=cfg.pre_post.timeout,
        run_in_shell=cfg.pre_post.run_in_shell,
        extra_env=env,
    )
    if post_rc not in (-1, 0):
        notify_backend.send("TKArcade: post-exit hook failed", f"App {appid}, exit {post_rc}")


def _ensure_proton_log_dir(appid: str, cfg: cfgmod.GameConfig) -> None:
    """Create the per-game Proton log directory when logging is on."""
    if not cfg.debug.proton_log:
        return
    try:
        proton_log_dir(appid).mkdir(parents=True, exist_ok=True)
    except Exception as e:
        log.warning("cannot create proton log dir: %s", e)


def _run_game_process(
    appid: str,
    cfg: cfgmod.GameConfig,
    final_cmd: list[str],
    extra_env: dict[str, str],
    rc_file: str,
) -> tuple[bool, int]:
    """Run the game. Returns (failed to start, exit code).

    The game may run inside `ludusavi wrap`; the sh shim writes the real
    exit code to rc_file, recovered here.
    """
    env = dict(os.environ)
    env.update({k: str(v) for k, v in extra_env.items()})
    log.info("exec: %s", shlex.join(final_cmd))
    run_cwd = local_run_cwd(appid, cfg)
    if run_cwd:
        log.info("cwd: %s", run_cwd)
    try:
        proc = subprocess.Popen(final_cmd, env=env, cwd=run_cwd)
    except OSError as e:
        # FileNotFoundError: missing binary. PermissionError/ETXTBSY and
        # friends: present but not runnable. Same contract exit (13) either
        # way, with a global log line and a notification.
        if isinstance(e, FileNotFoundError):
            log.error("game executable not found: %r", final_cmd)
        else:
            log.error("cannot execute game %r: %s", final_cmd, e)
        notify_backend.send(
            "TKArcade: cannot start game",
            f"{shlex.join(final_cmd)[:200]} ({e})",
            "critical",
        )
        write_global_log(appid, 13, final_cmd)
        return True, 13
    # The record tells the GUI the game is running; the signal handlers
    # are installed first so a Terminate right after the record appears
    # still reaches the game instead of killing the launcher.
    with runmod.forward_signals(proc), runmod.Record(appid):
        returncode = proc.wait()
    game_rc = _read_wrap_rc_file(rc_file, returncode) if rc_file else returncode
    if game_rc < 0:  # killed by signal N: report 128+N, like the wrap shim
        game_rc = 128 - game_rc
    log.info("game exit=%s", game_rc)
    return False, game_rc


QUICK_EXIT_SECONDS = 15


def _quick_failure_hint(exit_code: int, seconds: float) -> str:
    """Short likely-cause hint for a fast non-zero exit; '' when normal."""
    if exit_code == 0 or seconds > QUICK_EXIT_SECONDS or exit_code < 0:
        return ""
    if exit_code in (129, 130, 143):  # user stop signals (SIGHUP/INT/TERM)
        return ""
    reasons = {
        12: "pre-launch hook failed",
        13: "game executable missing",
        14: "prefix or runtime missing",
        15: "display missing",
        18: "runtime not set or invalid",
    }
    reason = reasons.get(exit_code, f"exit code {exit_code}")
    return f"{reason} after {seconds:.1f}s; check View Logs and Copy Diagnostics."


def _game_body(
    appid: str,
    cfg: cfgmod.GameConfig,
    game_cmd: list[str],
    final_cmd: list[str],
    extra_env: dict[str, str],
    rc_file: str,
) -> int:
    """pre hook -> game -> post hook, plus logging and notifications."""
    try:
        abort = _pre_hook(appid, cfg, extra_env, final_cmd)
        if abort is not None:
            return abort
        session_info = None
        if cfg.notifications.notify_on_launch:
            session_info = notify_launch(appid, cfg, game_cmd)
        _ensure_proton_log_dir(appid, cfg)
        start = time.monotonic()
        failed, game_rc = _run_game_process(appid, cfg, final_cmd, extra_env, rc_file)
        if failed:
            return game_rc
        # Game time only: the post-hook is launcher housekeeping.
        duration = time.monotonic() - start
        _post_hook(appid, cfg, extra_env, int(game_rc), duration)
        write_global_log(appid, int(game_rc), final_cmd, duration)
        if session_info is not None:
            name, icon = session_info
            notify_backend.send(
                f"Finished {name}",
                f"Played {notify_backend.format_duration(duration)}",
                icon=icon,
                expire_ms=5000,
            )
        hint = _quick_failure_hint(int(game_rc), duration)
        if hint:
            log.warning("quick exit: %s", hint)
            display = session_info[0] if session_info is not None else appid
            notify_backend.send(
                f"TKArcade: quick exit ({int(game_rc)})",
                f"{display}: {hint}",
                icon=(session_info[1] if session_info is not None else ""),
                expire_ms=8000,
            )
        return int(game_rc)
    finally:
        _remove_wrap_rc_file(rc_file)


@contextlib.contextmanager  # pyright: ignore[reportDeprecated]
def _terminate_cleanup() -> Iterator[None]:
    """Unwind the sessions when a stop arrives before the game spawns.

    The display/audio/nightlight sessions below only restore on the way
    out; the default SIGTERM action would kill the launcher with the dip
    or the night light still applied. Once the game runs,
    `running.forward_signals` takes over these handlers.
    """

    def handler(signum: int, frame: FrameType | None) -> None:
        raise SystemExit(128 + signum)

    previous = {sig: signal.getsignal(sig) for sig in runmod.TERMINATION_SIGNALS}
    for sig in runmod.TERMINATION_SIGNALS:
        signal.signal(sig, handler)
    try:
        yield
    finally:
        for sig, old in previous.items():
            signal.signal(sig, old)


def _run_game(
    appid: str,
    cfg: cfgmod.GameConfig,
    game_cmd: list[str],
    final_cmd: list[str],
    extra_env: dict[str, str],
    rc_file: str,
) -> int:
    """Run the pipeline with display/audio/nightlight restore guaranteed."""
    # NB: the sessions' __enter__ already called start(); never call it again
    # (a second call used to orphan a holder process).
    with (
        _terminate_cleanup(),
        disp_backend.DisplaySession(
            cfg.display.provider, cfg.display.output, cfg.display.mode, cfg.display.dip_seconds
        ),
        au_backend.AudioSession(cfg.audio.sink),
        nl_backend.NightlightSession(
            cfg.nightlight.provider if cfg.nightlight.disable_during_game else "off"
        ),
    ):
        return _game_body(appid, cfg, game_cmd, final_cmd, extra_env, rc_file)


def _launch_pipeline(
    appid: str, cfg: cfgmod.GameConfig, game_cmd: list[str], args: argparse.Namespace
) -> int:
    """Build the final command, honour --dry-run, then run the pipeline."""
    if not args.dry_run:
        # A launcher killed without cleanup leaves a stale running record.
        runmod.sweep()
    # Sentinel file so the real game exit code survives `ludusavi wrap`
    # (which returns 0 even when the game crashes). Empty = wrap off.
    rc_file = _wrap_sentinel(appid, cfg, args.dry_run)
    rc, final_cmd, extra_env, warnings = _final_command(
        appid, cfg, game_cmd, rc_file, prepare=not args.dry_run, dry_run=args.dry_run
    )
    if rc:
        return rc
    for w in warnings:
        log.warning("%s", w)
    if args.dry_run:
        print(f"Game ID: {appid}")
        print(f"Final: {shlex.join(final_cmd) if final_cmd else '(empty)'}")
        if extra_env:
            print(f"Env: {extra_env}")
        for w in warnings:
            print(f"warn: {w}")
        return 0
    if not final_cmd:
        log.error("empty game command and no custom_executable")
        _remove_wrap_rc_file(rc_file)
        return 11
    return _run_game(appid, cfg, game_cmd, final_cmd, extra_env, rc_file)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    action = _run_cli_action(args)
    if action is not None:
        return action

    game_cmd = _peel_lone_appid(args, _strip_double_dash(list(args.command)))

    gui_rc = _gui_fallback(args, game_cmd)
    if gui_rc is not None:
        return gui_rc

    rc, appid, cfg = _load_target(args, game_cmd)
    if rc is not None:
        return rc
    assert cfg is not None  # _load_target only pairs a None cfg with an rc
    rc, appid, cfg = _maybe_run_menus(args, appid, cfg, game_cmd)
    if rc is not None:
        return rc

    if not game_cmd and not cfg.general.custom_executable.strip():
        # e.g. bare `--edit <appid>` in a terminal: the editor may request
        # a launch, but there is no game command to run. Skipping here
        # beats executing a bare prefix stack (exit 1 from mangohud & co).
        log.info("no game command to run; launch skipped")
        return 0

    code = _prepare_launch(appid, cfg, game_cmd, args.dry_run)
    if code is not None:
        return code
    return _launch_pipeline(appid, cfg, game_cmd, args)


if __name__ == "__main__":
    raise SystemExit(main())
