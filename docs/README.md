# Documentation map

What each document is for and where the source of truth lives.

| Question | Document |
| --- | --- |
| What TKArcade does and how to use it | `README.md` (quick start) and `GUIDE.md` (full reference) |
| What changed, and when | `CHANGELOG.md` and the git history |
| Current config keys and launch behaviour | `GUIDE.md` ("Local games", "Config files") and `src/tkarcade/config.py` |
| Standing project decisions | `POLICIES.md` |
| Open work | `TODO.md` |
| Branch, commit, merge and push rules | `GIT.md` |
| Current session state (ambient) | `STATE.md` |
| QML/Kirigami rules learned the hard way | `QML-NOTES.md` |
| Dev environment, tests, packaging, releases | `DEVELOPMENT.md` |
| Why a landed design is the way it is | `decisions/` (frozen landing records) |
| An unapproved design waiting on a decision | `plans/` (proposals, deleted on landing) |
| Manual display checks before a release | `runbooks/real-display-checks.md` |
| Agent skills configuration (tracker, labels, domain docs) | `agents/issue-tracker.md`, `agents/triage-labels.md`, `agents/domain.md` |

## Rules

- `TODO.md` is the open list only. Finished work goes to `CHANGELOG.md`
  and git; standing decisions go to `POLICIES.md`.
- `STATE.md`, `GIT.md` and this map are the ambient documents (injected
  through `opencode.json`), so an agent always knows where each answer
  lives and which git rules apply without searching: keep them short
  and update `STATE.md` in the batch commit; `/handoff` is only for a
  mid-task stop.
- `AGENTS.md` routes by trigger ("before touching X, read Y"); this map
  is the exhaustive index behind it.
- `agents/` holds the per-repo configuration read by the global agent
  skills: GitHub tracker rules, triage labels and domain doc layout.
- `decisions/` are frozen landing records: they describe the state at
  landing, not necessarily today's behaviour. Correct them only when
  the rationale or the historical record is wrong; current behaviour
  belongs in `GUIDE.md`/`CHANGELOG.md`.
- `plans/` are unapproved designs waiting on a maintainer decision.
  They carry `Status: proposal, not approved` and are deleted when they
  land: the design becomes a `decisions/` record, the rest is history in
  git. A plan never describes current behaviour.
- `runbooks/` are procedures, not designs; keep them executable.
- A change that makes a document wrong updates it in the same commit.
  `tests/test_docs.py` enforces the rules above: every document must be
  listed here, `TODO.md` cannot carry a finished item, every decision
  keeps its landing banner, and every plan keeps its proposal banner.

## Decisions

Frozen landing records: they describe the state on their landing date,
not today's behaviour. Where the current form differs, the entry names
the newer record; the bodies stay untouched.

- `decisions/game-taxonomy.md` — Origin/Platform/Runtime axes and the
  `[runtime]` key.
- `decisions/settings-reorg.md` — the seven-tab game dialog and the
  merged runtime config.
- `decisions/prefix-name.md` — local prefix base and the original
  `<base>/<folder>` layout (origin subdirectories landed with
  `decisions/itch-source.md`).
- `decisions/library-import.md` — Lutris/Faugus readers, exact external
  prefixes, `[store]` identity, profiles for existing games and the
  checkable import page.
- `decisions/network-isolation.md` — per-game `unshare -Urn` and its
  failure policy.
- `decisions/running-indicator.md` — running records, signal forwarding
  and Terminate.
- `decisions/library-views.md` — two views (list and cards), the list's
  Icon/Banner art slider, the exact Cards per Row grid and the removed
  Icons view.
- `decisions/bold-library-text.md` — `[ui] backdrop_bold` now bolds the
  library without the backdrop art, under the new label.
- `decisions/artwork-provider.md` — why the artwork provider stays
  global instead of gaining a per-game override (reversed 2026-11-05;
  see `decisions/artwork-sources.md`).
- `decisions/artwork-sources.md` — per-game artwork provider, the
  Artwork Source AppID field, local name lookup and the icon fallback
  chain.
- `decisions/artwork-background.md` — the wide backdrop kind, its
  banner fallback and the no-automatic-download rule.
- `decisions/background-display.md` — the optional dimmed library
  backdrop, the delayed hover tooltip and their two `[ui]` switches
  (the tab is now Library: `decisions/preferences-pages.md`).
- `decisions/background-fit.md` — the sharp aspect-fit backdrop over a
  blurred copy that fills the page, so the wide art is never cropped.
- `decisions/exe-icon.md` — the icon embedded in a local game's
  executable as the last icon fallback, extracted with `icoextract`.
- `decisions/categories.md` — the persistent category store, the sidebar
  Categories section with icons and counts, the per-category editor, the
  checkable assignment dialog and category normalization (assignment
  superseded 2026-12-08; see `decisions/bulk-assignment.md`).
