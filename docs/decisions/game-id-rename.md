# Renaming a local game ID

Status: landed (2026-11-30).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

A local game's ID is created once (`local-<slug>`) and the Game ID field
is read-only. Renaming the game leaves the old ID, and a typo in the
name at creation sticks forever unless the config is edited by hand. The
storage layer already knew how to move a game between IDs for the
legacy migration (`_move_storage`), but nothing exposed it.

## Decision

1. **Manual**: the game context menu gains **Change Game ID…** for local
   games only. The dialog validates `local-<slug>` (lowercase words,
   single dashes), refuses an empty value, a `steam-` prefix, the same
   ID, a taken ID and a running game, then moves the config,
   `general.appid`, profiles, manual/cached artwork, winetricks state,
   the game log and the history records, and pins the prefix as the
   migration does. The renamed game is selected afterwards. A Steam game
   is not offered the action: its ID is derived from the Steam AppID and
   ties Steam's own files to the config.
2. **Automatic**: saving a local game whose name changed also renames
   the ID, but only while the ID still follows the name — the current
   ID equals `local_id_base(old_name)`. A hand-picked ID is never
   touched by later name edits; use the menu action instead. A taken
   target, a running game or an empty slug keeps the old ID and only
   logs the reason; the name still saves.
3. The dialog warns that the config, profiles, artwork, logs and history
   move; Steam shortcuts keep working because a shortcut maps to a local
   config by its executable, not by the ID.
4. `config.rename_game_id(old, new, cfg=None)` is the single entry
   point; `cfg` lets `saveGame` reuse the already-mapped config for the
   automatic rename. It preflights the target and the running record
   before any file moves.
5. The Game ID field stays read-only. `saveFields` selects the returned
   ID and shows "Game ID Changed to …" when an automatic rename happened.

## Consequences

- **Breaking for scripts and shortcuts that pass `--game-id local-…`**:
  after a name edit or a manual change the old ID stops existing. The
  CHANGELOG calls this out. The alternative — a permanent alias table —
  contradicts the no-shims policy.
- Moving storage is best-effort, like the legacy migration: a failure
  after the config moved can leave one artefact under the old ID (the
  helpers log it). The preflight only prevents the common collisions.
- A prefix pinned to the game name stays where it is; the ID change does
  not rename saves.
- The `clean_local_id` shape is enforced, so a hand-typed ID cannot
  reintroduce the old `local-___` / `local-Bad Hero` forms.
