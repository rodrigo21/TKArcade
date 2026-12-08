# Current state

Ambient instruction: `opencode.json` lists this file, `docs/README.md`
(the document map) and `docs/GIT.md` (git rules) under `instructions`,
so every session reads them without being asked. Keep it short and
factual — history lives in `CHANGELOG.md` and git, deferred work in
`TODO.md`, document roles in `docs/README.md`. Update it in the batch
commit; run `/handoff` only when stopping mid-task.

- Branch: `main`, clean; the batch is committed and awaits the push.
  The release-time `-git` PKGBUILD is committed; no maintainer churn is
  left in the tree.
- Landed: one hundred and forty-six batches. The latest: the import name
  suffixes (a free-form `[version]` and every trailing `(...)` state tag)
  and the import list showing the source's full title. Before it: the
  v1.1.0 release (deps floors, changelog Highlights, signed tag, stable
  PKGBUILD, AppImage). Before it: audit lot D and the audit's main
  batches; the whole audit is closed. #11 was dropped because the network
  probe is already cached.
- Verified: `scripts/check.sh --qml` (937 passed, no batch aborted) on
  the import diff; the release-prep fast suite passed; the AppImage 1.1.0
  answered `--version` and `--dry-run`. Ruff clean; catalogs 1141
  finished. Venv refreshed after the commit. Hosted CI covers lint plus
  the non-GUI suite on 3.12 and 3.14.
- Next: push the batch, then the `tkarcade-git` rebuild (the local
  package is still the r895 1.0 build; its `pkgver` bump is committed
  when that build runs). The Default carrying Runtime/Graphics/Audio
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
  under `/usr`). Package builds belong to the maintainer. Translations
  are active: new strings need a pt_BR entry and `tests/test_i18n.py`
  must stay green.
- Local: the stable package `tkarcade` 1.1.0 is installed (it replaced
  1.0.0; no `tkarcade-git` package). The v1.1.0 AppImage is
  `packaging/appimage/dist/TKArcade-1.1.0.AppImage` (the 1.0.0 local
  bundle was replaced; its asset stays on GitHub). The v1.1.0 GitHub
  release is public with the package
  (`tkarcade-1.1.0-1-any.pkg.tar.zst`) and the AppImage.
- Open decisions: none block the next theme.
  `docs/plans/epic-gog-sources.md` is parked for 2.0 with its own four
  decisions (scope, discovery, launch, import UI).
- Nothing blocking.
