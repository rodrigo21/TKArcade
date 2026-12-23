# TKArcade

[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pyproject.toml)

Steam and local game launch wrapper (inspired by steamtinkerlaunch), in Python 3.12+.

GPLv3-or-later (SPDX `GPL-3.0-or-later`); see [LICENSE](LICENSE).

[User guide](docs/GUIDE.md) · [Development](docs/DEVELOPMENT.md) ·
[Policies](docs/POLICIES.md) · [Decisions](docs/decisions/)

## Install

Pick one:

```bash
# run as an isolated tool (needs uv once: https://astral.sh/uv/install.sh)
uv tool install git+https://github.com/rodrigo21/TKArcade

# or with pipx
pipx install git+https://github.com/rodrigo21/TKArcade.git

# or build the local Arch package (needs base-devel + depends in the PKGBUILD)
cd packaging/arch/tkarcade && makepkg -si
```

This installs `tkarcade`: the launcher for Steam Launch Options
(`tkarcade %command%`) and, without arguments, the settings GUI
(`--gui` forces it, `--cli` forbids it). External helpers (GameMode,
Gamescope, MangoHud, Ludusavi, `protontricks`) are optional and come
from your distro.

The GUI needs PySide6 (Qt) 6.12 or newer: 6.12.0 carries the fixes for
CVE-2026-8168 (SVG), CVE-2026-105923 (VectorImage) and CVE-2026-15037
(QDom). Tool and AppImage installs resolve it from PyPI; the Arch
package already ships 6.12.

## Steam usage

Set the game's Launch Options to one of:

```
tkarcade %command%
tkarcade --menu %command%     # pre-launch menu (Launch / Settings / Cancel)
```

The AppID resolves automatically from the Steam environment. Logs go to
`$XDG_STATE_HOME/tkarcade/games/<gameid>.log` (full) plus a one-line
entry per run in `launcher.log`.

## itch.io games

**Add → itch.io Game** lists the games installed by the itch.io app and
opens the settings filled in. The app's database is read-only; TKArcade
does not download, install or update itch.io games. Native, Windows,
Java and HTML entries map to the existing launch paths; HTML opens the
local file in the browser and may need the itch app for games that rely
on its embedded web runtime.

The itch.io app is optional. Without it the source reports that its
database was not found; a game already configured still launches.

## Local games

**Add → Local** keeps the game's own origin. `[runtime] type` is
`native` for a Linux build, `wine` or `umu` for a Windows build; Steam
games use Steam's Proton or Steam Runtime. The library derives Origin
and Platform from it and shows a compact Runtime label. A Steam game
with no runtime prompts on launch to configure it; an unset local
runtime is refused (exit 18).

The runtime matrix, prefix rules, graphics layers and `[runtime]`
examples are in the [user guide](docs/GUIDE.md#local-games).

## Everyday use

- **Library** — filter by name/ID, origin, category, tags or issues;
  switch List/Cards. The view, art, columns and sort persist. Ctrl+F
  focuses the filter, F5 reloads and Ctrl+, opens Preferences.
- **Games** — Add → Steam/Local; right-click for Edit/Copy/Open/
  Validate/Clone/Remove; double-click plays, middle-click opens settings.
  **View Logs…** opens the live Game/Proton/Launcher viewer and
  **Copy Diagnostics** bundles versions, paths and validation.
- **Validation** — warning/error badges show a tooltip and open the
  report; Tools → Validate All Games checks the whole library.
- **Settings** — Preferences holds the global options and Global Defaults
  the new-game template; the game dialog has six tabs (Details,
  Execution, Commands, Performance, Display, System).
- **Tray** — optional status icon with recent games, Preferences, About
  and Quit.
- **CLI control** — `tkarcade --play ID` launches a game like the Play
  button (local/itch directly, Steam via the client); `--terminate [ID]`
  asks the running game (or all running games) to stop; `--status`
  prints the running games and launcher PIDs as JSON.

The [user guide](docs/GUIDE.md#gui-guide) covers every action, provider
and option.

## Files and logs

- `$XDG_CONFIG_HOME/tkarcade/games/<gameid>.toml` — per-game config.
- `$XDG_CONFIG_HOME/tkarcade/profiles/<name>.toml` — named global profiles.
- `$XDG_STATE_HOME/tkarcade/games/<gameid>.log` and `launcher.log`.
- `$XDG_CACHE_HOME/tkarcade/` — artwork and provider caches.
- `$XDG_DATA_HOME/tkarcade/prefixes/<origin>/<name>/` — managed
  Windows prefixes (`local/` today).

Game IDs are origin-prefixed (`steam-<appid>`, `local-<slug>`,
`itch-<slug>`). Export and import with `tkarcade --export FILE` /
`--import FILE` or the GUI buttons; the GUI export can also include the
stored artwork. Upgrading from a pre-1.0 build? Run `--migrate-ids` with
the old build first; 1.0 reads canonical IDs only.

The full config and XDG reference is in the
[user guide](docs/GUIDE.md#config-files-xdg).

## Exit codes

0 ok (the game's own code when it runs); 10 AppID not resolved;
11 empty game command; 12 pre-launch hook failed; 13 game executable
not found; 14 custom prefix, wine/umu runtime or Proton install not
found; 15 display needed but missing; 16 export/import failed;
17 validation issues found; 18 runtime not set (local games) or invalid
for the game's origin.
See `tkarcade --help` and `man tkarcade` (man ships in the Arch packages).

## Troubleshooting

* **Game starts and quits instantly** — check the per-game log; a custom
  prefix or env var is the usual suspect. `--dry-run` prints the final
  command without running it.
* **Ludusavi does nothing** — the game must exist in Ludusavi (manifest
  or custom entry); use `Open Ludusavi...` in the Saves section (or the
  hamburger menu) and the `Check Coverage` button. The `wrap` exit code
  is always 0; the real game code is recovered internally and logged.
* **Night Light stuck off** — a leaked inhibitor holder may survive a
  crash: `pkill -f nightlight_holder`.
* **GUI looks unthemed under Steam** — the editor runs in a subprocess
  with Steam-runtime library paths filtered out; child stderr lands in
  the per-game log.
* **Dialog warns about unreadable settings** — the file has invalid TOML
  (or needs a newer app); defaults are shown and saving overwrites it.

## Development

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) (venv, tests, packaging,
AppImage, releases).
