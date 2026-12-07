# Plan: global profiles

Status: proposal, not approved. The maintainer approved the design on
2026-12-07; implementation is pending. When it lands this becomes
`docs/decisions/global-profiles.md` with a landing banner and this file
is deleted.

## Goal

Replace the per-game profile snapshots with named **global profiles**:
one preset shared by any number of games, applied as a copy. The
motivation is importing a Lutris library with 200+ games: pick a profile
during the import and every new game arrives configured instead of being
set up by hand.

Global Defaults becomes the **Default** profile, used as the base when a
game is created or a profile is applied. Default stays launch-behaviour
only for now (see `TODO.md`, "Profiles").

## Model

- **Preset, not a live link.** Applying a profile copies the selected
  groups into the game config. Editing the profile does not touch games
  already applied; **Apply Profile…** reapplies it.
- The game stores `[general] profile = "<name>"` as provenance for the
  Reapply dialog only. The launcher never reads the profile.
- Default remains `defaults.toml`; named profiles live in
  `profiles/<name>.toml`. `Default` is reserved.
- A profile file is trimmed on save and on load: identity, executable,
  cwd, categories, store, metadata, tags, artwork, notes, the prefix
  block, `fresh_prefix`, winetricks verbs, Ludusavi `name_override`,
  `active_profile`, `profile` and edit locks never enter a profile.
- Applying a profile copies only the selected groups; the environment
  merges (profile wins on equal keys), so game-specific variables
  survive. Runtime copies `type`, `tool` and `steam_runtime` only.

## Groups

1. **Commands** — env, pre/post, `show_menu`/`menu_timeout`,
   `launch_args`, `custom_prefix`.
2. **Performance** — GameMode, Gamescope, MangoHud, RT upscale, debug.
3. **System** — display, notifications, idle inhibit, network
   isolation, night light, Ludusavi (without `name_override`).
4. **Runtime** — runtime type, tool and Steam runtime.
5. **Graphics** — DXVK and vkd3d-proton with their versions.
6. **Audio** — output sink.

## UI

- The header and tray **Global Defaults** entries become **Profiles…**
  with a new icon (`bookmarks`, fallback `document-properties`).
- The Profiles window keeps the Global Defaults layout and adds a
  profile row: `Profile: [Default ▾] [New…] [Rename…] [Delete]`.
  Saving writes the selected profile; Default cannot be renamed or
  deleted.
- The old per-game profile bar is removed. The game window instead
  shows the last applied profile with an **Apply Profile…** button; the
  game context menu has the same action for one or several games.
- Applying to **one** game opens a Metadata-style dialog: sections,
  current value, profile value, one checkbox per field, "Select all" per
  section, unchanged rows dimmed and unchecked, "Show unchanged"
  reveals them. Applying to **several** games uses group checkboxes
  only, because current values differ per game.
- The import dialog gets a **Profile:** selector and group checkboxes
  (all checked by default). The profile is applied before the
  Lutris/Faugus mapping, so source fields (exact prefix, executable,
  environment) still win. Games already in the library stay untouched,
  and the old per-source `lutris`/`faugus` profiles are no longer
  created.

## Migration

- Per-game profile code is removed: `load_effective`, the profile bar,
  import-created profiles, export of `profiles/<gameid>/`, and the
  `show_profile_bar` preference.
- An old `active_profile` is ignored; the launcher logs a warning when
  it is set. Old profile files are left on disk and can be cleaned as
  leftovers; nothing is deleted automatically.
- Rename updates the provenance markers across configs; delete clears
  them. A stale marker never breaks a launch.
- This is a breaking change and is called out as **BREAKING** in
  `CHANGELOG.md`.

## Delivery

Five approval-sized batches:

1. Global profile storage, trim, group application, rename markers and
   the provenance key (landed first).
2. Profiles window: selector, New/Rename/Delete, save path, screenshot.
3. Import: profile selector and group checkboxes.
4. Apply/Reapply: detailed single-game dialog, group dialog for many.
5. Remove per-game profiles, migration, cleanup, export and docs.

## Open

- Default carrying Runtime/Graphics/Audio is deferred to `TODO.md`.
- The detailed apply dialog shows only differing fields checked by
  default.
