# Current state

Ambient instruction: `opencode.json` lists this file, `docs/README.md`
(the document map) and `docs/GIT.md` (git rules) under `instructions`,
so every session reads them without being asked. Keep it short and
factual — history lives in `CHANGELOG.md` and git, deferred work in
`TODO.md`, document roles in `docs/README.md`. Update it in the batch
commit; run `/handoff` only when stopping mid-task.

- Branch: `main`, pushed, clean. The release-time `-git` PKGBUILD is
  committed; no maintainer churn is left in the tree.
- Landed: one hundred and twenty-seven batches. The latest: **Apply
  Profile…** copies a global profile into a game from the game window
  and the context menu; one game gets the per-field dialog (changed
  fields checked), several get the six group checkboxes. Before it: the
  Profiles window and the import profile selection.
- Verified: `scripts/check.sh --qml` (908 passed) on this diff; ruff
  clean; catalogs 1151 finished. Venv refreshed at `1.0.0.post7.dev0`.
  Hosted CI covers lint plus the non-GUI suite on 3.12 and 3.14.
- Next: batch 5 of `plans/global-profiles.md`: remove the per-game
  profiles (profile bar, `active_profile` launch path, import-created
  profiles, export/cleanup) and land the migration/docs. Playnite is
  parked for 3.0, only if another operating system is supported;
  Epic/GOG is 2.0.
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
  under `/usr`). Package builds belong to the maintainer. Translations
  are active: new strings need a pt_BR entry and `tests/test_i18n.py`
  must stay green.
- Local: the maintainer installed `tkarcade` 1.0.0 from the stable
  package; the release AppImage is
  `packaging/appimage/dist/TKArcade-1.0.0.AppImage`.
- Open decisions: none block the next theme.
  `docs/plans/epic-gog-sources.md` is parked for 2.0 with its own four
  decisions (scope, discovery, launch, import UI).
- Nothing blocking.
