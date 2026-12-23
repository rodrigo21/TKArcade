# Changelog

All notable changes to TKArcade are documented here.
Breaking config changes are called out explicitly under `Changed`.

## [1.9.0] - 2026-12-23

### Added
- Sidebar **Favorites (N)** action between Origins and Categories
  toggling Favorites Only; it hides when empty unless the filter is
  active, and its count follows the current hidden-games mode.
- Game Settings → Execution shows **Install Size** after Working
  Directory. The size is cached per game under
  `$XDG_CACHE_HOME/tkarcade/install-size/` and recalculated only when the
  saved Version metadata or install folder changes, or with **Refresh**.
- Favorite and Hidden toggles moved from the Details form rows to icon
  buttons beside the **Game** section title (the star matches the info
  panel; the eye toggles hidden); changed icons show a `●` dot.
- The info panel header gains the hide/unhide toggle next to the
  favorite star; its Play card shows install and prefix sizes when
  available, runtime and last played, and Details shows the added date.
- Folder scan for local games: Add Game → Local now offers **Single
  Game** (Profile + Runtime) and **Scan Folder…**, the latter opening the
  scan dialog that owns every scan option: folder, recursion depth
  (default 2), **Profile** and **Native** / **Windows (.exe)** filters
  (Wine and UMU are not split), also reachable from the hamburger menu.
  It lists `.sh`/`.AppImage`/`.jar`/`.exe`/`.html` candidates with their
  runtime and problem notes, and adds the checked ones as local configs
  from the Global Defaults + chosen profile (initial name = containing
  folder; already-added rows show **In Library** with the existing game
  name in the tooltip and stay disabled). The list uses three aligned,
  content-sized columns (**Game**, **Status**, **Executable Path**),
  with the path column taking the remaining width and growing with the
  window. When a folder has
  both native and Windows executables, the native row is preferred and
  checked while the Windows row starts unchecked with **Possible
  Duplicate** and an explanatory tooltip. Single Game also accepts a
  Profile before opening Game Settings.
- Spanish (`Español`) and German (`Deutsch`) GUI catalogs, shipped in
  the wheel and offered in Preferences → Language; the translation
  refresh script and `tests/test_i18n.py` now cover every catalog. These
  two catalogs are machine-translated and have not been reviewed by
  native speakers; corrections are welcome.
- **Prefixes…** in the hamburger menu: lists every managed Wine prefix
  with the games sharing it, its size (walked in the background) and an
  **Open Folder** button; missing prefixes are marked.
- Batch add of detected Steam games: the hamburger menu shows
  **Add Steam Games (N)…** when unconfigured installed games exist; the
  dialog lists them with checkboxes and creates their configs from the
  Global Defaults template in one go.
- Ludusavi saves panel (Game Settings → System → Saves): **Back up Now…**
  runs a manual backup, **Restore…** previews the file count/bytes and
  asks for confirmation before restoring, and the section shows the
  result status; coverage check and Open Ludusavi stay.
- Config version history: the last ten snapshots per game are kept in
  `config-history/<gameid>.tar.zst` (taken before Save, Reset, Apply
  Profile, Bulk Edit and restore; identical content is skipped). A
  **Version History…** dialog (Details tab and context menu) shows the
  timestamped versions with a unified diff and restores one, snapshotting
  the live config first.
- Quick-filter operators in the library search: `tag:`, `category:`,
  `status:`, `origin:`, `runtime:`, `tier:`, `favorite:` and `played:`
  (comparisons with `h`/`m`/`s` units), combined with plain text; the
  Ctrl+K command palette accepts the same operators for its game rows.
- CLI control: `tkarcade --play ID` launches a game like the GUI Play
  button (local/itch directly, Steam via the client), `--terminate [ID]`
  sends SIGTERM to the running game's launcher (all running games without
  an ID) and `--status` prints running games and launcher PIDs as JSON.
- Favorite games: mark a game as a favorite from the context menu,
  the Details tab or the info panel; favorites show a star in the
  list and on cards, and the advanced filter and saved views gain a
  Favorites Only criterion.

### Fixed
- The AppImage build keeps the verified appimagetool copy outside the
  bundler's work directory, fixing a 404 in the 1.8.1 build script.
- Sidebar row labels and icons are vertically centered between the
  divider lines in the desktop style.

## [1.8.1] - 2026-12-22

### Added
- Preferences → Library shows the artwork and provider cache sizes,
  and Clean Up Leftovers rows show each removed game's cached artwork
  size and newest file date.
- Optional cache budget in Preferences → Library: when enabled, the
  oldest downloaded artwork/provider entries are evicted once the
  total passes the limit, and oversized new downloads are refused
  instead of cached. Manual artwork is never touched.

### Fixed
- Cache budget eviction no longer deletes the per-game artwork
  manifest, so art the user cleared stays cleared and stored provider
  ids survive eviction.
- Cache budget eviction marks the evicted artwork kinds in the
  manifest, so the background fetch on window open no longer
  re-downloads them (Fetch Artwork still restores them).
- Preferences → Library shows manual artwork as its own total in the
  Caches line, separate from the downloadable artwork the budget
  counts.
- Importing a config archive now refuses archives past size caps
  (20 MB per member, 1 GB total) and game config names that collide
  after sanitization, instead of expanding them without bound.
- Installing or removing TKArcade's Steam Launch Options no longer
  overwrites changes Steam itself made to `localconfig.vdf` while the
  write was being prepared.
- Runtime version pruning now skips entirely when the preferences or
  any game config cannot be read, instead of deleting the default or
  a pinned DXVK/vkd3d-proton build.
- Playing a local or itch.io game that is already running is refused
  instead of spawning a second launcher on the same prefix, and a
  launch that fails before its running record appears frees the Play
  button as soon as its log line lands.
- Saving game settings no longer overwrites changes written by
  background metadata or artwork updates while the dialog was open.
- Leftover prefix cleanup rechecks whether the game is live again
  before deleting its prefix.

## [1.8.0] - 2026-12-22

### Added
- Multiple game settings windows can be open at once for comparing two
  games: settings windows are non-modal, a second game opens a parallel
  window, two windows tile side by side when they fit (cascading on
  narrow screens or with three or more), and asking Edit on an already
  open game focuses its window instead of duplicating it. Apply Profile
  reloads every open window for the affected games.
- **Ctrl+S** activates **Save** in the game settings and Preferences
  windows.
- Games can be hidden from the library without uninstalling or deleting
  them: right-click **Hide Game(s)** / **Unhide Game(s)** or use the
  **Hidden from the Library** checkbox in Details. The hamburger
  **Hidden Games** submenu chooses **Don't Show**, **Show Hidden Last**
  or **Only Hidden** (**Show Hidden Last** groups hidden games under a
  full-width **Hidden Games (N)** band, mutes hidden rows/cards and shows
  an eye-off badge (icon only); **Only Hidden** shows hidden games alone at
  full contrast, with a **No Hidden Games** empty state when there are
  none, eye-off markers in list/cards/info panel). Hidden games stay
  launchable via Steam, shortcuts and CLI; hidden games leave
  every GUI library surface, counts, search/Ctrl+K, validation batch,
  History and tray recents unless shown, and **Only Hidden** hides the
  non-hidden games from all of those surfaces.

### Fixed
- The Arch packages depend on `python-zstandard`, so vkd3d-proton
  `.tar.zst` archives unpack on Python below 3.14.
- Categories in the game settings window appear alphabetically
  (case-insensitive) both in the Categories field and in the Add
  Categories picker; accepting the picker and saving write the sorted
  list.
- Validation warming reschedules through a `QTimer` owned by the game
  model and stopped with its polling timers, so a pending chunk can no
  longer fire into a destroyed model and crash the Python 3.12 CI
  between tests.
- Importing an export tarball names any imported games that carry
  pre/post launch commands, in the GUI result and on the CLI, so a
  shared backup cannot run a foreign hook unnoticed on first Play.
- Metadata provider answers are read with the same 8 MB cap as artwork
  downloads, config updates from concurrent writers are serialized per
  game, and the metadata cache writes atomically.
- Steam launch-option backups keep only the ten newest copies, and
  validation results warm in chunks after each library refresh, so
  paints and the issues filter never block on validation probes.
- The standalone game editor's footer fits its width on narrow screens,
  so Cancel is no longer clipped while Launch and Save & Launch show.

### Changed
- **Apply Profile…** in the game settings window now sits in the
  bottom button row with **Diff vs Defaults** and **Reset to Global
  Defaults**, instead of above the tabs.
- Closing the game settings or Preferences window with unsaved changes
  now asks Save / Discard / Cancel instead of discarding silently;
  Save writes and closes, Discard drops the draft, Cancel keeps the
  window open. Fields changed since the loaded or last-saved state show
  a `●` marker before their label, checkbox text or group title.

## [1.7.0] - 2026-12-18

### Added
- **Import Collections…** in the hamburger menu, Views popover and
  command palette reads Steam (`sharedconfig.vdf`) and itch.io
  (`collections`/`collection_games`) collections read-only and adds the
  checked ones to `collections.toml` as Views filters. Stored source IDs
  resolve current configured games dynamically; opening Views syncs them
  from the sources, and each imported row has ↻ refresh and × remove.
  They never become categories or tags and never touch the sidebar.
- **Views button and smart views** in the library header: the Views
  popover offers the built-in Recent view, saved filter combinations in
  `views.toml`, Save View…, Manage Views… and Advanced Filters; Ctrl+K
  lists `View: <name>` and the view actions. Views travel in Export and
  Import; the sidebar stays Origins and Categories only.
- **Close to Tray When a Game Starts** preference
  (`[ui] close_to_tray_on_game_start`) hides the TKArcade window when a
  tracked game starts and brings it back when it exits; it applies only
  while the tray icon is active.
- **Web Browser** preference (`[ui] web_browser`) selects the browser
  used for itch.io HTML games at Add Game and target repair; empty keeps
  the system opener.

### Fixed
- The game model stops its polling timers before Python frees its Qt
  wrapper, avoiding the PySide6 6.12 teardown crash on Python 3.12.

## [1.6.2] - 2026-12-16

### Changed
- The main window title shows the app version and running game names;
  the tray icon tooltip shows `TKArcade` and the running game names
  without the version.

## [1.6.1] - 2026-12-16

### Fixed
- **Remove from Steam** clears `tkarcade %command%` only from profiles
  that hold that exact value, skips duplicate Steam roots, and keeps one
  backup of each original `localconfig.vdf`.
- Export archives and automatic backups are written with owner-only
  permissions (0600); the export dialog and CLI warn that preferences
  carry saved SteamGridDB/IGDB API keys.
- **Preview Launch** and `--dry-run` no longer migrate prefixes or
  install DXVK/vkd3d files into a prefix.
- Deleting a tag or category leaves the store entry in place when any
  game config cannot be updated; bulk tag/category edits, profile
  application and background artwork/metadata writes reread each config
  at save time so concurrent changes are not overwritten.
- Invalid `defaults.toml`, global profiles, categories and tags are
  copied to `.bak` before a save; invalid defaults and named profiles
  show the read warning in the settings dialog.
- Steam artwork lookups read the stored IGDB/VNDB IDs and VNDB release
  pick from `steam-<appid>.toml` instead of looking for a bare-number
  config.
- A second launch of the same game keeps its running record when the
  first launcher exits. Local artwork files over 20 MB are rejected
  before being read into memory. The IGDB token cache is created with
  owner-only permissions immediately, not after the first write.
- Inside an AppImage, restart and desktop shortcuts launch the AppImage
  file instead of the temporary mount's interpreter. History appends and
  rewrites/clear-all share a log lock and atomic replacement, so a game
  exit is not lost during a history edit.
- Batch metadata Apply only uses the preview cache and never downloads
  or waits on the GUI thread. Hook timeouts terminate the hook's whole
  process group, local folder artwork scanning runs in the worker,
  Clipboard notices stay short, and dead GameListModel delegates were
  removed.
- Tarball export and import run in worker threads and report through
  `exportFinished`/`importFinished`; the library refresh reuses one
  loaded config map and caches parsed Steam appmanifests. The global
  launcher log keeps its newest half above 2 MB and parsed sessions are
  cached by file signature.
- Review follow-ups: a cancelled pre-hook stops its process group,
  tag/category renames keep the old store entry when a game write
  fails, import/export workers always report failures (including
  truncated archives), history trimming counts UTF-8 bytes, running
  records lock writes, clears, reads and sweeps (read-only preview and
  dry-run leave them untouched), expired metadata previews say so,
  Steam launch-option writes prepare every profile before touching any
  and store private backups, and export closes its file when permission
  setting fails.
- A failed `--dry-run` prints its error without sending a desktop
  notification or writing a global log entry.

## [1.6.0] - 2026-12-14

### Added
- **Command Palette** (Ctrl+K): search games by name or ID (Enter
  plays, Ctrl+Enter edits) and run library actions (Preferences, Add
  Game, Import, Validate All, Reload, views, Info Panel toggle, Copy
  Launch Options, Copy Diagnostics, Open Logs).
- Fetch Artwork appends Local Folder candidates from a local game's
  folder (up to two subfolder levels): cover, banner/header,
  background/backdrop/hero, icon/logo and a single .ico; a pick is
  copied into the manual artwork slot.
- The Execution tab shows the opened game's prefix size on demand
  (background walk, session cache, Refresh); nothing is scanned at
  startup.
- **Bulk Edit…** sets or clears Status, Region, Age Ratings, Developer
  and Publisher on the selected games, field by field.
- **Set Runtime…** in the game context menu sets runtime.type and
  the tool (local/itch) or runtime.type and steam_runtime (Steam) on
  a selection of one origin; a mixed selection hides the entry.
- **Install in Steam** and **Remove from Steam** in the Dependency
  Status footer write `tkarcade %command%` into every profile's
  `localconfig.vdf` with Steam closed, a confirmation showing the
  current options, a backup under `state/backups/steam/`, and a Remove
  that only clears the exact value.
- A game that exits non-zero within 15 seconds shows a notification
  with the likely cause and points to View Logs and Copy Diagnostics.
  The Played column tooltip carries the last failure exit code.
- **Preview Launch…** in the game context menu shows the final
  command, extra environment and warnings without launching.
- **Copy Diagnostics** in the hamburger copies the version,
  OS/desktop, tool availability, selected-game validation and the
  last log lines.
- The post command receives `TKARCADE_APPID`, `TKARCADE_EXIT_CODE`
  and `TKARCADE_DURATION`.
- Removed games go to a Trash for 30 days (Preferences → Library
  sets the days; 0 deletes at once). Restore Removed Games... in the
  hamburger lists them with the days left, restores a config (refused
  when the ID exists again) and empties the trash.
- Every config import writes an automatic pre-import backup tarball
  and keeps the newest ten. Preferences → Library shows the count and
  size and clears them.
- Named global profiles also carry Categories, Age Ratings and
  Region: the profile editor opens on Details and shows those
  fields (Tags and the other Information fields stay per game),
  Apply Profile lists them under a new Details group (single-game
  diff and multi-selection checkbox), and the Lutris/Faugus import
  applies them. Default stays launch-only and never clears a game's
  details.

## [1.5.2] - 2026-12-14

### Changed
- The game context menu is grouped: play, edit (settings, profile,
  clone, ID, categories, tags, reset), Copy and Open submenus (open
  on hover or click), tools, shortcut/export, and Remove alone last.
  The visibility rules per origin and runtime are unchanged.

### Fixed
- With the Ludusavi GUI off, restore and backup now run without
  prompting (`wrap --force`). Without this, `wrap` asked on the
  terminal, which a GUI or Steam launch cannot answer, so backups
  silently never happened. `--force` also resolves cloud-sync
  conflicts without asking; `--validate` warns when cloud sync is
  configured, since those conflicts no longer prompt in this mode.
- Clearing a game's prefix, removing a game and the leftover cleanup
  now refuse to touch a game that is still running, so a live prefix
  cannot be deleted by mistake.
- Background metadata and artwork writes re-read the game config at
  save time instead of overwriting a newer edit with their snapshot.
- A stop request during the pre-launch display/audio/night-light setup
  now unwinds the sessions instead of leaving the dip or the night
  light applied, and the Plasma night-light holder exits with the
  launcher even when the launcher is killed.
- The Wine Versions dialog probes `wine --version` in the background
  instead of freezing the window on the first open.
- Double-clicking the Game column now starts the game even with
  the info panel enabled: the panel opens after a short delay,
  so the double-click wins. The panel itself arrives a beat
  after a single click.
- The icon-only toolbar buttons (view, columns, info panel,
  profiles, preferences, more actions) now show a tooltip
  naming the action on hover.

## [1.5.1] - 2026-12-10

### Changed
- The library backdrop now decodes the wide art at display size
  instead of its natural resolution, cutting the texture memory
  the backdrop holds while looking identical.

## [1.5.0] - 2026-12-10

### Highlights
- Game info panel: clicking a game's name (or its card) opens a
  right-side panel with its art gallery, Details metadata, play
  statistics, paths and links — no need to open the settings
  dialog to glance at a game.
- Full keyboard navigation: arrows in list and cards, panel and
  viewer keys, and Enter-family shortcuts for play/settings/panel.
- Help window (F1) explaining the program and every shortcut.

### Added
- Game info panel: with the toolbar toggle on, clicking a game's
  name (or its card) opens a right-side panel with its background
  art, play statistics, install and prefix paths, artwork status
  and links, plus Play and Configure actions — no need to open the
  settings dialog to glance at a game.
- Keyboard navigation and shortcuts: arrow keys in the cards
  view, Up/Down walking games with the panel open, Tab through
  the panel's clickable rows, Left/Right cycling art in the
  viewer, Enter plays behind a confirmation, Ctrl+Enter/Ctrl+E
  opens settings, Shift+Enter/Space opens the panel, Delete
  removes, F2 renames the ID, Ctrl+R reloads.
- Help window (F1 or the hamburger menu) explaining the program,
  mouse use and every keyboard shortcut.

### Changed
- The hover background preview is replaced by the info panel; the
  `[ui] background_preview` preference now gates the art inside the
  panel instead of a tooltip. The toolbar icons row now lives in
  the title row so it cannot be silently dropped by header
  overflow, and sessions without a resolvable icon theme (remote
  Wayland) get a fallback theme at startup instead of blank icons.

### Fixed
- Escape in the library filter clears the text first, then drops
  focus back to the list; closing the info panel likewise returns
  focus, so arrow navigation never goes dead after using either.

## [1.4.0] - 2026-12-09

### Highlights
- Per-game links: provider pages (Steam store, VNDB, IGDB) are
  added by Download Metadata without touching manual links, and
  rows can be added, edited, removed and opened in the browser
  from the game dialog's Details tab.

### Added
- Per-game links in the game dialog's Details tab: provider pages
  (Steam store, VNDB, IGDB) are added by Download Metadata without
  touching manual links, and rows can be added, edited, removed and
  opened in the browser.

### Fixed
- The library sidebar's itch.io origin filter stays selected; the
  filter whitelist dropped the key and fell back to All Games.
- Resetting an itch.io game to the Global Defaults template keeps its
  identity (name, executable, runtime and prefix); the local-family
  guard only matched `local-` IDs, so the itch values reverted.

### Changed
- Internal maintenance only: the GUI model is split into themed
  services, pyright strict gates every module, the test suites are
  split by theme, and CI enforces a coverage floor. No behaviour
  change for users.

## [1.3.2] - 2026-12-08

### Fixed
- **Ctrl+F** focuses the library filter again. The custom shortcut
  duplicated Kirigami's `SearchField` `StandardKey.Find` and made the
  sequence ambiguous.
- An itch.io installer whose receipt lists only the downloaded archive
  now finds the extracted Windows executable by scanning the install
  folder, while ignoring Unity crash handlers and installers.

### Changed
- The Arch packages list `itch-bin` as an optional dependency for the
  itch.io discovery source; the app remains optional and a configured
  game launches without it.

## [1.3.1] - 2026-12-08

### Fixed
- The compiled pt_BR catalog now carries the latest strings: the
  **itch.io Game** source, **Nenhum Wrapper Ativado** and **Diferenças
  vs Padrões** render in Portuguese. The About dialog names itch.io too.
- The display-check profile seeds artwork in the cache the views read,
  and the runbook describes the six-tab dialog, Search Data, the current
  tray menu and the itch.io origin.

## [1.3.0] - 2026-12-08

### Highlights
- **Add Game** gains an **itch.io Game** source backed by the optional
  itch.io app database, with native, Windows, Java and HTML launch
  mappings.
