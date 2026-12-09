# TODO — open work

Where the work stands: `docs/STATE.md` (injected into every session
through `instructions` in `opencode.json`; update it in the batch
commit, `/handoff` only for a mid-task stop).
This file is the open list only: finished work lives in `CHANGELOG.md`
and git, standing decisions in `docs/POLICIES.md`, and hard-won
QML/toolkit rules in `docs/QML-NOTES.md`. The document map is
`docs/README.md`. The order:

1. The release pass and the real-display checks when the maintainer
   opens a release.
2. Epic and GOG as origins in 2.0: each store origin gets its own ID
   prefix (`epic-`, `gog-`) and records `[store] kind/id`; itch lands
   that origin foundation first.
3. Playnite in 3.0, only if the project supports another operating
   system: its library import, its plugin metadata and its tag mapping.

## Releases

Next release, only when the maintainer opens the subject:

- [ ] Release pass: group the `Unreleased` entries, update the `-git`
  PKGBUILD, `diff -r` against TKSteamLaunch, check package versions,
  confirm `icoextract` and `pefile` ship in the AppImage bundle and run
  `scripts/display-check.sh`. Numbering/tag and signing are the
  maintainer's decision.
- [ ] **Real-display checks.** The last full pass was 2026-12-02; it
  was not repeated for v1.0.0, v1.1.0 or v1.2.0. Run every item in
  `docs/runbooks/real-display-checks.md` before the next release, and
  only when the window, display or theme changes.

## Recurring

- [ ] **Re-audit the environment presets.** Against vendor docs on
  every release tag (Mesa/NVIDIA semantics drift; verify `vblank_mode` /
  `__GL_SYNC_TO_VBLANK` values). Last: 2026-12-04 — the vsync pair
  stands against Mesa's current driconf registry (`vblank_mode`, 0 =
  never) and the 615.71.09 NVIDIA README; both are OpenGL/GLX-only, so
  Vulkan needs its own present mode and the presets carry that in their
  `note`. v1.1.0 and v1.2.0 landed after that audit; re-run it and
  record the date here.

## Refactors

Post-1.0; no behaviour change.

- [ ] **Split the god modules.** `gui/model.py` (~7.9k lines, 475
  functions) and `artwork.py` (~2.2k) hold several domains each: split
  the GUI model into library, metadata, artwork, runtime and
  preferences services, and artwork by function group, without
  changing the public slots. `config.py` (~2.9k) stays whole by
  decision (2026-12-09): `SECTION_KEYS` plus the `asdict` roundtrip
  give it one coherent load/save path, so a split costs coherence for
  little gain; revisit only if a config change starts hurting there,
  and keep the single-source key map intact if it ever lands.
  `launcher.py` stays whole too: stable launch path under the
  stdlib-first invariant.
- [ ] **Type and coverage gates.** Add pyright/mypy incrementally and a
  coverage run with a floor, then tighten both as the split lands.
- [ ] **Audit silent broad excepts.** The launch path's best-effort
  `except Exception` is deliberate; review the GUI/backend silent
  `except Exception: pass` sites and add at least `log.debug` where a
  failure would otherwise be invisible.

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
- [ ] **Global web browser preference.** The browser stays in each game's
  executable field. A `[ui] web_browser` would avoid editing game by
  game.
- [ ] **Web and Java runtime kinds.** HTML and JAR games launch as
  Native; add dedicated runtimes only if the label or fields confuse in
  use.
- [ ] **`.itch.toml` launch actions.** Read multiple actions from the
  optional manifest and offer a picker; no installed game uses it yet.
- [ ] **itch collections as categories.** Map the database
  `collections` into `[general] categories` when a game is added.

## 2.0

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