- `decisions/bulk-assignment.md` — the bulk Set Categories and Set Tags
  per-row contract: checked adds to every selected game, unchecked
  removes, a partial row leaves each game alone.
- `decisions/category-rename.md` — the manager's Rename and Delete:
  the rename-everywhere rewrite, the merge rule and icon, and the
  editor losing its delete row.
- `decisions/origin-prefixed-ids.md` — `<origin>-<body>` game IDs, the
  derived Steam AppID and the one-time rename migration; the 1.0 shim
  removal is `decisions/drop-shims.md`.
- `decisions/drop-shims.md` — the removed `--appid`/`--migrate-ids`
  paths, numeric cache rename and legacy prefix fold, and what stays.
- `decisions/game-id-rename.md` — Change Game ID for local games, the
  automatic follow on a name edit, and the storage that moves with it.
- `decisions/edit-locks.md` — the closed-by-default padlocks on the Game
  ID and Game Name, `[general] edit_unlocked`, and the locked ID
  blocking the automatic rename.
- `decisions/artwork-cache-keys.md` — canonical artwork cache keys, the
  numeric-name migration and cached art in the Removed games cleanup
  (the numeric rename left with `decisions/drop-shims.md`).
- `decisions/origin-runtime-actions.md` — the origin/runtime context
  menu matrix and the single model table behind it.
- `decisions/graphics-layers.md` — why `[graphics]` stays a plain-Wine
  feature and the runtime build is the version selector.
- `decisions/game-dialog-layout.md` — Details/Execution tabs, the
  manual metadata fields, status badges and the ProtonDB row.
- `decisions/settings-placement.md` — the global Preferences sections,
  the launch-behaviour-only Global Defaults template and the
  per-game-only fields; the five tabs that replaced its three are
  `decisions/preferences-pages.md`.
- `decisions/preferences-pages.md` — the five Preferences tabs, their
  grouping and the Runtime tab's four sections (now five; see
  `decisions/web-browser.md`).
- `decisions/web-browser.md` — the `[ui] web_browser` preference applied
  to itch.io HTML targets at Add Game and target repair.
- `decisions/external-runtimes.md` — configured-only runtime discovery,
  per-game DXVK/vkd3d version selection and the deferred archive cache.
- `decisions/runtime-manager.md` — the Manage Versions… dialog, the
  per-kind fork repository and manual version deletion.
- `decisions/runtime-archives.md` — latest-release download and safe
  archive extraction for DXVK/vkd3d-proton into the cache dir.
- `decisions/runtime-retention.md` — the three-newest-builds prune, the
  protected builds and why no signature check exists.
- `decisions/download-mirror.md` — the `[ui] download_mirror` prefix, the
  ghproxy URL shape and the digest check through a proxy.
- `decisions/runtime-sources.md` — one list and one default per runtime
  kind, the Wine build list, Proton discovery and the graphics sources.
- `decisions/protondb-local-games.md` — a local game's optional Steam
  store AppID for the ProtonDB rating, and the per-game cache key with
  its recorded target.
- `decisions/metadata-provider.md` — the registry as a whole: the three
  providers and their field map, the cache, rate gate and failure
  policy, the preview and lock rules, and the C1–C8 order.
- `decisions/metadata-download.md` — the Download Metadata action, the
  fill-empty-only rule, the Steam field mapping and its cache.
- `decisions/metadata-registry.md` — the provider registry, its
  per-provider cache and rate gate, and the Steam adapter split.
- `decisions/metadata-preview.md` — the preview before writing, the
  Replace existing values switch and the fill-empty default.
- `decisions/metadata-locks.md` — per-field `[metadata] locked`, the
  row toggle on Details and the lock winning over the replace switch.
- `decisions/metadata-vndb.md` — the VNDB fallback for a local game
  without a Steam AppID, `[metadata] vndb_id` and the candidate picker.
- `decisions/metadata-igdb.md` — the IGDB adapter, its Twitch
  credentials, `[metadata] igdb_id`, the provider menu and why
  PCGamingWiki was dropped.
- `decisions/artwork-igdb.md` — IGDB as the third artwork provider, its
  cover/banner mapping and the provider chain order.
- `decisions/artwork-igdb-lookup.md` — IGDB title search on Fetch
  Artwork, the provider-tagged picker and the cached IGDB id.
- `decisions/artwork-vndb.md` — VNDB as the fourth artwork source: the
  cover and screenshot banner, the id resolution, the opt-in explicit
  art filter and the picker-only-when-empty rule.
- `decisions/artwork-vndb-release.md` — the picked release's packaging
  front as an extra cover candidate, after the visual novel's image,
  which keeps the automatic pick.