- itch.io games use `itch-<slug>` IDs derived from the title, and
  managed prefixes move to `<prefix_base>/<origin>/<name>`.
- The category picker and editor reset their checks between games, and
  the Play action repairs an itch.io launch target moved by an update.

### Added
- **Add Game** gains an **itch.io Game** source. It lists games installed
  by the itch.io app, creates an `itch-<slug>` game and pre-fills the
  executable, runtime and `[store]` identity. Native scripts, Windows
  executables, Java archives and HTML games map to the existing launch
  paths; the itch app stays optional and there is no download or update.

### Fixed
- An itch.io Game ID follows the game title, not the install folder
  name, so a one-word folder no longer truncates a longer title. IDs
  generated from the folder by the first build migrate on startup.
- The Add Categories picker no longer keeps a previous game's checks
  when it is reused for another game in the same session. The category
  editor and the tag picker share the same reset.

### Changed
- Managed Windows prefixes now live under
  `<prefix_base>/<origin>/<name>`: local games use `local/`, and itch.io
  games will use `itch/`. An existing prefix in the old root layout moves
  on first use when no game is running and no imported exact prefix owns
  it; a failed move keeps the old path in use.

## [1.2.0] - 2026-12-08

### Highlights
- Tags and Genre are canonical everywhere: title case, case-insensitive
  dedupe and alphabetical order, shared by the manual editors, bulk
  edits and provider downloads.
- Bulk **Set Categories** and **Set Tags** patch per checkbox: a checked
  name is added to every selected game, an unchecked one removed, and a
  partially checked name is left as each game has it, matching Lutris.
- Every list that scrolls shows a vertical scroll bar when its content
  overflows, from the Tags popup to Session History and the Apply
  Profile fields.
- An imported name keeps its whole title: the trailing `[version]` and
  every state tag after it become their own fields.

### Fixed

- An imported name reads the display suffixes back whole: everything
  inside the trailing `[version]` becomes the version, whatever its shape
  (`Come Home [v1.05 Premium]`), and every parenthesized label after it
  becomes the state tag (`(Abandoned) (FVA)` stores `Abandoned, FVA`). A
  name without a version bracket still lifts only a known state label, so
  `(1993)` and `(SDL2)` stay in the title.
- The Lutris/Faugus import list shows each source entry's exact title,
  version and state tags included; the created game still stores the
  plain name with the split fields.
- Bulk **Set Categories** and **Set Tags** no longer copy the
  selection's whole union onto every selected game. A checked name is
  added to every selected game, an unchecked one removed, and a
  partially checked name (only some of the games carry it) is left as
  each game has it, matching Lutris; typing a name counts as checked.
  The tags clear confirmation is gone because clearing is now a per-row
  choice.
- Every list that scrolls now shows a vertical scroll bar when its
  content overflows: the top bar's Tags popup, Session History, the batch
  Download Metadata window, the existing-prefix and winetricks-verb
  pickers, and the Apply Profile field list. Session History reserves the
  bar's strip instead of floating it over the Clear button, so its header
  stays aligned.

### Changed

- Tags and Genre are title-cased, deduped case-insensitively and sorted
  alphabetically. A name that differs from another only by case merges
  into one, and provider downloads and cached metadata use the same
  form.

## [1.1.0] - 2026-12-07

### Highlights
- Global **Profiles…** and **Apply Profile…** replace per-game profiles.
  **BREAKING**: the profile bar, `[general] active_profile` and the
  import-created profiles are gone; games launch their live config.
- A repository-wide audit: a broken config is kept as `.bak` before a
  save, writes are fsynced, downloads check digest and size and refuse a
  downgrade to http, artwork writes are atomic and follow a game rename,
  and metadata keeps the picked VNDB release and drops a rejected IGDB
  token.
- Long work moved off the GUI thread: the validation cache warms in a
  worker, prefix, shader-cache and leftover deletes run in workers, and
  game settings no longer probes `pactl` on open.
- Steam's Proton builds, Linux Runtimes and Steamworks entries are no
  longer listed as games; the display mode targets the primary output;
  ludusavi reports 143 on a stop; the QML driver flake is fixed.

### Added

- The header and tray entries are now **Profiles…**. The window lists
  **Default** plus named global presets and can create, rename, delete
  and save them. Default keeps the launch-behaviour field set; a named
  profile also stores the runtime choice, graphics layers and audio
  sink.
- The Lutris/Faugus import has a **Profile** selector and six group
  checkboxes. The chosen profile seeds each new game before the source
  fields; unchecked groups are skipped, and games already in the library
  stay untouched.
- **Apply Profile…** in the game window and the context menu copies a
  global profile into a game: one game gets a per-field comparison with
  checkboxes (only changed fields start checked), several games get the
  six group checkboxes. The game's prefix and identity stay its own.

### Changed

- Import sources list **Lutris…** and **Faugus…** right after **Backup
  File…**; the two project-specific sources follow.
- A library import that creates **one** new game opens its settings
  window after the dialog closes. Several games only report the count,
  so a large import never stacks windows.
- The Search Data **Source** menu reads Steam, IGDB, VNDB.
- **SteamTinkerLaunch import** writes the mapped settings to the live
  config; it no longer creates a `steamtinkerlaunch` profile.
- Profile names keep spaces and Unicode (`My Profile.toml`), with path
  separators rejected.

### Removed

- **BREAKING**: per-game profiles are gone. The profile bar, its
  Save As/Clone menu, the `[general] active_profile` selection, the
  import-created `lutris`/`faugus`/`steamtinkerlaunch` profiles and the
  profile pass in exports no longer exist. An old `active_profile` is
  ignored; games launch their live config. Existing
  `profiles/<gameid>/` files are left on disk and can be deleted by the
  Removed Games cleanup. Use global **Profiles…** and **Apply Profile…**
  instead.

### Fixed

- Picking artwork for one kind no longer clears another kind's Clear
  mark.
- A `.webp` executable icon is included in the cached artwork set (the
  export and the removed-game cleanup).
- The prefix field reuses the per-refresh index instead of loading every
  game config per keystroke.
- A second metadata batch cancels the first cleanly, with no stale rows
  or early "finished" state.
- Switching the import source while a library read is running no longer
  leaves the page empty.
- Renaming a game whose ID stays pinned rewrites its shortcut label.
- The tag picker keeps the stored color when a suggestion is accepted.
- The artwork preview poll reads cached paths instead of four configs
  every 200 ms.
- A ludusavi-wrapped game stopped with Terminate reports exit 143 instead
  of the wrapper's 0 (TERM/INT/HUP traps write the signal code).
- A hook command or custom executable stored with `~` resolves to the
  home directory at launch and at validation.
- With no `[display] output`, the mode change goes to the primary output
  (`primary` on xrandr, `priority 1` on Plasma).
- A Steam game's prefix comes from the library that holds its
  appmanifest, not a compatdata left behind by an earlier install.
- A `run_in_shell` hook is no longer reported as a missing binary.
- VNDB requests are paced at 3.1 s, so a release fetch (two calls) and a
  bulk run stay under the provider's 200-requests-per-5-minutes limit.
- Apply Metadata reads the payload the preview already cached instead of
  fetching it again on the GUI thread.
- A runtime archive still being copied into the cache waits for the next
  scan instead of being quarantined as broken.
- Steam's Proton builds, Steam Linux Runtimes and Steamworks entries are
  no longer listed as installed games.
- A config or preferences write is flushed and fsynced before the
  rename, and a zero-byte file is reported as unreadable instead of
  loading defaults over it.
- Importing an archive ignores a symlinked game config, so a repacked
  archive cannot redirect a later save onto another store file.
- The command-line import extracts the archive once, not twice.
- Deleting a prefix, clearing a shader cache and removing leftover
  prefixes run in a worker; the dialog reports the result when it lands.
- The library header follows the filtered count, so it appears with the
  first game and disappears when the library empties.
- Opening another game's settings resets the environment-row focus, so
  Remove cannot delete a row that was never selected.
- The artwork store and re-encode workers hand the library refresh back
  to the GUI thread instead of resetting the model from a worker.
- Opening game settings no longer queries `pactl` on the GUI thread; the
  sink list loads when the System tab opens, and the stored sink is kept
  until then.
- Bulk Download Metadata passes a game's stored VNDB release, so its
  date and publisher come from the picked release instead of the visual
  novel's earliest one.
- A search candidate whose label adds a different year is no longer
  pre-checked as the game; a year only matches when it equals the date
  or year in the game's own name.
- An IGDB token rejected with 401/403 is dropped and requested again,
  instead of leaving every IGDB lookup empty until its expiry.
- A download shorter than its `Content-Length` is rejected instead of
  replacing good artwork with a truncated image; an artwork write goes
  through a temp file, and a manual slot drops its old format only after
  the new file lands.
- Renaming a game moves every cached format, the provider manifest and
  the executable icon, not only the `.png` names.
- A game whose ID ends in a cached kind suffix (`-icon`, `-banner`,
  `-background`, `-exe`) keeps its cover: cleanup and re-encode no
  longer treat another game's artwork as a kind file.
- A cancelled Export picker no longer arms the next file Browse: the
  export tarball (which carries the preferences and its API keys) is
  not written from an unrelated path. The Import dialog has the same
  guard.
- Fetch Artwork choices that arrive after the game window closed no
  longer reopen the prompt and store another game's artwork.
- A release without a sha256 digest is fetched directly instead of
  through the download mirror; a download must match the release size,
  and an HTTPS URL that redirects to HTTP is rejected.
- Importing an archive keeps a `<name>.bak` copy of the local
  preferences, categories, tags and defaults before overwriting them.
- A preferences or game config file that does not parse is copied to
  `<name>.bak` before a save replaces it with built-in defaults, so a
  typo no longer erases API keys, `prefix_base` or a game's settings.
- A config with a non-UTF-8 byte opens with a warning instead of a
  blank settings form, and the game launches from the built-in defaults
  instead of a traceback.
- The SteamTinkerLaunch import keeps the game's existing name, tags,
  metadata and artwork; it only overwrites the fields the STL file sets.
- Renaming an unpinned local game pins the WINEPREFIX folder its old
  name resolved to, so the rename no longer points the launch at an
  empty prefix.
- An external drive mounted through a systemd automount is no longer
  reported as “External drive not connected”: the real NTFS/exFAT mount
  layered over the autofs entry now counts as connected.
- The import tooltip translates the unavailable-drive reason in the
  pt_BR catalog.
- The Profiles editor follows a **local** runtime: Native shows the
  **Steam Runtime** choice, and the Wine/umu tool is saved as such
  instead of a Steam compat tool. Previously it behaved like a
  Steam/defaults form.
- **Apply Profile…** reloads the open game settings, so a later Save
  cannot write the pre-apply draft over the applied profile. Steam games
  never receive a local runtime; the runtime group is hidden and its
  keys are skipped.
- Profile names that would be truncated or changed on disk (over 120
  characters, trailing dot) are rejected; deleting a profile clears the
  game markers; Diff vs Defaults hides the provenance marker.
- A profile written by a newer TKArcade opens with a visible downgrade
  warning and Save asks before overwriting it. Applying a profile to
  several games validates every field first, so a failure leaves them
  all untouched before the save pass.

## [1.0.0] - 2026-12-04

### Highlights
- First stable release of the standalone TKArcade: canonical game IDs
  only, the pre-1.0 migration shims removed, and the pt_BR catalog
  complete.
- Five Preferences tabs, a filter-aware library empty state, a
  reorganization of Runtime and Library, and clickable validation
  reports with Validate All.
- A live Game/Proton/Launcher log viewer with Copy Diagnostics.
- Selected-game export with optional artwork, and local Desktop/application
  menu shortcuts that follow renames and removals.
- Accessibility names for icon-only controls and status/issue badges.

### Added

- A local game's context menu opens **Shortcut…** with **Application
  Menu** and **Desktop** choices. **Create** writes the checked targets
  and **Remove** deletes the checked ones that exist; the same dialog
  applies to every selected local game, and Steam selections are
  skipped because Steam owns their entries. Each row reports
  **Installed** / **Not Installed** and Remove reports any missing
  target, so removing a shortcut that was never created is explicit.
  Renaming a local game moves its shortcuts to the new ID, and removing
  the game deletes them.
  The Desktop box is disabled without an XDG desktop folder. The entry launches
  `tkarcade --game-id …` and uses the cached icon. Steam games are
  refused because Steam owns their entries.
- **Accessibility**: icon-only toolbar, artwork and lock controls carry
  `Accessible.name`; validation/status badges expose their tooltip text
  to screen readers. Tests pin the names.
- **Export Selected…** exports the chosen games with their profiles and
  optional artwork; the global defaults, preferences, categories and
  tags travel too so the selection imports cleanly.
- A game's context menu opens a live **Logs** viewer with Game, Proton
  and Launcher sources, a **Follow** switch, Copy, Copy Diagnostics and
  Open Folder. The Proton source appears when debug logging is enabled;
  the wrapper log's rotation is handled by polling. Diagnostics list
  versions, distro, session, GPU, paths and validation without secrets.
- The library's empty state understands filters: when games exist but
  none match, it says **No Games Match** and offers **Clear Filters**
  (search, issues, tags, category and origin) instead of claiming no
  games are configured. The footer's "Shown" count now includes the tag
  filter.
- The list and card validation badges open the game's validation
  report when clicked, and **Validate All Games** in the Tools menu
  lists every configured game with issues; both reports have **Copy
  Report**.
- **Export Configurations** offers **Include Artwork**: the tarball also
  carries every stored image (covers, icons, banners, backgrounds, the
  executable icon and manual slots) plus the provider manifest, under
  `cache/`; import restores them. Off by default.
- **Install From File…** in the DXVK/vkd3d version manager installs an
  archive already on disk through the same safe extractor; no network
  and no cache copy.
- The library remembers its sort role and direction across starts,
  alongside the view, list art and column layout.
- Library shortcuts: Ctrl+F focuses the filter, F5 reloads the library
  and Ctrl+, opens Preferences.
- A new local game with an executable but a blank name derives the name
  when it is saved (and when the executable is browsed): the executable
  suffix is dropped (`MyGame.sh` → `MyGame`), a generic wrapper
  (`start.sh`) uses the game folder without its platform suffix, and a
  Ren'Py `.sh` with its `.exe` beside it uses that name.
- Fetch Artwork opens a chooser before any image is downloaded: every
  source's candidates show as thumbnails, the row the automatic fetch
  would pick is marked **Automatic** and starts selected, and the confirm
  downloads only the selections. Steam's official assets (Library Cover,
  Library Hero, Header, client icon) are included and probed so a missing
  file stays out; SteamGridDB lists icons, covers and heroes, IGDB its
  artworks and screenshots, and VNDB every screenshot. The identity
  picker only resolves the game; the resolved SteamGridDB/IGDB/VNDB id is
  written on confirm, and kinds the source cannot fill (the IGDB/VNDB
  icon) are filled by the next provider only when empty. A chosen 32 px
  official icon skips the SteamGridDB weak-icon upgrade.
- Fetch Artwork can keep a kind: clicking the selected image again
  deselects it, and the confirm neither downloads nor chain-fills that
  kind, so art from another provider survives a second pass. The chooser
  gains a Background section with the source's banner candidates and a
  **Use the Banner** shortcut that copies the chosen banner into the
  background slot without a second download. The chooser previews grow
  (the icon keeps its size) and IGDB previews ask for larger CDN tokens.
- Fetch Artwork gains VNDB as a fourth provider: it needs no key, fills
  the cover with a visual novel's image and the banner with its least
  flagged screenshot, and resolves `[metadata] vndb_id` from the dialog
  draft, the stored id, the cache or a title search (an exact title
  wins, otherwise the picker). A picked id is stored back and clears
  `vndb_release` when the visual novel changes. The identity picker only
  opens when a title search cannot decide the game, so a SteamGridDB
  icon-fill candidate cannot replace the VNDB cover and banner. Preferences → Artwork
  gains **Hide Explicit Artwork** (`[ui] hide_explicit_artwork`, off by
  default): it drops VNDB images flagged explicit or violent and
  SteamGridDB `nsfw` entries on downloads, and never touches stored
  art.
- Fetch Artwork appends the packaging front of the picked VNDB release
  (`[metadata] vndb_release`) to the cover candidates, after the visual
  novel's own image, which stays the automatic pick; only the picked
  release is read, one extra request.
- Download Metadata runs on a library selection: the menu action lists
  each chosen game with the match it found and the fields it would fill,
  then Apply writes the checked rows only. A stored Steam, VNDB or IGDB
  identity wins; otherwise the game is searched by title in the source
  picked in the window (IGDB when its credentials exist, else Steam,
  VNDB available), and only the game's own title is checked by default.
  A searched match stores its identity on Apply. Fields fill only when
  empty, locks win, tags and age ratings fill only when the game has
  none, and the worker never writes, so the list stays usable while it
  resolves; a save or provider failure is counted and leaves that
  config alone. The sidebar categories stay manual; tags do not derive
  them.
- Imported games can keep another launcher's Wine prefix:
  `[runtime] prefix_exact = true` uses `prefix` as the WINEPREFIX itself
  and never moves or deletes it. `[store] kind`/`id` records a
  non-Steam store identity while the game keeps its local ID. Import…
  reads Lutris (`pga.db` + per-game YAML) and Faugus (`games.json`)
  libraries: a checkable list, new games checked, existing ones marked
  `In Library` and saved as a `lutris`/`faugus` profile, and runners
  without a TKArcade equivalent disabled. The readers are read-only on the other
  launcher's files and download nothing; they compare paths as text and
  run in the background, so a disconnected external drive only disables
  its rows with a warning instead of freezing the window.
- Preferences → Library can draw the selected game's wide background
  art behind the library (`[ui] library_backdrop`) and preview it in a
  delayed tooltip on hover (`[ui] background_preview`). The Visibility
  slider (`[ui] backdrop_visibility`, 10–60%) sets how strongly the art
  shows, and *Bold Text Over Background* (`[ui] backdrop_bold`) uses a
  heavier font for the list text over it. Both features are off by default and use the manual
  background, its cache, then the banner; neither downloads new art.
- Search Data lists the releases linked to a stored VNDB visual novel,
  with a Language filter built from the fetched rows; the pick drives
  the preview's Release Date and Publisher, is saved as
  `[metadata] vndb_release`, and the next download reuses it. Details
  shows the identity as `v2002/r1234`.
- Tags are editable on the Details tab: the row opens a checkable
  picker with the game's tags first and the global `tags.toml` store
  after them, plus a field for new names. Unchecking removes a tag from
  the game but keeps it in the store for other games, and Save persists
  the list. The row shows only whole tags that fit plus a `+N` count,
  and the picker grows to the longest tag: two columns when they fit,
  one column otherwise, capped at 60 grid units or 80% of the screen.
  A tag filter button
  beside the search field narrows the library by tags (every selected
  tag must match); tags never reach the sidebar. The read-only Tags row
  and its Clear button are gone.
- Tags gain a manager, reachable from the tag picker and the library's
  tag filter popup: rename a name across every game (renaming to an
  existing name merges them), delete one with a confirmation naming how
  many games carry it, and prune the names no game uses. An open game
  dialog follows the rename or deletion, so Save cannot write the old
  name back. The manager and the filter popup widen to the longest tag
  (half the screen for the manager), both open taller and scroll after
  24 grid units.
- The tag picker and the top-bar tag filter gain a search field: typing
  hides the names that do not match, while checked names keep their
  state and still reach OK when they are hidden.
- The library's tag filter remembers the selected names and the Match
  Any switch across restarts, and drops a name that leaves the store.
  The popup gains the switch beside its list.
- The selection menu gains **Set Tags…**: a searchable checkable picker
  replaces the tag list of every selected game (partial rows included),
  and clearing every tag from games that have some asks for
  confirmation first.
- The library table gains an optional **Tags** column, hidden by
  default, placed before ProtonDB: it lists each game's tags in their
  stored order, comma separated, and sorts by that text. A layout saved
  by an earlier version keeps its column order and widths; the new
  column lands before ProtonDB.
- The Search Data preview's **Tags** row opens the tag picker with the
  provider names checked, so each one can be accepted or declined
  before Apply; the button shows the first tag plus how many follow,
  the tooltip the whole list, and declining them all writes no tags.
- The library's per-tag counts follow the active filters: the search,
  origin, issues-only, category and tag selection (in AND) narrow the
  number beside every name, so the popup shows what the next check
  would leave. Match Any keeps the plain per-tag counts, where a check
  can only widen the list.
