# Dropping the pre-1.0 shims

Status: landed (2026-12-04).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

The pre-1.0 builds carried migration machinery for IDs and prefixes
written by older versions: the `--appid` alias, `--migrate-ids`, an
automatic rename on startup/import/list/validate, numeric cache-key
renames, and folding a Wine prefix left at the base into its game
folder. The compatibility promise starts after 1.0, so those paths only
kept dead code and ambiguous storage alive.

## Decision

1. Remove the `--appid` alias; `--game-id` is the only spelling. The
   private `gui.edit` subprocess flag follows as `--game-id`.
2. Remove `--migrate-ids`, the automatic `migrate_ids()` calls (GUI
   startup, launcher, import/export/list/validate) and the migration-only
   helpers `_planned_id`, `_planned_steam_id` and `migrate_ids()`.
3. Remove the numeric artwork cache-key rename (`migrate_cache_keys()`).
4. Remove `move_legacy_prefix()` and the launch-time prefix fold.
5. Keep the pieces that are not migrations: `canonical_id()` still turns
   a numeric `STEAMAPPID` into `steam-<appid>` (Steam always supplies the
   number that way), `rename_game_id()` still backs Change Game ID, the
   `config_version` newer-file guard stays, and the third-party importers
   still read other tools.
6. A pre-1.0 install must run `--migrate-ids` before upgrading; after
   1.0 it is gone. This is a **BREAKING** change, noted in `CHANGELOG.md`.

## Why

- The 1.0 format is the only format: keeping a second ID shape and a
  second prefix layout doubles every path lookup and hides which shape a
  user actually has.
- Removing the shims makes a numeric config or a base-level prefix fail
  visibly instead of being moved behind the user's back.
- Change Game ID is user data maintenance, not compatibility: it keeps
  its own rename path and tests.

## Rejected alternatives

- **Keep them one more release.** They would have to be maintained
  against the new format with no user left to migrate.
- **Keep a read-only numeric lookup.** A load that accepts an ID the
  rest of the app never writes leaves two vocabularies in every log and
  cache key.
