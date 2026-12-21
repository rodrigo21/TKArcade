# Unsaved-changes prompts

Status: landed (2026-12-21).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

The game settings and Preferences windows keep edits in a form draft
until Save, but Cancel, Escape and the window close button discarded
the draft without asking. Several actions (Reset to Global Defaults,
Apply Profile, the Wine/Proton managers and Re-encode) write at once,
so after closing and reopening some edits survived and others did not.

## Decision

1. Both windows compare the current draft with the state loaded (or
   last saved). The game window includes the Default template; the
   Preferences snapshot leaves out the Wine/Proton keys the manager
   dialogs persist as they act.
2. Closing through Cancel, Escape or the window close button with
   unsaved changes opens the shared `ConfirmDialog.askUnsaved` prompt:
   **Save** (default, Enter), **Discard** and **Cancel**.
3. Save writes and closes; a validation or save error closes only the
   prompt and keeps the window open with the draft and error shown.
   Discard closes without writing; Cancel returns to the window.
4. A clean close (or a close after Save) closes directly. The
   standalone editor keeps reporting `saved` or `cancelled` to the
   launcher, including the prompt's Save and Discard choices.
5. Actions that persist immediately stay immediate: Reset, Apply
   Profile, the Wine/Proton managers and Re-encode. Discard only drops
   the form draft; it cannot undo an action that already wrote.
6. Both dialogs compare the draft with the clean baseline per field:
   a changed field shows a `● ` marker before its label, checkbox text
   or group title (Environment Variables, Links, Notes). Reverting to
   the loaded value removes it; Save, Apply Profile, Reset and reopening
   clear it. Derived or read-only rows carry no marker. Reset to
   Factory Defaults remains dirty because it changes the draft without
   marking the baseline clean.

## Rejected alternatives

- **Auto-save on close.** An accidental close would persist invalid or
  unwanted edits, and Cancel would stop meaning discard.
- **Keep silent discard.** The current inconsistency between immediate
  actions and draft fields remains surprising.
- **Make every field apply immediately.** A separate structural change
  with more partial states and no Save review step.
- **A separate unsaved-changes window.** `ConfirmDialog` already owns
  the Save third button and the shell's modal confirmation shape.