- Artwork import takes any image format the Qt plugins read: AVIF,
  JPEG XL, HEIF, TIFF, SVG, PSD, ICO and the rest, not just PNG/JPEG/
  WebP. A pasted URL, a picked file or a provider download is decoded
  and written in the format set under Preferences → Artwork →
  **Stored Images** (`[ui] artwork_format` and `artwork_quality`).
- A picked `.exe` stores the largest frame of its embedded icon, and a
  local game whose executable is not a `.exe` uses the `.exe` beside it
  (a Ren'Py port's `.sh` and `.exe` pair), or the only `.exe` in the
  folder.
- **Re-encode Existing Artwork…** under Preferences → Artwork rewrites
  every stored image — downloaded cache and manual slots — in the
  current format/quality and updates the game configs. Files already in
  the target format are skipped.
- Every metadata row takes a lock, and the online Tags list joins them:
  a locked Tags list survives Apply and the silent Steam fill on save.
  A new lock button beside the Game title sets or clears every field
  lock at once, and each row keeps toggling on its own afterwards.
- Search Data with the Steam source looks a known AppID up as the window
  opens — a Steam game's own AppID, or a local game's store link — and
  leaves the query row out, since there is nothing to find. A local game
  without a link searches the Steam store by title and lists candidates,
  and the pick writes `[metadata] steam_appid`. A linked AppID that
  answers nothing falls back to the title once, and editing the field
  refetches at once.
- A newly added Steam game fills its metadata from the store on save,
  in the background: description, developer, publisher, genre, series,
  age ratings, release date and the online tags. Only empty fields are
  written, a locked field stays out, a value typed before saving wins,
  and a failed fetch changes nothing. The metadata cache answers a
  re-add without a second request.
- Details shows a Clear button next to the online Tags row: it empties
  the list in the dialog and Save persists it, so a wrong download is
  not stuck until a Replace-all download.
- Download Metadata fills online tags along with the metadata fields:
  the preview gained a Tags row, Apply writes it and Save persists
  `[metadata] tags`. Steam contributes genres, store features and the
  franchise, IGDB its genres, franchise, themes and keywords, and VNDB
  its non-spoiler tags rated 2.0 or more (top 20). The list stays apart
  from the manual `[general] categories` and from the `[metadata] tag`
  state label: it is out of the sidebar and the category store, and
  Details shows it read-only next to Series. The metadata cache payload
  carries a version now, so an entry written before the tags field
  refetches instead of answering without them.
- IGDB joins Fetch Artwork as the third provider: the per-game
  Download From menu and the global Artwork Source accept it, and its
  cover and banner (first artwork, else a screenshot) fill the cache
  with the `igdb` provider in the manifest. It needs the Twitch
  application from Download Metadata and a stored `[metadata]
  igdb_id`; it has no name search and no square icon, and the status
  line says which part is missing. The provider chain now starts with
  the chosen source and keeps the others in order for any number of
  providers.
- IGDB joins Download Metadata as the third provider: a **Metadata
  Source** menu on the Details tab picks Steam, VNDB or IGDB, the
  default keeps the previous routing (stored id, then Steam, then
  VNDB), and the VNDB/IGDB identity rows show for every game. IGDB needs
  a free Twitch application: `[ui] igdb_client_id` and
  `igdb_client_secret` in a new Metadata section on the Preferences
  Artwork tab; the app token is cached in `igdb-meta/.token.json` and
  renewed on expiry or a changed client id. A search saves its pick in
  `[metadata] igdb_id`, and IGDB fills every metadata field, the age
  ratings mapped from its global enum. PCGamingWiki was dropped: the
  site answers a plain HTTP client with a Cloudflare interstitial.
- Download Metadata falls back to VNDB for a local game without a Steam
  AppID: it searches by title, shows a candidate picker (the same choice
  dialog as a SteamGridDB name match) and saves the pick in `[metadata]
  vndb_id`, so the next download skips the search and a changed field
  never reuses the previous visual novel's fields. The preview and the
  field locks work as before; VNDB fills the synopsis, the developer and
  the release date, and the Steam store still wins when the game has a
  Steam AppID.
- Metadata fields on the Details tab can be locked against downloads: a
  lock toggle at the end of every lockable row saves in `[metadata]
  locked` (normalized CSV), shows `Locked` in the Download Metadata
  preview and is never replaced, even with **Replace existing values**
  on.
- Download Metadata on the Details tab previews the Steam store answer
  (`Field | Current | New`) and fills empty description, developer,
  publisher, genre, series, age ratings and a missing date only when
  Apply is pressed; a **Replace existing values** switch opts into
  overwriting typed fields. Works for a Steam game or a local game with
  `[metadata] steam_appid`. The cache is per game and records the AppID
  it was fetched for, and the boards come from ESRB, PEGI and USK.
- A local game can carry its Steam store AppID (`[metadata]
  steam_appid`, digits only): the ProtonDB table column, the Details
  rating and the context menu item then work for it, and saving a
  changed link refreshes the tier at once. The cache stays keyed by the
  game ID and records the AppID it was fetched for, so changing the link
  never shows the previous game's rating. The Artwork Source AppID stays
  art-only.
- A fourth artwork kind, `background` (`[artwork] background`): a wide
  backdrop with its own picker, cache file and Artwork-tab preview
  (icon, banner, background, cover). It downloads nothing of its own and
  falls back to the banner art, so both previews match until it has art
  of its own; a filled frame hugs the loaded picture with an equal margin
  on every side. Clearing it never removes the banner.
- The game dialog's Details tab carries manual metadata in
  `[metadata]`: description, developer, publisher, genre, series, age
  ratings, region and status. Age ratings are a checklist: CERO, ClassInd,
  ESRB and PEGI show first, while ACB, GRAC, IARC and USK sit behind a
  divider and the `Other Rating Boards` switch; the picker opens tall
  enough for the primary boards and caps at the screen height. Region and
  status store stable codes with
  translated labels, and a Steam game also shows its cached ProtonDB tier
  as a compact link to the ProtonDB page.
- The completion status appears in all three library views: a colored
  disc with a Unicode glyph and a tooltip in the list and icon views,
  and a pill with the label over the card banner.
- A Download Mirror field in Preferences → Runtime: an `https://` prefix
  prepended to GitHub download URLs, ghproxy style. Empty downloads
  direct, the release list still comes from the GitHub API, a pasted
  archive URL is never rewritten, and the SHA-256 digest is checked
  against what the mirror returns.
- A running game is marked in the list view: a positive wash over the row
  plus a green outline from the row number to the end of the name. The
  toolbar Play turns into Stop while the selected game runs, with the
  game's name in the tooltip, and stops it.
- A Steam game's Runtime is preselected from Steam's own compat mapping:
  the game's entry, else Steam's default tool (a Steam Linux Runtime
  entry means Native). The dialog only asks when Steam has no answer.
- The Artwork tab previews the icon, cover and banner the views actually
  draw (manual file, downloaded art, Steam art or the local executable's
  icon), smallest to tallest, framed and never upscaled past the source
  image. Clicking a preview picks a file; the two buttons under it open
  the URL prompt (PNG/JPEG/WebP, 20 MB cap) and clear that slot. Hovering
  shows the picture with its origin (manual, downloaded from Steam or
  SteamGridDB, Steam art, the executable) above the pick hint. The path
  fields and the per-kind Clear buttons are gone.
- The game dialog opens at half the screen width and the whole usable
  height; the old fixed size no longer fits the seven tabs and the
  artwork previews.
- A local game with no artwork shows the icon embedded in its executable:
  the `.ico` is extracted once with `icoextract` (new dependency, MIT) and
  cached next to the other art. Manual, downloaded and Steam art still win
  over it, and Clear leaves it in place.
- Per-game artwork source: `[artwork] provider` (`steam` or `sgdb`)
  overrides the global preference for Fetch Artwork and the background
  fetch; the Artwork tab exposes it as Download From (empty = global).
- Local games download artwork by name: SteamGridDB is searched with the
  display name (the `[version]` bracket dropped first, then the full
  name); an exact match downloads automatically, otherwise the dialog
  lists the candidates and remembers the pick in the cache sidecar.
- The icon keeps Steam's real client icon: the multi-size `.ico` when
  the app has one, otherwise the 32x32 jpg Steam itself draws. A
  SteamGridDB icon only fills the gap when Steam has no icon at all,
  and an icon left by the previous build is dropped once and
  re-downloaded on the next fetch.
- A runtime version manager in Preferences (Manage Versions… per layer):
  it lists the managed DXVK/vkd3d-proton builds with their recorded
  source, installs any GitHub release instead of only the latest, installs
  a pasted archive URL, and deletes managed versions after a
  confirmation. `[ui] dxvk_repo` / `vkd3d_repo` point a layer at a fork
  (DXVK-Sarek); empty keeps the official repository. Per-game selection
  is unchanged, so the new versions appear in the game dialog
  immediately.
- Preferences can download the latest DXVK and vkd3d-proton release;
  archives dropped into `$XDG_CACHE_HOME/tkarcade/archives` are extracted
  on the next GUI version scan into
  `$XDG_DATA_HOME/tkarcade/runtimes`. The launcher never downloads or
  unpacks anything.
- The category picker has an Add button next to the free-form field:
  typed names land in the list immediately (comma-separated; an existing
  category is checked instead of duplicated) and the dialog stays open.
- The Saves (Ludusavi) section has an Open Ludusavi... button next to
  Check Coverage..., both without side labels; a missing or Flatpak
  binary is reported in the dialog footer.
- Per-game DXVK and vkd3d-proton versions: `[graphics] dxvk_version`
  and `vkd3d_version` pick an installed version for a local Wine game;
  empty keeps picking the newest one. The Graphics section exposes both
  choices, and a missing selection is reported by the dialog and
  `--validate` instead of silently using another version.
- A hamburger action removes the configurations of games whose install
  is gone: Steam games without an appmanifest or install folder and
  local games whose executable no longer exists. It lists them in a
  confirmation first and offers the usual leftover cleanup afterwards.
- Games with validation issues show a badge in the table's name cell,
  on cards and on icons: an error icon for issues that block the launch
  or leave the config unapplied, a warning icon for launches that
  continue degraded.
  Its tooltip lists the same issues as Validate Game, one per line with
  an `Error:`/`Warning:` label; config keys stay verbatim.
- The library table adds Release Date (the manual `[metadata] date`,
  else the Steam store date cached for 30 days) and Installed (the
  `[general] installed_at` stamp written on the first save, or the
  game's `.toml` birth time for older configs). Session History shows
  the installed value too.
- A non-Steam shortcut launched through Steam applies the matching local
  game config: the launcher reads the shortcut's executable from Steam's
  `shortcuts.vdf` and uses the `local-*` config with that executable when
  no `steam-<n>` config exists.
- The new-name field of the tag picker offers the matching store names
  while you type: up to six, checked names left out, a click or Enter
  checks one with the store's casing, and a comma closes the list (the
  manual comma-separated path stays). The same picker backs categories
  and the bulk Set Tags action.
- Tags carry a color: the tag manager's row dot opens a fixed palette
  of eight Breeze tones plus "no color", and the dot shows in the
  manager, the top-bar filter popup and the tag picker. The Details
  summary and the library column keep the theme text color.
- **Edit Categories** owns the category maintenance: each row gains
  Rename (rewrites the name on every game; an existing name merges into
  it and keeps its icon) and Delete (the confirmation names the game
  count), and the editor keeps only the icon and the game list.

