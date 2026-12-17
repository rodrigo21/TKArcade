# Web browser preference

Status: landed (2026-12-17).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

An itch.io HTML game stores xdg-open (or gio open) in its executable
field. Choosing another browser means editing each game after Add Game,
and the choice is not shared between games.

## Decision

1. `[ui] web_browser` (Preferences → Runtime → Web Browser) holds a
   browser command or executable path. The value is trimmed on load and
   save; empty keeps the system opener (`xdg-open`, then `gio open`).
2. The preference is resolved when the itch.io mapping is built: the Add
   Game draft and the missing-target repair fill the executable with the
   configured browser and pass the local HTML file as its argument. A
   configured command that cannot be resolved becomes the game's problem
   instead of falling back silently.
3. Existing game configs keep their executable and arguments. Editing a
   game's executable field still overrides the preference for that game.
4. The value is a single executable command or path, not a command line
   with arguments.

## Rejected alternatives

- **Launch-time override of every existing game.** The launcher would
  have to guess whether the stored executable is the system opener or a
  deliberate per-game choice.
- **A browser command line with arguments.** The launch mapping stores
  one executable plus quoted arguments; splitting a user command line
  adds quoting rules and failure modes for no current need.
