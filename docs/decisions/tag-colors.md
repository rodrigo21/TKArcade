# Tag colors

Status: landed (2026-11-30).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

Every tag looked the same in the two places that list them side by
side — the top-bar filter popup and the picker — so a long store was
read name by name, and a tag's role (finished, co-op, genre) was not
visible at a glance. Tags are user-owned names; nothing carried any
visual identity.

## Decision

1. Colors live in `tags.toml` next to the names:
   `[tags] colors = { "Name" = "#rrggbb" }`. `normalize_color` accepts
   `#rrggbb` only (lowercase); anything else means no color.
   `save_tags(names, colors=None)` keeps the table on every existing
   caller and drops entries for names no longer stored.
2. The palette is fixed, eight Breeze tones (`#1d99f3`, `#1cdc9a`,
   `#fdbc4b`, `#f67400`, `#da4453`, `#e93c8c`, `#9b59b6`, `#7f8c8d`)
   plus "no color". No arbitrary color picker: the tones read as dots
   on both themes and keep the dialog simple.
3. The tag manager owns the choice: each row starts with a dot button,
   filled when the tag has a color and a hollow ring when it does not,
   which opens a 3×3 swatch popup. The other surfaces only display:
   the filter popup rows and the tag picker's rows get a small dot
   before the name, and the picker opts in with `showColors` so the
   category pickers keep their layout.
4. The Details summary button and the library's Tags column keep the
   theme text color: the desktop `Button` paints its whole label, so
   coloring one tag among several is not possible without chips, and a
   color never carries meaning on its own (the name always stays).
5. Lifecycle: `renameTag` moves the color; a merge keeps the target's
   color and inherits the old one only when the target has none;
   `deleteTag` and `pruneTags` drop the entry. `setTagColor` never
   refreshes the library (colors never filter or sort).
6. Export and import already copy `tags.toml`, so colors travel with
   the store; no separate file or schema version.

## Consequences

- Colors are not visible where the tags are read most (Details and the
  library column). That follows from dropping chips.
- A tag with no color shows no dot in the picker and the filter popup,
  and a hollow ring only where the color can be set (the manager).
- The palette is not configurable; adding a tone is a code change.
- A hand-edited `tags.toml` may use a `[tags.colors]` table instead of
  the inline table; both read the same and the next save writes the
  inline form.