- Categories work like Lutris's: the Library sidebar lists every
  category with its icon and game count under a Categories section,
  below a separator and the iconed Origins section (All Games/Steam/
  Local, each with its own icon: grid, Steam logo, computer); `All
  Categories` carries the library count, and clicking a
  category filters the game list (clicking it again, or All Categories,
  clears the filter). Categories persist in `categories.toml`, so one
  stays listed with `(0)` after its last game loses it. Origins uses
  the game-library folder icon and Categories a tag icon, and an
  `Edit Categories` action (gear and label, framed by separator lines)
  at the top of the section
  opens a manager whose per-category editor
  checks the games that carry it, changes its icon (folder by default,
  through KDE's icon picker, like Dolphin) and deletes it from the store
  and every game. The Set Categories dialog and the General tab's Add button
  share the checkable CategoryPicker, with a partially checked state for
  mixed selections and a field for new categories; categories are
  trimmed and deduplicated case-insensitively, and the filter matches
  any spelling. The separate category filter dialog is gone, and
  `TKARCADE_OPEN=category` expands the sidebar instead.
- Steam Linux Runtime for local native games: Settings → Runtime gains a
  `Steam Runtime:` combo (`[runtime] steam_runtime = scout|soldier|
  sniper|steamrt4`, empty = disabled, no migration needed) and the launch
  runs the game through `umu-run` with `PROTONPATH=umu-<name>` and
  `GAMEID=tkarcade-<appid>`, like Faugus. The field only applies to a
  local `native` game: Steam brings its own runtime for Steam games and a
  Windows build runs under Wine/umu. A runtime umu has not downloaded yet
  is a hint, not an error: the dialog names it, `--validate` prints a
  `(note)` line and umu downloads it on the first launch (the exit code
  contract is unchanged). The list's Runtime column shows the short form
  (`Steam Runtime (sniper)`).
- Winetricks UI in Settings → Runtime → Prefix: `Add…` opens a
  searchable `winetricks list-all` picker (parsed once per process) that
  appends verbs to the field the launcher already runs, and the section
  lists what the prefix holds from its own `winetricks.log`, apart from
  the verbs the field only installs at the next launch. `Protontricks…`
  (Steam) or `Winetricks…` (local games, with the resolved `WINEPREFIX`
  and `WINE`) opens the interactive tool in its own window and refreshes
  the list when it exits; a missing binary, an uncreated prefix and a
  Steam game with a custom `[runtime] prefix` (protontricks cannot
  target it) are refused with a message instead of opening the wrong
  prefix. The wrapped prefix hint no longer widens the form past the
  frame: at the 612 px minimum the Prefix buttons were unreachable.
- `TKARCADE_OPEN=<surface>` opens one GUI dialog at launch (`settings`,
  `settings:<appid>`, `artwork:<appid>`, `defaults`, `add`, `category`,
  `prefs`, `about`), and `scripts/display-check.sh` launches the shell
  against a throwaway profile with three seeded games. Together they are
  the runbook in `docs/runbooks/real-display-checks.md` for the checks
  offscreen tests cannot verdict. Nothing changes without the variable.
- Block Internet per game (Settings, "Network" section): the game runs
  in an unprivileged network namespace (`unshare -Urn`), so it has no
  route, DNS or interface except loopback. Multiplayer, achievements,
  online services and anything else that needs the network stop working,
  which is the point. The wrapper is applied innermost: pre/post hooks
  and the Ludusavi cloud restore/backup keep their own network. When the
  kernel or a sandbox forbids unprivileged user namespaces, the launcher
  refuses to start the game (exit 14) instead of silently going online,
  and `--validate` reports it. Known caveats (Proton and anti-cheat
  behaviour) are in `docs/decisions/network-isolation.md`.
- Running indicator and Terminate action in the GUI: the launcher
  records the game it is playing under
  `$XDG_STATE_HOME/tkarcade/running/` and removes the record on exit, so
  every launch path (GUI, tray, Steam's launch options) shows the game
  as running in the table, icons and cards views. `Terminate` in the
  game context menu (and on the card) sends SIGTERM to the launcher,
  which forwards it to the game's process group — wrappers such as
  `gamemoderun`, `gamescope` and `ludusavi wrap` included — and then
  restores the display, audio and nightlight sessions on the way out;
  a launcher that ignores the signal is SIGKILLed with its group after
  ten seconds. Stale records left by a crashed launcher are swept at the
  next launch or by the GUI.
- Add game flow: the Add dialog keeps its two sources (Steam Game,
  Local Game) and, for local games, a Game Type combo (Linux native,
  Windows Wine, Windows Proton via UMU) that preselects the same field
  in Settings. The type stays editable there afterwards.
- Settings warns when the configured executable ends in `.exe`/`.bat`/
  `.msi` but the game type is Linux (native), and offers a one-click
  switch to Wine (local games) or Proton (Steam games). The hint does
  not block saving.
- Friendly prefix names for local Windows games: `[runtime] prefix_name`
  puts the prefix under the prefix base as a readable directory instead
  of the game id (`prefix_dir` still wins when set). Settings offers a
  name field, a hint with the resolved directory and a picker of the
  existing Wine prefixes under the base; sharing a prefix between games
  stays possible and is reported there. Renaming only changes the config
  — nothing on disk is moved.
- Settings Compatibility for local games: a Windows runtime section
  (Wine binary or one of the discovered umu Proton installs, prefix dir
  with the Preferences default as placeholder, graphics layer) and a
  "Remove from prefix" button that deletes only the files the graphics
  marker records.
- Graphics layers for local Windows games: DXVK, vkd3d-proton or Wine's
  builtin vkd3d per game. At launch the newest version found in the
  configured directories is copied into the prefix and selected with
  `WINEDLLOVERRIDES`; a marker file records exactly what was copied, so
  removal (GUI button or `uninstall`) never touches other files, and
  switching layers does not delete anything. Missing versions warn and
  fall back to the builtin DLLs instead of blocking the launch.
- Local Windows games: the explicit game type now includes Wine (system
  `wine` or a configured binary) and Proton through `umu-run`. Both use
  `WINEPREFIX` under the configurable prefix base (per-game override
  wins) and never borrow Steam's Proton runtime; `umu` also needs a
  chosen Proton install (`PROTONPATH`). Missing pieces fail with exit 14
  (or 13 when no executable is configured) instead of a broken launch.
- Winetricks for local Windows games: `[runtime] winetricks_verbs` runs
  the host `winetricks` against the game prefix before launch, with
  `WINE` set to the chosen Wine binary or, for umu, the selected
  Proton's `files/bin/wine`. The prefix must exist (launch once first);
  the recorded prefix+verbs skip the rerun, and failures only warn.
- Pre-launch menu (widgets parity): landscape artwork with a play-icon
  fallback, the "name (appid)" header and the "Proton: <tool>" line.
- Settings General (widgets parity): the Game name field shows the Steam
  name read-only for Steam ids (it used to appear only for local games),
  a read-only Detected Runtime row reports the Proton tool/version, and
  the Game type row moves into the widgets field order.
- Session history (widgets parity): bold header row (Game, Last played,
  Sessions, Total time, Failures), per-game Sessions/Failures columns,
  and a confirmed "Clear History..." bulk action in the footer.
- Toolbar icon fallback: the columns button (and later buttons) pick
  the first name the theme ships (`iconName` slot) — `view-column`
  exists only in some themes, `table` in others.
- Theme-proof icons: runtime chains everywhere (`view-column` →
  `view-split-left-right` → `configure`; gamepad → `applications-games`;
  hamburger → `application-menu`) plus our own hicolor fallbacks for
  `view-column`/`overflow-menu` shipped by the package.
- Per-game settings as a modal window (point 1, widgets parity): a
  separate resizable `Window` (`WindowModal`, transient on the main
  window) with the centered capped scrolling form; the pageStack
  experiment is reverted (tiled wrong on a real display). Model
  load/save/profile slots and the profile-name prompt stay as landed.
- Settings gains Environment and Pre/Post Commands tabs (env table
  with add/remove, shell-quoted args fields).
- Scan, history and preferences as modal windows (point 2, widgets
  parity): separate resizable `Window`s (`WindowModal`, transient on
  the main window) with `open()` keeping the old call sites; the scan
  list scrolls. Confirms/about/utilities stay small dialogs.
- Settings Performance tab (System group with the mutually exclusive
  GameMode pair).
- Settings Display tab (Display Mode with Refresh + dip rule, Gamescope
  with presets, MangoHud with config combo + New flow, RT Upscaler).
- Settings Ludusavi tab (enable/restore/backup/override/prompts +
  threaded coverage check) and System tab (Notifications, Idle
  Suspend, Night Light groups); General gains the log file row.
- Settings Wine / Proton tab (fresh prefix, winetricks verbs, Proton
  log + Open, Wine Debug combo; off for native local games).
- Settings Reset (factory fields, saved on Save) and Global Defaults
  window (same tabs over the template); tray gains its Defaults entry.
- AddSource chooser (Steam game picker opens settings for the AppID,
  Local opens blank); save creates missing Steam configs.
- Clone Settings To... (game picker + overwrite confirm) and Reset to
  Global Defaults in bulk (confirm), in the game menu.
- Env Bulk Edit (KEY=value text) and Add Preset (chooser with driver/
  Proton tags, mismatch confirm, merge-missing).
- Settings show config load warnings and disable tool toggles whose
  binaries are missing (gamemoderun, gamescope, mangohud, ludusavi).
- Launch command preview (collapsible, Refresh, wrapper line) and Diff
  vs Defaults for the live dialog state; the settings window defaults
  taller so tab controls stay above the fold.
- Dependency Status box (widgets parity): the draft's custom prefix,
  executable/hook paths and tool/Steam launch-options checks as two
  columns of ✓/⚠/● lines, in the widgets' nested panel below the tabs,
  with the same wording and an "Open folder" link for broken paths.
  Refreshed with the preview; only opening the dialog scans the Steam
  userdata.
- Settings Display tab (widgets parity): the Display Mode, Gamescope,
  MangoHud and RT Upscaler groups draw as centered framed sections
  again, their checkboxes sit in the field column, and the Gamescope/
  Upscaler option rows gained the widgets' labels.
- Settings forms fill their panel: a `WidgetsFormLayout` sizes the label
  column to its labels and hands the rest to the field column, so fields
  reach the panel edge instead of a compact form centered with a hole
  left of the labels.
- Settings Performance/System/Ludusavi/Wine tabs (widgets parity): the
  groups draw as centered framed sections like Display's, every form
  fills the tab (the General tab lost its centered width cap), and the
  Ludusavi tab becomes a widgets form — checkboxes indented into the
  field column, "Game Name Override:"/"Coverage:" right-aligned labels
  and the prompts note in a spanning row.
- Settings Environment tab (widgets parity): a bold Variable/Value
  header row over the field columns and the widgets' Add/Remove pair —
  Remove drops the row whose field last took focus (the table selection
  it replaces); the per-row remove buttons stay.
- Settings window title and footer (widgets parity): the title names the
  game (`Game Settings — <name> (<appid>)`, `Game Settings (<appid>)`
  when unnamed) and the button box matches the widgets' — Diff vs
  Defaults and Reset to Global Defaults lead, Save (default, save icon)
  and Cancel close the row on the right.
- Dialogs (widgets parity): About looks like the widgets'
  `QMessageBox.about` (information icon, text beside it, window sized to
  the content, one right-aligned OK), Preferences becomes a widgets
  QFormLayout (right-aligned label column, checkboxes indented in the
  field column, form-sized window, widgets tooltips; the
  kirigami-addons FormCard is gone) and every dialog button row
  right-aligns Save/OK/Add Selected as the default button (Add, Scan,
  Import, Pre-launch, Category, Columns, editor picker, the settings
  prompts and the profile bulk edit).
- Profile semantics (widgets parity): Save writes to the active profile
  target (live file keeps only the selection), dirty profile switches
  ask to discard first, Save As/Clone/Delete confirm overwrites, Reset
  confirms then persists factory now.
- General tab pilot on Kirigami.FormLayout: side-by-side aligned labels
  when wide (QFormLayout parity), stacked labels when narrow.
- pt_BR catalog complete (719 strings, QML + Python): translator install
  in the Kirigami app, language picker in Preferences (restart to apply).
- Library phase: categories/tags (settings field, drawer filter, bulk
  set, Category column), Lutris-parity columns (Last Played, Platform,
  Runner, Wine, Install Dir), manual artwork (icon/cover/banner +
  Steam donor fallback in the table), per-game Wine prefix
  (point/create/clear) and compat-tool selector, launch args/cwd
  overrides, MangoHud FPS limit (libstrangle fallback), per-game
  audio sink with restore on exit.
- FormLayout across settings: Pre/Post fully, Display Mode and MangoHud
  groups, Wine fully; tables/checks-only groups and single-pair tabs
  stay stacked (a label column would orphan their checkboxes).
- File Export/Import (step 4): portal save picker, Export/Import menu
  entries, one modal Import window (tarball / STL checklist /
  predecessor copy). Lutris/Playnite/Faugus formats stay for the
  library phase.
- Confirms as PromptDialog (step 5): remove/cleanup/shader/history
  (Warning) and validate (Information, issues as subtitle); actions
  keep objectNames and fire via trigger(), cleanup keeps its checklist
  as mainItem.
- Column drag-reorder (step 7): title drag past a threshold drops the
  column in view order (step-swaps, persisted); taps still sort
  (TapHandler folded into the same gesture).
- About as a modal window too; Ctrl+Q always quits for real
  (Close-to-tray never blocks it, widgets parity): explicit sequence
  at application scope, `Keys.onPressed` on every window root, and a
  window-scoped Python filter — plus Kirigami's built-in Quit action
  (which calls close() instead) cleared of the sequence.
- System tray with recent games (step 6): `QApplication` migration,
  native context menu in the tray controller (Show/Hide, recents via
  Play, Preferences, About, Quit), close/minimize-to-tray in the shell;
  Global Defaults entry returns with the defaults UI.
- Drawer collapsed state persists: closing open reopens open (was
  always forced collapsed); dead mode-switch helper removed.
- Header bottom line spans the full width like the foot rule.
- Rule closing the table above the status line (same 1px/0.18
  hairline family).
- Drawer header without the collapse button: gamepad icon toggles,
  centered Library (balanced spacer), Kirigami built-in close row
  off, footer buttons centered.
- Gamepad icon (`input-gamepad`) for icon-less games and the drawer
  handle: `applications-games` renders as card suits in some themes.
- Drawer mode switch in the drawer footer as icon buttons (reachable
  when the toolbar overflows; hidden with a collapsed drawer); tiny
  pages collapse the title spacers so the icons never hide.
- Header separator double-click autofits the column to its contents
  (measured on the model, persisted per column, survives restarts);
  fresh profiles and resets start fitted capped at 300px instead of
  the old fixed widths. Header cells tile manually so fitted widths
  apply live.
  Separators also drag-resize (live preview, persists on release),
  the fit counts the sort glyph and the game icon, and the game
  column absorbs leftover width so fitted tables still fill up. A
  horizontal bar rescues columns dragged past the edge, with the
  header row following the scroll. Narrow windows shrink fitted
  columns to fit (24px floors) instead of overflowing. Divider
  gestures never sort, and
  the release after a double-click no longer re-applies the drag
  width over the fresh autofit.
- `--edit` and the pre-launch `--menu` are wired to the QML settings
  window: the launcher spawns `python -m tkarcade.gui.edit` with a
  sanitized environment (`clean_gui_env`) and reads one JSON line
  (`{"outcome", "appid"}`) — exit 2 means "no PySide6/display", any
  crash reads as cancelled (never launch on unknown intent). The child
  loads a small `Editor.qml` host that shows the settings window (with
  Launch and Save & Launch when a game command exists, `--pick` listing
  configured + Steam + local games) or the `PrelaunchMenu` (Launch /
  Settings… / Cancel, `menu_timeout` countdown stopped — not resumed —
  when Settings… opens, exactly like the widgets `MenuDialog`).
- `--menu` accepts a positional AppID like `--edit` (`tkarcade --menu
  588950`), and both take a configured local game id too (`tkarcade
  --edit local-glxgears`): a lone positional naming a game — Steam
  digits or a configured id — is read as the AppID, never as a command.
  Before, a local id fell through to the picker (and `--menu` opened an
  empty pre-launch menu), because only all-digit tokens were peeled.
- Single GUI instance: the shell listens on a per-user local socket
  (`$TMPDIR/tkarcade-gui-<uid>`, QtNetwork, no new dependency) and a
  second launch pings it and exits 0; the primary comes back from the
  tray (clears minimized, shows, raises, activates). A socket left
  behind by a crash is removed and reclaimed.
- Developer setup: `scripts/bootstrap.sh` recreates the venv (system
  site packages), the editable install and the commit hook on a fresh
  clone, writing only inside the working tree. `.opencode-model` is
  versioned now, so `AI-Model:` trailers match on every machine.

- View switcher with per-view icons and Ctrl+1/2/3 shortcuts;
  menu button uses the vertical ellipsis.
- Single-row toolbar (title, centered actions, search, views,
  columns gear, hamburger); Tools lives in the hamburger with a
  persisted Drawer Mode section; Configure Columns dialog
  (show/hide + Up/Down) plus header right-click.
- List is a native table (Addons ListTableView): real header with
  relief, centered titles and sort indicator, row selection with
  highlight, gutter numbers; needs kirigami-addons at runtime.
- Movable data columns (Move left/right menu, Reset Columns) with
  order and visibility persisted to prefs; Game stays first.
- Tools menu (Scan Steam Library, History viewer, Ludusavi, Logs,
  Clean Profiles, Reload, Preferences, About, Quit), issues-only
  filter, shown count in the footer, 3-button empty state, and
  background ProtonDB/artwork refresh with an offline kill-switch.
- Drawer options below a separator (sources stay on top) and
  window geometry: 1280x720 default, last size/maximized restored
  and persisted debounced.
- Multi-selection (Ctrl toggles, Shift extends, single tap resets)
  with toolbar Play/Add/Edit/Remove, per-game context menu (copies,
  install/prefix folders, shader cache, ProtonDB, validate, clear
  history, remove with profile cleanup), footer notices.
- List matches the widgets table: plain left-aligned headers over
  the data, single-line names (no played sub-line), row numbers in
  an outside gutter, played hover tooltip, tier badge opens ProtonDB
  on double-click, `gamePlayedTip` role and `openProtonDB` slot.
- Gallery-style drawer modes (Overlay/Sidebar/Collapsible Sidebar
  with collapse header) and gallery-style views: details list,
  icons grid and cards (Kirigami CardsLayout) behind a split-button
  view switcher (button cycles, arrow opens the Zoom/Sort panel);
  uniform delegate selection overlay across views, `idAt` proxy
  slot so keyboard navigation follows the highlight.
- List view selection (tap + arrow keys + highlight), positional
  `#` column, Columns menu (App ID/Played/ProtonDB/Source driven
  by proxy flags), styled header with sort indicators.
- Main-window UI parity in Kirigami: source drawer with counts,
  search field, rich rows (name, ID · played, tier badge), status
  counts. Filtering runs through a proxy model (tested in Python).
- List view like the widgets table (Game/App ID/Played/ProtonDB/
  Source, clickable headers, per-view row height).
- Async native file picker: Browse never freezes the UI (worker
  thread + result signal); `TKARCADE_VERBOSE=1` (or `--verbose`)
  shows portal handshake debug lines.
- Native file picker: the Add dialog uses the desktop's own picker
  via xdg-desktop-portal (jeepney) instead of the Qt fallback.
- Kirigami spike (branch only): QtWidgets parked under `widgets/`
  as reference, new Kirigami list/add/launch UI in `gui/` reusing
  the stdlib core untouched; `--gui` opens it, `--edit`/`--menu`
  report unavailable until its settings UI lands.

- New application icon: arcade cabinet with TK screen and play
  triangle (monochrome outline variant for the tray).
- Double-click plays the game, middle-click opens its settings
  (ProtonDB column still opens the page).
- Centered main toolbar actions; window opens at 1280x720 and
  remembers its size across runs (floored at 640x480).
- View menu with a Main Toolbar toggle; toolbar buttons show icon
  beside text.
- `TKARCADE_NO_NOTIFY` kill-switch: the test suite sets it, so test
  runs (and PKGBUILD checks) never pop desktop notifications.
- Main window restores maximized state across runs (size kept
  separately, never overwritten while maximized).
- Dependency Status hides Steam-only entries for local games.
- Display modes load on first opening the Display tab (Refresh and
  provider/output edits still re-query).

- Source sidebar: All/Steam/Local filter list with counts beside
  the games table (future sources appear there on their own).
- TKSteamLaunch import: one click copies games/profiles/defaults/
  preferences from the predecessor XDG dirs (missing files only,
  never overwrites) — do it early, formats still match.
- Menu bar + slim toolbar replace the Games/Tools/Application button
  rows (File/Game/Tools/Settings/Help; Play/Add/Edit/Remove up front).
  Copy Launch Options and the rest of the per-game actions live only
  in the row menu now, shown per source (no ProtonDB page for local
  games); Validate/Clone guard empty selections.
- Single Add Game entry: a source chooser (Steam / Local Linux)
  replaces the per-source buttons; room for Wine and UMU later.
- Local native Linux games: Add Local... (name + executable, unique
  `local-<slug>` ID), direct Play (detached, same logs/history/menu
  skip as Steam), Copy Launch Command, and exe-dir working directory.
  Settings show the editable name and hide Steam-only bits; clone and
  validation accept local IDs (missing custom executables flagged).
- Game identity groundwork for local (non-Steam) games: string IDs
  (`local-<slug>` alongside numeric Steam AppIDs), per-game display
  names, and a Source column (Steam/Local) in the games list.
  Steam-only lookups (ProtonDB, artwork) skip local rows.

### Changed

- Changing the interface language asks for a restart when the
  Preferences save it: **Restart Now** relaunches the GUI, **Later**
  applies it on the next start.
- The pt_BR catalog is complete again: every QML and tray string is
  translated, and `tests/test_i18n.py` is no longer skipped.
- **BREAKING**: 1.0 drops the compatibility shims. `--appid` and
  `--migrate-ids` are gone, IDs are no longer renamed on startup or on
  import, bare numeric AppIDs are not migrated for configs, profiles,
  logs, history or artwork, and a Wine prefix left at the base is no
  longer folded into its game folder. Run `--migrate-ids` with a
  pre-1.0 build before upgrading. `STEAMAPPID` still resolves to
  `steam-<appid>`.
- Saving a game drops the stale `[general] game_type` and `platform`
  keys; the runtime comes from `[runtime] type` and the platform is
  derived from it. Unknown future keys are still preserved.
- Preferences opens five tabs — General, Library, Artwork, Runtime and
  Tray — replacing the three mixed tabs. General gives Language and the
  game-dialog preview a section each; Library holds the hover preview, the
  backdrop, its visibility and the bold text; the tray rows move to
  their own tab; Artwork keeps its source choice, API keys and
  stored-image settings. The Runtime tab separates prefixes,
  Wine/Proton, graphics layers and the download mirror into their own
  sections. The visible "Preferences → Interface" paths become
  "Preferences → Library".
- The library list and the cards show a vertical scroll bar when the
  games overflow the window, so a long library no longer scrolls
  invisibly.
- The Cards view virtualizes its grid: only the visible cards exist and
  decode their covers at about twice the displayed width, so a large
  library no longer keeps every full-size cover in memory; the list's
  banner and icon decode at their slot size too.
- **BREAKING** for scripts that pass `--game-id local-…`: editing a
  local game's name now moves its ID with the name while the ID still
  follows it, and the context menu's **Change Game ID…** renames it by
  hand. The config, profiles, artwork, winetricks state, log and history
  move with it; Steam shortcuts keep working (they map by executable).
  A Steam game's ID is derived and never renamed.
- The Game ID and Game Name rows carry padlocks, closed by default
  (`[general] edit_unlocked`): the fields are read-only until unlocked,
  and a locked ID blocks the automatic rename that follows a name edit.
  An unlocked ID is edited in the settings window, and the lock state
  saves with the form.
- The library keeps two views. The list can show each game's banner
  (the wide art behind the name in the Game column) or its square icon,
  chosen with the View menu's slider; a game without a banner keeps the
  icon and the uniform row height.
  Cards gain a **Cards per Row** setting (2–6, four by default) and
  fill the window instead of stopping at two; every cover uses a 2:3
  frame and keeps its own proportion, letterboxing instead of cropping.
  The Icons view and its zoom are gone, and the shortcuts are now Ctrl+1
  (List) and Ctrl+2 (Cards). The view, the art choice and the column
  count persist in `[ui]`, and a selected banner row keeps the art
  visible under a translucent highlight.
- **Bold Library Text** (Preferences → Interface) now applies in the
  list and the cards on its own, with or without the backdrop art; it
  was previously tied to the background. The preference key stays
  `[ui] backdrop_bold`.
- Download Metadata's preview compares every field side by side: the
  **Current** and **New** columns carry one checkbox per value (an
  exclusive pair for scalars), the column headers check or clear a whole
  side, and Apply writes exactly the checked selection. The **Replace
  existing values** switch is gone (clearing Current does the same) and
  the Tags row no longer opens a second picker; the same-board age-rating
  rule holds as values are checked. Developer, publisher and genre are
  lists now: they split on `;` (or a comma-only older value) and are
  joined with `; `, and the provider adapters write that separator too.
  The column boxes start unchecked and act on a whole column (first click
  checks it, the next clears it); the New column names the provider it
  came from; lists render in full, so the window has a single scroll
  instead of a cramped column; the value columns start at the top, and a
  provider value the game already carries — list name or scalar text —
  shows struck through and dimmer in the New column, unchecked by default,
  and the description compares as a six-line scrolling box like
  Information; **Reset** discards the answer and
  the title candidates, leaving the fields and the game's identities
  untouched; and the window opens half the work area wide and at its
  whole height.

- Download Metadata merges the list fields instead of dropping them:
  the accepted provider tags append to the game's own list (its order
  first, deduped case-insensitively), and an age rating replaces only
  its own board, so PEGI and ESRB can come from different sources.
  **Replace existing values** still swaps a whole list, a lock blocks
  either write, and the preview's New column shows the merged result.
  Scalar fields keep the fill-empty rule, and the automatic Steam fill
  on adding a game still fills empty fields only.
- Status moved from the Information section to Game on Details, above
  State Tag: it is the library classification, not provider metadata. The
  Global Defaults editor opens on Execution, and its Details tab carries a
  line saying which fields stay per game.
- Stored artwork uses one format: `auto` (the default) writes AVIF at
  quality 85, then WebP at 90, then JPEG at 90, then PNG, whichever the
  installed Qt plugins can write. Icons never use JPEG, which has no
  transparency. Images above 4096 px on the longest side are stored
  with a warning; above 8192 px or 33 megapixels they are refused.
- Preferences → Artwork separates the default **Artwork Source** from the
  provider credentials under **API Keys**. IGDB is a real stored choice:
  Save no longer falls back to Steam.
- The game dialog's Details tab is tidier: **Search Data** is an icon-only
  button right beside the Information title, with the action in its
  tooltip; the Artwork row shows one whole banner preview at the Artwork
  tab's shape instead of four cropped thumbnails; and the ProtonDB badge
  opens the page on a double-click, like the library tier cell.
- ProtonDB is no longer a **Metadata Source**: the rating is not a
  metadata field and that entry only re-read its cache. The source menu
  lists Steam, VNDB and IGDB, Apply is always available, and the
  ProtonDB row on Details gained a search button for a local game: it
  opens the Steam title search with the name ready, with or without a
  link, and the pick writes `[metadata] steam_appid`.
- The Search Data window is shorter and its fields start at the top: the
  Metadata tab sits in a scroll area like the Artwork tab, instead of a
  fixed-height form that centered its content with blank space above and
  below.
- Download Metadata is now **Search Data**, a window opened from the
  Information title: the source menu, the title search and the Steam,
  VNDB and IGDB identity fields moved into it. A query that looks like an
  id (`v2002`, `1145360`, an AppID) goes straight to the provider; a name
  lists candidates in the window instead of a separate picker. Apply
  still writes the draft and Save persists it, and the Details tab keeps
  a "Matches:" line with the identities in use.
- Artwork left the game dialog: the four slots, the Artwork Source
  AppID, the provider and Fetch/Clear now live in the Search Data
  window's **Artwork** tab. Details shows a banner preview that opens
  it, Notes moved to the end of Details, and the seventh tab
  is gone: six tabs remain.
- The game dialog tabs are now Details and Execution: Launch moved to the
  top of Execution and stays editable in Global Defaults, while the
  runtime, prefix, layers and debug switches remain per game. A footer
  switch hides the profile bar, persisted as `[ui] show_profile_bar`.
- The runtime manager keeps the three newest builds it installed per
  layer: each install and every scan prunes the rest, except a build
  marked as default or pinned by a game. Builds dropped into the archive
  cache, an external folder or the distro tree are never touched.
- Artwork cache files are named after the canonical game ID
  (`steam-<appid>`, `local-<slug>`), like every other per-game store. The
  startup migration renames the numeric Steam names once, never
  overwriting an existing file. The Removed games cleanup now also sees
  games that left nothing but cached art, lists their file count and
  deletes the grids, sidecar, executable icon, manual artwork, ProtonDB
  and release-date entries.
- The graphics list picks up the distro build on its own: `/usr/share/dxvk`
  and the `vkd3d-proton` equivalent are scanned read-only and shown as
  "System Version". Delete stays limited to the builds TKArcade installed.
  Choosing a different download source reloads the release list instead of
  leaving the previous repository's entries, the redundant "Download
  Release…" button is gone (the list loads when the dialog opens and when
  the source changes), and the manager explains what the default radio and
  Delete do. The Wine and Proton managers now show each build's path under
  its name at a narrower width, so the rows no longer clip and long Proton
  paths are no longer cut.
