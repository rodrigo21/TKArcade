# Current state

Ambient instruction: `opencode.json` lists this file, `docs/README.md`
(the document map) and `docs/GIT.md` (git rules) under `instructions`,
so every session reads them without being asked. Keep it short and
factual — history lives in `CHANGELOG.md` and git, deferred work in
`TODO.md`, document roles in `docs/README.md`. Update it in the batch
commit; run `/handoff` only when stopping mid-task.

- Branch: `main`; v1.3.0 is released and pushed; the tree is clean.
- Released: `v1.3.0` (2026-12-08), signed tag and public GitHub release
  with the stable package and `TKArcade-1.3.0.AppImage`.
- Landed: one hundred and fifty-two batches. The latest: itch.io IDs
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
- Verified: `scripts/check.sh --qml` (963 passed) on the itch fix diff;
  both `makepkg` `check()` runs passed the same suite; the AppImage
  reports `1.3.0`. `pytest tests/test_docs.py tests/test_i18n.py` (10
  passed) after the decision note. Ruff and formatting clean. Venv
  refreshed after the branch and merge commits and after the release.
  Hosted CI covers lint plus the non-GUI suite on 3.12 and 3.14.
- Next: test the real Add Game list, launch one native and one Windows
  itch.io game, and confirm the local prefix migration.
  No batch is in flight. The Default carrying Runtime/Graphics/Audio
  stays a `TODO.md` item. Playnite is parked for 3.0, only if another
  operating system is supported; Epic/GOG is 2.0.
- Deferred: the audit's #15 (launch parse) has no description in the
  repository and is dropped. #19 (role constants): the `ROLE_NAMES`
  drift was fixed; the single-table refactor is the TODO item. Tag
  display polish is manual order only now, if use shows the need (chips
  dropped, colors landed).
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
- Local: the stable package `tkarcade` 1.1.0 is installed (it replaced
  1.0.0; no `tkarcade-git` package). The 1.3.0 builds sit in
  `/home/rodrigo/Curioso/Packages/makepkg/Packages` (`tkarcade`
  `1.3.0-1` and `tkarcade-git` `1.3.0.r0.g50f55db-1`), not installed.
  The v1.3.0 AppImage is `packaging/appimage/dist/TKArcade-1.3.0.AppImage`
  (the 1.2.0 local bundle was replaced; its asset stays on GitHub). The
  v1.3.0 GitHub release is public with the package
  (`tkarcade-1.3.0-1-any.pkg.tar.zst`) and the AppImage.
- Open decisions: none block the next theme.
  `docs/plans/epic-gog-sources.md` is parked for 2.0 with its own four
  decisions (scope, discovery, launch, import UI).
- Nothing blocking.
