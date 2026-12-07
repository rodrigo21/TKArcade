# Current state

Ambient instruction: `opencode.json` lists this file, `docs/README.md`
(the document map) and `docs/GIT.md` (git rules) under `instructions`,
so every session reads them without being asked. Keep it short and
factual — history lives in `CHANGELOG.md` and git, deferred work in
`TODO.md`, document roles in `docs/README.md`. Update it in the batch
commit; run `/handoff` only when stopping mid-task.

- Branch: `main`, pushed, clean. The release-time `-git` PKGBUILD is
  committed; no maintainer churn is left in the tree.
- Landed: one hundred and thirty-three batches. The latest: the security
  batch (a cancelled Export/Import picker no longer arms the next
  Browse, a late Fetch Artwork answer is ignored, the download mirror
  needs a sha256 digest and the bytes must match the release size and
  stay on https, an import backs up the global stores). Before it: the
  data-safety batch and the profiles work with its audit fixes.
- Verified: `scripts/check.sh --qml` (912 passed) on this diff; ruff
  clean; catalogs 1141 finished. Venv refreshed after the commit and
  after the merge. Hosted CI covers lint plus the non-GUI suite on 3.12
  and 3.14.
- Next: the audit batches 3–6 (artwork, metadata, GUI threads, QML) in
  new sessions. The Default carrying Runtime/Graphics/Audio stays a
  `TODO.md` item. Playnite is parked for 3.0, only if another operating
  system is supported; Epic/GOG is 2.0.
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