- **BREAKING**: `[ui] dxvk_dirs`, `vkd3d_dirs`, `dxvk_repo` and
  `vkd3d_repo` are gone. Extra version folders are registered in
  `$XDG_DATA_HOME/tkarcade/runtimes/.external.json` through the manager
  (Add Folder…, removed again without touching the files), and the
  migration reads the old directory keys once and drops them on save.
  The download source is a picker inside Manage Versions…: official,
  DXVK-Sarek, the discontinued DXVK-GPLAsync (with a warning) or a custom
  `owner/repo`, stored as `[ui] dxvk_source` / `vkd3d_source`. The layer
  default (`dxvk_default` / `vkd3d_default`) is marked in the same list
  and preselects new games; a launch whose game version is empty uses it,
  falling back to the newest installed build when it vanished, while a
  version pinned by the game still warns. The "Download Latest…" buttons
  leave the Runtime tab.
- **BREAKING**: `[ui] proton_dirs` is gone. Proton installs are
  discovered instead: the distro tree first
  (`/usr/share/steam/compatibilitytools.d`), then every Steam library
  from `libraryfolders.vdf` (`compatibilitytools.d` and
  `steamapps/common/Proton*`), which also picks up builds in secondary
  libraries that the old scan missed. The Runtime tab shows the list,
  marks one build as the preselection for the game dialog (Steam games
  keep Steam's own compat choice), and opens ProtonPlus
  (ProtonUp-Qt when that is the only one installed). A Proton installed
  outside every Steam library is no longer visible.
- **BREAKING**: `[ui] wine_binary` is replaced by a managed Wine list.
  Preferences keeps `wine_versions` (`name=path` entries joined by the
  path separator) and `wine_default` (an entry name, empty = `PATH`), and
  the Runtime tab opens a Wine manager with the builds, their
  `wine --version`, a default marker, Add, Rename and Remove. The builds
  stay where the system keeps them; nothing is copied or symlinked. A
  local game stores the entry name in `[runtime] tool` and picks from a
  combo (global default, the list, Custom path), so a raw path written by
  an older build still launches. The old value is migrated on the first
  load and dropped on save. The Prefix Base field gains a folder picker.
- The Artwork Source AppID field stays and now wins over the game's own
  artwork: type any Steam AppID (installed or not) whose art the game
  should use. The Find… picker next to it is gone, and the per-game
  provider combo names the global preference it falls back to. A local
  game without an AppID is looked up by name on SteamGridDB.
- Preferences opens as three tabs (Interface, Artwork, Runtime) instead
  of one scrolling page, with one label column per tab and the same
  single Save/Cancel footer. The header now carries a Preferences
  button (`preferences-system` icon) between Columns and the hamburger
  menu, so the hamburger entry is gone.
- Global Defaults has its own header button next to Preferences, and the
  hamburger menu is grouped by what each entry acts on: the library data
  and history (Scan, Import, Export, History), the per-game tools
  (Validate, Ludusavi, Logs), the library maintenance entries (Clean Up
  Leftovers, Remove Uninstalled Games, Reload) and the app entries. The
  issues filter is a checkbox beside the filter field, as the widgets
  shell had it (the box drops its label in narrow windows and the filter
  field grows with the window; the actions row no longer wraps out of
  the header at 1280).
- The library's default layout leads with Release Date, Origin,
  Platform, Played, Last Played and Installed; Runtime, Wine, ProtonDB,
  Game ID and Install Dir start hidden after them. **BREAKING**: saved
  column order and visibility reset once to these defaults; fitted
  widths are kept.
- The Flatpak Ludusavi warning names Wine/Proton prefixes now, since the
  sandbox may hide a local Wine game's prefix too.
- A preset that targets specific Proton flavors also checks local games
  now: an UMU game is matched by the Proton it will launch with, while
  Wine, native and UMU-without-a-Proton games are reported as a
  mismatch (still offered through "Apply Anyway?"). Steam games with no
  compat-tool mapping keep offering every preset.
- The app describes itself as a Steam and local game launch wrapper now
  (README, man page, desktop entry and About).
- `PROTON_LOG`/`PROTON_LOG_DIR` are set only for Proton and umu
  launches; Wine and native games keep the stored setting without
  passing variables they ignore. The start notification shows the
  runtime label instead of claiming Proton when the runtime is unknown,
  `--validate` prints the missing-Steam note only when the validated set
  includes a Steam game, and Steam detection also matches the Flatpak
  process before a compat-tool mapping is written.
- The local Runtime list reads Native, UMU, Wine in both the Add Game
  dialog and Settings.
- The Runtime column uses compact Steam Linux Runtime labels (`SLR`,
  `SLR 1.0`–`SLR 4.0`); Settings and the launch menu keep the full
  names. The Wine column shows `—` for native games and Steam Linux
  Runtime tools, and the Proton install name (not the full
  `PROTONPATH`) for a local UMU game.
- The Graphics section shows a layer's version picker only while that
  layer is on. D3D12 now uses two mutually exclusive checkboxes,
  `vkd3d-proton` and `vkd3d`, with the lower compatibility of Wine's
  builtin noted in a tooltip; the vkd3d-proton version picker appears
  only for `vkd3d-proton`.
- **BREAKING**: DXVK/vkd3d discovery scans only the directories set in
  Preferences now. Lutris's default runtime directories (including the
  Flatpak path) are no longer read; add the directory in Preferences if
  your versions live there.
- Preferences is grouped into Interface, Tray, Artwork and Runtime
  sections now, with one label column across the frames; every setting
  stays global.
- **BREAKING**: the Global Defaults template carries launch behaviour
  only now. Saving from the dialog writes no `[metadata]`, `[runtime]`,
  `[graphics]`, `[audio]`, `[debug]`, `[artwork]` or `[notes]` section
  and no `name`, `categories`, `custom_executable`, `launch_cwd` or
  `active_profile` key; the Runtime tab is disabled with a note and the
  per-game General `Game` and System `Audio` sections hide. New games
  start without a runtime until one is chosen (the launcher exits 18),
  and an existing `defaults.toml` keeps its per-game keys until the next
  save.
- The Steam game's Compat Tool list shows only real Proton builds now:
  Steam's anti-cheat runtime tools (`Proton EasyAntiCheat Runtime`,
  `Proton BattlEye Runtime`) and the appended `System wine (...)` row
  are gone — the first launch no game as a compat tool, and system Wine
  is not an installed Steam tool at all. A directory counts as a Proton
  build only when it holds the `proton` launcher.
- **BREAKING**: game IDs are origin-prefixed now: `steam-<appid>` for
  Steam games and `local-<slug>` for local ones, so a future store with
  numeric IDs cannot collide with Steam AppIDs. Configs, profiles,
  winetricks state, logs, history and local artwork are renamed on first
  run (or with `tkarcade --migrate-ids`); numeric `--appid` values and
  old AppIDs in launch options keep working. Scripts that read
  `games/<appid>.toml` by number must use `steam-<appid>`.
- **BREAKING**: the per-game TOML identity key is `[general] gameid`
  now (was `appid`) and the wrapper flag is `--game-id` (was `--appid`,
  still accepted until the 1.0 cleanup). Old files load unchanged — the
  ID always came from the filename — and are rewritten with the new key
  on the next save; copied launch commands use `--game-id`.
- The canonical ID reads **Game ID** throughout the GUI now — library
  column title in Columns and the header menu, the sort menu, the export
  header and the Game tab label — matching Copy Game ID; the numeric
  Steam AppID keeps its own name.
- The library's **Copy App ID** entry is **Copy Game ID** now, since it
  copies the canonical origin-prefixed ID (`steam-77`), and a new **Copy
  Steam AppID** entry copies the numeric AppID for Steam games only.
- Local Wine/UMU games can create their prefix from the settings Runtime
  tab: **Create** shows until the prefix exists and asks for
  confirmation before making the directory; Open never creates one.
  Steam's Create asks for confirmation too.
- Context-menu actions follow the game's origin and configured runtime
  now: local games gain Open Install Folder (the executable's folder, or
  `launch_cwd`), local native games no longer offer a prefix, Wine/UMU
  prefixes read Open Prefix Folder, and Clear Shader Cache, Open
  ProtonDB and the prefix entry stay Steam/proton-aware. The rules live
  in `GameListModel.contextActions()` instead of QML checks.
- The settings confirmations are separate dialog windows now, the same
  widgets `QMessageBox` shape as About: an icon, a right-aligned default
  button and a box that hugs its content. A long value (a prefix path,
  an unsaved-edits note) gets a wrapping block of its own instead of
  widening the box to its natural width.
- The library's confirmations (remove games, leftover cleanup, shader
  cache, clone overwrite, reset) are separate dialog windows of the same
  shape now, instead of popups inside the main window; the leftover
  cleanup keeps its checklist as the dialog body.
- Every remaining dialog is a separate window too: the library's
  validate report, clone and set-categories inputs, the category filter,
  Configure Columns, and the settings prompts (profile name, presets,
  bulk environment, prefix and verb pickers, Diff vs Defaults). No
  `Kirigami.Dialog` popup is left in the shell, so none can land behind
  a modal window.
- **BREAKING**: the runtime choice moved from `[general] environment` to
  `[runtime] type`, next to the other launch settings; the values are
  unchanged (`proton`, `native`, `wine`, `umu`). An old config loads with
  the runtime unset: the library shows `Not Set` and the launcher exits
  18 until it is chosen again in the game settings. The old key is
  dropped on the next save (no migration shim, pre-1.0). The library
  column and the settings combo are named `Runtime` (was `Runner`), and
  the local Windows choices read `Native`, `Wine`, `UMU`. The matrix is
  explicit now: Proton is Steam-exclusive and Wine/UMU are local-only,
  so an invalid pairing shows no label and the launcher refuses it with
  a message naming the valid choices.
- The library list lost its Category column: a comma-joined tag list read
  poorly next to the other columns. Categories stay editable on the
  Game tab, settable in bulk from the context menu, and filterable from
  the drawer; an old column order that still lists the slot resets to
  the default layout.
- Each settings tab shares one label column: the fields of every section
  frame start at the same x, sized to the tab's widest label, instead of
  each form sizing its own and shifting a few pixels between sections.
- Settings' second tab is `Commands` now: it holds the environment
  variables and the pre/post hooks, and its old name collided with the
  `Environment` (how the game runs) choice on the Runtime tab. No config
  key moved.
- The profile controls (the active selector plus Save As/Clone/Delete,
  now behind an overflow menu) sit in a bar above the settings tabs, so
  they are reachable from every tab instead of living on General; the
  actions keep their dialogs and semantics.
- A Steam game whose `[runtime] prefix` moves the compatdata dir can use
  the interactive Winetricks window: protontricks always targets Steam's
  own dir, so the game's Proton (explicit `[runtime] tool`, else Steam's
  compat mapping) provides `WINE` and the custom container's `pfx` is the
  `WINEPREFIX`. The button reads `Winetricks…` in that case; an
  unresolvable Proton is refused with a message instead.
- Ludusavi resolves a local game by its name now: without
  `[ludusavi] name_override` the wrap and the coverage check fall back
  to `[general] name` for non-Steam ids (`--infer steam` can never match
  a `local-*` id, so `wrap` used to find nothing). The explicit override
  still wins and Steam games keep the `--infer` behaviour. The coverage
  check and the GUI placeholder use the dialog's name, so they are right
  before the game is saved.
- **BREAKING**: a local game's WINEPREFIX is always a subfolder now.
  `[runtime] prefix` (and the Preferences prefix base) is the **base**;
  the prefix itself is `<base>/<folder>`, where the folder is
  `[runtime] prefix_name`, else the game name normalised (`TK's
  good-game_1` → `TKsGoodGame1`: apostrophes dropped, other punctuation
  splits words, each word capitalised), else the AppID. The GUI pins the
  derived name into `prefix_name` on save, so renaming a game never moves
  the prefix; the `Wine Prefix` field is the base. On the next launch a
  prefix still sitting at the base is moved into the subfolder (a target
  with files in it blocks the launch instead of being merged). Steam's
  compatdata dir is untouched.
- Graphics (DXVK/vkd3d) is a Wine-only setting: `umu` and Steam's Proton
  already ship both, so the section is hidden for them and `[graphics]`
  is ignored (an existing install is neutralised at launch). `--validate`
  no longer reports missing layer versions for those environments.
- Documentation: `README.md` and the man page describe the `[runtime]`
  model, the prefix base with its `<base>/<folder>` rule and the Steam
  Linux Runtime field, and the config examples run (Wine with DXVK, or a
  native game inside a runtime). The docs tree now has one map
  (`docs/README.md`): `decisions/` keeps the landing records and
  `runbooks/` the procedures, with `TODO.md` holding open work only.
- The read-only identifier on the General tab reads `App ID` instead of
  `Steam App ID`, since local games carry one too.
- Per-game metadata: optional `[metadata] version`, `date` and `tag`
  sit next to Categories on the Game tab and show up as name suffixes
  in every view — `Name [version] (TAG)` — while the saved name stays
  plain. A trailing `[x]` typed into the name moves into `version` on
  save; `date` accepts `YYYY-MM-DD`, `YYYY-MM` or `YYYY` and is
  validated before saving.

- **BREAKING**: `[artwork] donor_appid` is now
  `[artwork] artwork_appid`, the Steam AppID whose art a game uses (it
  does not have to be installed): a local game can borrow a Steam game's
  images. The field is renamed "Artwork Source AppID", and the art is
  resolved per kind (icon, cover, banner) through the manual slot, the
  cache, Steam's own cache and the source AppID's.
- Artwork is now fetched from Steam first: the official assets (client
  icon, `library_600x900` capsule, `library_hero`) come from Steam's
  public CDN and need no key. A multi-size client icon is unwrapped to
  its 256x256 PNG, since Qt reads the 16x16 frame otherwise. SteamGridDB
  is the community fallback and still needs a key; a new Preferences
  setting, "Artwork Source" (`[ui] artwork_source`, `steam` by default),
  lets a fetch try SteamGridDB first and use the official art only for
  what the community has no entry for. `Fetch Artwork` in the
  Artwork/Notes tab re-downloads the three kinds (so a provider change
  takes effect) and the Status row names the provider — "Official Steam
  Artwork" or "SteamGridDB Artwork" — while the art's copy lives in a
  sidecar. The background fetch covers games whose source AppID is set.
  "Find…" filters by the AppID or name already typed in the field.
- "Clear…" (Artwork/Notes) removes the artwork downloaded for the
  Artwork Source AppID — the cache belongs to that AppID, so every game
  pointing there falls back together — and marks it, so the background
  fetch stops filling it back until `Fetch Artwork` is pressed again.
  Manual picks are untouched. The Status row now says "Artwork Cleared"
  while that mark stands, instead of showing the game as one whose
  artwork simply never arrived; `Fetch Artwork` still restores it.
- The cards view's banner uses the per-game cover now and falls back to
  the icon, so the `cover` slot has a consumer at last. The banner keeps
  the art's own aspect and fits it whole instead of cropping a portrait
  cover into a landscape frame; `CardsLayout` still stretches every card
  in the row to the tallest one. The Artwork Status messages lost the
  repeated "Use Fetch Artwork" wording, which used to wrap mid-sentence
  next to that button at the 612 px settings minimum.
- **BREAKING**: the per-game runtime settings live in one `[runtime]`
  section. `[runtime] prefix` replaces `[proton] wine_prefix` (Steam
  compatdata dir) and `[runtime] prefix_dir` (local `WINEPREFIX`), and
  `[runtime] tool` replaces `[proton] wine_version` (Steam compat tool),
  `[runtime] wine_binary` and `[runtime] proton_path`: the key means
  whatever `[general] environment` needs (compatdata dir vs full prefix;
  compat tool vs Wine binary vs `PROTONPATH`). `[proton]` disappears and
  `winetricks_verbs`/`fresh_prefix` move to `[runtime]`. There is no
  migration shim (pre-1.0): old files keep the stale keys as ignored
  unknown entries (nothing reads them) and the moved settings must be
  re-picked in Settings.
- The game dialog drops the Launch and Compatibility tabs: Game and
  Launch merge on General, the pre/post commands move next to the env
  vars on Environment, and the new Runtime tab holds the environment
  selector, the tool, the prefix, winetricks verbs, the graphics layers
  and the Proton debug switches. System now lists Night Light before
  Network, and the executable row reads "Game Executable:" for local
  games and "Custom Executable (Override):" for Steam games. The other
  tabs keep their names.
- Local AppIDs get a proper slug. Runs of non-alphanumerics collapse into
  one dash and apostrophes are elided, so `Bad Hero - Episode 1` becomes
  `local-bad-hero-episode-1` instead of `local-bad-hero---episode-1`, and
  `Hero's Rhapsody -_- Jianghu Dream` becomes
  `local-heros-rhapsody-jianghu-dream`. Accents are folded to ASCII
  (`Pokémon Café` → `local-pokemon-cafe`); a name with no ASCII letters
  left (Japanese, Cyrillic, Arabic) uses a short stable hash of the name
  (`local-1f0c3a9d`) instead of a run of underscores. IDs are still
  generated once, when the game is added, and renaming a game never
  changes its ID.
- **BREAKING**: existing local AppIDs are migrated automatically once, at
  GUI startup, and on demand with `tkarcade --migrate-ids`. The game
  config, profiles, artwork, grid images, per-game log, winetricks state
  and session-history lines move to the new ID, and `[artwork]
  donor_appid` references are repointed. Prefix directories are never
  renamed (Wine's registry holds absolute paths): the config pins the old
  directory through `[runtime] prefix_name` instead. Steam shortcuts
  created before this change still pass the old AppID in their launch
  options and must be fixed by hand; a running game keeps its old ID
  until it exits.
- Tools → Clean Profiles is now **Clean Up Leftovers**: it still deletes
  saved profiles of games that were removed, and now also their session
  log, Proton logs and session-history lines. A new optional checkbox
  deletes the Proton/Wine prefix too (off by default; Steam's
  `compatdata` is never touched, and a prefix shared with a configured
  game is kept).
- **BREAKING**: the game type is explicit. `auto` and configs without a
  `game_type` load as "not set": the settings window blocks Save until
  Steam games pick Windows (Proton) or Linux (native), and the launcher
  refuses to guess with exit 18. There is no migration shim (pre-1.0);
  existing files are kept as they are, nothing is rewritten or deleted.
  Local games now pick native, Wine or Proton via `umu-run` explicitly.
- **BREAKING**: graphics layers combine instead of picking one.
  `graphics.layer` is replaced by `graphics.dxvk` (bool) and
  `graphics.vkd3d` (`"proton"`, `"wine"` or off): DXVK covers
  D3D9/10/11 and vkd3d-proton covers D3D12, so both run in the same
  prefix, selected per API through `WINEDLLOVERRIDES`. Settings show a
  DXVK checkbox plus a D3D12 layer combo, and the status line/removal
  covers both. Configs with the old key load with every layer off (no
  migration shim, pre-1.0).
- UI wording is Title Case across the program: labels, buttons, menus,
  window and dialog titles, checkboxes, table columns and status
  messages, in English and in the pt_BR catalog. Tool names keep their
  own spelling (`wine`, `umu-run`, `winetricks`, `vkd3d-proton`,
  `MangoHud`, `DXVK`, `logind`, `compatibilitytools.d`), command-line
  flags and paths stay verbatim, and the "(s)"/"(ies)" plural markers
  stay lowercase.
- Package metadata requires `PySide6>=6.12`: Qt 6.12.0 is the first
  branch with the fixes for CVE-2026-8168 (SVG nesting DoS),
  CVE-2026-105923 (VectorImage null dereference) and CVE-2026-15037
  (QDom XML injection). Tool and AppImage installs now resolve a
  patched Qt; the Arch package already depended on 6.12.
- vkBasalt is out of scope, roadmap included, and any successor would
  be a separate project. The SteamTinkerLaunch importer therefore stops
  carrying `VKBASALT_*` variables and stops counting STL's two vkBasalt
  toggles among the ignored settings; a profile that enabled vkBasalt in
  STL imports without it (the layer was never installed by TKArcade, so
  the variables did nothing here).

- Settings window: every tab now shares the same framed sections. General
  splits into Game and Profile, Environment gets an "Environment
  Variables" box that fills the tab (its Add/Bulk Edit/Add Preset/Remove
  row stays under the frame), and the Notes box is five lines tall
  instead of a half-page editor. The last tab is "Artwork/Notes": an
  ampersand in a QQC2 button text is a mnemonic, and the escaped source
  elided at the default width.
