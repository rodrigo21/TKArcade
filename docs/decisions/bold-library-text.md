# Bold library text

Status: landed (2026-11-30).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

`[ui] backdrop_bold` ("Bold Text Over Background") bolds the library
text only while the backdrop art is on: `boldLibraryText` was
`libraryBackdrop && backdropBold`. A user who wants heavier text for
legibility without the art cannot get it, and the option disappears
from the effect as soon as the backdrop is disabled.

## Decision

1. The option bolds the library on its own: `boldLibraryText` is
   `backdropBold`, with no dependency on `libraryBackdrop`. It covers
   the list (name, Played, the text columns, status badges) and the
   cards (played/origin lines), the same labels it already bolded.
2. The Preferences label becomes **Bold Library Text** and the tooltip
   "Uses a Heavier Font in the List and Cards."; the checkbox is no
   longer disabled when the backdrop is off.
3. The preference key stays `[ui] backdrop_bold`, so existing configs
   keep their value; no migration and no new key.
4. Headers and the row number gutter keep their own weight
   unconditionally, as before.

## Consequences

- Bold text is a metric-only aid: fixed table columns elide earlier, as
  they already did with the backdrop on.
- Renaming the label while keeping the key is deliberate: the key is
  internal, the label is what the user reads, and a config break for a
  wording change is not worth it.
- The backdrop's own switches (`library_backdrop`, `backdrop_visibility`,
  `background_preview`) are unchanged.