- `decisions/artwork-gallery.md` — the Fetch Artwork chooser: candidate
  rows before any download, the marked automatic pick, the official
  Steam assets, the per-source kinds and the chain fill after confirm.
- `decisions/artwork-chooser-keep.md` — clicking a selected chooser image
  keeps that kind (no download, no chain fill), the Background section
  mirrors the banner with **Use the Banner**, and the previews grow.
- `decisions/online-tags.md` — `[metadata] tags`, the Tags row in the
  Download Metadata preview and why online data stays out of the manual
  categories.
- `decisions/manual-tags.md` — the editable tag list, the global
  `tags.toml` store, the Details picker and the top-bar AND filter (§5
  superseded 2026-11-18; see `decisions/metadata-merge.md`).
- `decisions/tag-manager.md` — the store maintenance dialog: rename
  across every game, merge into an existing name, delete with a
  game-count confirmation, prune unused names and the content-fitted
  window.
- `decisions/tag-genre-normalization.md` — tags and Genre in canonical
  title case, case-insensitive dedupe, alphabetical order and the
  `; `-joined Genre form.
- `decisions/tag-autocomplete.md` — the new-name field's suggestions:
  the picker rows, the checked names left out, the six-row cap, the
  comma rule and the Enter/Escape precedence.
- `decisions/tag-colors.md` — the fixed palette in `tags.toml`, the
  manager's dot button and where the dots show (never the Details row
  or the library column).
- `decisions/metadata-window.md` — the Search Data window (Metadata and
  Artwork tabs), the identities moved off the form, the Steam auto-fill
  on add and the six-tab game dialog.
- `decisions/artwork-storage.md` — Qt-decoded imports (AVIF, JPEG XL,
  HEIF, SVG and the rest), the stored-format setting and its fallback
  chain, the pixel limits, the executable icon and the re-encode pass.
- `decisions/artwork-export.md` — the optional artwork pass in Export,
  the cache archive paths and the import path checks.
- `decisions/metadata-merge.md` — the default list merge for Download
  Metadata: tags append, an age rating replaces its own board, the
  Replace switch stays the wholesale overwrite, and the preview shows
  the result.
- `decisions/metadata-preview-merge.md` — the per-field comparison that
  replaced it: checkboxes for both columns, the header select-all, the
  `;` list separator for developer/publisher/genre and the removed
  Replace switch.
- `decisions/metadata-vndb-release.md` — the VNDB release list under the
  identity, the pick driving Date and Publisher, the client-side
  language filter and `[metadata] vndb_release`.
- `decisions/global-profiles.md` — named global presets replacing the
  per-game profiles: copy-on-apply, the six field groups, the Profiles
  window, import selection, the per-field apply dialog, and the removed
  per-game storage and launch path.
- `decisions/bulk-metadata.md` — the selection-based Download Metadata
  batch: the per-game list, the source for identity-less title searches,
  the fill-empty write with stored identities, and why the sidebar stays
  manual.
- `decisions/import-mapping.md` — the import fixes: the name's
  `[version]` split, Global Defaults (or the live config) as the base,
  the Lutris Gamescope mapping and the MangoHud env vars that become
  native options.
- `decisions/itch-source.md` — itch.io as a game origin: the optional
  read-only app database, the `itch-<slug>` ID, Add Game discovery, the
  per-origin prefix layout with its migration, the native/wine/java/html
  launch mapping and the Play repair.
- `decisions/links.md` — per-game link rows: the `[metadata] links`
  storage, provider page links appended by Download Metadata without
  touching manual rows, and the Details editor.
- `decisions/smart-views.md` — the Views header popover, Recent, saved
  filter combinations in `views.toml`, advanced filters, Ctrl+K entries
  and the Origins/Categories-only sidebar.
- `decisions/import-collections.md` — on-demand selective import of
  Steam and itch.io collections into categories.
- `decisions/unsaved-changes.md` — the Save/Discard/Cancel prompt when
  closing the game settings or Preferences with a dirty draft.
- `decisions/multiple-settings-windows.md` — non-modal, parallel game
  settings windows, duplicate focus, side-by-side/cascade placement and
  Apply Profile reloading every matching window.
- `decisions/hidden-games.md` — the per-game `[general] hidden` flag,
  the hamburger Hidden Games modes (hide/separate/only), the separate
  section header, the Only Hidden empty state and the rule that
  launch/CLI/export stay unaffected.
- `decisions/info-panel.md` — the right-docked game info sheet
  (click the Game column or card), `[ui] info_panel`, and
  `[ui] background_preview` repurposed from hover tooltip to panel
  art (supersedes §2–3 of `decisions/background-display.md`).

## Plans

- `plans/epic-gog-sources.md` — Epic and GOG as game origins: discovery
  through Heroic's files, the local-family launch choice, the import flow
  and four decisions the maintainer still owes; targeted at 2.0, after
  the 1.0 release.