- Compatibility stays reachable for local games: the Proton box is
  hidden and the Wine fields are disabled with a note saying the
  settings apply to Steam games only, instead of a greyed-out tab button.
- Settings window: eight tabs instead of ten. The new Launch tab gathers
  the executable, prefix, extra args, working directory, pre-launch menu
  and log file, with the pre/post commands as a group of their own;
  Ludusavi becomes a "Saves" group inside System and Notes sits under
  Artwork; MangoHud and the RT upscaler join Performance; Wine/Proton
  becomes Compatibility, split into Wine and Proton groups.
- Settings footer blocks (Dependency Status, Launch Command Preview)
  start collapsed: they are reference material, and expanded they cost
  every tab a third of its height. Expanding one still persists the
  choice for the next window.
- Dialog bodies use a 12px layout margin, matching the widgets
  `QDialog`/`QMessageBox` (10px under Breeze, 11px offscreen), and each
  content-driven window height reads that margin back from its body.
- Dialog sizes follow the widgets windows (r240): About is 396 wide
  (400 there), Preferences 414 (420), the pre-launch chooser 468 (480)
  with a height that hugs its content instead of a fixed 198px box, and
  Scan (Add Games) and Import size themselves to their lists instead of
  a fixed rectangle — the STL import buttons leave the scrolling list
  for a widgets-style Select All / Select None / Import row, and the
  Import window follows the page on screen (a long STL list no longer
  stretches the backup-file page).
- Environment tab: a game without variables opens with one empty row
  already there (the widgets table always showed one to type into; an
  empty key is still dropped on save), the four buttons are centered and
  ordered Add, Bulk Edit..., Add Preset..., Remove, and every tab keeps
  a wider gap before the Dependency Status block below it.
- Settings bottom blocks: Dependency Status and Launch Command Preview
  are group boxes with a centered checkbox title now (the dependency
  list also lost its redundant second, nested frame) and unchecking
  either one collapses the whole block, giving the tabs their room
  back. Both choices persist (`[ui] show_dependency_status`, the
  preview reuses the existing `show_preview`, so the Preferences dialog
  and the dialog stay in sync).
- The tray context menu is a QML menu now, opened at the icon through
  the model; entries, recent games and Close/Minimize-to-tray behave
  as before, and `Quit` still bypasses Close-to-tray. The shell still
  builds a `QApplication`: on Plasma the tray comes from the platform
  theme as a `KStatusNotifierItem`, which creates a `QMenu` (a widget)
  in its constructor, so a `QGuiApplication` aborts the process inside
  `QSystemTrayIcon.show()`.
- TKArcade starts here as a standalone repo renamed from
  TKSteamLaunch 1.1.1 (full history preserved, new remote).
  **BREAKING**: config/state/cache now live under the `tkarcade`
  XDG directories, so no settings carry over automatically.
- Pre-0.1: `-git` is the only Arch package (normal PKGBUILD
  returns with the 0.1.0 release); third-party recipes under
  `packaging/arch/` stay in sync with TKSteamLaunch until this
  project supplants it.
- AppImage release asset now carries the version
  (`TKArcade-<version>.AppImage`).

- **BREAKING**: `[general] game_type` is now `[general] environment`,
  with the same values (`proton`, `native`, `wine`, `umu`) and the same
  launch behaviour. The field answers "how does it run", not "what is
  it": origin (Steam/Local) and platform (Linux/Windows) are derived.
  A config with the old key loads with the environment unset, so the
  launcher refuses to launch (exit 18) until it is chosen again; the
  old key stays in the file untouched (no migration shim).
- **BREAKING**: the free `[general] platform` label is removed. The
  Platform column no longer holds a typed label such as "PC"; it shows
  the system the game is built for (`Linux` for `native`, `Windows`
  otherwise), derived from the environment. Categories cover labels
  like "Steam Deck".
- Library and settings vocabulary follows Lutris: `Source` is now
  `Origin` (Steam/Local), `Platform` is the target system and `Runner`
  names the environment (`Steam Proton`, `Steam Runtime`, `Native`,
  `Wine`, `Proton (UMU)`). Settings renames "Game Type" to
  "Environment" and drops the platform hint from its choices, because
  Windows is a platform, not an environment.

### Fixed

- The list's validation and status badges show their tooltips again:
  the background-preview overlay covered the name cell and swallowed
  the badge hover, so only the card view explained the issue. The
  preview now hangs off the cell, below the row content, and stays
  closed while a badge tooltip is open.
- The library window and the editor/pre-launch windows report `tkarcade`
  as their Wayland app id, matching the installed desktop entry, so
  Plasma's task manager shows the TKArcade icon instead of the generic
  Wayland one.
- The choice prompts (Take Artwork From…, Gamescope preset, MangoHud
  template), Add Env Preset and Clone Settings open as a modal overlay
  over the large Search Data, settings or library window, so the combo
  list has room; the editor game picker shows the games as a list in its
  own window.
- The library backdrop no longer crops the background art to the window:
  a sharp aspect-fit copy shows the whole picture, and a blurred copy of
  the same art fills the page behind it.
- The library header actions (view, Columns, Preferences, Defaults and
  the hamburger) no longer disappear on a window clamped below the
  1280 minimum: with the Tags button the title row overran the slot
  Kirigami reserves, so the tag button now goes icon-only in compact
  mode and the filter yields instead of hiding the actions row.
- Editing a field in the game dialog no longer resolves the artwork a
  dozen times: one model slot returns the four previews, their origin
  tokens, the status and the provider in a single pass (one config read
  instead of one per slot).
- Card covers and grid icons decode off the UI thread, so a large grid
  does not freeze while the pictures load.
- A background artwork pass no longer discards every cached validation
  result: the badge, the tip and the issues filter recompute a game only
  when its config or the preferences changed since the last check.
- The Categories sidebar is built in the same pass that loads the table
  rows, instead of four to five scans of every game config per refresh
  (and a refresh follows every save, fetch and re-encode).
- Selecting many games no longer scans the whole visible list per id:
  the filter maps each AppID through the source row index.
- An image download stops at the read cap instead of buffering the whole
  body first: a 2 GB response or a stalled CDN can no longer exhaust the
  GUI's memory before the size check runs.
- A configured download mirror must be an `https://` prefix. A plain
  `http://` one is ignored and the asset downloads direct, matching what
  Preferences and the manual already promise; the URL and the bytes no
  longer travel in clear text.
- A runtime archive that fails to extract is renamed with a `.failed`
  suffix, so the background scan stops retrying it on every game dialog.
  An archive TKArcade downloaded itself is deleted instead, and the tar
  extractor rejects symlinks and hard links that would dangle once the
  staging directory is removed.
- A save no longer deletes another process's in-flight temp file. The
  atomic writer swept every `.<name>.*.tmp` in the directory before its
  own write, so a GUI save during a launch could make the launcher's
  rename fail and lose that write.
- The artwork sidecar is written atomically like the config files. A
  crash or a second worker mid-write used to truncate it, and the next
  read returned `{}`, losing every recorded provider and cached
  SteamGridDB/IGDB id.
- The IGDB token cache is private to the account: the file is `0600` and
  its directory `0700`, so the Twitch bearer token is no longer readable
  by other local users.
- A page that answers `200` but is not an image (a Cloudflare challenge,
  an error page) is no longer stored as artwork. The empty slot made the
  kind look filled, so the providers were never asked again and only a
  manual repair recovered it.
- Stored executable icons now join the storage format: the background
  pass after startup and Re-encode Existing Artwork rewrite them as AVIF
  (or the chosen format) and record the suffix in the sidecar, so no
  generated image stays outside the format and the cache still hits
  instead of re-extracting the executable.
- A local game's executable icon no longer loses to official Steam art
  (the 32x32 client icon): manual and SteamGridDB/IGDB icons still win,
  and a donor's cached cover no longer becomes the icon ahead of it.
  A Fetch Artwork or the first background pass now upgrades a 32x32
  official icon from SteamGridDB when a key is set; a game with no
  community icon keeps the official one. The pass runs once, guarded by
  `grids/.icon-upgrade-v1`.
- An icon extracted automatically from an executable stored the ICO as
  it came, and Qt reads its first frame: the 16x16 one. The cache now
  keeps the best frame (a PNG frame extracted, a BMP-only icon reordered
  largest first) and icons cached by the previous version are
  re-extracted once. Stored icons are also capped at 1024 px on the
  longest side, since nothing in the interface draws them bigger.
- The Global Defaults editor no longer offers fields the template never
  keeps: personal Notes and the Ludusavi game-name override are per game,
  so they hide there instead of disappearing on save. The template is
  also trimmed when it is read, so a hand-edited or pre-split
  `defaults.toml` cannot pre-fill a new game with an identity, runtime,
  graphics, audio, artwork, notes or a save-name override.
- A long category name no longer widens the whole sidebar: the drawer
  paints a nested action without eliding it, so the name is elided to the
  width left by the count and the game count stays whole. Hovering a
  category shows its full name and count. The sidebar opens 12 grid
  units wide and its edge can be dragged (10–25 units, persisted as
  `[ui] drawer_width`); the elide follows the resulting width.
- An imported game splits a trailing `[version]` from its name into
  `[metadata] version` at read time (Lutris and Faugus), so the name, the
  new `local-*` ID and name matching use the plain title without waiting
  for the game dialog's save.
- Imported games start from Global Defaults and imported profiles from
  the existing game's config, instead of a blank object that erased the
  defaults: the source fills its own fields, turns MangoHud, Gamescope,
  GameMode and idle inhibition only on, and merges its environment.
  Lutris Gamescope maps onto `[gamescope]` (window mode, game and output
  resolutions, FPS limiter, flags, grab cursor, HDR), and `MANGOHUD`,
  `MANGOHUD_DLSYM` and `MANGOHUD_CONFIGFILE` (a file inside the MangoHud
  directory) become `[mangohud]` options instead of `[env]` entries.
- A game name's display suffixes read back the way they are shown: a
  trailing parenthesized state label (`(Completed)`, `(On Hold)` and the
  other status words) moves into `[metadata] tag`, and a version token
  before it (`Game [v17] (Completed)`) into `[metadata] version`. A
  trailing bracket must look like a version to count, so `[ENG]` and
  `[Repack]` stay in the name, as do ordinary parentheses such as
  `(1993)` or `(Director's Cut)`.

- Fetch Artwork with IGDB works directly: without a stored id it
  searches the title, takes an exact match automatically or lists
  provider-tagged candidates in the same picker, and writes the resolved
  id to `[metadata] igdb_id` (also cached for the silent pass), so Details
  and Search Data reuse it. A Steam game searches its official name; a
  stored id or the dialog draft still wins, and a source AppID's IGDB game
  is never written to the local game. The draft field updates at once, so
  a later Save cannot erase the stored id. Clear keeps the choice.
- Fetch Artwork restores a tile cleared on a game with an Artwork Source
  AppID: the tile's ✕ marked the game, the fetch marked the source
  AppID, and the game mark survived, so the tile stayed empty after the
  source downloaded its art. Fetch now drops both marks.
- Saving a game fills its missing artwork, not only when the game is new
  or its Steam store link changed. Search Data's metadata Save now
  reaches a local game's artwork too.
- An IGDB entry picked in Search Data works in Fetch Artwork before Save:
  the draft `[metadata] igdb_id` is passed to the provider instead of
  only the stored one.
- Search Data's SteamGridDB match picker, image URL prompt and Clear
  confirmation open transient to the Search Data window, so they no
  longer land behind the modal window that opened them.
- A failed artwork fetch no longer leaves its status on the next game
  opened in the dialog.
- Fetch Artwork brings back every artwork cleared with a tile's ✕,
  including the background: the backdrop has no download of its own and
  its cleared mark was never dropped, so the tile stayed empty even
  after the banner returned.
- A Steam release date written month first ("Jun 11, 2021") is parsed
  like the day-first form ("30 Nov, 2020"). The store answers both orders
  in the same English locale, and the month-first ones were silently
  dropped from the store metadata and from the library's release date.
- Clear on the Artwork tab empties the tile for real. The downloaded
  file was removed, but the preview fell back to Steam's own art, to the
  icon embedded in the executable, or to the cover/banner sibling, so the
  images came back on the next refresh. A cleared game or a cleared kind
  now shows nothing until **Fetch Artwork**; the tile's clear also drops
  that kind's downloaded copy.
- Download Metadata on an unsaved game says "Save the Game First."
  instead of ignoring the press: a game with no ID has no cache key, so
  the button did nothing on the Add Game dialog.
- The metadata preview always opens with **Replace existing values**
  off. The switch kept its last state for the whole session, so one
  opt-in turned every later download into an overwrite of typed values.
- An expired metadata cache still fills the preview when the provider
  fails, instead of reporting nothing found while a good answer sits on
  disk. The failed refresh leaves the cached entry untouched, and a
  provider entry with no field is no longer cached for 30 days.
- Steam's online tags no longer repeat a name that appears in both its
  genre and its category lists.
- The library's ProtonDB badge shows a "Pending" game as grey text on
  grey instead of an unreadable black bar, in the list, card and game
  dialog views.
- The Description box on the Details tab no longer clips long text: it
  fills the space the other sections leave, shrinks to five lines with
  the window and scrolls the rest inside its own frame.
- Combo box popups are as wide as their field instead of shrinking to the
  longest item, so the list lines up with the control on every dialog.
- The library's Wine column shows the compat tool name only. A
  distro-packaged build reports an epoch-prefixed version line
  (`1792530497 cachyos-11.0-…`), which stretched the column; the version
  stays in the game dialog, the pre-launch menu and notifications.
- A Proton build packaged by the distro in `/usr/share/steam` (such as
  `proton-cachyos-slr`) is listed in the game dialog's Compat Tool combo
  with its version. The list now reads the same roots as the Proton
  manager: the distro tree first, then every Steam library.
- A Steam game with no per-game compatibility tool shows the default
  tool and its version in Detected Runtime (and in the launch
  notification) instead of a bare "Proton".
- A Steam game added from the game dialog looks up its ProtonDB
  tier, release date and artwork immediately: the background fetch used
  to run only at start, so the ProtonDB column stayed empty until the
  next launch. A new local game gets its name-based art lookup the same
  way.
- The game's row icon no longer shows the cover after Fetch Artwork: the
  cached icon is checked before the cached cover, which is now only the
  fallback when no square icon exists.
- The release picker in Preferences → Runtime → Manage Versions… shows
  its label once: the desktop style already paints the closed field, so
  the combo now elides that string instead of drawing a second copy on
  top of it (the doubled glyphs) and the full tag stays in the tooltip.
- Hand-typed uppercase `STEAM-<n>` IDs are recognized as Steam games and
  canonicalized to `steam-<n>`.
- A GUI that cannot open its single-instance socket exits with an error
  instead of pretending another instance is running and closing silently.
- Writing a config through a symlink updates the target and keeps the
  link (dotfiles setups).
- The context menu no longer walks the shader cache on the GUI thread:
  the size is computed in the background and fills in when ready.
- The game dialog's Steam launch-options probe runs in the background;
  the dependency row updates when it lands, and the parsed result is
  cached by file mtime for the next open.
- Steam library paths are cached until Reload, so refreshing the list
  no longer reparses `libraryfolders.vdf` once per game.
- A hand-written `[debug] winedebug` value is kept in the Runtime combo
  and survives Save; the selector no longer resets it to Off.
- Artwork cache lookups keep dots in a local game ID, and Clear no
  longer deletes another game's cached art when the ID contains one.
- Export/import keeps the category store now (`categories.toml`), so
  category icons survive a migration; importing a tarball in the GUI
  also migrates legacy game IDs immediately.
- A directory without the `proton` launcher is no longer accepted as a
  Proton install: validation and the launch now agree, instead of
  passing a broken `PROTONPATH` to umu.
- The SteamTinkerLaunch import report no longer counts STL-only
  settings (`USEGAMEMODE`, `USEMANGOHUD`, ...) as dropped default-off
  environment values.
- A failing `gsettings` call is reported when the GNOME night light is
  disabled, instead of silently leaving it on.
- Game state and cache paths (winetricks state, artwork, ProtonDB and
  release-date caches) sanitize the game ID like the config paths do.
- Clear Prefix and the leftover cleanup refuse a directory that does not
  hold a `drive_c` (a local WINEPREFIX, or the `pfx` inside a Steam
  container): a wrong prefix path can no longer wipe an unrelated
  folder. A shared custom prefix is refused for Steam games too.
- Writing a Proton compat tool to Steam's `config.vdf` is atomic now: a
  failed dump no longer truncates the file, and the backup stays as the
  last resort.
- `fresh_prefix` clears the recorded winetricks verbs after wiping the
  prefix, so the verbs are reinstalled on that same launch instead of
  being skipped by the stale state file.
- The Configure Columns list follows the table order now: moving a
  column up or down there no longer leaves the dialog out of sync.
- A session that finishes while the Session History window is open shows
  up immediately, and a background refresh no longer selects the first
  game after the selection was cleared on purpose.
- Playtime and the "Played" notification stop at game exit, before the
  post-exit hook. A game killed by signal N reports 128+N (e.g. 143 for
  SIGTERM) with or without Ludusavi's wrap, matching the exit-code
  contract.
- A running record that cannot be written no longer aborts the launch
  (the GUI just shows no running marker); concurrent launches also stop
  sharing one temp file.
- Reload drops the cached Steam game list now, so games installed since
  the last scan appear without restarting TKArcade. A Steam game's
  `custom_executable` override replaces the game after Steam's
  `waitforexitandrun` verb, and a `~` in a `[runtime] prefix` is
  expanded before being exported as `STEAM_COMPAT_DATA_PATH`.
- The game settings' prefix Open button resolves a Steam custom prefix
  with `~` like the rest of the app, instead of handing the literal
  home-relative path to the desktop opener.
- Migrated profile snapshots are rewritten with the new game ID. The
  runtime healed it on load, but the file kept pointing at the old ID.
- Terminate no longer SIGKILLs the launcher during its post-hook: the
  10 s escalation stops, and revalidates the launcher, once the game's
  record is gone or replaced. The Table view's running marker and the
  `runningIds` bindings also update as soon as a session starts or ends;
  before, only the first column was repainted.
- `--dry-run` no longer changes anything before printing the command: it
  skips the fresh-prefix wipe, the pending winetricks run, the legacy
  prefix move (still validated) and the pre-launch menu, and leaves the
  one-shot menu skip and fresh-prefix toggle armed for the real launch.
- The Add Game dialog no longer squeezes the Steam game list: the games
  are radio rows in a list that scrolls past 20 gridUnits, the window
  hugs its content (the old body was 8px short of its margins) and the
  width follows the longest `name [appid]`, capped at 90% of the
  screen. Local keeps the old dialog size.
- The Global Defaults template reaches new Local games now: Add Game opens
  Settings seeded from it instead of blank settings. Resetting a local
  game also keeps its executable and runtime type/tool/prefix, so a
  configured game stays launchable while every other field comes back
  from the template.
- The library's Played and Last Played columns and the session tooltip
  refresh once a finished session reaches the launcher log, instead of
  staying stale until the next full refresh or a restart.
- The pre-launch menu names the runtime the launch will actually use —
  the Proton tool, the UMU Proton, the Wine binary, the Steam Runtime
  or `Native` — instead of always claiming Proton. A Steam game's
  custom prefix resolves as the compatdata directory itself (its
  sharing is reported in the settings hint), a local prefix living
  under a `compatdata` folder is no longer treated as Steam-owned, and
  the game list no longer reads ProtonDB data for local games.
- A Steam game with a custom `[runtime] prefix` no longer runs its
  pending winetricks verbs against Steam's default compatdata directory:
  the launch logs a skip and points at Winetricks in the game settings,
  which targets the configured prefix. The default Steam prefix keeps
  running the verbs through protontricks.
