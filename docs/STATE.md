# Current state

Ambient instruction: `opencode.json` lists this file, `docs/README.md`
(the document map) and `docs/GIT.md` (git rules) under `instructions`,
so every session reads them without being asked. Keep it short and
factual — history lives in `CHANGELOG.md` and git, deferred work in
`TODO.md`, document roles in `docs/README.md`. Update it in the batch
commit; run `/handoff` only when stopping mid-task.

- Branch: `main`; `v1.9.0` tagged and pushed, GitHub release public with
  the stable package and `TKArcade-1.9.0.AppImage`. Real-display pass
  remains the maintainer's step. It carries the sidebar-favorites batch
  (**Favorites (N)** clickable header between Origins and Categories with
  divider lines, hidden when empty unless filter active; custom
  GlobalDrawer topContent list preserving heading font and collapsed
  section icons), the sidebar row centering fix (zero vertical padding
  in the desktop style), install-size/settings-icons (cached Install Size
  in Execution after Working Directory, Version/folder invalidation and
  Refresh; Favorite/Hide icon buttons in the Game title with changed
  dots; info panel hide toggle, install/prefix sizes, Runtime, Last Played
  and Added; gold favorite badge), folder-scan cleanup (single
  FolderScanDialog options, In Library status, content-sized columns with
  path filling remaining width, native-preferred duplicate warning on
  unchecked Windows rows, tag picker test scroll fix) and the folder-scan
  batch (Add Game → Local Single Game/Scan Folder, Profile selector with
  provenance, Native/Windows filters, depth default 2). Before it,
  `v1.8.1` tagged and pushed, GitHub
  release public with
  the stable package and `TKArcade-1.8.1.AppImage`. Real-display pass
  remains the maintainer's step. It carries the audit-hardening,
  race-window, prune/cache/prefix guard, cache usage/budget/evicted-mark,
  startup-window log and AppImage tools batches, plus the post-tag
  build-script tool-dir fix (0f2b886). Before it, v1.8.0 was tagged
  and pushed with hidden games with the Hamburger **Hidden
  Games** modes (hide/separate/only, Show Hidden Last with full-width
  **Hidden Games (N)** band, continuous numbering, muted rows/cards and
  icon-only eye-off badge, Only Hidden empty state), right-click/Details
  toggles and the hidden flag profile/export contract landed and pushed.
  Before it, the extra-translations batch landed and pushed: Spanish
  (`es`) and German (`de`) catalogs (machine-translated with protected
  glossary/overrides), LANGUAGE_NAMES autonyms, multi-catalog refresh
  script and generalized test_i18n.
  Before it, the prefixes-view batch landed and pushed: hamburger
  **Prefixes…** lists managed Wine prefixes with sharing games, size
  (background walk) and Open Folder; missing ones marked.
  Before it, the steam-batch batch landed and pushed: hamburger
  **Add Steam Games (N)…** opens a checkbox dialog of unconfigured
  Steam games and saves the checked ones from the Global Defaults
  template in one go (`unconfiguredSteamCount`, `addSteamGames`).
  Before it, the saves-panel batch landed and pushed: Ludusavi manual
  backup/restore in Game Settings → System → Saves (status line, restore
  preview confirmation, result message; backend `backup_game`/
  `restore_preview`/`restore_game`).
  Before it, the config-history batch landed and pushed: per-game
  zstd snapshots in `$XDG_STATE_HOME/tkarcade/config-history/`
  (dedupe, keep 10, hooks before Save/Reset/Profile/Bulk/restore,
  rename follows ID, cleanup forgets) with the Version History dialog
  (diff + restore) from Details and the context menu.
  Before it, the filter-operators batch landed and pushed: quick-filter
  operators (`tag:`, `category:`, `status:`, `origin:`, `runtime:`,
  `tier:`, `favorite:`, `played:`) shared with the Ctrl+K palette, tooltip
  and GUIDE documentation.
  Before it, the CLI-control batch landed and pushed: `--play ID`,
  `--terminate [ID]` and `--status` (JSON of running games/PIDs), with
  README and man updates.
  Before it, the favorites batch landed and pushed: `[general] favorite`,
  star badges in list/cards/info panel, Details checkbox, context menu
  toggle, Favorites Only filter and saved-view criterion, and the
  local-folder-scan item recorded in TODO.
  Before it, the cache-cleanups-2 batch landed and pushed: `_store`
  uses `room_for`, `budget_bytes` is cached by preferences signature,
  and the Caches line shows manual artwork separately.
  Before it, the starting-window log fix landed and pushed: a failed
  launch's global log line ends the 60 s Play window for that game.
  Before it, the cache-evicted mark landed and pushed: budget eviction
  marks the evicted kinds in the manifest and the background fetch
  skips them until Fetch Artwork.
  Before it, the cache-manifest guard landed and pushed: budget
  eviction skips the `.json` manifests in `grids/`, so cleared marks
  and stored provider ids survive eviction.
  Before it, the cache-provider cleanups landed and pushed: the
  budget spinbox shows 0 while off, provider cache rewrites count
  only net growth against the budget, and the provider-directory
  list lives in one place.
  Before it, the cache-totals fixes landed and pushed: Preferences
  cache totals re-walk on every open instead of serving session-old
  numbers, and the budget walk/evict decision is serialized between
  parallel fetch workers.
  Before it, the cache-budget fixes landed and pushed: an opt-in
  downloadable-cache budget (0 = off, 1024 MiB when enabled) evicting
  the oldest artwork/provider groups and refusing oversized writes;
  manual artwork and the IGDB token are exempt.
  Before it, the cache-usage fixes landed and pushed: Preferences →
  Library shows artwork/provider cache sizes walked in the background,
  and Clean Up Leftovers rows show cached artwork bytes and newest
  file date.
  Before it, the AppImage tool checksum landed and pushed: the build
  script downloads the pinned appimagetool 1.9.0, verifies its SHA-256
  and serves the verified copy to pyproject-appimage over loopback.
  Before it, the prune/cache/prefix guard fixes landed and pushed: an
  empty game config no longer blocks runtime pruning, the
  launch-options cache drops old file signatures, and prefix deletion
  shares the per-game lock with trash/restore.
  Before it, the race-window fixes landed and pushed: a Play pressed
  during launcher startup counts as running until its record lands,
  and the Steam launch-options write rechecks each profile file
  immediately before writing it.
  Before it, the audit-hardening fixes landed and pushed: import
  tarball size caps and safe-stem rejection, the Steam localconfig
  prepare/write race, the runtime prune guard for unreadable configs,
  already-running Play refusal, locked game-settings save, prefix
  cleanup recheck, single-parse Steam launch-options cache, streaming
  graphics DLL compare and the dead `store_manual`/`split_args` removal.
  Before it, the validation warming timer-owner fix landed, verified
  locally and on two hosted runs.
  Before it, the alphabetical categories fix in
  the game settings field and Add Categories picker is implemented,
  verified, and awaits maintainer approval to land. Before it, the
  non-modal parallel settings windows and Ctrl+S Save shortcut are
  implemented, verified, and await maintainer approval to land. Before
  it, the Save/Discard/Cancel close prompt and `●` changed-field markers
  for game settings and Preferences are implemented, verified, and
  await maintainer approval to land. Before it, the editor footer
  minimum width fix is implemented, verified, and awaits maintainer
  approval to land. Before it, the Apply Profile footer move is
  implemented, verified, and awaits maintainer approval to land.
  Before it, the validation-warming fix is implemented,
  verified, and awaits maintainer approval to land. Before it, the
  twelve audit fixes are implemented, verified, and await maintainer
  approval to land. v1.7.0 tagged and
  pushed; the tree carries the audit-fixes diff. Landed Import
  Collections (`collections.toml` source IDs as Views filters, Steam
  `sharedconfig.vdf` and itch `butler.db` readers, sync on Views open,
  ↻ refresh and × remove per row; never categories/tags/sidebar). Before
  it, Views
  and smart views (`views.toml`, header Views popover with Recent, saved
  filters, Advanced Filters, Manage Views and Ctrl+K actions; the
  sidebar stays Origins and Categories). Before it, the Close
  to Tray When a Game Starts preference (`[ui]
  close_to_tray_on_game_start`, Preferences → Tray, hides the window
  while a tracked game runs and returns it when the game exits). Before
  it, the game model timer teardown fix: `GameListModel.__del__` stops
  `_running_timer` and `_kill_timer` before Python frees the Qt wrapper,
  avoiding the intermittent PySide6 6.12 / Python 3.12 teardown crash in
  CI. Before it,
  the `TKARCADE_OPEN` startup fix (the launch surface opens on the event
  loop after the shell maps). Before it, the Web Browser preference
  (`[ui] web_browser`, Preferences → Runtime → Web Browser, applied to
  itch.io HTML targets at Add Game and target repair). Before it, the CI
  coverage floor raise from 78 to 81 (hosted selection measured 81.72%
  locally). Before it, the v1.6.2 release
  package (stable PKGBUILD at
  1.6.2, upscaler recipe at 1.2.0.post1). Before it, the tray tooltip
  version removal:
  `TKArcade` or `TKArcade — Jogo`, same shape as the window title
  without the version. Before it, the tray icon tooltip fix with
  version and the footer tooltip removal. Before it, the status bar
  tooltip hover fix and the window title tooltip change (window title
  keeps app version plus running game names). Before it, the upscaler
  1.2.0.post1 package (stable PKGBUILD at 1.2.0.post1, -git rebuilt at
  1.2.0.post1.r0.ga4ab631f). Before it, the v1.6.1 release package
  (stable PKGBUILD at 1.6.1, upscaler recipe at 1.2.0). Before it, the
  dry-run failure reporting fix: errors print to stderr without
  a notification or global log write. Before it, the review follow-ups
  to the repository audit fixes: pre-hook cancellation stops its
  process group, failed tag/category renames keep the old store entry,
  workers
  always report export/import failures, history trims by UTF-8 bytes,
  running records lock writes/clears/reads/sweeps and read-only
  preview/dry-run leave them untouched, expired metadata previews say
  so, Steam launch-option writes prepare all profiles before touching
  any with 0600 backups, and export closes its file on chmod failure.
  Before them, the repository audit fixes: Steam launch-option
  dedupe/exact removal and backup, 0600 export/backup with API-key
  warning, read-only preview/dry-run, config store/write ordering with
  `cfgmod.update` and `.bak` for unparseable files, canonical Steam
  artwork IDs, running record PID guard, 20 MB local artwork cap,
  private atomic IGDB token, AppImage `$APPIMAGE` commands,
  locked/capped history log, cache-only batch metadata Apply,
  process-group hook timeout, worker local-art scan and export/import,
  cached refresh/ACF parses, short clipboard notice, and dead model
  delegates removed.
