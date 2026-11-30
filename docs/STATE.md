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
- Landed: ninety-one batches. The latest: a local game's ID follows
  the name while it matches the old slug, the context menu's **Change
  Game ID…** and an unlocked Game ID field rename it by hand (config,
  profiles, artwork, logs, history move), and the Game ID and Game Name
  rows start behind closed padlocks (`[general] edit_unlocked`); a
  locked ID blocks the automatic rename. Before it: the two library
  views.
- Verified: `scripts/check.sh --qml` (895 passed, 3 skipped) on the
  landed diff; `ruff` clean. The venv was refreshed after the push.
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
