# Bulk Set Categories and Set Tags

Status: implemented (2026-12-08).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

Goal: the selection menu's Set Categories and Set Tags assign per
checkbox, as Lutris does, instead of writing one list to every selected
game.

## Evidence

**Lutris** (`lutris/gui/config/edit_game_categories.py`) skips an
inconsistent checkbox: a category only some of the selected games carry
is left alone for each game. A checked box adds the category to every
game that lacks it; an unchecked box removes it from every game that has
it.

**The old bulk write.** The picker sent every row with `state > 0`,
partial rows included, and the model replaced the whole list of every
selected game with that union. Opening the dialog and accepting it
untouched already copied one game's category to all the others.

## Decisions

**Three states, three meanings.** A checked row (2) reaches every
selected game, an unchecked row (0) leaves every game that carries it,
and a partial row (1) left untouched keeps each game as it is. Typing a
name turns it into a checked row; clicking a partial box checks it, and
a second click unchecks it.

**The picker sends rows, not names.** `CategoryPicker` accepts with
`picked(rows)` carrying `{name, state, color}`. The single-game pickers
(GameSettings categories and tags) keep their replace path by filtering
`state > 0`; only the two library dialogs read the state.

**The model patches per game.** `applyCategories` and `applyTags` read
the rows, drop the unchecked names from each selected game, append the
checked ones it lacks, normalize and save only when the list changes.
Both keep each game's stored order and spelling; tags are title-cased
and sorted by their normalizer. The replace-based `setCategories` and
`setTags` slots are gone.

**The tags clear confirmation is gone.** An empty pick no longer means
"replace every list with nothing": clearing is the explicit result of
unchecking the rows, so no confirm stands between the user and the
write. A partial tag stays on the games that have it until its box is
checked and unchecked again.

**Categories keep their own normalization.** `normalize_categories`
preserves order and first spelling; it is applied to the rows and to the
result, as before.
