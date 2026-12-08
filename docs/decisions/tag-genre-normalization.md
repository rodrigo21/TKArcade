# Tag and Genre normalization

Status: landed (2026-12-08).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

Provider vocabularies disagree on casing: VNDB sends lowercase tag
names, Steam and IGDB mix title and sentence case, and a manually typed
name could duplicate a stored one with another casing. The same name
could therefore appear twice in the picker and the filter, and a game
opened with the provider's order was not stable between downloads. The
Genre field had the same problem: it is a `; `-joined list, but its
parts arrived in provider order and with the provider's casing.

## Decision

1. One canonical form for every tag name: trim, collapse whitespace,
   uppercase the first letter of each word and leave the rest intact.
   `female protagonist` becomes `Female Protagonist`, `RPG` stays `RPG`
   and `co-op` stays `Co-op`.
2. Names that differ only by case are one tag. The first spelling in
   the list wins; the canonical form is applied before the comparison.
3. The tag list is sorted case-insensitively. This applies to the
   game's `[metadata] tags`, the global `tags.toml` store, the Details
   picker, the library column and the tag filter.
4. Genre is the same list behind a `; ` join: split on `;`, or on `,`
   for older comma-only data, canonicalize and sort the parts, then join
   with `; `. The empty string stays empty.
5. Normalization runs at every boundary: config load and serialization,
   Details Apply, bulk Set Tags, the tag manager's rename/delete, the
   store read/write, the saved tag filter and every provider payload
   read from or written to the metadata cache. Existing configs show the
   canonical values on load and persist them on the next save.
6. Tag colors are keyed by the canonical name. A color stored under an
   older casing is re-keyed by the next store write.

## Rationale

- The provider's order carries relevance (VNDB returns its strongest
  tags first), but the list is a user-owned vocabulary after it lands;
  a stable alphabetical order is easier to scan and compare.
- Keeping the rest of a word intact preserves the acronyms users care
  about (`RPG`, `FPS`, `LGBTQ+`) without a maintained allowlist.
- Deduping case-insensitively is already the store and filter rule; the
  canonical form closes the remaining gap between a game and the store.

## Consequences

- The provider's tag order is not shown after normalization; the
  rating floor still chooses which VNDB tags enter the list.
- A lowercase acronym with no uppercase sibling becomes title case
  (`rpg` -> `Rpg`); an uppercase spelling already on the list wins the
  case-insensitive merge.
- Configs keep their old spelling on disk until their next save; an
  export copies the file as it is, and the import normalizes it on read.
- Genre values with a comma inside one name remain ambiguous in the
  legacy comma-only form; the `;` form avoids that.
