# Multiple settings windows

Status: landed (2026-12-21).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

Only one game settings window existed, modal on the main window. A
player comparing two games had to close one, reopen the list and open
the other; Clone Settings copies a whole config into a configured game,
so it does not replace side-by-side inspection of two drafts.

## Decision

1. Game settings windows are non-modal. The primary `GameSettings`
   declaration stays in `MainPage.qml` for existing callers and tests;
   a `Component` creates an extra `GameSettings` instance when another
   game is opened while the primary is visible.
2. Opening settings for a game that already has a visible window
   focuses that window instead of creating a duplicate. A single
   Global Defaults/Profiles window is kept the same way. Add New/itch
   drafts can use a free window without duplicate detection.
3. Extra windows are tracked in `extraSettings`; their `finished` signal
   removes them from the list, destroys them on the next event-loop turn
   and re-arranges the remaining windows. Main page destruction destroys
   any extras still open.
4. Placement: one window is centered half-screen as before; two windows
   go side by side when `2 * minimumWidth` fits the work area; a narrow
   screen with two windows and any three or more windows use a cascading
   overlap. `GameSettings.tileRect()` is the pure geometry helper.
5. Applying a profile (from any settings window or the context menu)
   reloads every visible settings window whose game is in the applied
   ID list; the Apply Profile dialog is transient on the settings window
   that opened it and still on the main window from the context menu.
6. `settingsOpen()` is true while any settings window is visible.

## Consequences

- Two games can be inspected and edited in parallel; each window keeps
  its own draft, markers and dirty-close prompt.
- `findChild("gameSettings")` and the standalone editor path keep
  working through the primary instance; extra windows live as top-level
  `Window`s with the same object name.
- Non-modal settings let the main library stay interactive while a
  dialog is open; per-window modal confirmations and Apply Profile stay
  modal on their owning window.
- Clone Settings keeps its current whole-config, configured-target
  behaviour; changing it is a separate theme.

## Rejected alternatives

- **Always create every settings window dynamically.** Breaks the
  existing primary object, tests and the Python shortcut lookup.
- **Keep `WindowModal` and add a "new window" action inside the
  settings window.** The main list is needed to choose the second game,
  and a modal parent blocks that path.
- **Allow two windows for the same game.** Concurrent saves would
  race and overwrite each other; focusing the existing window is
  predictable.
- **Force side-by-side below the minimum width.** Each window would
  violate its footer minimum and clip controls; cascade is the fallback.
