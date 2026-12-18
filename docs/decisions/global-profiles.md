# Global profiles

Landing record (2026-12-07). Describes the state when this landed;
current behaviour lives in `GUIDE.md` and `CHANGELOG.md`.

## Decision

Named **global profiles** replace the per-game profile snapshots. A
profile is a preset copied into a game, not a live link: applying it
writes the chosen settings into the game config and records
`[general] profile` as provenance only. Editing a profile never changes
games until **Apply Profile…** runs again.

- Named profiles live in `$XDG_CONFIG_HOME/tkarcade/profiles/<name>.toml`;
  names keep spaces and Unicode, reject path separators, and `Default`
  is reserved.
- **Default** stays `defaults.toml`. It is the base for new games and a
  profile that can be applied; it carries launch behaviour only.
- A profile file is trimmed on save and on load: identity, executable,
  cwd, categories, store, metadata, tags, artwork, notes, the prefix
  block, `fresh_prefix`, winetricks verbs, Ludusavi `name_override`,
  `active_profile`, `profile` and edit locks never enter a profile.
- Six groups: Commands, Performance, System, Runtime, Graphics, Audio.
  Runtime copies only `type`, `tool` and `steam_runtime`; the prefix and
  verbs stay with the game. The environment merges (profile wins on
  equal keys), so game-specific variables survive.

## UI

- **Profiles…** (header and tray) edits Default and the named profiles:
  selector, New, Rename, Delete and Save. Named profiles show the
  runtime choice, graphics and audio; Default keeps the launch-only
  field set.
- **Apply Profile…** in the game window and the context menu applies a
  profile. One game opens a Metadata-style per-field dialog with section
  headers, current/profile columns, changed fields checked and a
  **Show Unchanged Fields** switch. Several games use the six group
  checkboxes.
- The Lutris/Faugus import has a **Profile** selector and the same six
  group checkboxes. The profile seeds each new game before the source
  fields; source fields that have a value win. Games already in the
  library are skipped and stay untouched.

## Removal and migration

- Per-game profiles are gone: `load_effective` returns the live config,
  the profile bar and its menu are removed, imports no longer create
  source profiles, the export excludes profiles, and
  `[ui] show_profile_bar` is gone.
- An old `active_profile` is ignored; the game launches its live config.
  Existing `profiles/<gameid>/` directories are left on disk and are
  picked up by the Removed Games cleanup.
- A SteamTinkerLaunch import now writes the mapped settings to the live
  config. This is a breaking change and is called out in `CHANGELOG.md`.

## Rejected

- **Live inheritance** (a game pointing at a profile read at launch):
  it needs override tracking or read-only inherited fields, and it would
  make one profile edit change every attached game at once. Preset plus
  explicit Apply keeps per-game exceptions (imported prefixes,
  executables) intact.
- **Keeping per-game profiles alongside global ones**: two profile
  concepts in the same UI and import flow.
- **Default carrying runtime/graphics/audio**: dropped (2026-12-18);
  runtime differs per origin and new games keep the explicit choice, so
  Default stays launch behaviour only.
