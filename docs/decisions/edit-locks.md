# Identity edit locks

Status: landed (2026-11-30).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

The Game ID and Game Name are the two fields that move files: a name
edit can rewrite a local game's ID, config, profiles, artwork, logs and
history (see `game-id-rename.md`). They were plain text fields, so a
stray keystroke could rename a game and move its storage. The metadata
locks protect values against Download Metadata, not against typing, and
`steam_appid` is deliberately unlocked as identity.

## Decision

1. `[general] edit_unlocked` is a CSV of the identity fields that are
   **unlocked** for editing. `EDIT_UNLOCKABLE_FIELDS` is `("id",
   "name")`. An empty value means both are locked, which is the default
   for new and existing configs; the list stores the exceptions so the
   default needs no migration.
2. The Details tab's Game ID and Game Name rows end with an
   `EditLockButton` (`settingsEditLockId` / `settingsEditLockName`),
   closed by default. The tooltip says "Locked; Click to Edit" or
   "Unlocked; Click to Lock". A Steam game shows no lock: its name is
   Steam's and its ID derives from the AppID.
3. A locked field is read-only; a new game starts open so its name can
   be typed (the ID field is hidden until the first save), and the saved
   config closes both locks.
4. An unlocked Game ID is edited directly in the field; Save applies the
   rename first, then writes the other fields under the new ID, reusing
   `renameGameId`. A validation error keeps the window open.
5. The automatic rename that follows a name edit passes `_auto_id` from
   the form: a locked ID blocks it, so editing the name moves the ID
   only when the ID is unlocked too. The menu's **Change Game ID…** is
   an explicit action and is not gated by the lock.
6. Locks are part of the form draft: Save persists them, Cancel drops
   them, like the metadata locks; a profile carries its own copy.

## Consequences

- Unlocking is one click per field; the default protects the storage
  moves without hiding the field.
- A name edit with the ID locked changes only the name (and no files
  move), which is the safe default.
- Hand-edited configs can set `edit_unlocked = "id,name"`; unknown
  names are dropped on load.
- The identity locks and the metadata locks are separate lists with
  separate tooltips; the "lock all metadata" title button does not
  touch them.