- Launcher state paths sanitize the game ID now: an odd `--game-id` can
  no longer place the per-game log or the wrap sentinel outside the
  state directory, and the global log writes the same sanitized token
  the history parser expects. A running-game record without a usable
  process start time counts as dead instead of matching an unreadable
  process.
- Resetting a local game to the Global Defaults template keeps its name
  and prefix folder name now — both are identity, and the prefix path
  stems from them — while a Steam game still resets fully. Cloning a
  game to the other origin warns that the runtime must be reviewed for
  the new origin, and saving a config with no game ID is refused
  instead of writing `games/unknown.toml`.
- The issues-only filter, Validate Game and `--validate` report a Steam
  game no longer installed in Steam (appmanifest or install folder
  missing) instead of treating the stale config as healthy.
- Switching a local game from UMU to Wine no longer copies the umu
  Proton path into the Wine binary field and saves it as `[runtime] tool`;
  the read-only Detected Runtime row is hidden for Wine, since the Wine
  field already names the binary.
- The local UMU Proton picker lists only directories holding the
  `proton` launcher now, so `Proton EasyAntiCheat Runtime` and
  `Proton BattlEye Runtime` are gone from the `PROTONPATH` choices.
- Steam context-menu items work again with origin-prefixed IDs: the
  digit-only test left in `MainPage.qml` hid Copy Launch Options and
  Open ProtonDB, and wrongly showed Copy Launch Command.
- The fresh-prefix toggle (`[runtime] fresh_prefix`) only wipes this
  game's own `compatdata/<appid>` prefix now: it uses the configured
  `[runtime] prefix` when set, else `STEAM_COMPAT_DATA_PATH`, and
  refuses a target whose folder is not this AppID or that is a symlink.
  It is Proton-only (other runtimes keep the flag and log a warning),
  and disarming it after a successful wipe no longer saves the effective
  profile snapshot over the live config when a profile is active.
- A Steam game with no configured runtime (including STL imports) no
  longer dies with exit 18 when launched through `tkarcade %command%`:
  the launcher offers to configure it. Configure opens the settings on
  the Runtime tab with the inferred `proton` or `native` preselected,
  and the game starts after Save. Not now (or closing the prompt or the
  settings) launches with the inferred runtime and saves nothing, so
  the prompt returns on the next launch. If the editor cannot start,
  the inferred runtime is used silently. A local game still needs an
  explicit runtime.
- Launching a Steam game with `tkarcade %command%` no longer loses the
  game to a dead pre-launch menu: Steam injects `gameoverlayrenderer.so`
  through `LD_PRELOAD`, which broke Qt Quick's OpenGL context and
  aborted the editor child. The child environment now drops Steam
  library and overlay entries, a crash is distinguished from Cancel,
  and the config-triggered menu falls back to a direct launch. `--edit`
  reports a crashed editor with exit 15; `--menu` launches directly,
  like the no-PySide6/no-display case.
- The Profile selector shows the profile names again: its combo asked
  for a `display` text role that the plain name list does not have, so
  the field and the dropdown came up blank. Every other tooltip in the
  shell was checked; they already hide when their text would be empty.
- Resizing a dialog now hands the extra height to its capped list or
  text area instead of leaving it empty above the buttons: the Edit
  Categories manager, the category editor and picker, the prefixes and
  winetricks verb pickers, the bulk environment editor and the
  differences report all grow with the window.
- Hovering a title action button while its label is visible no longer
  pops an empty tooltip; a Played cell without sessions no longer shows
  one either.
- Clicking a row in the list no longer recenters it: every click (plain,
  Ctrl, Shift) used to scroll the row to the middle of the viewport, so it
  moved out from under the cursor and a double-click's second click landed
  on another game. The mouse now never scrolls; the keyboard still brings
  the current row into view, by the least amount (QTableView parity).
- Play on a local game no longer launches whatever `tkarcade` sits on
  `PATH`: the child runs the interpreter that owns the GUI, so a branch
  opened from the venv plays the branch. Before, a system package built
  from another branch ran instead and could refuse the launch (exit 18,
  "game type not set") while the GUI in front was new. The Steam
  launch-options row now names the `tkarcade` Steam resolves (with its
  version) and warns when it is another build or missing from `PATH`.
- The Runtime tab shows a local game's prefix as the `<base>/<folder>`
  path the launch uses: the base and the folder name sit on one row with
  `(Base)`/`(Folder)` suffixes, and each field carries its picker inline
  (`Choose the Prefix Base…`, `Choose an Existing Prefix…`), which leaves
  room for `Clear…`/`Open` at the minimum window width. A Steam game keeps
  the single `Custom Prefix Dir:` field with its `Browse…`/`Create`
  buttons. The existing-prefix list now covers the base the game itself
  uses, not only the Preferences one. `Clear…`/`Open` follow the prefix
  **on disk**, not the field text, so a local game under the default base
  can reach its prefix at last (and a base whose folder is created at
  launch shows neither, instead of failing to open); long values, which
  the field scrolls without an ellipsis, are also in its tooltip.
- The Runtime tab's actions share one width now (`runtimeButtonWidth`, 108
  px; the Artwork tab already did this with `artButtonWidth`), so they
  stack in a column: every button sat on the style's 80 px floor except
  `Winetricks…`/`Protontricks…`, which took its label width (86) and
  looked bigger than its neighbours. The Debug `Open` joins the column;
  `Remove from Prefix` (Graphics) keeps its own size because its label
  needs 121 px and would elide at 108.
- A Steam game's prefix `Clear…`/`Open` end where the other actions do:
  its hint is empty, and the row's label used to leave the layout, which
  let the pair pack left under the field.
- The interactive winetricks/protontricks window keeps its output in
  `$XDG_STATE_HOME/tkarcade/games/<appid>-winetricks.log` and a non-zero
  exit is reported in the dialog with that path; protontricks also
  refuses earlier when the game has no compatdata prefix (it needs the
  game installed and launched once, which used to fail silently).
- Unchecking a category in the Set Categories or GameSettings picker now
  removes it from the game: the checkbox rows are copies, so the toggle
  never reached the dialog's list and Accept rewrote the old set. The
  delegate writes through its row index, and the QML test clicks the
  checkbox instead of setting `checked`.

- Header sorting now repaints the table on the first click. The proxy
  order was correct, but QtQuick's TableView did not re-request its rows
  after `QSortFilterProxyModel.sort()`, so the view stayed one order
  behind (the arrow moved, the rows did not).
- The library columns (Last Played, Platform, Runner, Wine, Install Dir,
  Category) render their values. The table delegate only had cells for
  App ID and Source, so enabled columns stayed blank; the double-click
  autofit only looked inert because those columns were already fitted.
  Install Dir and Category show the full value in a tooltip when elided.
- The Steam scan window sizes itself from the longest `name [appid]`
  instead of a fixed 40 grid units, and its list can scroll horizontally
  when the screen cap is reached; long names were clipped before.
- Preferences opens wide enough for the form (30 grid units minimum,
  34 by default); at the old 23 the placeholders and translated labels
  were cut.
- Session History has a real table header: button-set background, bold
  centred titles, vertical rules between the columns and the closing
  hairline, matching the games table. The action column is labelled
  Actions and its per-row Clear buttons show a button frame.
- Validate Game names the game in the title and drops the repeated
  AppID prefix from each issue; the CLI report is unchanged.
- The header actions (view, Columns, hamburger/Preferences) no longer
  disappear in pt_BR: once the window is wide enough to show the four
  title buttons with text, the search filter's width came from a fixed
  380px guess for them. Wider translated labels made the title row
  overrun the space Kirigami reserves, and the whole actions row went to
  the overflow menu. The cap now follows the real button widths,
  measured inside the title component; English never hit it.
- The Kirigami shell follows `preferences.language`: only the
  standalone editor installed the bundled catalog, and the shell built
  its window untranslated, so the language picker (or a seeded
  `pt_BR`) left the whole interface in English. `main()` installs the
  catalog before the engine loads, which covers the QML strings and the
  Python-side tray menu alike.
- Settings never stacks a label above its field: Kirigami's `FormLayout`
  drops to a one-column form whenever the dialog is narrower than the
  form's *natural* width, and the Launch tab's hidden `.exe` hint row
  (a wrapped sentence at its full line width) inflated that width on a
  real display, so only that tab showed labels above the fields.
  `WidgetsFormLayout` pins `wideMode`, the hint label no longer reports
  its unwrapped line as width, and a QML case checks every tab at the
  default and at the minimum width.
- View switching keeps the selected game (list → icons → cards): the
  hidden `TableView` drops its selection model's selection and clears it
  again when it comes back, and the reverse sync mirrored that empty
  selection back into the page's `selectedIds`, which the grids and the
  row highlight read. The page now owns the selection (every keyboard
  and click path writes it) and the table is a one-way mirror.
- Audio output sink picker lists the `pactl` Description instead of the
  raw node name (`alsa_output.pci-…analog-stereo`): `list_sinks` parsed
  only `pactl list short sinks` and returned `(name, name)`, so the
  promised description was a dead end — `audioSinks` re-duplicated it and
  the combo read the first column. The long form is parsed now (a sink
  without a Description falls back to its name) and the config keeps
  storing the node name the launcher needs.
- Settings tabs scroll again: `ScrollView` takes its scrollable size
  from the content's implicit size, so the tab wrappers (an explicit
  `height:` only) left `contentHeight` at -1 and everything below the
  fold was unreachable in short windows — Display, General and the
  other tabs now show a scroll bar and reach their last fields. Same
  fix in the Preferences form and the import dialog's STL list.
- Middle-click on a game opens its settings in all three views (table
  rows, icons grid, cards), matching the widgets event filter; the QML
  gesture layer only accepted the left and right buttons.
- Preferences (widgets parity): the SteamGridDB key row sits inside the
  form card, indented like the delegates and ordered before the Language
  picker, and the window opens at a height that fits the form instead of
  leaving an empty third.
- Empty library state (widgets parity): the middle button is `Import...`
  (the Steam scan stays in the menu, like the widgets Tools entry), the
  hint walks the three setup steps, and no table header floats over the
  placeholder.
- Settings footer and wrapper summary (widgets parity finish):
  `Reset to Global Defaults` moves from the profile row to the footer,
  and the wrapper summary reads "Will launch with: …" and sits above the
  buttons instead of below them. The summary no longer advertises a
  wrapper the command builder skips: the preview ran before the
  missing-binary pass unchecked the toggle, so a stored `gamemoderun`
  could appear in the "will launch with" line while the preview warned it
  was skipped.
- `--edit` and `--menu` opened nothing and hung until Ctrl+C: the editor
  child (`gui/edit.py`) set up `Editor.qml` and jumped straight into
  `app.exec()` without calling the host's `start()`, which is what creates
  the settings/picker/pre-launch window. The offscreen QML harness called
  `start()` itself, so the suite stayed green while the real CLI flows
  froze.
- The tray icon's right-click menu never opened: on Plasma the SNI host
  only shows a context menu the app exports through `setContextMenu()`
  and never delivers `activated(Context)` without one, so the QML menu
  could not be reached from the tray. The menu is now a native `QMenu`
  built in `gui/tray.py` (same entries, recents and Global Defaults
  rebuilt on every open).
- The tray menu labels are translated again: the retired QML menu used
  `qsTr()`, so the native `QMenu` left the pt_BR menu English-only with
  five orphaned `main` entries in the catalog. They now go through a
  `TrayMenu` Python context, covered by `tests/test_i18n.py`.
- Steam library scan reads the legacy `libraryfolders.vdf` layout too
  (capitalized root key, bare `"1" "/path"` strings): secondary
  libraries no longer vanish on old Steam installs, with or without
  the `vdf` package.
- Removed dead imports: `logging` in the Kirigami tray controller,
  `urllib.error` in the artwork and ProtonDB helpers.
- Config: cloning a game rewrites the destination snapshot with the
  destination AppID (live config and profiles); prefs cleaners drop
  non-decimal "digits" instead of crashing `int()`; pre/post hook
  timeout clamps to 1–3600s on load (same as the save path).
- Library model: the "Steam detected" count no longer includes local
  games, cached validation issues are dropped on every refresh, and
  saving Preferences propagates the tray state (close/minimize-to-tray
  take effect without a restart).
- Launcher launch path: the game config is parsed once (the refresh
  re-parse only runs after `--edit`/`--menu` may have saved), repeat
  `setup_logging()` calls no longer stack a second file handler on the
  same `<appid>.log`, and a non-executable game binary returns the
  contract exit 13 (log + notification) instead of a traceback.
- Library: resized column widths persist for every column. The prefs
  cleaner only accepted logical columns 0–5, so widths set on Last
  Played, Platform, Runner, Wine, Install Dir and Category were written
  and then silently dropped on the next load.
- Library header: the table header used its own static defaults (90px
  for the Last Played/Platform/Runner/Wine/Install Dir/Category
  columns) while the table rendered 80px, so every unfitted one of
  those columns shifted its title and divider 10px off. Header,
  delegate and `columnWidthProvider` now read a single
  `defaultColumnWidth` helper.
- Library footer: the shown count also appears while the drawer's
  Category filter is active (it already did for search, issues-only
  and source, so the list looked unfiltered).
- Cards view: the right-click game menu and click-to-select never
  worked. `Kirigami.Card.clicked()` carries no mouse event, so the
  right-click branch was dead and the left-click branch threw
  (`mouse` undefined); the menu now runs through a `MouseArea` that
  claims only right-clicks and Ctrl/Shift clicks, so plain presses
  still reach the card and the Play action. Ctrl/Shift multi-select
  now works in the cards view like in the list and icons views.
- Removed residual dead code and stale notes: duplicated portal debug
  line, unreachable `launch_args` exception handler (`split_args` never
  raises), redundant artwork cleanup loop, and the nightlight holder /
  STL importer comments that no longer matched the code.
- Preferences dialog uses FormCard delegates (native settings look);
  the API key row stays plain (FormTextFieldDelegate needs a
  KLocalizedContext the engine does not install).
- Header toolbar split in three zones: buttons + centered filter live
  in the title row (plain RowLayout honors fill), view icons stay in
  the actions row pinned right at any window width. Narrow windows
  show icon-only buttons; the filter clamps to 600–1200px and the
  icons never hide or overflow into a menu.
- Narrow toolbar fits without hiding the icon row (honest minimum
  width, slimmer filter fraction); the toolbar test now asserts the
  right-aligned order instead of the retired centering. The geometry
  dump still identifies each row item by class, and the icon dump
  reports rendered sizes plus null pixmaps.
- Geometry dump also logs the toolbar row (bar widths, visible
  delegates, hidden count) and the icon theme lookup, for real-display
  diagnosis in one run.
- Columns button back to `view-column`: the supra-theme audit proved
  wrong (the chain here ships it, not `table`); toolbar icon names are
  theme-relative, so no local audit test.
- Toolbar popups open deferred past the release click, which dismissed
  them instantly on a real display.
- Columns button uses the `table` icon: `view-column` ships in no icon
  theme and rendered an empty button; a test audits every toolbar icon
  against the Breeze actions set.
- Window minimum forced to 1280x720 so the toolbar never crowds into
  the overflow chaos on small windows.
- Header grid line starts past the gutter and stops at the vertical
  encounter (that segment does not exist in TKS); footer line kept.
- Header toolbar: action row right-pins the corner icons; the filter
  fills buttons-to-icons and grows proportionally; no header title and
  no balancing dead weight, so no blank corner anywhere.
- Gutter back strip runs the full table height behind rows and empty
  area, so the framed number column stays complete with zero games.
- Gutter header has no "#" title and no divider stub into the game
  column (TKS has no gutter column); the divider is a sibling overlay
  above delegates and highlight, spanning rows and empty area.
- Grid lines in the original divider style: full-width line under the
  header row plus the gutter divider running the whole table height
  (rows and empty area, never scrolls).
- Drawer header is a plain Item so the drawer-edge separator runs full
  height and meets the header lines (a ToolBar header makes Kirigami
  inset it around the header zone); status text steps right off the
  divider tip.
- Table frame hugs the list flush with rounded corners (TKS look); no
  margins, so its top edge never reads as a second header separator.
- Drawer Library bar shares the Kirigami global toolbar height, so its
  separator meets the Games header line; header heights locked by test.
- Header titles are centered TKS-style with a small ▲/▼ mark overlaid
  at the right edge, vertically centered.
- View button is icon-only like Dolphin (icons per mode plus
  Ctrl+1/2/3); menu button uses the existing overflow-menu icon;
  geometry dump behind TKARCADE_DEBUG_GEOMETRY=1.
- Header strip shares the body x origin (stray outer margins had
  shifted every title and divider away from its column); header
  geometry locked by test.
- Number gutter frames rows like the widgets vertical header
  (Button set, follows selection highlight).
- Selected rows paint highlightColor behind highlightedTextColor
  text (tier badge joins the highlight); selection state lives on
  the delegate via selectedIds, no row index involved.
- Row clicks pass the page explicitly (QML ids are file-scoped, so
  the bare `gamesPage` reference inside RowClickHandler.qml resolved
  to nothing and every click died silent: no selection, no
  highlight, no multi-select).
- List view migrated from Addons ListTableView to plain QtQuick
  TableView with a custom Button-set header bar (full-bleed
  background, centered bold titles, sort indicators, tap-to-sort
  and right-click column menu). The proxy is now a real 6-column
  table model with order/visibility mapping, so icons and cells
  always track their rows through sorts.
- Header actions (Play/Add/Edit/Remove, search, views, columns,
  hamburger) live in the window header like plasma-systemmonitor,
  buttons centered with symmetric spacers.
- Header bar borrows the toolbar background (full-bleed Button
  set, bold titles) and the table sits flush under the window
  toolbar, like plasma-systemmonitor. The delegate carries its
  own implicit size (zero-size collapse hid text and background).
- Hamburger menu no longer overlaps (popup at cursor); header
  titles use the toolbar Button set, semibold off; selected rows
  use highlighted text; icons and tooltips track rows through sorts.
- Invented row dividers removed again; alternating tint stays off.
- Kirigami count properties live on the QMetaObject (drawer and
  status counts rendered `undefined` before); Steam play validates
  the AppID and drops the menu skip when the handoff fails.
- Reset to Global Defaults applies the user's `defaults.toml` template
  again (the built-in factory values had silently replaced it, ignoring
  a customised template); the defaults editor gains the widgets "Reset
  to Factory Defaults", in memory only so Cancel still discards it.
- Save and Reset over a config written by a newer TKArcade ask first
  and then really overwrite the file (the save path used to reject the
  newer-version file outright, so the accepted downgrade failed).
- Switching profiles with unsaved edits offers Save again (widgets
  Save/Discard/Cancel); the old Discard/Cancel pair could only drop the
  edits.
- Global Defaults is reachable from the hamburger menu (it was
  tray-only, so a shell without a tray could not open the editor).
- The defaults editor no longer offers Diff vs Defaults (widgets had
  that action for a game only; the editor edits the template itself).
- Escape cancels the separate dialog windows (widgets parity): a QML
  `Window` has no `QDialog` reject(), so Escape did nothing in About,
  Preferences, Scan, Import, the game settings, Add, the editor picker,
  Session History and the pre-launch menu. Each dialog now installs the
  window-scoped filter that turns Escape into the same close its Cancel
  button does (settings, picker and pre-launch keep reporting their
  cancel outcome from `onClosing`), and an open popup — a confirmation
  dialog or a combo menu — is dismissed first, in the widgets order,
  instead of the window closing behind it.
- Enter activates a dialog's default button (widgets parity): the QML
  `Window`s ignored Return, so About, Preferences, Scan, Import, Add,
  the game settings, the picker, Session History and the pre-launch
  menu could only be confirmed with the mouse. Every dialog body now
  takes the key and fires the button the widgets made default (Save,
  Save & Launch in the editor's launch mode, the current import page's
  own Import, Launch while it can launch); an open popup's accept goes
  first, and an editable TextArea keeps Return for its own newline.
- Keyboard navigation in the game list (widgets parity): the views
  never took focus, so the table's Up/Down — and the icons grid's
  arrows — were dead code, and the table had no Home/End/Page keys at
  all. The visible view now holds the focus like the widgets view did,
  the TableView's own navigation is off (it moved the current index
  behind the page's selection bookkeeping), and Home/End/PageUp/
  PageDown move the selection through the same path as a click.
- The settings dialog keeps its Launch Command Preview and Dependency
  Status live: the widgets wired every field to a rebuild, the QML
  dialog only refreshed on load, the runtime combo and its own button,
  so the box could describe a command the fields no longer built. The
  dialog now watches its own draft (the same snapshot the dirty check
  uses) and rebuilds when it moved.
