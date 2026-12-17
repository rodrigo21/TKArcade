# TODO — open work

Where the work stands: `docs/STATE.md` (injected into every session
through `instructions` in `opencode.json`; update it in the batch
commit, `/handoff` only for a mid-task stop).
This file is the open list only: finished work lives in `CHANGELOG.md`
and git, standing decisions in `docs/POLICIES.md`, and hard-won
QML/toolkit rules in `docs/QML-NOTES.md`. The document map is
`docs/README.md`. The order:

1. The release pass when the maintainer opens a release.
2. Epic and GOG as origins in 2.0: each store origin gets its own ID
   prefix (`epic-`, `gog-`) and records `[store] kind/id`; itch lands
   that origin foundation first.
3. Playnite in 3.0, only if the project supports another operating
   system: its library import, its plugin metadata and its tag mapping.

## Releases

Next release, only when the maintainer opens the subject:

- [ ] Release pass: group the `Unreleased` entries, update the `-git`
  PKGBUILD, check package versions (including the vendored
  `pyproject-appimage` against its AUR upstream), confirm `icoextract`
  and `pefile` ship in the AppImage bundle and run
  `scripts/display-check.sh`. Numbering/tag and signing are the
  maintainer's decision.

## Recurring

- [ ] **Re-audit the environment presets.** Against vendor docs on
  every release tag (Mesa/NVIDIA semantics drift; verify `vblank_mode` /
  `__GL_SYNC_TO_VBLANK` values). Last: 2026-12-16 — the vsync pair
  stands against Mesa's current driconf registry (`vblank_mode`, 0 =
  never; installed Mesa 26.3.2 ships `vblank_mode=0` in
  `00-mesa-defaults.conf`) and the NVIDIA README (595.99.02
  `__GL_SYNC_TO_VBLANK=0`: swaps without waiting for vblank); both are
  OpenGL/GLX-only, so Vulkan needs its own present mode and the presets
  carry that in their `note`. Re-run on every release tag and record the
  date here.

## Fixes

- [ ] **`TKARCADE_OPEN` at startup.** On real Wayland,
  `TKARCADE_OPEN=prefs` did not show the Preferences dialog because
  `open_surface` runs before the main window is mapped; calling it after
  the window shows works. Defer it to the event loop, test it, and check
  the other surfaces.

## Refactors

Post-1.0; no behaviour change.

- [ ] **Type gate.** Pyright gates every module in CI (strict mode
  on all 62 included modules). The coverage floor is a ratchet:
  raise it, never lower it. Current floor 81.

## Profiles

- [ ] **Default profile with Runtime/Graphics/Audio.** Named global
  profiles carry them, but Default stays launch behaviour only, so a new
  game still starts Not Set. Decide whether Default inherits those groups;
  it reverses the boundary recorded in `decisions/settings-placement.md`.

## itch.io

- [ ] **HTML with a real runtime.** The browser opens the local
  `index.html`, but games that need HTTP or `SharedArrayBuffer` break.
  Decide between an ephemeral local server and QtWebEngine, the Lutris
  path, which adds Chromium to the package.
- [ ] **Web and Java runtime kinds.** HTML and JAR games launch as
  Native; add dedicated runtimes only if the label or fields confuse in
  use.
- [ ] **`.itch.toml` launch actions.** Read multiple actions from the
  optional manifest and offer a picker; no installed game uses it yet.
- [ ] **itch collections as categories.** Map the database
  `collections` into `[general] categories` when a game is added.

## Library

- [ ] **Saved filters / smart views.** Named sidebar filters combined
  from the existing status/tags/origin/runtime filters (never played,
  no prefix, and so on); the sidebar rework below decides where they
  sit.
- [ ] **Steam collections as categories.** Read Steam's
  `sharedconfig.vdf` collections and map them into
  `[general] categories` (distinct from the itch collections item
  above).
- [ ] **Recent section in the sidebar.** Games with sessions sorted by
  last played, hidden when there is no history; deferred until the
  sidebar rework.
- [ ] **Re-analyze the sidebar.** It carries many sections today; decide
  what groups, collapses or moves elsewhere before adding more entries.

## 2.0

- [ ] **Drop the TKSteamLaunch config import.** Remove
  `config.import_tksteamlaunch`, its GUI action, QML case, tests and
  i18n strings once that project is archived. **BREAKING**: no
  one-click import of `~/.config/tksteamlaunch` remains.
- [ ] **Epic and GOG game sources.** The Add Game dialog picks the source
  (Steam, itch.io, Local); a new store needs its own scan and a decision
  record. A store game gets an `epic-`/`gog-` ID and `[store]` metadata,
  following the itch origin foundation. A batch import is optional and
  needs its own decision. Design: `docs/plans/epic-gog-sources.md`.
- [ ] **IGDB without a per-user key.** Every user registers a Twitch
  application and pastes `[ui] igdb_client_id` / `igdb_client_secret`,
  and the Twitch console requires an OAuth redirect URL the app never
  uses. Playnite hides the setup behind its own backend service, which
  owns the Twitch keys. Decide at 2.0: project-hosted proxy (hosting,
  uptime, IGDB redistribution terms) against a key embedded in the
  package (public secret, Twitch confidentiality expectation) against
  dropping IGDB. No plan yet; a design lands before any code. A
  real-key smoke test of the adapter still waits on the maintainer's
  Twitch application.

## 3.0

Only if the project supports another operating system. Playnite is
Windows-only, so its formats wait for that decision.

- [ ] **Playnite library import.** A per-format reader for Playnite's
  library file, the ID/name mapping onto existing games and an
  ImportDialog page; an imported store game records its store in a
  `[store]` field and keeps a `local` ID. Design: a plan lands before
  the reader.
- [ ] **Playnite plugin metadata** (Steam/Epic/GOG/PCGW/VNDB) on top of
  the Playnite import: the enrichment reads the imported entries and
  fills the manual metadata fields through the registry. The bulk
  action needs its own plan.
- [ ] **Playnite tag mapping.** Map Playnite tags into `tags.toml` when
  the import lands.
