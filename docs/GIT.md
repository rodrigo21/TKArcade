# Git workflow (single source)

Branch, commit, merge and push rules live here. `AGENTS.md` keeps a
short checklist, `DEVELOPMENT.md` covers tags/releases and
`POLICIES.md` covers packaging exceptions; if any of them disagrees
with this file, this file wins and the other document must be fixed.

This file is ambient (`instructions` in `opencode.json`), so every
session has the rules in context.

## 1. Start

- Read `git status --short` and the recent log before touching git:
  know the branch and every dirty file.
- Never discard uncommitted work (`git reset --hard`,
  `git checkout --`, `git clean -f`); investigate unexpected state or
  ask first.
- The maintainer's `pkgver` churn in
  `packaging/arch/tkarcade-git/PKGBUILD` stays dirty and out of
  commits. Never use `git add -A` or `git add .`: stage explicit paths.
- Multi-file features, GUI/QML work and risky refactors land on a
  short-lived branch off `main` (`git switch -c <theme> main`);
  `main` stays untouched until the change is approved. Trivial fixes
  and docs-only changes may commit on `main`.
- One theme per batch. If the work moves to another area, stop and
  hand it off; start a new session when the context budget calls for
  it (`AGENTS.md`).
- Work branches stay **local** by default. Push one only when the
  hosted CI must validate it before landing (a workflow/CI change or a
  risky change): push the branch, wait for the run, then land and
  delete the remote branch. A pushed branch adds a second run (branch
  and `main`). Docs-only and trivial fixes never need a branch push.

## 2. Commit

- Commit only after the maintainer approves the implemented diff:
  implement, verify, show the diff and wait. An unapproved design is a
  working-tree edit, never a commit to amend later.
- One commit per area/theme. A feature branch may carry several working
  commits; `main` receives exactly one squash commit when it lands.
- Review `git diff` and `git diff --cached` before committing; the
  index must contain only the intended explicit paths.
- Never commit secrets or machine-local data: `.env`, API keys
  (SteamGridDB), user XDG/Steam paths.
- Refresh the venv before a test round and again after committing: the
  editable install reads `src/`, but the version comes from
  `git describe`, so only the post-commit refresh names the new commit.
  Repeat it after any later change.
  `uv pip install --python .venv/bin/python --no-deps --no-build-isolation -e .`
- Message: `type(scope): imperative summary` (Conventional Commits,
  summary under 70 characters), plus a body explaining the *why* when
  it is not obvious.
- The local `commit-msg` hook adds `Co-Authored-By` and `AI-Model:`,
  both naming the models in `.opencode-model` (the tool's name only
  when the file is empty); keep `opencode.json` and `.opencode-model`
  in sync with the models actually used.
- Sign with GPG when pinentry answers (`git commit -S`). Never bypass a
  failing hook or signing check (`--no-verify`, `--no-gpg-sign`).
- User-facing changes get a `CHANGELOG.md` entry under Unreleased, with
  explicit **BREAKING** notes.
- A change that makes a document wrong updates it in the same commit.
  `tests/test_docs.py` enforces the document map and the open-only
  `TODO.md`.

## 3. Land and push

The maintainer's approval of the diff covers the whole landing: the
branch commit, the squash-merge, the branch delete, the venv refresh
and the push run together (steps below). If anything diverges from the
approved diff — scope change, failing check, unexpected dirty state —
stop before pushing and report.

1. `git switch main`.
2. `git merge --squash <branch>` and commit the result as one commit.
3. `git branch -D <branch>`; if the branch exists on the remote,
   `git push origin --delete <branch>`. A squash leaves the branch
   "unmerged" to git, so the delete is expected.
4. Before deleting a feature branch, point the `-git` PKGBUILD pin back
   at `main` (`POLICIES.md`).
5. Refresh the venv again after the merge, so the local build matches
   the landed version.
6. `git push origin main`. Push each batch; never rewrite pushed
   history or tags, and never force-push.

The batch commit already carries `docs/STATE.md`: update it before the
commit and include it in the squash. Do not add a separate
`docs: update the work state` commit for an unchanged landing. Run
`/handoff` and commit its result only when stopping mid-task, or when
the landing changed the recorded state; never amend pushed history, so
a late correction is a new commit.

Then start a new session when the context budget calls for it.

## 4. Tags and releases

Only when the maintainer opens the subject. Tags are `vVER` (annotated,
signed); releases are `VER` with CHANGELOG notes. The release pass also
updates the release PKGBUILD, commits the current `-git` PKGBUILD and
runs the display checks; see `DEVELOPMENT.md` and `POLICIES.md`.

## 5. Handoff state

- `docs/STATE.md` records the branch, whether the tree is clean, what
  landed, verification numbers, the next concrete step and blockers.
  No commit hash (it changes on every commit) and no history.
- PKGBUILD `pkgver` churn is never recorded as work.
- The batch commit carries the updated state; there is no separate
  handoff commit for a normal landing. A `docs: update the work state`
  commit is only for a mid-task stop or a post-landing correction, and
  it is pushed as a new commit, never as an amend.