- Every launch path reports itself (widgets parity): the model emitted
  nothing, so a failed Steam handoff, a launcher that could not spawn
  and a play request from the tray recents were all silent, and the
  status line never carried the widgets' "Launched X." — the model now
  emits `launchReported` and the shell shows the sticky status line or a
  transient warning. The two "Open ... folder" menu entries and the
  Dependency Status links no longer discard their `openPath` failures.
- Two widgets menu entries are back where they belong: Validate Game
  leads the Tools entries in the hamburger (it only existed in the game
  context menu, and it validates the current selection, asking for one
  like the widgets did) and the table header's right-click menu closes
  with Reset Columns, as the widgets header context menu did — only the
  columns dialog offered it before.
- The settings dialog re-reads its profile list whenever the window is
  focused again (widgets `focusInEvent`): a profile written from outside
  — the CLI, a second editor — shows up without reopening the dialog,
  and an active profile that vanished on disk is cleared.

- Diff vs Defaults ignores identity fields (appid, name) and the
  profile selection memory.

### Removed

- Scan Steam Library… (the batch add of unconfigured Steam games) and
  its dialog: Add Game already lists the same games and opens the full
  settings dialog for the one picked. A per-source batch import returns
  with the Epic/GOG sources (`TODO.md`).
- The parked QtWidgets implementation (`src/tkarcade/widgets/` and its
  test module): the Kirigami QML shell replaced it, the launcher already
  opened the QML app, and the tray menu was the last piece to move.
  `--edit`/`--menu` are wired to the QML windows through
  `gui/edit.py` (the same subprocess protocol the widgets child used).
- The pt_BR catalog dropped the widget strings with their sources; the
  refresh script is one `lupdate6` pass (QML plus the tray menu) and
  `lrelease6`, and `-no-obsolete` prunes dead entries instead of letting
  them pile up.

## [1.1.1] - 2026-10-05

### Fixed
- Profile Delete asks first and Save/Clone ask before overwriting an
  existing profile.
- Save and Reset over a newer-version config need an explicit Ok, so a
  loud fallback can no longer be silently downgraded.
- Steam quick-launch rejects non-numeric App IDs, and a failed Steam
  handoff no longer plants a menu skip that would eat the next menu.
- Game add/clone pickers reject non-numeric App IDs instead of writing
  garbage configs.
- Mode list no longer queries on dialog open (Refresh/provider/output
  only) and rapid Refresh never stacks workers.
- `summarize().last` is the newest stamp, not file order.
- Launch-without-save now persists just the profile selection, so the
  launcher resolves the profile shown in the dialog (never overwriting
  an unreadable live file on this path).
- Unreadable (not just invalid) config files fall back to defaults
  everywhere instead of crashing dialogs.
- Display mode no longer gets stuck on the dip mode when the target
  apply fails or the launch is interrupted: the original mode is
  recorded after the first apply and restored best-effort.
- xrandr mode lines keep every refresh rate (e.g. `164.96*+ 60.00`),
  so same-resolution dips avoid a resolution flicker.
- Shipped Qt translations actually load from installed packages: the
  catalog dir is a real package with an explicit wheel rule (previously
  English-only outside a source checkout), and repeat installs on one
  process no longer skip a second app.

## [1.1.0] - 2026-10-05

### Added
- Play button (Games row) and Play in the context menu for launching
  through the client; Play uses the real selection. Launching from
  the program (button, tray, menu) skips the pre-launch menu once
  via a fresh sentinel, even with show-menu enabled.
- Backup now includes preferences.toml; context menu order mirrors
  the button rows, with Copy Launch Options leading the copies group.
- In-app language option (Preferences): system default, English, or
  shipped locales — restart to apply, games unaffected (no LC_ALL leak).
- Display dip delay slider (3-15 s, per game, default 8 s) for the
  same-mode VRAM clock workaround; slider and note show only for
  the current mode.
- Display same-mode workaround for the AMD VRAM clock bug: requesting
  the current mode dips one mode down and back before the game starts
  (same resolution, closest lower refresh; logged, never aborts).
- Mode picker shows backend numbers and the current mode, keeps manual
  entry valid, and warns that same-mode requests dip first.
- Export/import now carries profiles (whitelist extended, traversal
  still rejected), and games clone live config plus profiles to
  another AppID ("Clone Settings To...", picking from the Steam
  game list, with overwrite confirm).
- Display mode picker lists detected modes (manual entry kept) with
  a Refresh button; apply/restore log values and failures loudly.
- Per-game history clearing: exact token match, atomic rewrite, in
  the History dialog (Clear Selected) and the game context menu.
- System tab grouped (Notifications / Idle Suspend / Night Light)
  with the night-light toggle named; PT-BR strings included.

### Fixed
- Pre-launch menu shows the active profile's wrappers (it rendered
  the live file while launching the profile).
- Display mode goes through kscreen numeric mode IDs (the WxH@rate
  string form is silently ignored) and the picker lists offered
  modes sorted by resolution then rate, descending.
- Mode list fills in a worker thread (a wedged kscreen-doctor once
  hung dialog construction); dialog open performs zero backend
  queries, and worker threads stop cleanly on accept/reject.
- Crafted AppIDs can no longer escape the log/proton-log dirs
  (`safe_stem` centralized in xdg, applied to every AppID path).
- Validate and the pre-launch countdown check the effective
  (profile-resolved) config, not just live.
- Clone replaces (not merges) destination profiles; export skips
  hand-placed nested profile junk the importer would refuse.

## [1.0.0] - 2026-10-04

### Added
- GUI translations via Qt Linguist, starting with PT-BR (351 strings;
  CLI stays English). New UI strings require `tr()` (enforced by test).

### Added
- Display dip delay slider (3-15 s, per game) for the same-mode
  VRAM clock workaround.
- Display same-mode workaround for the AMD VRAM clock bug: requesting
  the current mode dips one mode down and back before the game starts
  (same resolution, closest lower refresh; logged, never aborts).
- Mode picker shows backend numbers and the current mode, keeps manual
  entry valid, and warns that same-mode requests dip first.
- Mode picker shows backend numbers and the current mode, keeps manual
  entry valid, and warns that same-mode requests dip first.
- Export/import now carries profiles (whitelist extended, traversal
  still rejected), and games clone live config plus profiles to
  another AppID ("Clone Settings To...", picking from the Steam
  game list, with overwrite confirm).
- Display mode picker lists detected modes (manual entry kept) with
  a Refresh button; apply/restore log values and failures loudly.
- Per-game history clearing: exact token match, atomic rewrite, in
  the History dialog (Clear Selected) and the game context menu.

### Fixed
- Pre-launch menu shows the active profile's wrappers (it rendered
  the live file while launching the profile).
- Display mode goes through kscreen numeric mode IDs (the WxH@rate
  string form is silently ignored) and the picker lists offered
  modes sorted by resolution then rate, descending.
- Dip slider (default 8 s) and note show only for the current mode;
  worker threads stop on dialog close (close() bypasses reject,
  which once aborted suite teardown).
- Mode list fills in a worker thread (a wedged kscreen-doctor once
  hung dialog construction); dialog open performs zero backend
  queries, and worker threads stop cleanly on accept/reject.
- Crafted AppIDs can no longer escape the log/proton-log dirs
  (`safe_stem` centralized in xdg, applied to every AppID path).
- Validate and the pre-launch countdown check the effective
  (profile-resolved) config, not just live.
- Clone replaces (not merges) destination profiles; export skips
  hand-placed nested profile junk the importer would refuse.

## [0.9.0] - 2026-10-04

### Added
- Single binary: bare `tksteamlaunch` (or `--gui`) opens the settings
  GUI, `--cli` guarantees launcher mode; the `tksteamlaunch-gui` and
  `tksteamlaunch-appimage` entry points are gone (BREAKING for direct
  callers; the desktop file and AppImage use `tksteamlaunch` now).
- Gear-and-play app icon (font-free paths, gray gear + orange play),
  also wired as the AppImage icon.
- Scan Library batch-add for Steam games without a config, and
  per-game Clear Shader Cache (with size) in the context menu.
- User-focused README (uv tool/pipx/local package installs) with dev
  docs split into docs/DEVELOPMENT.md; new man page installed by both
  Arch packages; single-entry AppImage recipe in packaging/appimage/.
- FPS Limit (DXVK) now uses `DXVK_CONFIG="dxgi.maxFrameRate = 60;
  d3d9.maxFrameRate = 60"`: the `DXVK_FRAME_RATE` env var was removed
  upstream (doitsujin/dxvk#5331); DX9/10/11 only.
- Tray quick-launch: recent games section (steam:// URLs, 1-10
  configurable) with Preferences toggle and count.

### Changed
- Config files carry a `config_version` stamp (current: 1). Files from
  the future fail loudly (dialog warning, launcher fallback with an
  error, validate issue) instead of silently resetting; pre-stamp
  files load as before.

## [0.8.1] - 2026-10-04

### Added
- Movable game-list columns (drag the header) with a header context
  menu to show/hide columns (Game always on) and reset to the
  Game | App ID | Played | ProtonDB default; layout persists.

## [0.8.0] - 2026-10-04

### Changed
- **BREAKING**: selecting a profile now affects the launch: the
  launcher runs the active profile's content, falling back to the
  live config (with a warning) when the selection is missing or
  unreadable. Saving with a profile active writes the profile file
  and keeps only the selection in the live file, so Game Defaults
  stays pristine; `--validate` reports dangling selections.
- Reset to Global Defaults persists immediately (with confirmation):
  no more staged reset silently discarded by Cancel. Profiles are
  never touched by Reset.
- Fixed populate clobbering: live preview collects no longer overwrite
  the config mid-populate, which left late fields (Ludusavi, Wine /
  Proton, notes) stale on Reset and profile switches — looking like
  "nothing changed".

### Added
- Per-game display mode (phase 1: Plasma via kscreen-doctor, X11 via
  xrandr): optional output + WIDTHxHEIGHT[@RATE], applied on launch
  and restored on exit, failures warn without aborting. Empty mode
  disables it; GNOME/wlroots detect but warn as phase 2.
- Main window Played column (total time, sorts by seconds) fed by the
  session log; History dialog gained Clear History with confirmation.
- FPS Limit (DXVK) env preset (`DXVK_FRAME_RATE=60`, DX9/10/11 only).
- Proton Wayland env preset (`PROTON_ENABLE_WAYLAND=1` for GE,
  CachyOS and DW builds); No Esync and Disable D3D9 presets note
  where the toggle is a known no-op.
- Right-click context menu on the game list: Edit, Copy App ID /
  Game Name / Launch Options, Open Install Folder / Proton Prefix /
  ProtonDB Page, Validate, Remove (entries disable when N/A).
- Multi-select (Ctrl/Shift+click) for Remove and Reset to Global
  Defaults, with one confirmation listing the games; removing offers
  to clean up leftover profiles via a checkbox table.
- Context menu shows only multi-game actions on multiple selection;
  Tools row has Clean Profiles for orphaned profiles anytime, Games
  row has Reset, and empty Remove/Reset hint at selecting first.

### Added
- Opening the game dialog on a config file that cannot be parsed warns
  that defaults are shown (and will be written on save) instead of
  silently switching to them. The same warning fires when switching to
  an unreadable profile or back to an unreadable live file, and
  unreadable (not just invalid) files no longer crash the dialog open.

### Fixed
- Config writer escapes control characters (CR, ESC, NUL, …) and quotes
  exotic keys: a pasted line break can no longer produce an unreadable
  TOML file that resets the game to defaults on the next load.
- Config saves (games, profiles, defaults, preferences) are atomic
  (temp file + rename): a crash mid-write no longer truncates the file.
- Atomic saves sweep stale temp files left by a previous crash.
- Saving with a profile active writes the profile file and keeps
  only the selection in the live file (see Changed above); edits no
  longer revert on reopen and Game Defaults stays pristine.
- Game list App ID column sorts numerically (9, 80, 1044620) instead
  of lexicographically.

## [0.7.0] - 2026-09-30

### Added
- Guided empty state on the main window (Add / Import / Copy Launch
  Options) when no games are configured.
- Game list filter by name or App ID plus "With issues only" (same
  checks as `--validate`), with a "N shown" status suffix.
- Live "Will launch with: ..." wrappers summary in the game dialog
  footer, updated on every field change.
- Advanced tabs (Environment, Pre/Post Commands, Wine / Proton) hidden
  behind an "Advanced" footer toggle; auto-expanded when the game
  already uses them.
- Broken custom-executable/hook paths surface as live Dependency
  Status warnings with an "Open folder" link when the parent exists.
- New presets: DXVK Sarek for pre-1.3 Vulkan GPUs, D7VK switch for
  GE-Proton.

### Fixed
- SteamTinkerLaunch importer drops default-off (`"0"`/`"none"`) flags
  via allowlist (numeric scales and unknown keys kept) and reports
  pre/post hooks or custom executables missing on disk (cross-PC paths).
- Env preset applicability audited against current Valve/CachyOS/GE
  docs and the installed Proton scripts: CachyOS-only vars no longer
  offered on Valve/GE, GE-only `PROTON_NO_NTSYNC` no longer offered
  elsewhere, DW-Proton recognized as its own flavor.

## [0.6.0] - 2026-09-30

### Added
- Profile selection persists per game; Clone confirms before copying
  live settings; profile list refreshes on dialog focus.
- Profile combo starts with `(Game Defaults)` to reload the saved game
  settings; switching (or deleting the active) profile with unsaved
  edits asks Save / Discard / Cancel.
- SteamTinkerLaunch importer: common settings land in a
  `steamtinkerlaunch` profile (live config untouched), with usage
  notice; profile Clone button.

## [0.5.0] - 2026-09-28

### Added
- Proton log capture per game (off by default, warning in notification).
- WINEDEBUG selector per game (Off/-all/+err/+warn,+err).
- VSync disable presets for Mesa and NVIDIA (verified against docs).
- Idle suspend inhibitor per game (logind idle lock only).
- Proton prefix fresh-start toggle (deletes compatdata before launch).
- Winetricks verbs per game via protontricks (unattended, skips repeats).
- Config diff viewer (game vs global defaults).
- SteamGridDB artwork fallback (API key in Preferences, own cache).
- RT upscaler support (linux-rt-upscaler wrap, XWayland enforced).
- Richer pre-launch menu: centered buttons with icons, landscape game
  art, `Name (AppID)` header, playtime and active wrappers, optional
  auto-launch countdown (`menu_timeout`).
- Compat preset catalog (FSR4, sync, D3D fallbacks, locale, HDR...) with
  GPU/Proton applicability tags and mismatch confirm.

### Changed
- Settings dialog regrouped: Environment, System and Display tabs;
  status box in two columns with blanks packed last; collapsible
  3-line command preview.
- Main window and dialogs center on the available area; game list
  sorts A-Z by default with clickable headers.

### Fixed
- SteamGridDB single-object game responses handled (artwork works).

## [0.4.0] - 2026-09-28

### Added
- Dynamic versioning from git tags (`uv-dynamic-versioning`); releases
  are cut by tagging. PKGBUILD derives `pkgver()` the same way.
- Real pre-launch menu dialog (Launch / Settings / Cancel) for `--menu`.
- Status tray icon (normal/monochrome) with menu, minimize/close to
  tray and a Preferences dialog (`preferences.toml`).
- Bundled application icons and freedesktop desktop entry.

### Changed
- **BREAKING:** `show_preview` moved from `defaults.toml [ui]` to
  `preferences.toml`; old key ignored.
- LICENSE file removed (SPDX common license covers GPL-3.0-or-later);
  nightlight-holder console script removed (use `python -m`).

### Fixed
- Minimize-to-tray deferred past the state-change event.
- Reload rescans Steam games again (per-process cache is cleared).
- GUI test suite hermetic to pytest-qt presence.

### Added
- Live launch-command preview box in dialogs (global `[ui] show_preview`
  toggle); tool toggles disable when their binaries are missing.
- Per-game config profiles (switch/save-as/delete, in-memory until Save).
- ProtonDB tier column in the main window (30-day cache, background
  refresh; double-click opens the game page).
- Session history dialog (last played, sessions, total time, failures).
- Steam launch-options verifier (dialog status + `--validate` input).
- Gamescope option presets (1080p144, 1440p165, 4K60, borderless, Deck).
- Per-game notes tab.
- Config export/import tarballs (`--export`/`--import`, GUI buttons).
- MangoHud starter templates (minimal, fps-cap, full) in New Configuration.
- Env presets (FSR, RADV shaders, SDL Wayland) via Add Preset.
- pytest suite (`tests/`, 41 tests) and ruff config in `pyproject.toml`.
- `Co-Authored-By` trailer policy + `scripts/git-hooks/commit-msg` hook.
- "Preview Command" button in the game dialog (dry-run parity).
- `tksteamlaunch --list` prints configured and detected games.
- Per-game logs rotate at 1 MiB (3 backups).
- Desktop `notify-send` alerts on hook failures and launch blockers.
- Transient game-start notification (per-game `[notifications]` toggle,
  game icon, Proton version lookup).
- Session-end notification with playtime.
- Detected Proton runtime shown read-only in the game dialog.
- Ludusavi coverage check (manifest entry + local saves via preview).
- Pre-launch menu: `--menu` flag and per-game `show_menu` setting
  (Launch / Settings / Cancel, display fallback launches directly).
- `--edit` accepts a positional AppID and shows a game picker when
  no AppID is given.

### Changed
- "Preview Command..." button removed (replaced by the live preview box);
  ludusavi shown by bare name in previews, like other wrappers.
- Build backend setuptools → hatchling; local install via
  `uv venv --system-site-packages` + `uv pip install --no-deps .`.
- `--help` documents the exit-code contract.
- **BREAKING:** `nightlight.provider = "kde"` no longer recognized
  (renamed to `"plasma"`); unknown values fall back to auto-detect.
- **BREAKING:** legacy ludusavi keys (`enable_restore`, `enable_backup`,
  `use_gui_progress`) no longer honored; affected games load with
  ludusavi off.
- **BREAKING:** no config migration machinery remains; sparse/unknown
  files load as-is with built-in defaults for missing keys.

### Fixed
- Minimize-to-tray deferred past the state-change event.
- Ctrl+Q quits the app; closing without close-to-tray drops the tray
  icon so the app really exits.
- Single GUI instance: followers raise the open window and exit.
- Status tray rebuilt safely: persistent menu reference, update in
  place instead of delete/recreate, guarded teardown.
- Steam launch-options check now parses real `localconfig.vdf` files
  (lowercase `apps` node, nested blocks); venv paths with flags match.
- Command preview uses `%command%` instead of `<game-command>`.
- Start notification folds runtime and wrappers into one line and uses
  the same Proton tool display as the game dialog (no more lone
  "Proton" when only the tool mapping exists).
- Dialog buttons ordered Launch | Save | Save & Launch with theme
  icons; "Launch" runs with the saved configuration, discarding
  unsaved edits.
- Settings dialogs opened from Steam no longer fall back to the Fusion
  style: the editor runs in a subprocess with Steam-runtime library
  paths filtered out of `LD_LIBRARY_PATH`.
- `--menu` flag no longer opens the pre-launch menu twice.
- Qt/desktop environment logged per run to diagnose GUI theming.
- NightLight holder spawned twice per launch, leaking an inhibitor;
  single spawn with idempotent start().
- Empty game command executed a bare prefix stack; now skipped with
  a log line, and "Save && Launch" hides when nothing can launch.
- Unbalanced quotes in prefix/args fields no longer crash launch,
  validation or Save (whitespace fallback).
- String booleans in TOML (`"false"`) now parse correctly.
- Ludusavi coverage tolerates non-integer `bytes` values.
- GameMode/CachyOS conflict resolved on dialog load (Feral wins).
- Add Game ignores blank names instead of writing `unknown.toml`.
- Copy Launch Options handles missing clipboard (headless).
- Command preview never kills the dialog on unexpected errors.
- Ludusavi coverage check runs off the UI thread; worker threads
  always joined (terminate fallback) before their owners close.
- "Check Coverage" button hidden in Global Defaults (per-game only).
- Pre/post hooks with `run_in_shell` now receive the game's env vars
  (previously dropped).

## [0.1.0] - 2026-09-23

First tagged baseline: launcher pipeline, PySide6 GUI, ludusavi `wrap`,
per-game snapshots, night light holder.
