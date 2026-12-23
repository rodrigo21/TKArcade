# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

## Before exploring, read these

- **`GLOSSARY.md`** at the repo root, when it exists.
- **`docs/decisions/`**: frozen landing records that touch the area you're about to work in. Start from `docs/README.md`, which indexes every record.
- **`docs/plans/`**: unapproved designs waiting on a maintainer decision.

If any of these files don't exist, proceed silently. Don't flag their absence and don't suggest creating them upfront. The `@domain-modeling` skill creates `GLOSSARY.md` lazily when the first term is resolved. Do not create `docs/adr/` in this repo: decisions live in `docs/decisions/`.

## Repo rules win

Follow `AGENTS.md`, `docs/GIT.md` and `docs/README.md`. Repo rules override the skills' default document layout and workflow.

- An unapproved design stays in `docs/plans/` with the proposal banner.
- A landed design becomes a `docs/decisions/<slug>.md` record with its landing banner, added to `docs/README.md` in the same change; `tests/test_docs.py` enforces both.
- No tracker issue, design note or skill output overrides the approval rule in `AGENTS.md`.

## File structure

Single-context repo:

```
/
├── GLOSSARY.md
├── docs/
│   ├── decisions/
│   └── plans/
└── src/tkarcade/
```

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in `GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in the glossary yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `@domain-modeling`).

## Flag decision conflicts

If your output contradicts an existing `docs/decisions/` record, surface it explicitly rather than silently overriding:

> _Contradicts `docs/decisions/example.md` (decision), but worth reopening because…_
