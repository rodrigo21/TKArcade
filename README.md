# TKArcade

[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pyproject.toml)

Steam and local game launch wrapper (inspired by steamtinkerlaunch), in Python 3.12+.

GPLv3-or-later (SPDX `GPL-3.0-or-later`); see [LICENSE](LICENSE).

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

## Local games

Games added with **Add → Local** keep their own origin. `[runtime] type`
says how the game runs: `native` (a Linux build), `wine` or `umu` for
local games; Steam games use `proton` (Steam's Proton) or `native`
(Steam Runtime). The library derives `Origin` (Steam/Local) and
`Platform` (Linux/Windows) from it, and the `Runtime` column shows a
compact runtime label (`Native`, `Wine`, `UMU`, `Steam Proton`, plus
`SLR` and `SLR 1.0`–`SLR 4.0` for the Steam Linux Runtimes); there is
no separate platform label. A Steam game with no configured
runtime prompts on launch to configure it: the settings open on the
Execution tab with the type inferred from `%command%` preselected
(`proton` with Proton's `waitforexitandrun` or a `proton` binary,
`native` otherwise). Not now launches with that inferred type and saves
nothing, so the prompt returns next launch; the inference is also the
fallback when the settings cannot start. An unset or invalid pairing is
still refused for local games (exit 18): pick the runtime in the
settings dialog. The old `[general] environment` key is ignored.

Local Windows games never borrow Steam's Proton. `wine` runs the game
with the Wine build the game selects, else the default build from
Preferences, else `wine` from PATH; `umu` runs `umu-run` with
`PROTONPATH` set to an installed Proton build. Proton installs are
discovered, never configured: the distro tree
(`/usr/share/steam/compatibilitytools.d`, first), then every Steam
library listed in `libraryfolders.vdf` (its `compatibilitytools.d` and
`steamapps/common/Proton*`). Preferences lists what was found and one
button opens ProtonPlus (or ProtonUp-Qt); one build can be marked as
the preselection for the game dialog (a Steam game keeps Steam's own
compat choice). TKArcade only reads what is on disk:
install and update Proton with ProtonPlus/ProtonUp-Qt, Wine with the
distro.

Preferences keeps the Wine builds in one list (`[ui] wine_versions`,
`name=path` entries) with one marked as the default (`wine_default`,
empty = PATH). The builds stay in their system location: nothing is
copied or symlinked, and the first row of the manager is always `wine`
from PATH. The game dialog picks from that list.

Prefixes live in `$XDG_DATA_HOME/tkarcade/prefixes/<name>` by default.
Preferences moves the base and a per-game `[runtime] prefix` overrides
it, but both are only the **base**: the WINEPREFIX of a local game is
always a subfolder of it. The subfolder is `[runtime] prefix_name` when
set (the GUI pins it from the game name on save, so renaming the game
never moves the prefix), else the normalised game name (`TK's
good-game_1` → `TKsGoodGame1`), else the AppID. An imported game may set
`[runtime] prefix_exact = true` instead: then `prefix` is the WINEPREFIX
itself, `prefix_name` is ignored, and TKArcade never moves or deletes it
because another launcher owns it.
`[runtime] tool` overrides the global choice per game, and its meaning
follows `[runtime] type`: a Steam compat tool for `proton`, the Wine
build name from Preferences (a raw path still resolves) for `wine`, the
`PROTONPATH` install for `umu`. The same
applies to `[runtime] prefix`: Steam's compatdata dir for `proton` (used
as-is, no subfolder), the WINEPREFIX *base* for local games.
`[runtime] winetricks_verbs` runs the host
`winetricks` before launch against an existing prefix (`WINE` is the
chosen Wine binary, or the selected Proton's `files/bin/wine` for umu);
launch once first so the runtime creates the prefix. In the GUI,
`Add…` searches `winetricks list-all` and appends a verb to that field,
the Prefix section lists the verbs the prefix already has (from its
`winetricks.log`), and `Protontricks…`/`Winetricks…` opens the
interactive tool against the game's own prefix. A Steam game with a
custom `[runtime] prefix` uses `winetricks` too (protontricks only
targets Steam's own dir): the game's Proton supplies `WINE` and the
custom container's `pfx` is the `WINEPREFIX`.

`[runtime] steam_runtime` runs a **local Linux** game inside a Steam
Linux Runtime through `umu-run` (`scout`, `soldier`, `sniper` or
`steamrt4`; empty = the plain host). umu builds a passthrough
compatibility tool for native apps, so the launch only adds
`PROTONPATH=umu-<name>` and `GAMEID=tkarcade-<gameid>`: no WINEPREFIX and
no graphics layer. The field is ignored for Steam games (Steam picks
their runtime) and for Wine/umu games. Runtimes live in
`$XDG_DATA_HOME/umu/` and umu downloads a missing one on the first
launch that asks for it — the dialog says so and `--validate` prints a
`(note)`, never an issue; only a missing `umu-run` refuses (exit 14).

`[graphics] dxvk` and `[graphics] vkd3d` copy a matching build into the
prefix at launch and select it through `WINEDLLOVERRIDES`. The version is
per game: `dxvk_version` / `vkd3d_version`, with empty meaning the layer
default (`dxvk_default` / `vkd3d_default` in the preferences, itself
empty = newest installed). Builds live in
`$XDG_DATA_HOME/tkarcade/runtimes/<layer>`, one directory per version,
plus the distro trees when they exist (`/usr/share/dxvk` and the
`vkd3d-proton` equivalent, read-only and labelled "System Version") and
any folder registered with **Manage Versions… → Add Folder…** (stored in
`runtimes/.external.json`; the files stay where they are).
Archives dropped into `$XDG_CACHE_HOME/tkarcade/archives` are extracted
on the next GUI scan; one that fails to extract is renamed with a
`.failed` suffix, so the scan stops retrying it. The manager lists every
build with where each came from, marks one as the default, installs any
release of the chosen source, a pasted archive URL or a local archive
file, and deletes managed versions. After an
install, and on every scan, it keeps the three newest builds it installed
per layer: the default build and any version pinned by a game are never
pruned, and a build dropped into the archive cache, an external folder or
the distro tree is left alone. An `[ui] download_mirror`
(Preferences → Runtime → Downloads → Download Mirror) is an `https://` prefix
prepended to the GitHub asset URLs, ghproxy style; empty downloads
direct, and a pasted archive URL is never rewritten. The
source is a preset per layer — official (the default), DXVK-Sarek or the
discontinued DXVK-GPLAsync for DXVK — or a custom `owner/repo`.
TKArcade does not read another launcher's default layout, and the
launcher never downloads or unpacks anything. DXVK covers
D3D9/10/11
and vkd3d-proton covers D3D12, so the two combine (`dxvk = true` plus
`vkd3d = "proton"`); `vkd3d = "wine"` keeps Wine's builtin vkd3d, which
has lower compatibility. A selected version that is no longer installed
is reported by the dialog and `--validate`; the layer falls back to
Wine's builtin instead of silently choosing another version. A marker
(`tkarcade-graphics.json`) records the copied files; **Remove from
prefix** deletes only those. Only a plain Wine prefix takes the layers:
`umu` and Steam's Proton ship their own DXVK/vkd3d, which own the DLL
search path, so the section is hidden for them and `[graphics]` is
ignored by design (`docs/decisions/graphics-layers.md`). To change those
versions, pick a different Proton build — the per-game compat tool in
Steam, or another runtime for a local umu game.

```toml
# Local Windows game under Wine, with the graphics layers.
[general]
gameid = "local-doom"

[runtime]
type = "wine"
tool = "/usr/bin/wine"
prefix_name = "DoomEternal"

[graphics]
dxvk = true
dxvk_version = "v2.6.2"   # empty = newest installed
vkd3d = "proton"
vkd3d_version = "v2.13"   # empty = newest installed
```

```toml
# Imported game: the other launcher owns the WINEPREFIX and store entry.
[general]
gameid = "local-doom-2016"

[runtime]
type = "wine"
prefix = "/home/me/Games/doom-prefix"
prefix_exact = true

[store]
kind = "gog"
id = "1207658691"
```

```toml
# Local Linux game inside a Steam Linux Runtime.
[general]
gameid = "local-openra"

[runtime]
type = "native"
steam_runtime = "sniper"
```

## GUI guide

**Main window** — filter by name/ID (or issues only), by source
(All Games/Steam/Local under the Origins section) or by a category in
the Categories section below it, which lists each category with its
icon and game count and keeps it at `(0)` until deleted from its
manager (**Edit Categories**, the gear row: Edit changes the icon and
the games, Rename renames it across every game, Delete strips it from
every game); drag column headers to reorder, right-click them to
show/hide columns; the view switcher offers the list (Icon or Banner
art, the banner drawn behind the name in the Game column, chosen in
its arrow menu) and Cards (2–6 per row, four by default, covers kept
whole inside a 2:3 frame), with Ctrl+1 and Ctrl+2 switching between
them; Ctrl+F focuses the filter, F5 reloads the library and Ctrl+,
opens Preferences; the view, the list art, the column count and the sort
order are remembered across starts;
right-click a row for Edit/Copy/Open/Validate/Clone/Remove (multi-select
works for Remove and Reset, multi shows only multi-game actions). Copy
Game ID copies the canonical ID; Steam games also offer Copy Steam AppID
for the numeric one. The Open actions follow the game's origin and
runtime: local games open their executable's folder (or `launch_cwd`),
only Wine/UMU games offer a prefix, and Steam adds ProtonDB and its
shader cache. Remove Uninstalled Games
drops the configs whose Steam install entry or local executable is gone
(listed in a confirmation first); games with validation issues carry an
error or warning badge in the table and card views, whose tooltip
lists them and a click opens the validation report; **Validate All
Games** (whole library) lives in the Tools menu and both reports offer
**Copy Report**; Clear Shader Cache per
game; double-click the ProtonDB rating to open its page; the Played
column totals session history (clearable in Session History); the tray
icon lists recent games for quick launch through Steam. Preferences →
Library can draw the selected game's background art behind every
library view (`[ui] library_backdrop`, `[ui] backdrop_visibility`
10–60% and off by default, plus `[ui] backdrop_bold` for heavier text
across the list and cards) and preview the same art in a delayed
tooltip when the pointer rests on a game (`[ui] background_preview`,
off by default); both use
the manual background, its cache, then the banner, and neither
downloads anything. The backdrop keeps the whole picture: a sharp,
aspect-fit copy sits over a blurred copy of the same art that fills the
page, so the wide art is never cropped to the window.

**Import Configurations** — the toolbar's Import… window reads an
export tarball, SteamTinkerLaunch configs, the predecessor project, or a
Lutris/Faugus library. The Lutris and Faugus pages list the installed
games with a checkbox: new games start checked, games already in the
library start unchecked, are marked `In Library` and import as a
`lutris`/`faugus` profile, and runners without a TKArcade equivalent
are disabled with the reason.
An imported game keeps the other launcher's WINEPREFIX
(`[runtime] prefix_exact`), its arguments, environment, hooks, MangoHud/
GameMode switches and categories, plus a non-Steam store identity
(`[store] kind`/`id`) while keeping its `local-*` ID. A new game starts
from Global Defaults, and an imported profile from the live config: the
source only turns settings on and merges its environment, so a default
it does not know about survives. Lutris Gamescope options become
`[gamescope]` arguments, and the MangoHud variables (`MANGOHUD`,
`MANGOHUD_DLSYM`, `MANGOHUD_CONFIGFILE` inside the MangoHud directory)
become `[mangohud]` options instead of `[env]` entries; a variable with
no equivalent stays. A trailing `[version]` and a parenthesized state
label (`(Completed)`, `(On Hold)` and the other status words) move into
`[metadata] version` and `[metadata] tag`, including a version token
before the label (`Game [v17] (Completed)`); ordinary parentheses such
as `(1993)` stay in the name. Nothing is written
to the other launcher's files, and the import downloads no artwork or
metadata. Paths are compared as text, never stat'ed: a game on a
disconnected external drive (autofs) is listed disabled with the reason
instead of blocking the window, and the reader runs in the background.

The default table layout shows Release Date, Origin, Platform, Played,
Last Played and Installed after the game name; Runtime, Wine, ProtonDB,
Game ID, Install Dir and Tags start hidden (header menu or Configure
Columns). A saved layout gains Tags before ProtonDB on the first
start, keeping its order and widths; Tags lists the game's tags in
their stored order, comma separated, and sorts by that text. Release
Date shows the manual `[metadata] date` first and
otherwise the Steam store release date, cached for 30 days; Installed
uses the `[general] installed_at` stamp written on the first save, or
the game's `.toml` birth time for older configs. Session History shows
the same installed value.

**Game dialog** — six tabs: Details (the game, optional `version`/`date`/
`tag` metadata shown as name suffixes, categories, the identity line, a
ProtonDB rating linking to its page — a local game gets a search
button beside it — one banner artwork preview and the
Notes box at the end), Execution, Commands,
Performance, Display and System.
Developer, publisher, genre, series, age ratings (CERO/ClassInd/ESRB/PEGI
first, the other boards behind a divider and switch), region, status,
description and Notes stay manual, with a lock toggle on each row that
keeps that field out of every download, and a lock button beside the
Game title that locks every field at once. An icon button next to
the Information title opens a window with two tabs. **Metadata** picks
the source (Steam, VNDB or IGDB) and holds the Steam AppID,
VNDB and IGDB identity fields: a known Steam AppID — a Steam game's own,
or a local game's store link — is looked up as the window opens and
leaves no query row, while a local game without one searches the Steam
store by title. A stored VNDB or IGDB id fills the query, an id typed
in place of a title goes straight to the provider, and a title lists
candidates. Under the VNDB id a Language filter narrows the releases
linked to the visual novel, and the Release pick drives the preview's
Release Date and Publisher; Save stores it as `[metadata] vndb_release`
and Details shows the identity as `v2002/r1234`. The answer arrives as
per-field preview rows and writes the dialog draft: the **Current** and
**New** columns carry one checkbox per value, the New column names the
provider it came from, the column headers (unchecked until clicked) check
or clear a whole side, **Reset** drops the answer and the title
candidates, and Apply writes exactly the checked selection (typed scalars
stay selected by default, and a locked row is never written). Lists
render in full, one scroll covers the whole preview, a value the game
already carries, list name or scalar text, shows struck through and dimmer
in the New column; the description compares as a six-line scrolling box, and
the window opens
half the work area wide and at its whole height, so both columns have
room. Developer, publisher and genre are lists: they split on `;`
(or on a comma-only older value) and are written with `; `. Save
persists the draft and fills any missing artwork with the chosen
provider. Details shows the identities back as a
"Matches:" line, and a newly added Steam game fills its own store entry
on save: empty fields only, locks respected, tags and release date
included. IGDB needs a free Twitch application (client
id and secret in Preferences → Artwork → API Keys, apart from the
default Artwork Source); the Twitch console asks for an OAuth
redirect URL, where any public HTTPS address works, because the
download uses the client-credentials grant and never redirects. The
preview's Tags row lists the game's own tags and the provider's tags as
checkboxes, so each can be kept or declined before Apply:
Apply writes the checked ones into `[metadata] tags`, where Steam
contributes genres, store features and the franchise, IGDB its genres,
franchise, themes and keywords, and VNDB its non-spoiler tags rated 2.0
or more (top 20). Tags are not categories: they stay out of the sidebar
and the category store. Details shows the list next to Series in a
button that opens a checkable picker: the game's tags come first, then
the global `tags.toml` store, and new names can be typed, with the
matching store names offered while you type. A tag can carry a color
(the tag manager's dot opens a fixed palette); its dot shows in the
manager, the tag filter popup and the picker. The window
grows to the longest tag — two columns when they fit, one otherwise,
capped at 60 grid units or 80% of the screen. The button shows only the
whole tags that fit, then a `+N` count.
Unchecking
removes a tag from the game but keeps it for other games, and Save
persists the list; its lock still blocks Download Metadata. A tag
filter button beside the library search narrows the list by tags, and
every selected tag must match by default; a switch makes any selected
tag match, and both the selection and the switch survive a restart. The
count beside each name follows the search, origin, issues, category and
tag selection, so it previews what the next check would leave. A
name that leaves the store is dropped from the selection. The selection
menu sets the tag list of several games at once; clearing every tag from
games that have one asks for confirmation. Apply writes the checked
Current names first, then the checked provider names, deduped
case-insensitively, so the game's own order survives; a list with every
box cleared writes nothing. Age ratings keep one value per board:
checking a provider rating unchecks the current value of the same board,
and the reverse. A lock blocks either list write.
A selection skips the per-game window: **Download Metadata…** in the
selection menu lists the chosen games, resolves each one off the GUI
thread — stored identity first, otherwise a title search in the source
picked in the window — and shows the match and the fields it would
fill. Apply writes the checked rows only: empty fields, no merge, locks
win, and a searched match stores its identity. A batch downloads no
artwork and no ProtonDB tier.
Execution (launch settings first, then the runtime selector and tool,
the Steam Linux Runtime of a local native game, prefix with its
installed and pending
winetricks verbs plus the interactive protontricks/winetricks window,
Create for a missing prefix — the Steam custom dir or a local WINEPREFIX,
made only after a confirmation, while Open never creates one — DXVK and
vkd3d layers, Proton debug switches), Commands (variables, curated
presets and the pre/post commands), Performance
(GameMode, MangoHud, RT upscaler), Display (Gamescope, monitor mode),
System (notifications, idle suspend, network, night light, audio,
Ludusavi saves). The Description box on Details
fills the space the other sections leave, shrinks to five lines with
the window and scrolls longer text inside its frame. The window's
**Artwork** tab picks the manual
icon/cover/banner/background files, an optional Artwork Source AppID (any
Steam AppID whose art overrides the game's own; a local game's
executable icon still beats that AppID's official Steam icon, and a
32 px official icon is upgraded from SteamGridDB when a key is set), the
per-game download
provider (Steam, SteamGridDB, IGDB or VNDB; Steam first by default) and
Fetch/Clear; a local game without an AppID is looked up by name on
SteamGridDB and a stored choice keeps the same art across fetches. IGDB
needs a Twitch application and the IGDB ID that Search Data saves; a
Fetch without one searches the title (an exact match wins, otherwise the
identity picker) and writes the resolved id to `[metadata] igdb_id` on
confirm, so Details and Search Data reuse it. The silent pass also caches
it, and Clear keeps it. IGDB fills the cover and the banner, and its
square icon slot stays with the other providers. VNDB needs no key: it
fills the cover with a visual novel's image and offers every screenshot
as the banner, resolves `[metadata] vndb_id` the same way (a picked id is
written back on confirm, and another visual novel clears the stored
release pick), and leaves the
square icon slot alone too. Fetch Artwork opens a chooser with the
source's candidate images: the row the automatic fetch would pick is
marked **Automatic** and starts selected, the other rows show the rest
of the provider's list, and only the selected images are downloaded on
confirm. Clicking the selected image again keeps that kind: it is
neither downloaded nor filled by the chain, so art from another source
survives a second pass. The Background section reuses the banner
candidates and **Use the Banner** copies the chosen banner into that
slot without a second download. Steam's official candidates keep the
file order (Library Cover 2x/1x, Header; Library Hero) and are probed
so a missing asset stays out; SteamGridDB lists icons, covers and
heroes; IGDB lists its artworks and screenshots after the cover; VNDB
lists every screenshot least flagged first, and the packaging front of
the picked release (`[metadata] vndb_release`) after the visual novel's
own image, which stays the automatic row. Kinds the source cannot
fill (the IGDB/VNDB icon) are filled by the next provider when empty,
and an offered kind is never replaced by a fallback after the confirm.
The identity picker opens only
when a title search cannot decide the game, so its pick never downloads
an image. Preferences → Artwork → **Hide Explicit Artwork** (`[ui]
hide_explicit_artwork`, off by default) drops VNDB images flagged
explicit or violent and SteamGridDB `nsfw` entries from the chooser and
downloads; it never deletes stored artwork, and IGDB and Steam carry no
flags.
Saving a game fills any missing art with
the chosen provider, an existing game included. The
`background` slot is a wide backdrop with no automatic download of its
own: it falls back to the banner art when empty, the chooser can store
an explicit pick (including a copy of the banner), and clearing it never
removes the banner. A local game whose icon slot is still empty shows the icon
embedded in its executable — or in the `.exe` shipped beside a native
launcher, as a Ren'Py port ships — extracted once into the cache. Clear empties
the tile for real: a cleared kind, and every slot of a cleared game,
shows no art — not even Steam's own or the executable's icon — until
Fetch Artwork, which restores the tile even when the art comes from an
Artwork Source AppID. Above the
AppID row, framed thumbnails (icon, banner, background, cover) show what
the list and the cards draw, at the image's own size; a filled frame
hugs the loaded picture with an equal margin on every side, so the art
never touches the rounded corner, and the backdrop's preview matches the
banner's while it has no art of its own. Clicking one picks that file
and the buttons under it download an image from a URL or clear the slot,
while the hover tooltip names the kind and shows the picture larger with
its origin. A pasted URL or a picked file takes any format the Qt
plugins read (AVIF, JPEG XL, HEIF, TIFF, SVG…), and a picked `.exe`
yields its embedded icon; Preferences → Artwork → **Stored Images**
writes them in the chosen format — `auto` is AVIF at quality 85, then
WebP at 90, JPEG at 90, PNG — and **Re-encode Existing Artwork…**
rewrites what is already stored. Images over 4K warn, and over 8192 px
per side or 33 megapixels are refused; a square icon is kept at 1024 px
on its longest side, since nothing draws it bigger. The
dialog opens at half the screen width and the full usable height. The
footer shows the live wrapper summary and a launch-command preview. The
chosen status also appears as a colored disc in the list and a pill on
cards.

**Profiles** — named snapshots per game. Selecting one changes what
launches; saving with a profile active writes the profile (Game
Defaults stays pristine). `Save As...`/`Clone...` manage profiles. The
game dialog footer switch hides the profile bar; the choice persists in
`[ui] show_profile_bar`.

**Global Defaults...** — template copied into new games and by
per-game `Reset to Global Defaults` (persists immediately, with
confirmation). The template holds launch behaviour only: identity,
runtime, graphics, audio, artwork and notes stay per game. Game files
always store complete snapshots; unknown
keys are preserved. Files carry a `config_version` stamp; newer files
warn instead of silently resetting.

## Config files (XDG)

* `$XDG_CONFIG_HOME/tkarcade/games/<gameid>.toml` — per-game snapshot.
* `$XDG_CONFIG_HOME/tkarcade/profiles/<gameid>/<name>.toml` — profiles.
* `$XDG_CONFIG_HOME/tkarcade/defaults.toml` — new-game template only.
* `$XDG_CONFIG_HOME/tkarcade/tags.toml` — the global tag store shared by
  the game picker and the library tag filter.
* `$XDG_DATA_HOME/tkarcade/prefixes/<name>/` — local Windows prefixes
  (default base; Preferences can move it, per-game `runtime.prefix` is
  the base unless `runtime.prefix_exact` makes it the WINEPREFIX itself,
  and the folder is `runtime.prefix_name`, else the
  normalised game name, else the Game ID).
* `$XDG_STATE_HOME/tkarcade/games/<gameid>.log` and `launcher.log`.
* `$XDG_CACHE_HOME/tkarcade/` — e.g. the ProtonDB tier cache.

Game IDs are origin-prefixed: Steam games use `steam-<appid>` and local
games `local-<slug>`, so a future store with numeric IDs cannot collide
with Steam AppIDs. Export/import the configs with
`tkarcade --export FILE` / `--import FILE` (or the GUI buttons); the GUI
Export can also include the stored artwork.
`tkarcade --migrate-ids` renames IDs written by older versions (bare
Steam AppIDs and the old local slug rules; the GUI and the launcher do
it on startup); the config, profiles, winetricks state, logs, history
and local artwork move together.

A local game's ID follows its name while the ID still equals the name's
slug: editing the name moves the ID and everything keyed by it. The
context menu's **Change Game ID…** renames it by hand (local games only;
a Steam ID is derived from the AppID), and Steam shortcuts keep working
because they map to the config by executable. The Game ID and Game Name
rows start locked: click the padlock to edit a field, and a locked ID
ignores name edits. The state saves with the form (`[general]
edit_unlocked` holds the unlocked fields).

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
