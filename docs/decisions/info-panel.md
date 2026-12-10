# Game info panel

Status: landed (2026-12-10).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).
Supersedes §2–3 of `decisions/background-display.md` (the hover
preview); its §1 (the library backdrop) stands.

## Problem

The game's wide art and details were only reachable inside the
settings dialog or as a delayed hover tooltip
(`BackgroundPreviewTip.qml`, 500ms rest) showing nothing but the
picture. Both were passive glances; there was no panel for
"who is this game" without opening the dialog.

## Decision

1. A Kirigami `OverlaySheet` docked at the right edge, nearly full
   height, opened by clicking the Game column (list) or the card
   (cards). The header is the game name in a large heading; the
   body stacks the background art, play statistics, install/prefix
   paths (`contextActions`), artwork status (`artworkPanel`) and
   links (`loadGame`); the footer holds Play/Stop and Configure.
2. The panel is opt-in via `[ui] info_panel` (off by default),
   toggled from the toolbar; the toggle persists like the rest of
   the display preferences. Panel open follows the clicked game, not
   the live selection.
3. `[ui] background_preview` keeps its key and now gates only the
   art inside the panel (Preferences label changed accordingly).
   No config break: the key's meaning changed, its shape did not.
4. The hover tooltip is deleted. The panel replaces it: when the
   panel preference is on, the click that selects a game also opens
   its details, so a passive hover preview would only duplicate it.
5. The sheet is instantiated lazily through a `Loader`: the
   Kirigami `OverlaySheet` template logs binding-loop warnings
   (`implicitHeight`, `shortHeaderMargins`) merely by existing with
   a header, so an eagerly instantiated sheet would pollute every
   session and the warning-free QML tests. The loader spans the
   page (`anchors.fill`) or the template positions the sheet
   against a 0×0 parent.
6. Right-docking overrides the template's centered placement:
   explicit `x`/`y`/`height` bindings (which also break the
   template's implicit-height cycle); width comes from the
   content's `Layout.preferredWidth` (~38% of the window, floor
   40 grid units).

## Consequences

- `BackgroundPreviewTip.qml` and both hover loaders (row and card)
  are gone; the card's `previewEnabled` property went with them.
- The toolbar icons row moved out of Kirigami's `actions`
  machinery into the title row (see `docs/QML-NOTES.md`): header
  overflow there was silently hiding the row.