- Released: `v1.9.0` (2026-12-23), signed tag and public GitHub release
  with the stable package and `TKArcade-1.9.0.AppImage`.
  `v1.8.1` (2026-12-22), signed tag and public GitHub release
  with the stable package and `TKArcade-1.8.1.AppImage`.
  `v1.8.0` (2026-12-22), signed tag and public GitHub release
  with the stable package and `TKArcade-1.8.0.AppImage`.
  `v1.7.0` (2026-12-18), signed tag and public GitHub
  release with the stable package and `TKArcade-1.7.0.AppImage`.
  `v1.6.2` (2026-12-16), signed tag and public GitHub
  release with the stable package and `TKArcade-1.6.2.AppImage`.
  `v1.6.1` (2026-12-16), signed tag and public GitHub
  release with the stable package and `TKArcade-1.6.1.AppImage`.
  `v1.6.0` (2026-12-14), signed tag and public GitHub
  release with the stable package and `TKArcade-1.6.0.AppImage`.
  `v1.5.2` (2026-12-14), signed tag and public GitHub
  release with the stable package and `TKArcade-1.5.2.AppImage`.
  `v1.5.1` (2026-12-10), signed tag and public GitHub
  release with the stable package and `TKArcade-1.5.1.AppImage`.
  `v1.5.0` (2026-12-10),
  signed tag and public GitHub release with the stable package and
  `TKArcade-1.5.0.AppImage`;
  the full real-display pass ran clean on 2026-12-10 (all 11 items;
  backdrop blur verified on the installed build, memory on a copied
  47-game profile). `v1.4.0`, `v1.3.2`, `v1.3.1` and `v1.3.0` keep
  their releases.
