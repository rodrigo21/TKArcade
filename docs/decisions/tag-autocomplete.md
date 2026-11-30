# Tag autocomplete

Status: landed (2026-11-30).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

The picker's new-name field deduplicated only by whole name, case
insensitively (`addTyped`). A name the user half-remembered was retyped
by hand, so a near-duplicate spelling became a second store entry that
only the tag manager could merge. The filter field searches the
existing names but cannot be used while typing a new one, and the
minimum-size dialog shows few rows at once.

## Decision

1. Typing in `CategoryPicker`'s new-name field opens a list of the
   picker rows whose lowercase name contains the typed text. The source
   is `catRows` — the game's checked names first, then the global store
   — never a provider call or a second read of the store.
2. Checked rows are left out: the list already shows them. A partially
   checked row (the bulk pickers' mixed state) is offered and accepting
   it marks it fully checked. The list is capped at six rows and carries
   no scroll bar; the query narrows it.
3. The field keeps its comma-separated input. A comma closes the list:
   a suggestion would have to rewrite one segment of the field, so
   multi-name typing stays manual.
4. Accepting a suggestion checks that row with the store's casing,
   clears the field, reveals the row and closes the list. It never
   writes the store or the config: Save still persists the picker's
   result.
5. Keyboard: Up/Down move the highlight, Enter accepts the highlighted
   name while the list is open (otherwise it stays the dialog's OK), Esc
   closes only the list. The window's Escape filter ignores a visible
   popup, and the list never takes focus, so the field owns those keys.
6. The popup's `parent` is the field itself, so `x`/`y` stay field-local:
   a `mapToItem()` binding reads (0,0) before the layout pass and never
   re-evaluates (`docs/QML-NOTES.md`). It opens above the field (the
   footer is below), sizes itself from its widest row, is capped by the
   window width and never takes focus, so typing continues.
7. One shared component, so the game's tags, the Search Data Tags row,
   the details and library category pickers and the bulk Set Tags picker
   all gain the behaviour. The tag manager's rename field is not
   covered.

## Consequences

- A name that no row matches is still typed by hand; the list only
  offers what the picker already knows.
- Casing comes from the store: the typed casing of an accepted name is
  discarded, matching `addTyped`'s existing rule.
- The popup is attached to the field (its parent), so it moves with the
  dialog; its width is capped by the window, not by the screen.
- A store name that matches but is already checked cannot be suggested;
  unchecking it in the list is the only way back.
