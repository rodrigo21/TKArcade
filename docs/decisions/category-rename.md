# Category rename

Status: landed (2026-11-30).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

Categories could be edited (icon and games) and deleted, but only from
inside `CategoryEditorDialog`, one row deep in the manager, and the
name itself was fixed. A misspelling or an abandoned name therefore
stayed forever unless the whole category was deleted and recreated on
every game. `renameTag` already solved the same problem for tags, with
a merge when the target exists; categories had no equivalent.

## Decision

1. `renameCategory(old, new)` mirrors `renameTag`: it normalizes both
   names, rewrites `[general] categories` on every config carrying the
   old name (case insensitively), saves the store and refreshes, and a
   game carrying both names ends up with the target once.
2. A plain rename keeps the old category's icon. A merge into an
   existing name keeps the target's casing and icon and drops the old
   entry; the store alone would not be enough because `refresh()`
   registers every name found on a config.
3. Guards match the tag manager: an empty or unknown old name, an empty
   new name and the same name each answer a message without writing.
   Case-only differences count as the same category.
4. The manager row owns the maintenance actions: **Edit** (icon and
   games), **Rename** and **Delete**. The editor loses its Delete row,
   so there is one maintenance point and one confirmation. Rename opens
   a small prompt prefilled with the current name; Delete names the
   game count in its question.
5. `deleteCategory` answers the number of games it stripped the name
   from, and the manager shows each action's message like the tag
   manager does.
6. The manager width follows its longest row up to half the screen,
   because three buttons plus a name no longer fit the fixed 24 grid
   units.

## Consequences

- A merge discards the old icon; the target is the surviving entity.
- Deleting from the manager and deleting from the editor are the same
  operation, so the editor's button was removed rather than kept in two
  places.
- The opened editor keeps its snapshot of the games; a rename happens
  in the manager only, so an editor window never edits a stale name.
- Any caller comparing the old `Deleted X.` message breaks; only the
  model tests did.