- Landed: two hundred and fifty-nine batches. The latest: the
  sidebar-favorites batch (Favorites (N) clickable section header with
  own divider lines, hidden at 0 unless filter active, favoriteCount
  respecting hidden mode; custom sidebar row renderer inside GlobalDrawer
  topContent keeps heading/body fonts, separators and collapsed icons).
  Before it: the
  install-size/settings-icons batch (persistent per-game Install Size
  cache in Execution after Working Directory with Version/folder
  invalidation and Refresh; Favorite/Hide icon buttons in the Game title
  with changed dots; info panel hide toggle, install/prefix sizes,
  Runtime, Last Played and Added; gold favorite badge). Before it: the
  folder-scan cleanup batch (single
  FolderScanDialog options, In Library
  state, three content-sized columns with path filling remaining width,
  native-preferred duplicate warning on unchecked Windows rows, tag
  picker test scroll fix). Before it: the folder-scan batch (Add Game →
  Local Game Single Game/Scan Folder, Profile selector with provenance,
  Native/Windows (.exe) scan filters, FolderScanDialog depth default 2
  with runtime/problem rows and already-added detection, pt_BR/es/de
  strings). Before it: the extra-translations batch (Spanish and German
  catalogs, LANGUAGE_NAMES, multi-catalog refresh script, generalized
  test_i18n). Before it: the prefixes-view batch (Prefixes… dialog with managed prefixes, shared
  games, background size walk, Open Folder, Missing state). Before it:
  the steam-batch batch (Add Steam Games (N)… dialog with checkboxes,
  batch config creation from the Global Defaults template). Before it:
  the saves-panel batch (manual Ludusavi backup, restore preview+confirm+
  restore and status in Game Settings → System → Saves). Before it:
  the config-history batch (config-history `<gameid>.tar.zst` snapshots,
  dedupe/keep 10, snapshot hooks, rename move, cleanup forget, Version
  History dialog with diff/restore). Before it: the
  filter-operators batch (quick-filter `tag:`/`category:`/`status:`/
  `origin:`/`runtime:`/`tier:`/`favorite:`/`played:` operators, shared
  with the Ctrl+K palette). Before it: the CLI-control batch
  (`--play ID`, `--terminate [ID]`, `--status` JSON; README and man
  updated). Before it: the agent-skills setup batch
  (`docs/agents/` tracker, domain and triage config, `AGENTS.md` Agent
  skills block, docs map entries; GitHub triage labels created).
  Before it: the
  favorites batch (`[general] favorite`, star badges list/card/info
  panel, Details checkbox, context menu toggle, Favorites Only filter
  and saved view; local-folder-scan TODO entry). Before it: the
  cache-cleanups-2 batch (`_store` via `room_for`, cached
  `budget_bytes`, manual artwork total separate in Preferences).
  Before it: the starting-window log fix (a failed launch's global log line clears
  the Play startup window for that game). Before it: the
  cache-evicted mark (eviction records the kinds in the manifest; the
  background fetch skips them until Fetch Artwork). Before it: the
  cache-manifest guard (budget eviction skips `grids/*.json`, keeping
  cleared marks and stored provider ids). Before it: the
  cache-provider cleanups (budget spinbox reads 0 while off,
  provider rewrites count net growth only, one shared provider-dir
  list). Before it: the cache-totals fixes (cache totals re-walk on
  every Preferences open,
  budget decision serialized between fetch workers). Before it: the
  cache budget (`[ui] cache_budget_mb`, 0 = off; one 1024 MiB default limit
  shared by oldest-first eviction and write refusal, manual artwork
  and the IGDB token exempt). Before it: the cache-usage display
  (Preferences → Library cache totals walked
  off-thread, leftover rows show artwork bytes and newest date; no
  automatic eviction). Before it: the AppImage tool checksum
  (pinned SHA-256 for appimagetool 1.9.0,
  verified download served to the bundler over loopback; the TODO
  item closed). Before it: the prune/cache/prefix guards (empty
  config no longer blocks pruning,
  launch-options cache drops old signatures, prefix delete and
  trash/restore share the per-game lock). Before it: the race-window
  fixes (Play during launcher startup counts as running
  for 60 s until the record lands, per-file Steam launch-options
  recheck immediately before writing). Before it: the
  audit-hardening fixes (import tarball caps and safe-stem rejection,
  Steam localconfig stale-write guard, runtime prune skip on
  unreadable configs, already-running Play refusal, locked
  game-settings save, prefix cleanup recheck, per-file launch-options
  cache with single-flight parse, streaming graphics DLL compare,
  dead `store_manual`/`_split_args`/`_write_atomic` removal). Before
  it: hidden games
  (per-game `[general] hidden`, modes `hide`/`separate`/`only`, Show
  Hidden Last full-width count band with continuous numbering, muted
  hidden rows/cards and icon-only eye-off badge, Only Hidden empty state,
  Details checkbox/context toggles, profile/default omission, export
  import carry, weakref filter source cleanup, tag popup delegate
  preservation). Before it: the validation warming timer-owner fix.
  Before it: the twelve audit fixes (Arch `python-zstandard` dependency,
  import hook warning, capped network JSON reads, per-game config write
  lock, atomic metadata cache, pyright gate over every module including
  `collection_service`, chunked validation warming, Steam backup prune to
  ten, one atomic writer, one ICO parser, hoisted role columns; the QML
  driver already batched subprocesses, only its marker text was stale).
  Before it: Import
  Collections (`collections.toml` source IDs, Steam/itch readers, Views
  Collections section, sync on open, ↻ refresh, × remove). Before it:
  Views and smart views (`views.toml`, header Views popover, Recent,
  saved filters, Advanced Filters, Manage Views, Ctrl+K, sidebar frozen
  to Origins and Categories). Before it: the Close to Tray
  When a Game Starts preference (`[ui] close_to_tray_on_game_start`).
  Before it: the `GameListModel.__del__` timer teardown fix for the
  PySide6 6.12 / Python 3.12 CI segfault. Before it: the `TKARCADE_OPEN` startup fix
  (surface opens on the event loop after the shell maps). Before it: the
  Web Browser preference (`[ui] web_browser` for itch.io HTML targets at
  Add Game and target repair). Before it: the CI coverage floor raise
  from 78 to 81 (measured 81.72% on the hosted selection). Before it:
  the v1.6.2 release package
  (stable PKGBUILD at
  1.6.2, upscaler recipe at 1.2.0.post1). Before it: the tray tooltip
  version removal (`TKArcade`
  or `TKArcade — Jogo`). Before it: the tray icon tooltip with version
  and footer tooltip removal. Before it: the status bar tooltip hover
  fix and window title change. Before it: the upscaler 1.2.0.post1
  package (stable PKGBUILD at 1.2.0.post1, -git rebuilt at
  1.2.0.post1.r0.ga4ab631f). Before it: the v1.6.1 release package
  (stable PKGBUILD at 1.6.1, upscaler recipe at 1.2.0). Before it: the
  dry-run failure reporting fix. Before it: the review follow-ups to
  the repository audit fixes. Before it: the repository audit fixes
  (twenty findings). Before it: the v1.6.0 release package (stable
  PKGBUILD at 1.6.0, upscaler recipe at 1.1.7.post6). Before it: the
  command
  palette (Ctrl+K; games play/Edit with Enter/Ctrl+Enter, library
  actions run from the same list). Before it: the library
  batch (Local Folder artwork candidates copied into the manual slot,
  per-game prefix size walked on demand with a session cache and
  Refresh, and Bulk Edit for Status/Region/Age Ratings/Developer/
  Publisher). Before it: the
  Steam/runtime batch (Set Runtime… for single-origin selections;
  Install in Steam / Remove from Steam writing LaunchOptions with
  backup, confirmation and exact-value removal). Before it: the
  launch-diagnostics batch (Copy Diagnostics in the hamburger, a
  quick-exit hint notification and last failure code in the Played
  tooltip, Preview Launch in the context menu, and post-hook
  TKARCADE_APPID/EXIT_CODE/DURATION). Before it: the data-safety
  batch (30-day Removed Games trash with Restore/Empty Trash and a
  Preferences days setting; automatic pre-import backups with count,
  size and Clear in Preferences; TODO gained the Library items:
  saved filters, Steam collections, Recent and the sidebar rework).
  Before it: Categories,
  Age Ratings and Region in named global profiles (profile editor
  opens on Details, Apply Profile Details group, Lutris/Faugus
  import; Default skips them, Tags stay per game). Before it:
  the v1.5.2
  release package (stable PKGBUILD at 1.5.2, upscaler recipe at
  1.1.7.post6). Before it: the grouped
  game context menu (Copy and Open submenus, destructive
  tail last, hidden entries collapsed in multi-selection). Before it:
  the info-panel
  click delay (a double-click on the Game column plays instead of
  opening the sheet, and the panel opens after a beat) plus hover
  tooltips on the icon-only toolbar buttons. Before it: the audit
  fixes
  (Ludusavi `--force` without the GUI, running-game guards on the
  destructive actions, config writes that re-read before saving, a
  SIGTERM unwind before the game spawns, the night-light holder dying
  with its launcher, background Wine version probes and the dead
  `clean_local_id` removed). Before it: the Ludusavi wrap
  fix (forced restore/backup when the GUI is off, so a terminal-less
  launch can answer; a validate warning when cloud sync is on).
  Before it: the packaging
  audit (the PySide6 6.12 floor, the GPL license under
  `/usr/share/licenses`, the unused `qt6-tools` makedepend dropped, the
  icoextract floor matched to Arch's 0.3.0, and the upscaler recipe at
  1.1.7.post5). Before it: the v1.5.1
  release package (stable PKGBUILD at 1.5.1). Before it: the library
  backdrop decodes at display size (memory). Before it: the
  v1.5.0 release package (stable PKGBUILD at 1.5.0). Before it: the
  Help window (F1, shortcut reference). Before it: keyboard
  navigation and shortcuts (focus handoff after search
  and panel, panel/viewer keys, cards arrows, Enter/Ctrl+Enter/
  Shift+Enter/Delete/F2/Ctrl+R). Before it: the search-field
  Escape behaviour (clear first, then drop focus). Before it:
  the game
  info panel (right-docked sheet, `[ui] info_panel`, hover preview
  retired) plus the toolbar icons fix (icon-theme repair at
  startup, icons row moved into the title row). Before it: the
  v1.4.0 release package (stable PKGBUILD at 1.4.0). Before it:
  strict
  pyright everywhere (wave C7: config, model, settings_service and
  the twelve already-clean modules join; all 62 included modules
  are strict now. The earlier count overstated by two: model and
  settings_service had never carried the directive).
  Before it: strict
  pyright wave C6 (artwork_service and artwork_providers join).
  Before it: strict
  pyright wave C5 (runtime_service and library_service join).
  Before it: strict
  pyright wave C4 (metadata_service and editor_service join).
  Before it: strict
  pyright wave C3b (library_import, cleanup_service, status_service
  and store_service join). Before it: strict
  pyright wave C3a (launch_service, import_service,
  runtime_archives and settings_service join). Before it: strict
  pyright wave C2 (igdb, portal, vndb and kirigami_app join; ~580
  annotation fixes, two latent Optional crashes defused). Before
  it: `launcher.py`, `filter.py` and `model.py` join the strict
  gate (role declarations, Qt override signatures widened to the
  stubs, roleNames returning QByteArray). Before it: strict pyright
  wave B (ten more modules incl. steam/metadata; annotation
  cascades and three latent Optional defusals). Before it: strict
  pyright wave A (fourteen more modules; ~150 annotation fixes, two
  latent Optional crashes defused). Before it: strict pyright on
  xdg/gpu/exeicon/history (the pyproject include deduped and its
  comment refreshed). Before it: the QML cases split into
  shell/settings/metadata/tags/artwork/dialogs files plus a helpers
  module (213 cases; the driver collects from every
  kirigami_qml_cases*.py). Before it:
  `test_kirigami_model.py` split into library/artwork/metadata/
  settings files plus a helpers module (227 tests, check.sh maps
  the glob). Before it: `filter.py` and `model.py` join the
  pyright gate (role constants declared for the checker, Qt
  override signatures widened to the stubs, roleNames returning
  QByteArray per the Qt contract). Before it: the pyright gate
  widened to 60 modules (graphics, library_import,
  runtime_service and artwork_io join; guards/casts keep runtime
  behaviour, one latent crash in the prefix helper becomes an
  explicit None). Before it: the pyright
  gate widened to 56 modules (already-clean ones added as-is; thirteen annotation
  fixes across seven files; filter and model deferred). Before it:
  `launcher.py` joins the pyright gate (annotation fix, an assert
  on the load-target contract, and a None guard where a Steam cfg
  could crash the runtime-paths helper). Before it: the pyright
  gate widened to fourteen leaf/service modules (clean modules
  added as-is; cast/guard annotation fixes in igdb, vndb,
  releasedate and settings_service). Before it: a pyright baseline
  gate over the leaf modules (steam/xdg/config; six annotation
  fixes, no behaviour change). Before it: the game-dialog backend
  (file pickers, form load, name suggestion) moved to
  `gui/editor_service.py`, closing the god-module split (model.py
  keeps the table core and the delegates). Before it: shortcuts
  and leftover cleanup moved to `gui/cleanup_service.py`
  (slots delegate). Before it: status probes and play statistics
  moved to `gui/status_service.py` (slots delegate; caches and
  signals stay on the model). Before it: library import
  (candidates, tarball/STL, itch discovery) moved to
  `gui/import_service.py` (slots delegate). Before it: the
  category/tag stores moved to `gui/store_service.py` (slots
  delegate; the assignment helpers moved with their callers).
  Before it: global profiles and preference persistence moved to
  `gui/settings_service.py` (slots delegate). Before it: library
  editing (form maps, save, clone, reset, remove) moved to
  `gui/library_service.py` (slots delegate; `validate_local_game`
  moved with its callers). Before it: play routing and the running
  lifecycle moved to `gui/launch_service.py` (slots delegate;
  timers, running state and signals stay on the model). Before it:
  prefix lifecycle, Wine tools/verbs and env presets joined
  `gui/runtime_service.py` (the signal declarations a move had
  swallowed are back on the model). Before it: runtime archives
  and version management moved to `gui/runtime_service.py` (slots
  delegate; `_WINE_VERSION_CACHE` moved with its only user).
  Before it: the artwork fetch/store/gallery actions moved to
  `gui/artwork_service.py` (slots delegate; the weak-icon threshold
  moved with its only user). Before it: metadata fetch/search/batch
  moved to `gui/metadata_service.py` (slots are thin delegates;
  workers keep their model seams for the tests). Before it: the
  library filter proxy moved to `gui/filter.py` (`model.py` keeps
  `GameListModel`; the wiring sites import the proxy from its new
  module). Before it: artwork.py split into transport/cache/
  providers behind the same facade (the public surface, including
  the test patch seams, moved with it). Before it: a CI coverage
  floor (measured 81% on the hosted selection; floor 78, a ratchet).
  Before it: the silent-except audit (write/worker/action failures
  now log at debug; probes, event filters and the launch-path idiom
  keep their deliberate pass). Before it: the model roles derive from one table (constants, names-by-id and
  the sort list can no longer drift). Before it: per-game links
  (provider pages append on download; manual rows editable in
  the Details tab). Before it: the artwork provider list is one
  shared constant instead of three literal copies. Before it:
  resetting an itch.io game keeps its identity (the
  local-family guard missed `itch-` IDs). Before it: the library
  sidebar's itch.io origin filter stays selected (the filter whitelist
  dropped the key and fell back to All Games). Before it: Ctrl+F focuses
  the library filter again, an itch installer whose receipt lists only
  an archive finds the extracted executable,
  and `itch-bin` is an optional Arch dependency. Before it: the pt_BR
  catalog is recompiled, the wrapper line and About text are translated,
  and the display-check profile seeds real artwork in the cache. The
  runbook now describes the six-tab dialog, Search Data, the current tray
  menu and the itch.io origin. Before it: itch.io IDs
  come from the game title, old folder-based IDs migrate on GUI start,
  and the category picker/editor reset their checks between games. Before
  it: an itch.io game
  source that reads the optional app database, adds `itch-<slug>` games
  through Add Game, maps native/Windows/Java/HTML launches, repairs a
  moved target on Play and moves managed prefixes to
  `<prefix_base>/<origin>/<name>` with a root-layout migration. Before
  it: the release TODO
  is current (the 1.0 gate gone, the preset audit and the real-display
  checks open as owed). Before it: vertical scroll bars for every list
  that scrolls (the Tags popup, Session
  History, batch Download Metadata, the prefix and winetricks pickers,
  the Apply Profile fields), all AsNeeded; History reserves the strip so
  its header stays aligned. Before it: per-row bulk assignment for
  categories and tags. Before it: canonical tags and Genre, the import
  name suffixes and the v1.1.0 release. The whole audit is closed. #11
  was dropped because the network probe is already cached.
