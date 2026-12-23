# User guide

The full TKArcade reference. [README](../README.md) covers install and
quick start; development lives in [DEVELOPMENT.md](DEVELOPMENT.md).

- [Quick tour](#quick-tour)
- [Local games](#local-games)
- [Library](#library)
- [Game dialog](#game-dialog)
- [Imports](#imports)
- [Preferences](#preferences)
- [Version manager](#version-manager)
- [Files and XDG](#files-and-xdg)

## Quick tour

1. Install TKArcade and set a Steam game's Launch Options to
   `tkarcade %command%` (or `tkarcade --menu %command%` for the
   pre-launch menu).
2. For a local game, use **Add → Local**, pick the executable and set
   its runtime: `native`, `wine` or `umu`.
3. Open **Preferences** for app-wide options, **Global Defaults** for the
   template of new games, and the game dialog for everything per game.

The library is the main window. Right-click a game for the per-game
actions; the six-tab dialog holds its settings, metadata and artwork.

## Local games

**Add → Local** keeps the game's own origin. The runtime type decides how
it starts:

| `[runtime] type` | Use |
| --- | --- |
| `native` | A Linux executable; optionally inside a Steam Linux Runtime (`steam_runtime`). |
| `wine` | A Windows game under the wine from the game's build list, else the Preferences default, else `wine` from `PATH`. |
| `umu` | `umu-run` with `PROTONPATH` set to an installed Proton build. |
| `proton` | Steam games only: Steam's own Proton integration. |
| `native` (Steam) | Steam's Linux runtime. |

The library derives **Origin** (`Steam`/`Local`) and **Platform**
(`Linux`/`Windows`) from the runtime and shows a compact Runtime label:
`Native`, `Wine`, `UMU`, `Steam Proton`, or the Steam Linux Runtime
labels (`SLR`, `SLR 1.0`–`SLR 4.0`).

A Steam game with no configured runtime prompts at launch: the dialog
opens on Execution with the type inferred from `%command%` preselected
(`proton` when the command carries Proton's `waitforexitandrun` or a
`proton` binary, `native` otherwise). **Not now** launches with that
inferred type and saves nothing, so the prompt returns. A local game
with no runtime is refused (exit 18) until one is chosen.

### Builds

Local Windows games never borrow Steam's Proton. **wine** uses the build
the game selects, else the default Wine build in Preferences, else
`wine` from `PATH`. **umu** runs `umu-run` with a discovered Proton
build.

Proton installs are discovered, never configured: the distro tree
(`/usr/share/steam/compatibilitytools.d`) first, then every Steam library
listed in `libraryfolders.vdf` (its `compatibilitytools.d` and
`steamapps/common/Proton*`). Preferences lists what was found; one build
can be marked as the dialog preselection. A Steam game still keeps
Steam's own compat choice. TKArcade only reads what is on disk: install
Proton with ProtonPlus/ProtonUp-Qt, Wine with the distro.

Wine builds live in one Preferences list (`[ui] wine_versions`,
`name=path` entries) with one default (`wine_default`, empty = `PATH`).
The first row is always `wine` from `PATH`; nothing is copied.

### Prefixes

Local prefixes live under
`$XDG_DATA_HOME/tkarcade/prefixes/<origin>/<name>` by default: local
games under `local/`, itch.io games under `itch/`. Preferences moves the
**base**; a per-game `[runtime] prefix` overrides the base. Both are only
the base: the actual WINEPREFIX of a managed game is a subfolder of the
origin directory.

A prefix from the older layout (`<base>/<name>`) moves to the origin
directory on first use when no game is running and no imported exact
prefix owns it. A failed move keeps the old path in use; nothing is
deleted.

The subfolder is `[runtime] prefix_name` when set (the GUI pins it from
the game name on save, so renaming never moves the prefix), else the
normalised game name (`TK's good-game_1` → `TKsGoodGame1`), else the Game
ID.

An imported game may set `[runtime] prefix_exact = true`: then `prefix`
is the WINEPREFIX itself, `prefix_name` is ignored, and TKArcade never
moves or deletes it because another launcher owns it.

`[runtime] tool` overrides the global choice per game. Its meaning follows
the runtime: a Steam compat tool for `proton`, the Wine build name (or a
raw path) for `wine`, the `PROTONPATH` install for `umu`.
`[runtime] prefix` likewise means Steam's compatdata directory for
`proton` (used as-is) and the prefix base for local games.

`[runtime] winetricks_verbs` runs the host `winetricks` before launch
against an existing prefix (`WINE` is the chosen Wine binary, or the
selected Proton's `files/bin/wine` for umu). Launch once first so the
runtime creates the prefix. In the dialog, **Add…** searches
`winetricks list-all`; the Prefix section lists verbs already in the
prefix, and **Protontricks…**/**Winetricks…** opens the interactive tool.
A Steam game with a custom `[runtime] prefix` uses `winetricks` too
(protontricks only targets Steam's own directory).

`[runtime] steam_runtime` runs a **local Linux** game inside a Steam Linux
Runtime through `umu-run`: `scout`, `soldier`, `sniper` or `steamrt4`
(empty = plain host). umu builds a passthrough tool for native apps, so
the launch only adds `PROTONPATH=umu-<name>` and
`GAMEID=tkarcade-<gameid>`: no WINEPREFIX and no graphics layer. The
field is ignored for Steam games and for Wine/umu games. Runtimes live
in `$XDG_DATA_HOME/umu/`; umu downloads a missing one on the first launch
that asks for it (the dialog and `--validate` report it as a note). Only
a missing `umu-run` refuses (exit 14).

### Graphics layers

`[graphics] dxvk` and `[graphics] vkd3d` copy a matching build into the
prefix at launch and select it through `WINEDLLOVERRIDES`. The version is
per game (`dxvk_version`, `vkd3d_version`); empty uses the layer default
from Preferences, itself empty = newest installed.

Builds live in `$XDG_DATA_HOME/tkarcade/runtimes/<layer>`, one directory
per version, plus the distro trees (`/usr/share/dxvk` and the
`vkd3d-proton` equivalent, read-only, labelled **System Version**) and
any folder registered with **Manage Versions… → Add Folder…**
(`runtimes/.external.json`; the files stay where they are). Archives
dropped into `$XDG_CACHE_HOME/tkarcade/archives` are extracted on the
next GUI scan; a failure is renamed with a `.failed` suffix. The manager
installs any release of the chosen source, a pasted URL or a local
archive file, marks one build as default and deletes managed versions.
See [Version manager](#version-manager).

DXVK covers D3D9/10/11 and vkd3d-proton covers D3D12, so they combine
(`dxvk = true` plus `vkd3d = "proton"`); `vkd3d = "wine"` keeps Wine's
builtin vkd3d, with lower compatibility. A selected version that is no
longer installed is reported by the dialog and `--validate`; the layer
falls back to Wine's builtin instead of choosing another version.

A marker (`tkarcade-graphics.json`) records the copied files;
**Remove from prefix** deletes only those. Only a plain Wine prefix takes
the layers: `umu` and Steam's Proton ship their own DXVK/vkd3d and own
the DLL search path, so the section is hidden and `[graphics]` is
ignored by design. To change those versions, pick another Proton build.

### Configuration examples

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

## Library

### Filters and navigation

The main window filters by name/ID, origin (All Games/Steam/Local) or a
category in the sidebar. Categories show their icon and game count and
stay at `(0)` until deleted. **Edit Categories** (the gear row) edits a
category's icon and games, renames it across every game, or deletes it.
**Set Categories** (the selection menu) adds the checked names to every
selected game, removes the unchecked ones, and leaves a partially
checked name as each game has it.

The tag filter sits beside the search: every selected tag must match by
default, and a switch changes it to any selected tag. The selection and
the switch survive a restart. Counts beside each tag follow the search,
origin, issues, category and tag selection, previewing what the next
check would leave; a name that leaves the store is dropped. The selection
menu sets tags on several games at once with the same checked/unchecked
rule.

The quick filter also accepts operators: `tag:rpg` (repeat for AND,
quotes for spaces), `category:action`, `status:completed`,
`origin:local|steam|itch`, `runtime:native|wine|umu|proton|unset`,
`tier:gold`, `favorite:yes|no` and `played:>10h` (units `h`, `m`, `s`;
operators `>`, `>=`, `<`, `<=`, `=`; no operator means `>=`). Operators
combine with each other and with the remaining text, and unknown
`key:value` tokens stay plain text. The Ctrl+K command palette matches
its game rows with the same operators.

The issues-only filter shows only games that fail validation, and
Advanced Filters adds Favorites Only (also a saved-view criterion).
Mark a game as a favorite from the selection menu, the star beside the
Game section title in Details or the info panel star; favorites show a
star in the list and on cards.

**Import Collections…** in the hamburger menu, Views popover and Ctrl+K
reads Steam's `sharedconfig.vdf` collections and itch.io's `butler.db`
collections read-only and adds the checked ones to
`$XDG_CONFIG_HOME/tkarcade/collections.toml` as Views filters. Only
collections with a configured matching game not yet imported are listed.
The store keeps the source AppIDs/game IDs; current configured games are
resolved dynamically, so games added later appear without reimporting.
Opening Views syncs imported entries from the sources (a missing or
locked source keeps the saved snapshot), and each imported row under
**Collections** has ↻ refresh and × remove; clicking the row filters the
library. They are not categories or tags, never appear in the sidebar
and never edit game configs.

**Views** beside the filter opens the smart-view popover. **Recent** shows
games with recorded sessions sorted by last played. Named views store a
filter combination (origin, category, tags, status, runtime, history,
issues and favorites) in `$XDG_CONFIG_HOME/tkarcade/views.toml`; **Save View…** names the
current filter, **Manage Views…** renames, applies or deletes saved views,
**Clear** resets every filter and **Filters…** opens the advanced filter
dialog (origin, category, status, runtime, issues and history). Applying
a manual filter clears the active view. Ctrl+K also lists saved
`View: <name>` entries, Advanced Filters, Save Current Filter and Manage
Views. The sidebar holds Origins, Favorites and Categories; queries and
collections never add sidebar sections. The **Favorites (N)** action
appears only while there are favorite games in the current hidden mode
(or while the Favorites filter is active); clicking it toggles Favorites
Only. Export and Import carry
`views.toml`.

### Views and columns

The view switcher offers:

- **List** — Icon or Banner art. Banner draws the wide art behind the name
  in the Game column; the art choice is in the view menu.
- **Cards** — 2–6 per row, four by default; covers keep their 2:3 frame.

Ctrl+1/Ctrl+2 switch views; Ctrl+F focuses the filter, F5 reloads,
Ctrl+, opens Preferences, Ctrl+S saves the open game settings or
Preferences and Ctrl+K opens the **Command Palette**. The view, list art,
column count and sort order are remembered.

### Keyboard shortcuts

F1 opens Help, which lists every shortcut. The essentials:

- **Enter** plays the selected game (asks first); **Ctrl+Enter** or
  **Ctrl+E** opens its settings; **Shift+Enter** or **Space** opens
  the info panel; **Delete** removes; **F2** changes the game ID
  (local games); **Ctrl+R** reloads.
- In the filter field, **Esc** clears the text first and drops focus
  on the empty field; **Down**/**Enter** hand focus to the list.
- In the info panel, **Up/Down** walk the games, **Tab** moves
  between clickable rows (Enter/Space activates), and **Esc** closes
  the artwork viewer first, then the panel.

The default table shows Release Date, Origin, Platform, Played, Last
Played and Installed after the game name; Runtime, Wine, ProtonDB, Game
ID, Install Dir and Tags start hidden. Drag headers to reorder,
right-click to show/hide columns, or use **Configure Columns**. Tags
lists the game's tags alphabetically, comma-separated, and sorts by
that text. Release Date uses the manual `[metadata] date` first, else the
Steam store date (cached 30 days). Installed uses
`[general] installed_at`, or the config file's birth time for older
games.

### Actions

Right-click a game for Edit/Copy/Open/Preview Launch/Validate/Clone/
Set Runtime/Bulk Edit/Remove; multi-select works for Remove, Reset,
Set Categories/Tags and Bulk Edit, and shows only multi-game actions.
**Bulk Edit…** changes only the checked fields on every selected game:
Status, Region, Age Ratings, Developer and Publisher; a checked empty
field clears it. **Preview Launch…** shows the exact final
command, extra environment and warnings without launching anything.
**Set Runtime…** applies the runtime to a selection of only Steam or
only local/itch games: Steam takes Proton/Native plus the Steam
Runtime choice (the compat tool stays in Steam's manager); local games
take Native/UMU/Wine plus the Wine/Proton tool. Copy Game ID copies
the canonical ID; Steam games also offer Copy Steam AppID.

A game that exits non-zero within 15 seconds raises a notification
with the likely cause (hook, executable, prefix/runtime, display,
runtime unset) and points to View Logs and Copy Diagnostics; the Played
column tooltip shows the last failure code. The hamburger's **Copy
Diagnostics** copies the version, OS/desktop, tool availability,
selected-game validation and the last log lines.

**Prefixes…** in the hamburger menu lists every managed Wine prefix with
its games (shared prefixes show all of them), its size and **Open
Folder**; sizes are walked in the background.

**Add Game → Local Game** offers **Single Game** and **Scan Folder…**.
Single Game shows the **Profile** and **Runtime** combos and opens the
new-game settings with the profile's fields applied and the runtime
chosen; Scan Folder opens the scan dialog, where every scan option
lives. The profile seeds the new games before the runtime/executable
fields, which win on conflict; the chosen profile is recorded as
provenance. Steam and itch.io additions stay on Global Defaults.

**Scan Folder…** (hamburger menu, or Add Game → Local → Scan Folder…)
walks a folder and its subfolders down to the chosen **Recursion Depth**
(default 2: the folder plus one sublevel) looking for `.sh`, `.AppImage`,
`.jar`, `.exe` and `.html`/`.htm` files, filtered by the **Native**
(`.sh`, `.AppImage`, `.jar`, `.html`/`.htm`) or **Windows (.exe)**
checkboxes; hidden folders, `__MACOSX`, `.git`,
`node_modules` and installer/helper names are skipped. Each candidate
gets its runtime (`native`, `wine`/`umu`, `java` or the browser opener),
shows **In Library** (with the existing game's name in the tooltip) or
a missing-tool/problem note, and the list has three aligned columns
(**Game**, **Status**, **Executable Path**): Game and Status hug their
contents, and the path column takes the remaining width and grows with
the window, eliding only when the dialog is too narrow. When one folder holds both
a native and a Windows candidate (for example a Ren'Py `.sh` + `.exe`),
the native row is preferred and checked; the Windows row starts
unchecked, shows **Possible Duplicate** with an explanatory tooltip and
stays selectable manually. The checked ones become local games on **Add Selected**
using the dialog's Profile (a `.exe` without Wine/UMU is still addable
with a warning; jar/html/sh without their tool or executable bit are
disabled). The initial name is the folder holding the executable; no
UMU/Wine choice is made during the scan.

**Add Steam Games (N)…** in the hamburger menu appears when installed
Steam games have no config yet; the dialog lists them with checkboxes
and **Add Selected** saves the checked ones from the Global Defaults
template in one go.

**Command Palette** (Ctrl+K) searches every game by name or ID (Enter
plays it, Ctrl+Enter opens its settings) and the library actions:
Preferences, Add Game, Import…, Validate All Games, Reload Library,
List/Cards view, Toggle Info Panel, Copy Launch Options, Copy
Diagnostics and Open Logs Folder; arrow keys move, Esc closes.

**View Logs…** opens the live viewer: Game (the wrapper log), Proton
(only when `[debug] proton_log` is on) and Launcher (the global
one-line-per-run log). It follows new lines, copies the current source,
copies a diagnostics bundle and opens the log folder.

**Shortcut…** on a local game (or a local selection) asks for
**Application Menu**, **Desktop** or both. **Create** writes the checked
targets and **Remove** deletes the checked ones that exist; Steam
selections are skipped because Steam owns their entries. Each row shows
**Installed** / **Not Installed** (or “N of M Installed” for a
selection); Remove reports missing targets instead of pretending they
were deleted. Renaming a local game moves its shortcuts to the new ID;
removing the game deletes them. The Desktop box is disabled when no XDG
desktop folder exists. The entry launches `tkarcade --game-id …` and
uses the cached icon.

**Export Selected…** exports the chosen games with optional artwork.
Global defaults, preferences, categories and tags travel too, so the
selection imports cleanly. Preferences carry any saved SteamGridDB or
IGDB API keys; the dialog warns about this and the archive is written
with owner-only permissions (0600), so do not share it.

**Remove Game** moves the config to the Trash instead of deleting it:
the hamburger menu's **Restore Removed Games…** lists what was removed,
how many days remain, and offers **Restore** (refused when a game with
the same ID exists again) and **Empty Trash**. Entries expire after the
days set in Preferences → Library; 0 deletes immediately. Prefixes,
artwork and logs still go through the leftover cleanup separately.

Open actions follow origin and runtime: local games open the executable's
folder (or `launch_cwd`), only Wine/UMU games offer a prefix, and Steam
adds ProtonDB and its shader cache. Double-click plays; middle-click opens
settings. The Played column totals session history (clearable in Session
History). The tray lists recent games for quick launch through Steam.

**Remove Uninstalled Games** drops configs whose Steam install entry or
local executable is gone, after a confirmation.

### Validation

Games with validation issues carry an error or warning badge in the list
and cards. Hover shows the messages; click opens the game's report.
**Validate All Games** in the Tools menu lists the whole library with
issues, and both reports offer **Copy Report**. The CLI equivalent is
`tkarcade --validate`.

### Library backdrop

Preferences → Library can draw the selected game's background art behind
every view (`[ui] library_backdrop`), with Visibility (`[ui]
backdrop_visibility`, 10–60%, off by default) and **Bold Library Text**
(`[ui] backdrop_bold`).

The **info panel** (`[ui] info_panel`, off by default, toggled from
the toolbar) opens at the right edge when you click a game's name
(or its card): wide art, play statistics with the last played date,
runtime, install/prefix paths with their sizes when available, added
date, artwork status and links, with star and hide toggles in the
header and Play and Configure in the footer.
**Background Art in the Info Panel** (`[ui] background_preview`, off
by default) gates the art inside the panel.

Both use the manual background, its cache, then the banner, and neither
downloads anything. The backdrop keeps the whole picture: a sharp,
aspect-fit copy sits over a blurred copy that fills the page, so wide art
is never cropped.

## Game dialog

Six tabs: **Details**, **Execution**, **Commands**, **Performance**,
**Display** and **System**.

### Details

Details holds the game name and ID (both locked by default; click a
padlock to edit), optional `version`/`date`/`tag` metadata shown as name
suffixes, categories, the identity line, the ProtonDB rating (a local
game gets a store search beside it), one banner artwork preview and the
Notes box. Beside the **Game** title, icon buttons toggle **Favorite**
(star) and **Hidden** (eye); both are draft state saved with the game
and show a `●` dot when changed.

Developer, publisher, genre, series, age ratings, region, status,
description and Notes stay manual. Tags and Genre are title-cased,
deduped case-insensitively and sorted alphabetically; Genre stores its
values joined with `; `. Every metadata row has a lock that
keeps it out of downloads; the button beside the game title locks or
unlocks them all. Age ratings show CERO/ClassInd/ESRB/PEGI first and the
other boards behind a divider.

**Version History…** (also in the game context menu) lists the last
ten saved config snapshots (newest first) with a diff against the live
file and **Restore**; the live config is snapshotted first, so a restore
is reversible. Snapshots live in
`$XDG_STATE_HOME/tkarcade/config-history/<gameid>.tar.zst` and are taken
before Save, Reset to Global Defaults, Apply Profile, Bulk Edit and
restore; identical content is not duplicated.

The icon beside **Information** opens **Search Data**.

For a Steam game, the **Dependency Status** footer also carries
**Install in Steam** and **Remove from Steam** buttons: they write
`tkarcade %command%` into every profile's `localconfig.vdf` (Steam
must be closed; the confirmation shows the current options), keep a
copy of each file under `$XDG_STATE_HOME/tkarcade/backups/steam/`,
and Remove only clears the value when it is exactly
`tkarcade %command%`.

### Search Data

Two tabs: **Metadata** and **Artwork**.

Metadata picks the provider (Steam, VNDB or IGDB) and holds the Steam
AppID, VNDB and IGDB identity fields. A known Steam AppID (a Steam game's
own, or a local game's store link) is looked up on open and leaves no
query row; a local game without one searches the Steam store by title.
A stored VNDB/IGDB id fills the query; an id typed in place of a title
goes straight to the provider; a title lists candidates.

Under the VNDB id, a Language filter narrows the linked releases, and the
Release pick drives the preview's Release Date and Publisher; Save stores
it as `[metadata] vndb_release` and Details shows `v2002/r1234`.

The answer arrives as per-field preview rows in **Current** and **New**
columns, each value with a checkbox and the provider named in New. The
column headers check or clear a whole side; **Reset** drops the answer
and candidates; **Apply** writes exactly the checked selection (typed
scalars stay selected; locks win). A value the game already has appears
struck through and dimmer. Developer, publisher and genre are lists split
on `;` (or a comma-only older value) and written with `; `.

Save persists the draft and fills missing artwork with the chosen
provider. Details shows the identities as a **Matches:** line; a newly
added Steam game fills its own store entry on save (empty fields only,
locks respected, tags and release date included).

IGDB needs a free Twitch application (Client ID and Secret in
Preferences → Artwork → API Keys). The Twitch console asks for an OAuth
redirect URL; any public HTTPS address works because the download uses
the client-credentials grant and never redirects.

The Tags row lists the game's own tags and the provider's tags as
checkboxes. Steam contributes genres, store features and the franchise;
IGDB genres, franchise, themes and keywords; VNDB non-spoiler tags rated
2.0+ (top 20). Tags are not categories: they stay out of the sidebar and
the category store.

Details shows the tags next to Series in a button that opens a checkable
picker: the game's tags first, alphabetically, then the global
`tags.toml` store, with
new names typeable and matching store names offered. A tag can carry a
color from a fixed palette (the manager's dot); its dot shows in the
manager, filter and picker. The picker grows to the longest tag, two
columns when they fit, capped at 60 grid units or 80% of the screen;
the button shows the tags that fit plus `+N`. Unchecking removes a tag
from the game but keeps it for others. The tag lock still blocks Download
Metadata.

A selection skips the per-game window: **Download Metadata…** in the
selection menu lists the chosen games, resolves each off the GUI thread
(stored identity first, else a title search in the window's source), and
shows the match and fields it would fill. Apply writes the checked rows
only: empty fields, no merge, locks win, and a searched match stores its
identity. A batch downloads no artwork and no ProtonDB tier.

### Artwork tab

The Artwork tab picks the manual icon/cover/banner/background files, an
optional **Artwork Source AppID** (any Steam AppID whose art overrides
the game's own; a local game's executable icon still beats that AppID's
official Steam icon, and a 32 px official icon is upgraded from
SteamGridDB when a key is set), the per-game provider (Steam,
SteamGridDB, IGDB or VNDB; Steam first by default) and Fetch/Clear.

A local game without an AppID is looked up by name on SteamGridDB; a
stored choice keeps the same art across fetches.

IGDB needs a Twitch application and the IGDB ID that Search Data saves.
Fetch without one searches the title (an exact match wins, otherwise the
identity picker) and writes the resolved id to `[metadata] igdb_id` on
confirm. IGDB fills cover and banner; its square icon slot stays with the
other providers.

VNDB needs no key: it fills the cover with a visual novel's image and
offers every screenshot as the banner. It resolves `[metadata] vndb_id`
the same way; a picked id is written back on confirm, and another visual
novel clears the stored release pick. VNDB has no square icon either.

A game's web links live in `[metadata] links` (name/url rows, edited
in the Details tab's Links section and opened in the default browser).
Download Metadata appends the provider's page — the Steam store page,
the VNDB or IGDB entry — when the game does not carry that URL yet;
manual links are never touched.

**Fetch Artwork** opens a chooser with the source's candidates: the row
the automatic fetch would pick is marked **Automatic** and starts
selected; only the selected images download on confirm. Clicking a
selected image again keeps that kind (no download, no chain fill), so art
from another source survives a second pass. The Background section reuses
the banner candidates; **Use the Banner** copies the chosen banner into
that slot without a second download.

The chooser also appends **Local Folder** candidates from a local
game's folder and up to two subfolder levels: `cover.*`, `banner.*` or
`header.*`, `background.*`/`backdrop.*`/`hero.*`, `icon.*`/`logo.*` and a
single `.ico` for the icon, case-insensitive, without following symlinks.
A chosen local image is copied into the game's manual artwork slot; the
game folder is never changed.

Steam's official candidates keep the file order (Library Cover 2x/1x,
Header; Library Hero) and are probed so a missing asset stays out;
SteamGridDB lists icons, covers and heroes; IGDB lists artworks and
screenshots after the cover; VNDB lists screenshots least flagged first,
then the packaging front of the picked release (`[metadata]
vndb_release`), after the visual novel's own image, which stays the
automatic row. Kinds the source cannot fill (the IGDB/VNDB icon) are
filled by the next provider when empty; an offered kind is never replaced
by a fallback after confirm. The identity picker opens only when a title
search cannot decide the game, so its pick never downloads an image.

Preferences → Artwork → **Hide Explicit Artwork** (`[ui]
hide_explicit_artwork`, off by default) drops VNDB images flagged
explicit or violent and SteamGridDB `nsfw` entries from the chooser and
downloads; it never deletes stored art. IGDB and Steam carry no flags.

Saving a game fills missing art with the chosen provider, an existing
game included. The `background` slot is a wide backdrop with no automatic
download: it falls back to the banner, the chooser can store an explicit
pick (including a copy of the banner), and clearing it never removes the
banner.

A local game whose icon slot is empty shows the icon embedded in its
executable (or in the `.exe` beside a native launcher, as a Ren'Py port
ships), extracted once into the cache. Clear empties the tile for real:
a cleared kind, and every slot of a cleared game, shows no art until
Fetch Artwork, even when the art would come from an Artwork Source AppID.

Above the AppID row, framed thumbnails (icon, banner, background, cover)
show what the list and cards draw, at the image's own size; a filled
frame hugs the picture with an equal margin. Clicking one picks that
file; the buttons under it download from a URL or clear the slot, and the
hover tooltip names the kind and shows it larger with its origin.

A pasted URL or picked file takes any format the Qt plugins read (AVIF,
JPEG XL, HEIF, TIFF, SVG…); a picked `.exe` yields its embedded icon.
Preferences → Artwork → **Stored Images** writes them in the chosen
format (`auto` is AVIF at quality 85, then WebP at 90, JPEG at 90, PNG);
**Re-encode Existing Artwork…** rewrites what is stored. Images over 4K
warn; over 8192 px per side or 33 megapixels are refused. A square icon
is kept at 1024 px on its longest side.

### Execution, Commands, Performance, Display and System

- **Execution** — launch settings, **Working Directory**, **Install
  Size** after it (cached per game and recalculated only when the game's
  Version metadata or install folder changes, or with **Refresh**),
  runtime selector and tool, the Steam
  Linux Runtime of a local native game, prefix (with its on-demand size
  and **Refresh**) and installed/pending
  winetricks verbs plus the interactive tool, **Create** for a missing
  prefix (Steam custom dir or local WINEPREFIX; only after confirmation;
  **Open** never creates one), DXVK/vkd3d layers and Proton debug
  switches.
- **Commands** — environment variables, curated presets and pre/post
  commands. The post command also receives `TKARCADE_APPID`,
  `TKARCADE_EXIT_CODE` and `TKARCADE_DURATION` (seconds).
- **Performance** — GameMode, MangoHud and the RT upscaler.
- **Display** — Gamescope and monitor mode.
- **System** — notifications, idle suspend, network, night light, audio
  and Ludusavi saves. In **Saves (Ludusavi)**, **Check Coverage…**
  resolves the game in Ludusavi's manifest; **Back up Now…** runs
  `ludusavi backup` and **Restore…** previews the file count/bytes,
  asks for confirmation and runs `ludusavi restore` (status shown in the
  section); **Open Ludusavi…** launches the tool.

The Description box fills the space the other sections leave; it shrinks
to five lines with the window and scrolls longer text.

The window opens at half the screen width and the full usable height.
The footer shows the wrapper summary and a launch-command preview. The
chosen status appears as a colored disc in the list and a pill on cards.
Closing the window (Cancel, Escape or the close button) with unsaved
changes asks Save, Discard or Cancel. Fields changed since the window
loaded or last saved show a `●` before their label; reverting removes
the marker. Categories are listed and saved alphabetically in the
field and in the Add Categories picker. Right-click **Hide Game** (or
**Unhide Game** when shown) and the eye icon beside the Game section
title in Details toggle a non-destructive hidden flag; the hamburger menu's
**Hidden Games** submenu chooses **Don't Show**, **Show Hidden Last** or
**Only Hidden**. **Show Hidden Last** puts visible games first and lists
hidden games under a tinted **Hidden Games (N)** band in list and cards;
those hidden rows and cards are muted and carry an eye-off badge (icon only)
while keeping normal selection and actions. **Only Hidden** shows hidden
games alone across the library at full contrast, or a **No Hidden Games**
empty state with no Add/Import buttons when there are none. Hidden games stay installed, launchable via
Steam/shortcuts/CLI and present in configs/export; when shown they
play/edit normally with the eye-off marker. Settings windows
are non-modal: opening Edit for another
game while one is open creates a parallel window, and two windows sit
side by side when the screen fits their minimum widths. Editing an
already open game focuses its window instead of duplicating it.

### Profiles and Global Defaults

**Profiles…** in the header and the tray edits the **Default** template
and the named global profiles. The selector at the top switches between
them; **New…**, **Rename…** and **Delete** manage the named ones, and
**Save** writes the profile on screen. Names keep spaces and Unicode.
Default keeps the launch-behaviour fields only; a named profile also
stores the runtime choice, the graphics layers, the audio sink, and
the Details fields: Categories, Age Ratings and Region. Its prefix and
identity stay per game; Tags, the other Information fields, artwork
and notes stay per game too. With Native, the profile also
stores the Steam Runtime; its Wine/umu tool is the local tool, not
Steam's compat tool.

**Apply Profile…** (game window and context menu) copies the chosen
settings into a game: one game gets a per-field comparison, several use
the group checkboxes (Commands, Performance, System, Runtime, Graphics,
Audio, Details). Only changed fields start checked; the environment
merges, and the game's prefix and identity are never touched. A named
profile's Details group carries Categories, Age Ratings and Region;
Default skips it. The last applied profile is recorded as provenance, not as a live
link: editing a profile does not change games until it is applied again.

**Default** is the profile used as the base when a game is created or a
profile is applied without choosing another one. **Reset to Global
Defaults** applies it to an existing game (persists immediately, after
confirmation). Default holds launch behaviour only: identity, runtime,
graphics, audio, artwork and notes stay per game, and applying Default
never changes a game's Categories, Age Ratings or Region.

There are no per-game profiles. Imports no longer create `lutris`,
`faugus` or `steamtinkerlaunch` snapshots; existing games stay untouched,
and a SteamTinkerLaunch import writes its mapped settings to the live
config.

Game files always store complete snapshots; unknown keys are preserved.
Files carry a `config_version` stamp; newer files warn instead of
silently resetting.

## Imports

**Add Game → itch.io Game** lists the games installed by the itch.io app
and opens the settings with the executable, runtime and `[store]`
identity already filled. It reads the app's database read-only and never
downloads, installs or updates a game; an unconfigured game gets an
`itch-<slug>` ID and a managed prefix under `<prefix_base>/itch/`.
Without the app the list reports that its database was not found;
already configured games keep launching. HTML games open in the browser
named by `[ui] web_browser` (Preferences → Runtime → Web Browser; empty
uses the system opener); the preference applies to new imports and
target repair, while existing games keep their executable field. A
configured browser that cannot be found is reported instead of falling
back silently.

**Import…** reads an export tarball, a Lutris or Faugus library,
SteamTinkerLaunch configs, or the predecessor project.

The Lutris and Faugus pages list installed games with a checkbox: new
games start checked, games already in the library start unchecked and
stay untouched. Runners without a TKArcade equivalent are disabled with
the reason. Importing a single new game opens its settings window; a
larger import only reports
how many were created. A **Profile** selector and the group checkboxes
seed the new games before the source fields; unchecked groups are
skipped.

An imported game keeps the other launcher's WINEPREFIX
(`[runtime] prefix_exact`), arguments, environment, hooks,
MangoHud/GameMode switches and categories, plus a non-Steam store
identity (`[store] kind`/`id`) while keeping its `local-*` ID. New games
start from the selected profile (or Global Defaults); existing games are
skipped. The source only turns settings on and merges its environment, so a
default it does not know survives. Lutris Gamescope options become
`[gamescope]` arguments; MangoHud variables (`MANGOHUD`, `MANGOHUD_DLSYM`,
`MANGOHUD_CONFIGFILE` inside the MangoHud directory) become
`[mangohud]` options instead of `[env]` entries; a variable with no
equivalent stays.

Everything inside a trailing `[version]` moves into `[metadata] version`,
whatever its shape (`Game [v1.05 Premium]`), and the parenthesized labels
after it become `[metadata] tag`, all of them (`Game [v17] (Completed)
(FVA)` stores `Completed, FVA`). Without a version bracket, a known state
label (`(Completed)`, `(On Hold)`…) still moves; ordinary parentheses
such as `(1993)` stay in the name. The import list shows each entry's
exact source title, so a game is picked by its full
`Name [version] (TAG)`.

Every config import first writes an automatic backup of the current
configs under `$XDG_STATE_HOME/tkarcade/backups/` (the newest ten are
kept); Preferences → Library shows their count and size and can clear
them.

Nothing is written to the other launcher's files, and the import
downloads no artwork or metadata. Paths are compared as text, never
stat'ed: a game on a disconnected external drive is listed disabled with
the reason instead of blocking the window, and the reader runs in the
background.

## Preferences

Preferences has five tabs:

- **General** — interface Language (asks for a restart when changed) and
  **Show Launch Command Preview**.
- **Library** — Background Art in the Info Panel, Background Behind
  the Library with Visibility, Bold Library Text, Keep Removed Games
  (Days, default 30; 0 deletes at once), Import Backups (count, size
  and Clear), Caches (downloaded artwork, manual artwork and provider
  sizes, computed in the background) and Cache Budget
  (downloadable-cache limit in MB, 0 = off; manual artwork is exempt
  and shown separately).
- **Artwork** — Artwork Source, Hide Explicit Artwork, API Keys
  (SteamGridDB, IGDB), Stored Images (Format, Quality, Re-encode).
- **Runtime** — Prefix, Wine & Proton defaults, Graphics Layers
  (DXVK/vkd3d defaults), Web Browser (browser for itch.io HTML games) and
  Downloads (Download Mirror).
- **Tray** — Enable Status Bar Icon, Icon Style, Minimize/Close to Tray,
  Close to Tray When a Game Starts (hides while a tracked game runs and
  returns when it exits), Recent Games and count.

The artwork source and API keys are global defaults; each game's
Artwork tab can override the source for its own downloads. The Proton
default is a dialog preselection only: a Steam game launches with
Steam's own compat choice. Closing Preferences with unsaved changes
asks Save, Discard or Cancel; changed fields show a `●` marker before
their label.

## Version manager

**Manage Versions…** in Preferences → Runtime opens the layer manager for
DXVK or vkd3d-proton:

- Lists every build with its origin (official, fork, URL, external or
  system) and marks the default for new games.
- **Install** any release of the chosen source, a pasted archive URL or a
  local archive file (`.tar.gz`, `.tar.zst`, `.zip`).
- The download mirror (`[ui] download_mirror`) prefixes GitHub asset URLs
  with an `https://` host, ghproxy style; empty downloads direct, and a
  pasted archive URL is not rewritten. A release without a `sha256`
  digest downloads direct, an asset must match the release size, and a
  redirect away from `https://` is refused.
- Sources are official, DXVK-Sarek or the discontinued DXVK-GPLAsync for
  DXVK, or a custom `owner/repo`.
- Installed builds keep the three newest managed versions per layer; the
  default and any version pinned by a game are never pruned, and builds
  from the archive cache, an external folder or the distro tree are left
  alone.
- **Remove from prefix** deletes only the files a layer copied (the
  `tkarcade-graphics.json` marker). Managed versions can be deleted from
  the list; external folders are only unregistered.

The launcher never downloads or unpacks anything: downloads happen in the
GUI manager.

## Files and XDG

- `$XDG_CONFIG_HOME/tkarcade/games/<gameid>.toml` — per-game snapshot.
- `$XDG_CONFIG_HOME/tkarcade/profiles/<name>.toml` — named global profiles.
- `$XDG_CONFIG_HOME/tkarcade/defaults.toml` — new-game template only.
- `$XDG_CONFIG_HOME/tkarcade/tags.toml` — global tag store shared by the
  picker and the library tag filter.
- `$XDG_CONFIG_HOME/tkarcade/categories.toml` — categories and icons.
- `$XDG_CONFIG_HOME/tkarcade/views.toml` — saved smart views.
- `$XDG_CONFIG_HOME/tkarcade/collections.toml` — imported Steam/itch.io
  collections shown as Views filters.
- `$XDG_STATE_HOME/tkarcade/games/<gameid>.log` and `launcher.log`.
- `$XDG_STATE_HOME/tkarcade/trash/` — configs of removed games waiting
  for Restore (expired after the Preferences Library days).
- `$XDG_STATE_HOME/tkarcade/backups/` — automatic pre-import backups
  (newest ten).
- `$XDG_CACHE_HOME/tkarcade/` — artwork, provider and ProtonDB caches.
- `$XDG_DATA_HOME/tkarcade/prefixes/<origin>/<name>/` — managed Windows
  prefixes (`local/` today).
- `$XDG_DATA_HOME/tkarcade/runtimes/<layer>/` — managed DXVK/vkd3d builds.
- `$XDG_DATA_HOME/umu/` — Steam Linux Runtimes downloaded by umu.

Game IDs are origin-prefixed: `steam-<appid>`, `local-<slug>` and
`itch-<slug>`. A local game's ID follows its name while the ID still
equals the name's slug: editing the name moves the ID and everything
keyed by it. An itch.io ID is fixed at Add Game and never follows a name
edit. The context menu's **Change Game ID…** renames local games only; a
Steam ID is derived from the AppID and an itch.io ID from the title
slug at Add Game. Steam shortcuts keep working because they map to the config by
executable. Game ID and Game Name start locked; click the padlock to
edit, and a locked ID ignores name edits. The state is stored in
`[general] edit_unlocked`.

Export/import the configs with `tkarcade --export FILE` / `--import FILE`
or the GUI buttons; the GUI export can also include the stored artwork.
TKArcade 1.0 reads only canonical IDs: run `--migrate-ids` with a pre-1.0
build before upgrading, because the command and the automatic rename are
gone.
