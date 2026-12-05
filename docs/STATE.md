# Current state

Ambient instruction: `opencode.json` lists this file, `docs/README.md`
(the document map) and `docs/GIT.md` (git rules) under `instructions`,
so every session reads them without being asked. Keep it short and
factual — history lives in `CHANGELOG.md` and git, deferred work in
`TODO.md`, document roles in `docs/README.md`. Update it in the batch
commit; run `/handoff` only when stopping mid-task.

- Branch: `main`, pushed, clean. The release-time `-git` PKGBUILD is
  committed; no maintainer churn is left in the tree.
- Landed: one hundred and twenty batches. The latest: `v1.0.0` is
  tagged and pushed, with the grouped changelog and the stable Arch
  package added after the tag (its tarball checksum). Before it: local
  shortcuts follow renames/removals; the shortcut dialog, log viewer,
  selected exports and accessibility names.
- Verified: `scripts/check.sh --qml` (899 passed) on the release diff;
  ruff clean; venv refreshed at `1.0.0.post1.dev0`. Hosted CI covers
  lint plus the non-GUI suite on 3.12 and 3.14.
- Next: the maintainer builds the stable package and AppImage, runs the
  display checks and publishes the GitHub release. Every real-display
  check passed 2026-12-02; re-run the runbook before publishing.
  Playnite is parked for 3.0, only if another operating system is
  supported. Epic/GOG is 2.0, and so is the IGDB per-user credential
  review.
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
- Local: an earlier `makepkg -f` left a package at r810 in
  `~/Curioso/Packages/makepkg/Packages/`; nothing is installed, and the
  installed app stays at r799.
- Open decisions: none block the next theme.
  `docs/plans/epic-gog-sources.md` is parked for 2.0 with its own four
  decisions (scope, discovery, launch, import UI).
- Nothing blocking.
