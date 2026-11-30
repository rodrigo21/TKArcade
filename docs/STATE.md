# Current state

Ambient instruction: `opencode.json` lists this file, `docs/README.md`
(the document map) and `docs/GIT.md` (git rules) under `instructions`,
so every session reads them without being asked. Keep it short and
factual — history lives in `CHANGELOG.md` and git, deferred work in
`TODO.md`, document roles in `docs/README.md`. Refresh it with
`/handoff` before stopping mid-task.

- Branch: `main`, pushed, clean. The working tree carries only the
  maintainer's `pkgver` churn in
  `packaging/arch/tkarcade-git/PKGBUILD`, never committed.
- Landed: ninety batches. The latest: the library keeps two views; the
  list switches between square icons and the banner art behind the name
  in the Game column (8u rows), Cards take 2–6 exact columns (four by
  default) with uncropped 2:3 covers, and the view state persists in
  `[ui]`; `backdrop_bold` now bolds the library without the backdrop,
  under "Bold Library Text". The Icons view and Ctrl+3 are gone.
- Verified: `scripts/check.sh --qml` (893 passed, 3 skipped) on the
  landed diff; the offscreen screenshots covered the banner rows, the
  180 px View popup, the uniform cards and the standalone bold in
  `org.kde.desktop` and Fusion. The venv was refreshed after the push.
- Next: the 1.0 gate waits on the maintainer's release call (visual
  pass, shim removal, translations, release pass). On the real display,
  check the backdrop blur, the **Release Cover** row for a VNDB game
  with a release pick, and the long combos in the large windows (Wine,
  Proton, DXVK, vkd3d, language, release), which share the window height
  and were not opened one by one. Playnite is parked for 3.0, only if
  another operating system is supported. Epic/GOG is 2.0, and so is the
  IGDB per-user credential review.
- Deferred: the audit's #15 (launch parse) and #19 (role constants) in
  `TODO.md`; tag display polish is manual order only now, if use shows
  the need (chips dropped, colors landed).
- The Proton default is a dialog preselection only: a Steam game
  launches with Steam's own compat choice, and the manager says so.
- Process: the maintainer's rule (2026-11-06) is in `AGENTS.md` — no
  checks while iterating, one verification pass on the approved diff.
  The venv is the only build under test: refresh it before a test round
  and after every commit and merge (`docs/GIT.md`); the agent never
  installs the app on the system (no `makepkg -i`, `pacman -U`, writes
  under `/usr`). Package builds belong to the maintainer. Translations
  stay suspended (English-only new strings) until the 1.0 pass restores
  the catalog.
- Local: an earlier `makepkg -f` left a package at r810 in
  `~/Curioso/Packages/makepkg/Packages/`; nothing is installed, and the
  installed app stays at r799.
- Open decisions: none block the next theme.
  `docs/plans/epic-gog-sources.md` is parked for 2.0 with its own four
  decisions (scope, discovery, launch, import UI).
- Nothing blocking.
