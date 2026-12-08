# itch.io game source

Status: implemented (2026-12-08).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

Goal: add itch.io as a game origin like Steam, through **Add Game**. The
itch app is an optional discovery dependency: TKArcade reads its database
read-only, and a configured game launches without the app. There is no
batch import, download, install or update through TKArcade.

## Evidence

- `~/.config/itch/db/butler.db` (Flatpak:
  `~/.var/app/io.itch.itch/config/itch/db/butler.db`) reads with
  `sqlite3` in read-only mode.
- `caves` lists installed items, `games` carries the title/URL and
  `install_locations` the install root. `caves.verdict` is a JSON record
  with `basePath` and `candidates` (`path`, `flavor`, engine data).
- `.itch/receipt.json.gz` inside an install is the fallback when the
  candidate list is empty.
- The app can repeat a `caves` row for the same install; the reader
  dedupes by `game_id`.
- The maintainer's library at landing had 44 games: 38 native, 3 HTML, 1
  Windows and 1 Java; one install had no launch target.

## Decisions

1. **A first-class origin.** `steam.origin()` returns `steam`, `local` or
   `itch`. An itch game gets `itch-<slug>`, where the slug comes from
   `install_folder_name`; collisions get a numeric suffix. The ID is
   fixed like a Steam ID: a name edit never renames it.
2. **The store identity is durable.** `[store] kind = "itch"`,
   `id = <game_id>`, `path = <install root>` and `target = <relative
   launch file>` identify the install for the Add list, repair and
   Browse. A game already in the library is filtered out by store ID.
3. **Add Game only.** A third source, **itch.io Game**, lists installed
   games with a launch target that are not configured yet. Selecting one
   opens the settings prefilled; Save creates the game. Rows without a
   target are disabled.
4. **Managed prefixes by origin.** A managed prefix is
   `<prefix_base>/<origin>/<name>`: `local/` for local games, `itch/` for
   itch, with room for `epic/` and `gog/`. Steam keeps compatdata and an
   imported exact prefix stays untouched.
5. **No `~/.wine`.** A Windows itch game uses `wine` (else `umu`) and a
   managed prefix under `<prefix_base>/itch/`; the prefix is deleted with
   the game like a local one.
6. **Launch mapping stays small.** Native scripts/executables run
   `native`; a Windows `.exe` runs `wine`/`umu`; a `.jar` runs `native`
   with `java -jar`; an HTML game runs `native` with `xdg-open` (or
   `gio open`) and the local entry file. There is no Web or Java runtime
   kind.
7. **HTML is best-effort.** The local file can fail when the game needs
   HTTP or `SharedArrayBuffer`; the target stays editable and the itch
   page URL can be used instead. A server or QtWebEngine is a follow-up.
8. **`.itch.toml` is deferred.** The optional multi-action manifest is
   not read; the database candidate is the target.
9. **Repair on Play.** A missing `path/target` triggers a read of the
   current candidate by store ID. A valid new target updates the launch
   fields and starts; otherwise Play refuses with a message. A target
   that still exists is never overwritten. Browse starts at
   `[store] path`.
10. **The app is not a runtime dependency.** Discovery and repair need
    the database; launching does not. Without the app, Add Game reports
    that the library cannot be read and Local games keep working.

## Prefix migration

A managed local prefix in the old root layout (`<base>/<name>`) moves to
`<base>/local/<name>` on first use:

- only for managed local/itch prefixes;
- only when the old directory exists and the new one does not;
- never while a game is running;
- never when another configuration owns the old path as its exact prefix;
- a failed move keeps the old path in use and logs a warning.

`prefix_target()` falls back to the legacy path when the move did not
happen, so a launch through a Steam shortcut cannot lose saves.
`iter_prefixes()` lists the legacy root and one level of origin
directories, so the picker sees both during the transition.

## Surface

- `src/tkarcade/itch.py`: the reader (GUI/helper-only, stdlib).
- `steam.py`: origin registry, `itch-<slug>` parsing, labels.
- `config.py`: `new_itch_id`, origin-aware prefix paths and the
  migration, `[store] path/target`.
- `gui/model.py`: candidate scan, prefill draft, Play repair, source
  counts.
- `AddDialog.qml` and `GameSettings.qml`: the third source, disabled
  rows, prefilled settings, hidden store fields.
- `main.qml`: the itch.io source row.

## Rejected alternatives

- **An ImportDialog batch page.** The maintainer wants the Steam flow:
  one game at a time from Add Game.
- **Downloading, installing or updating through TKArcade.** It needs
  authenticated itch.io/butler work and duplicates the app.
- **Using `~/.wine`.** Outside the managed base, and forbidden.
- **Web or Java runtime kinds now.** Native mapping covers the launch
  with no new runtime matrix.
- **A local HTTP server or QtWebEngine now.** The local file is the
  chosen first step; the heavier browser is a follow-up.

## Consequences

- Updating a game through the itch app can move the inner version
  folder; Play repairs the target on the next start, or asks for the new
  executable when the database has no candidate.
- The HTML launch is intentionally weaker than the itch app's embedded
  browser; see `TODO.md` for the follow-up.
- The itch database schema is internal. A missing table or column
  degrades to a readable Add Game hint, never a crash.

## Later corrections

- 2026-12-08: the slug for a new ID comes from the game title, not the
  install folder name; the first build used the folder and made
  `itch-rhinestone` from a longer title. Existing IDs that still match
  the old folder formula migrate on the next GUI start, moving the
  config, artwork, logs and managed prefix through `rename_game_id`.
  Change Game ID now accepts `itch-<slug>` too.