- Verified: the v1.9.0 release ran the full QML suite (1101 passed)
  before the tag; the stable and `-git` packages built (`tkarcade`
  1.9.0-1 and `tkarcade-git` 1.9.0.r1.gaaad79c-1; 1101 tests each), the
  upscaler and vendored recipes built (`linux-rt-upscaler`
  1.2.0.post1-1, `linux-rt-upscaler-git` 1.2.0.post1.r2.gb3819a48-1,
  `pyproject-appimage` 4.3-1), and the AppImage built from the tag
  reports `1.9.0` (`--version`, `--help` and `--dry-run --game-id
  local-smoke` pass). The preset audit stands at v1.8.1 (installed Mesa
  26.3.3-1); the GitHub release is public with
  `tkarcade-1.9.0-1-any.pkg.tar.zst` and `TKArcade-1.9.0.AppImage`.
  Real-display pass remains the maintainer's step. The sidebar-favorites
  batch (including the row centering fix) ran `scripts/check.sh --qml`
  (1101 passed, twelve QML batch
  re-run warnings), ruff/format clean,
  pyright 0 errors, offscreen sidebar screenshots/geometry clean
  (expanded with Origins/Favorites/Categories and dividers, collapsed
  icons and Favorites toggle, empty/no-favorite and favoritesOnly-at-0
  states, no QML warnings), translations at 0 unfinished (1484 strings),
  `git diff --check` clean; the venv was refreshed after the commit. The
  install-size/settings-icons batch ran
  `scripts/check.sh --qml` (1101 passed, ten QML batch re-run warnings),
  ruff/format clean, pyright 0 errors, offscreen screenshots clean
  (Install Size row, Game title Favorite/Hide icons with changed dots,
  gold favorite badge on a selected row and info panel with hide toggle,
  sizes, Runtime and Added), translations at 0 unfinished (1483 strings),
  `git diff --check` clean; the venv was refreshed after the commit. The
  folder-scan cleanup batch ran `scripts/check.sh --qml`
  (1098 passed, nine QML batch re-run warnings), ruff/format clean,
  pyright 0 errors, offscreen dialog screenshots/geometry clean (three
  content-sized columns, In Library and Possible Duplicate rows, minimum
  width 576 and resize 828→1300 growing the path column), translations
  at 0 unfinished (1474 strings), `git diff --check` clean; the venv was
  refreshed after the commit. The folder-scan batch ran
  `scripts/check.sh --qml` (1097 passed, ten QML batch re-run warnings),
  ruff/format clean, pyright 0 errors, offscreen dialog screenshots
  clean (Single Game, Scan Folder modes, candidate rows and empty state
  at minimum width), translations at 0 unfinished, `git diff --check`
  clean; the venv was refreshed after the commit. The extra-translations
  batch ran
  `scripts/check.sh --qml` (1093 passed, eight QML batch re-run
  warnings), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; the venv was refreshed after the commit. The prefixes-view
  batch ran `scripts/check.sh --qml` (1092
  passed, eight QML batch re-run warnings), ruff/format clean, pyright
  0 errors, offscreen menu/dialog screenshots clean, translations at 0
  unfinished, `git diff --check` clean; the venv was refreshed after
  the commit. The steam-batch batch ran `scripts/check.sh --qml` (1091
  passed, eight QML batch re-run warnings), ruff/format clean, pyright
  0 errors, offscreen menu/dialog screenshots clean, translations at 0
  unfinished, `git diff --check` clean; the venv was refreshed after
  the commit. The saves-panel batch ran `scripts/check.sh --qml` (1090
  passed, eight QML batch re-run warnings), ruff/format clean, pyright
  0 errors, translations at 0 unfinished, `git diff --check` clean; the
  venv was refreshed after the commit. The config-history batch ran
  `scripts/check.sh --qml`
  (1088 passed, eight QML batch re-run warnings), ruff/format clean,
  pyright 0 errors, offscreen context-menu/dialog/details screenshots
  clean, translations at 0 unfinished, `git diff --check` clean; the
  venv was refreshed after the commit. The filter-operators batch ran `scripts/check.sh --qml`
  (1084 passed, eight QML batch re-run warnings), ruff/format clean,
  pyright 0 errors, translations at 0 unfinished, `git diff --check`
  clean; the venv was refreshed after the commit. The CLI-control batch
  ran `scripts/check.sh --qml` (1083
  passed, eight QML batch re-run warnings), ruff/format clean, pyright
  0 errors, `git diff --check` clean; the venv was refreshed after the
  commit. The agent-skills setup diff ran `pytest tests/test_docs.py`
  (7 passed) and `scripts/check.sh` (1079 passed, 1 deselected;
  ruff/format clean, pyright 0 errors), `git diff --check` clean; GitHub
  labels `needs-triage`, `needs-info`, `ready-for-agent` and
  `ready-for-human` created. The v1.8.1 release ran the full QML suite (1078 passed,
  eight QML batch re-run warnings), ruff/format clean and pyright 0
  errors before the tag; the stable and `-git` packages built
  (`tkarcade` 1.8.1-1 and `tkarcade-git` 1.8.1.r1.g0da2d3f-1), the
  upscaler and vendored recipes built (`linux-rt-upscaler`
  1.2.0.post1-1, `linux-rt-upscaler-git` 1.2.0.post1.r2.gb3819a48-1,
  `pyproject-appimage` 4.3-1), and the AppImage built from the tag
  with the post-tag build-script fix (`TOOL_DIR` outside
  pyproject-appimage's work dir; 0f2b886) reports `1.8.1` with
  `icoextract` 0.3.1 and `pefile` 2024.8.26 inside (`--help` and
  `--dry-run --game-id local-smoke` pass). The preset audit stands at
  v1.8.1 (installed Mesa 26.3.3-1 still ships `vblank_mode=0`; NVIDIA
  595.99.02 README from 2026-12-16). The GitHub release is public with
  `tkarcade-1.8.1-1-any.pkg.tar.zst` and `TKArcade-1.8.1.AppImage`.
  Real-display pass remains the maintainer's step. The v1.8.0 release
  ran the full QML suite (1047 passed,
  eight QML batch re-run warnings) before the tag; the stable and `-git`
  packages built (`tkarcade` 1.8.0-1 and `tkarcade-git`
  1.8.0.r1.gbd13714-1; 1047 tests each), the upscaler and vendored
  recipes built (`linux-rt-upscaler` 1.2.0.post1-1,
  `linux-rt-upscaler-git` 1.2.0.post1.r2.gb3819a48-1,
  `pyproject-appimage` 4.3-1), and the AppImage built from the tag
  reports `1.8.0` with `icoextract` 0.3.1 and `pefile` 2024.8.26 inside
  (`--help` and `--dry-run --game-id local-smoke` pass). The preset
  audit stands at v1.8.0 (installed Mesa 26.3.2-3 still ships
  `vblank_mode=0`; NVIDIA 595.99.02 README from 2026-12-16). The GitHub
  release is public with `tkarcade-1.8.0-1-any.pkg.tar.zst` and
  `TKArcade-1.8.0.AppImage`. Real-display pass remains the maintainer's
  step. The v1.7.0 release ran the full QML suite (1037 passed,
  two QML batch re-run warnings) before the tag; the stable and `-git`
  packages built (`tkarcade` 1.7.0-1 and `tkarcade-git`
  1.7.0.r0.g74652fe-1; 1037 tests each), the upscaler and vendored
  recipes built (`linux-rt-upscaler` 1.2.0.post1-1,
  `linux-rt-upscaler-git` 1.2.0.post1.r0.ga4ab631f-1,
  `pyproject-appimage` 4.3-1), and the AppImage built from the tag
  reports `1.7.0` with `icoextract` 0.3.1 and `pefile` 2024.8.26 inside
  (`--help` and `--dry-run --game-id local-smoke` pass). The preset
  audit stands at v1.7.0 (installed Mesa 26.3.2-2 still ships
  `vblank_mode=0`; NVIDIA 595.99.02 README from 2026-12-16). The GitHub
  release is public with `tkarcade-1.7.0-1-any.pkg.tar.zst` and
  `TKArcade-1.7.0.AppImage`. The English and pt_BR display checks ran on
  2026-12-18 and were all ok (maintainer). The favorites batch ran
  `scripts/check.sh --qml` (1080 passed, eight QML batch re-run
  warnings), ruff/format clean, pyright 0 errors, offscreen
  list/cards/settings/filter/sheet screenshots clean, translations at
  0 unfinished, `git diff --check` clean; the venv was refreshed after
  the commit. The cache-cleanups-2 batch
  ran `scripts/check.sh --qml` (1078 passed, eight QML batch re-run
  warnings) and `scripts/check.sh` after a pyright rename (1077
  passed, 1 deselected), ruff/format clean, pyright 0 errors,
  offscreen Preferences Caches screenshot clean at minimum width,
  `git diff --check` clean; the venv was refreshed after the commit.
  The starting-window batch
  ran `scripts/check.sh --qml` (1077 passed, eight QML batch re-run
  warnings), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; the venv was refreshed after the commit. The cache-evicted batch ran
  `scripts/check.sh --qml` (1076 passed, eight QML batch re-run
  warnings), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; the venv was refreshed after the commit. The cache-manifest batch
  ran `scripts/check.sh` (1073 passed, 1 deselected), ruff/format
  clean, pyright 0 errors, `git diff --check` clean; the venv was
  refreshed after the commit. The cache-provider batch
  ran `scripts/check.sh --qml` (1073 passed, eight QML batch re-run
  warnings), ruff/format clean, pyright 0 errors, offscreen
  budget-row screenshot clean at minimum width (spinbox reads 0
  while off), `git diff --check` clean; the venv was refreshed after
  the commit. The cache-totals batch ran
  `scripts/check.sh --qml` (1071 passed, eight QML batch re-run
  warnings), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; the venv was refreshed after the commit. The cache-budget batch ran
  `scripts/check.sh --qml` (1069 passed, eight QML batch re-run
  warnings), ruff/format clean, pyright 0 errors, offscreen
  Preferences budget-row screenshot clean at minimum width,
  `git diff --check` clean; the venv was refreshed after the commit.
  The cache-usage batch ran
  `scripts/check.sh --qml` (1064 passed, eight QML batch re-run
  warnings), ruff/format clean, pyright 0 errors, offscreen
  Preferences/Cleanup screenshots clean at minimum width,
  `git diff --check` clean; the venv was refreshed after the commit.
  The AppImage checksum batch
  verified the download-verify-serve flow in isolation (`bash -n`,
  `sha256sum -c` against the pinned digest, loopback GET through
  `requests` matching the digest), `tests/test_docs.py` passed,
  `git diff --check` clean; the venv was refreshed after the commit.
  The prune/cache/prefix
  batch ran `scripts/check.sh --qml` (1062 passed, eight QML batch
  re-run warnings), ruff/format clean, pyright 0 errors,
  `git diff --check` clean; the venv was refreshed after the commit.
  The race-windows batch ran
  `scripts/check.sh --qml` (1058 passed, eight QML batch re-run
  warnings), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; the venv was refreshed after the commit. The audit-hardening batch
  ran `scripts/check.sh --qml` (1056 passed, eight QML batch re-run
  warnings), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; the venv was refreshed after the commit. The hidden-games batch ran
  `scripts/check.sh --qml` (1047 passed, eight QML batch re-run warnings),
  ruff/format clean, pyright 0 errors, hidden-flag config roundtrip and
  hidden-games modes model/QML cases passed (Show Hidden Last full-width
  band with count, continuous numbering, muted hidden rows/cards and
  icon-only eye-off badge, Only Hidden empty state), `tests/test_docs.py`
  and `tests/test_i18n.py` passed, pt_BR catalog 1401 strings compiled,
  offscreen screenshots of Show Hidden Last list/cards with the band,
  muted hidden row/card and icon-only eye-off badge plus Only Hidden and
  empty states clean, `git diff --check` clean. The validation warming
  timer-owner batch ran `tests/test_kirigami_model.py::test_warming_timer_is_model_owned_and_stopped_before_delete`
  plus three crash-anomaly cases (4 passed), the hosted selection locally
  on Python 3.14 (1005 passed, 39 deselected, coverage 81.56%),
  `scripts/check.sh --qml` (1044 passed, seven QML batch re-run
  warnings), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; hosted `checks` runs 50909693501 and 50910078001 passed 3.12,
  3.14 and lint. The sorted settings
  categories batch ran `scripts/check.sh --qml` (1043 passed, seven QML
  batch re-run warnings), ruff/format clean, pyright 0 errors, the new
  categories-order QML case passed, `tests/test_docs.py` and
  `tests/test_i18n.py` passed, offscreen Game Settings and Add
  Categories screenshots clean (field and rows alphabetical, zero QML
  warnings), `git diff --check` clean. The multiple settings
  windows batch ran `scripts/check.sh --qml` (1043 passed, seven QML
  batch re-run warnings), ruff/format clean, pyright 0 errors, the new
  multi-window QML case and two Ctrl+S shortcut cases passed,
  `tests/test_docs.py` and
  `tests/test_i18n.py` passed, offscreen parallel settings windows
  screenshot check clean (two drafts/markers, duplicate Edit focused
  the open window), `git diff --check` clean. The unsaved-changes prompt
  batch ran `scripts/check.sh --qml` (1043 passed, seven QML batch
  re-run warnings), ruff/format clean, pyright 0 errors, the eight new
  QML cases passed, `tests/test_docs.py` and `tests/test_i18n.py`
  passed, offscreen prompt screenshots clean (Save highlighted,
  Discard, Cancel) and changed-field marker screenshots clean with no
  column shift or clipping, `git diff --check` clean. The
  editor footer minimum
  width fix ran `scripts/check.sh --qml` (1043 passed, two QML batch
  re-run warnings), ruff/format clean, pyright 0 errors, offscreen editor
  launch-mode footer screenshot clean at 708 px, `git diff --check`
  clean. The Apply Profile footer
  batch ran `scripts/check.sh --qml` (1043 passed, two QML batch re-run
  warnings), ruff/format clean, pyright 0 errors, offscreen GameSettings
  footer screenshot check clean, `git diff --check` clean. The
  issues-worker batch ran `scripts/check.sh --qml` (1043
  passed, two QML batch re-run warnings), ruff/format clean,
  pyright 0 errors, `git diff --check` clean. The audit-fixes batch ran
  `scripts/check.sh --qml` (1042 passed,
  two QML batch re-run warnings), ruff/format clean, pyright 0
  errors, `git diff --check` clean. The Import Collections batch
  ran `scripts/check.sh --qml`
  (1037 passed, two QML batch re-run warnings), ruff/format clean,
  pyright 0 errors, offscreen Views/Collections popup and Import
  Collections dialog screenshots clean, translations at 0 unfinished and
  `git diff --check` clean; the venv was refreshed after the commit and
  merge. The Views and smart views batch ran
  `scripts/check.sh --qml` (1032 passed), ruff/format clean, pyright 0
  errors, offscreen Views popup and Advanced Filters screenshots clean,
  translations at 0 unfinished and `git diff --check` clean; the venv
  was refreshed after the commit and merge. The Close to Tray When a
  Game Starts batch ran
  `scripts/check.sh --qml` (1030 passed, two QML batch re-run warnings),
  ruff/format clean, pyright 0 errors, an offscreen Preferences → Tray
  screenshot check clean, translations at 0 unfinished and `git diff
  --check` clean; the venv was refreshed after the commit and merge. The
  model timer teardown fix ran
  `tests/test_kirigami_model.py::test_model_del_stops_the_polling_timers`,
  `scripts/check.sh --qml` (1028 passed), ruff/format clean, pyright 0
  errors, the Python 3.12 hosted selection locally (989 passed, 1
  skipped), and three consecutive hosted CI runs on the branch with
  `tests (3.12)`, `tests (3.14)` and `lint` green; `git diff --check`
  clean; the venv was refreshed after the commit. The `TKARCADE_OPEN`
  startup fix ran
  `tests/test_kirigami_app.py` (14 passed) and `scripts/check.sh --qml`
  (1027 passed, 2 QML batch re-run warnings); ruff/format clean, pyright
  0 errors, and `TKARCADE_OPEN=prefs scripts/display-check.sh --lang
  pt_BR` opened Preferences on the real display; `git diff --check`
  clean; the venv was refreshed after the commit. The Web Browser
  preference batch ran `scripts/check.sh --qml` (1026 passed),
  ruff/format clean, pyright 0 errors, the offscreen screenshot check on
  Preferences → Runtime clean, and the translations at 0 unfinished; the
  suite without pytest-qt also passed (fast 1025 passed + 1 deselected,
  full 1026 passed, 2 QML batch re-run warnings); the real-display check
  item 12 passed on 2026-12-17 in English and pt_BR (layout, persistence
  and Add Game state); `git diff --check` clean; the venv was refreshed
  after the commit. The coverage floor raise ran
  `scripts/check.sh` (1021 passed, ruff/format clean) and the hosted
  selection with `--cov-fail-under=81` (985 passed, 81.72%); `git diff
  --check` clean; the venv was refreshed after the commit. The v1.6.2
  release ran the full QML suite on its tag
  (1022 passed) before the tag; the stable, `-git` and both upscaler
  packages built (`tkarcade` 1.6.2-1 and `linux-rt-upscaler`
  1.2.0.post1-1), and the AppImage built from the tag reports `1.6.2`
  with `icoextract` and `pefile` inside. The preset audit stands from
  today's pass. The tray tooltip version removal ran `scripts/check.sh --qml`
  (1022 passed), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; the venv was refreshed after the commit. The tray icon tooltip
  fix ran `scripts/check.sh --qml`
  (1022 passed), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; the venv was refreshed after the commit. The status bar
  tooltip hover fix ran `scripts/check.sh --qml`
  (1021 passed), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; the venv was refreshed after the commit. The window
  title/status tip batch ran `scripts/check.sh --qml`
  (1021 passed), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; translation refresh found 0 new strings; the venv was refreshed
  after the commit. The upscaler 1.2.0.post1 and `-git` recipes built
  (`linux-rt-upscaler` 1.2.0.post1-1 and `linux-rt-upscaler-git`
  1.2.0.post1.r0.ga4ab631f-1). The v1.6.1 release ran the full QML suite
  on its tag (1020 passed) before the tag; the stable, `-git` and
  upscaler packages built (`tkarcade` 1.6.1-1 and `linux-rt-upscaler`
  1.2.0-1), and the AppImage built from the tag reports `1.6.1` with
  `icoextract` and `pefile` inside. The preset audit was refreshed against Mesa 26.3.2
  and the NVIDIA 595.99.02 README. The dry-run failure fix ran
  `scripts/check.sh --qml` (1020
  passed), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; the venv was refreshed after the commit. The review follow-ups
  ran `scripts/check.sh --qml` (1019
  passed), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; the venv was refreshed after the merge. The repository audit
  ran `scripts/check.sh --qml` (1010
  passed), ruff/format clean, pyright 0 errors, `git diff --check`
  clean; the venv was refreshed after the merge. The v1.6.0 release ran
  the full QML suite on its tree
  (990 passed) before the tag; the stable, `-git` and upscaler packages
  built (`tkarcade` 1.6.0-1 carries `pyside6>=6.12`), and the AppImage
  built from the tag reports `1.6.0` with `icoextract` and `pefile`
  inside. The preset audit stands from today's 1.5.2 pass. The manual
  display checks of batches A-E and the real Ludusavi launch remain
  the maintainer's step. The command palette batch ran `scripts/check.sh --qml`
  (990 passed) with palette search and QML palette cases; ruff/format
  clean, pyright 0 errors. No real display check ran. The library
  batch ran `scripts/check.sh --qml` (989
  passed) with bulk edit, prefix-size, local-folder art scanner/store
  and QML dialog cases; ruff/format clean, pyright 0 errors. No real
  display check ran. The Steam/runtime batch ran `scripts/check.sh --qml`
  (988 passed) with bulk runtime, Steam LaunchOptions write/backup/
  remove and QML dialog/button cases; ruff/format clean, pyright 0
  errors. No real display check ran. The launch-diagnostics batch ran `scripts/check.sh --qml`
  (987 passed) with preview, diagnostics, quick-failure hint, post-hook
  env and QML dialog cases; ruff/format clean, pyright 0 errors. No
  real display check ran. The data-safety batch ran `scripts/check.sh --qml`
  (984 passed) with trash, restore, expiry, import-backup rotation and
  QML dialog/prefs cases; ruff/format clean, pyright 0 errors. No real
  display check ran. The profile details change ran `scripts/check.sh --qml`
  (979 passed) with new config, model and QML cases; ruff/format clean,
  pyright 0 errors. No offscreen screenshot or real display check ran.
  The v1.5.2 release ran the full QML suite on its tag
  (976 passed) before the tag; the stable and `-git` packages built
  (`tkarcade` 1.5.2-1 carries `pyside6>=6.12` and the license file),
  the upscaler recipe built at 1.1.7.post6, and the AppImage built from
  the tag reports `1.5.2` with `icoextract` and `pefile` inside. The
  presets were re-audited against Mesa 26.1.2 and NVIDIA 595.99.02.
  The real-display check and the real Ludusavi launch remain the
  maintainer's step. The grouped context menu ran `scripts/check.sh --qml`
  (976 passed), including the order case, the submenus-closed check
  and the pt_BR catalog test; ruff clean. Two older QML cases that read
  `visible` on items inside the closed submenus now assert the page
  properties that drive them (Qt propagates a hidden parent's visible
  false). No real display check ran. The info-panel delay ran `scripts/check.sh --qml`
  (976 passed, the two new QML cases included); ruff clean. No real
  display check ran. The audit fixes ran `scripts/check.sh --changed` (976
  passed) and `--qml` (976 passed); ruff and formatting clean, pyright
  0 errors. No real launch ran. The Ludusavi fix ran `tests/test_backends.py` +
  `tests/test_launcher.py` (179 passed) and `scripts/check.sh
  --changed` (192 passed); ruff and formatting clean. No real launch
  ran (maintainer's step: a Ren'py profile game should produce a new
  backup zip). The packaging audit ran `scripts/check.sh --changed`
  (4 passed) and `tests/test_docs.py` + `tests/test_packaging.py`
  (10 passed); ruff and formatting clean. The upscaler tarball sha and
  its top-level directory match the recipe, and `makepkg --printsrcinfo`
  parses all three changed recipes. All three packages built with
  `makepkg`: `tkarcade` 1.5.1-1 and `tkarcade-git` 1.5.1.r4.g368d097-1
  (967 tests each; the stable package carries `pyside6>=6.12` and
  `/usr/share/licenses/tkarcade/LICENSE`) and `linux-rt-upscaler`
  1.1.7.post5-1. The itch source-filter and reset-identity cases, the
  links cases and the role cases pass, with `scripts/check.sh
  --changed` and `--qml` (967 passed each) on the links diff,
  `--changed` (236 passed) on the role-table batch and (290 passed)
  on the except-audit batch, and the coverage gate measured 81%
  locally (floor 78), and `--changed` (966 passed) on the artwork,
  filter, metadata-service, artwork-service, runtime-service,
  launch-service, library-service, settings-service, store-service,
  import-service, status-service, cleanup-service and
  editor-service splits, and `--qml` (967 passed) on the prefix-,
  launch-, library-, settings-, store-, import-, status-,
  cleanup- and editor-service batches, and pyright reports 0 errors
  on the widened leaf set (all 62 modules), the split model
  tests pass (227) and the QML driver passes all 213 cases from the
  split files, and strict pyright is clean on every one of the 62
  included modules (model and settings_service carried no directive
  until wave C7; the real count before it was 47, not 49);
  the 1.3.2 diff ran 964;
  both 1.3.2 `makepkg` `check()` runs passed the same suite; the AppImage
  reports `1.3.2` and the package carries the `itch-bin` optdepend. The
  itch reader resolves an archive-only installer to its Unity exe with
  the Wine runtime, and the maintainer confirmed that row and Ctrl+F on
  the real display. The full interactive pass ran clean on
  2026-12-10. Ruff and formatting clean. Venv refreshed
  after the merge and release. Hosted CI covers lint plus the non-GUI
  suite on 3.12 and 3.14.
- Next: nothing blocking. The `linux-rt-upscaler` 1.1.7.post5 build
  replaced the installed `-git` 1.1.4.r8. The full real-display
  pass ran clean on 2026-12-10 (all 11 items). Playnite is parked for
  3.0, only if another operating system is supported; Epic/GOG is 2.0.
- Deferred: the audit's #15 (launch parse) has no description in the
  repository and is dropped. Tag display polish is manual order only
  now, if use shows the need (chips dropped, colors landed). Default
  carrying Runtime/Graphics/Audio is dropped: runtime differs per origin
  and new games keep the explicit choice; the boundary stays as landed.
- The Proton default is a dialog preselection only: a Steam game
  launches with Steam's own compat choice, and the manager says so.
- Process: the maintainer's rule (2026-11-06) is in `AGENTS.md` — no
  checks while iterating, one verification pass on the approved diff.
  The venv is the only build under test: refresh it before a test round
  and after every commit and merge (`docs/GIT.md`); the agent never
  installs the app on the system (no `makepkg -i`, `pacman -U`, writes
  under `/usr`). Package builds run only when the maintainer opens the
  subject. Translations are active: new strings need a pt_BR entry and
  `tests/test_i18n.py` must stay green.
- Local: the installed package is `tkarcade-git` `1.7.0.r11.gf7ccdeb-1`
  (no `tkarcade` package remains), carrying
  `/usr/share/licenses/tkarcade-git/LICENSE`; `linux-rt-upscaler`
  `1.2.0.post1-1` and `pyproject-appimage` `4.3-1` are installed. The
  v1.9.0 build artifacts sit in
  `/home/rodrigo/Curioso/Packages/makepkg/Packages`
  (`tkarcade` `1.9.0-1`, `tkarcade-git` `1.9.0.r1.gaaad79c-1`,
  `linux-rt-upscaler` `1.2.0.post1-1`, `linux-rt-upscaler-git`
  `1.2.0.post1.r2.gb3819a48-1` and `pyproject-appimage` `4.3-1`; none
  installed from this release; `linux-rt-upscaler-git` stays uninstalled).
  The v1.9.0 AppImage is
  `packaging/appimage/dist/TKArcade-1.9.0.AppImage` (reports `1.9.0`);
  the build replaced the 1.8.1 AppImage in `dist` (the GitHub release
  asset stays). The v1.9.0 GitHub release is public with the package
  (`tkarcade-1.9.0-1-any.pkg.tar.zst`) and the AppImage.
- Open decisions: none block the next theme.
  `docs/plans/epic-gog-sources.md` is parked for 2.0 with its own four
  decisions (scope, discovery, launch, import UI).
- Nothing blocking.
