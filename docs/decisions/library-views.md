# Library views

Status: landed (2026-11-30).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

`Kirigami.CardsLayout` defaults to `maximumColumns: 2` and the page never
overrode it, so the cards view showed two cards per row on every screen;
the card's own 18 grid unit cap left most of a wide window empty. The
icons view scaled the game icon (often a 32 px Steam client icon or a
generic fallback) up to 192 px, which read as blurry decoration next to
the cards. The list showed only the square icon, while Lutris shows the
wide banner per row.

## Decision

1. Two views: the list and the cards. The Icons view, its
   `GameIconDelegate`, its grid keyboard navigation and its zoom are
   removed; `cycleView()` toggles list and cards, and the shortcuts are
   Ctrl+1 (List) and Ctrl+2 (Cards), with Ctrl+3 retired.
2. The list art is chosen in the View menu's slider, with two
   positions: **Icon** (the square 32 px slot, 2 grid unit rows) and
   **Banner** (the wide art as the Game column's background, 8 grid
   unit rows). In banner mode the Game cell paints the image at its own
   2.14:1 proportion (height × 2.14, `PreserveAspectFit`) and clipped at
   the column edge; the name starts over the art and continues into the
   plain column area, and a scrim covers only the banner area so the
   text stays readable. The other columns keep the plain row
   background. A game without banner art keeps the plain row and the
   uniform row height. The view state persists in `[ui]`
   (`library_view`, `list_art`, `card_columns`), saved as it changes and
   not through the Preferences dialog. A selected banner row shows the
   art under a translucent highlight (40%) and keeps the theme text
   color, instead of the solid highlight and its inverse text color.
3. The model exposes `gameBanner` (`artmod.resolve(appid, "banner",
   artwork_appid)`: manual banner, downloaded cache or Steam's landscape
   header), separate from `gameCover`.
4. The cards use a virtualized `GridView` (`model: gameFilter`,
   `cellWidth`/`cellHeight` from `cardColumns`) instead of a
   `GridLayout`/`Repeater`: only the visible cards exist and decode
   their art, and the exact column count comes from the cell width. The
   View menu's slider is "Cards per Row", 2 to 6, four by default; cards
   fill their column and no longer carry the 18 grid unit cap. Every
   cover uses the same 2:3 frame (`banner.height: width * 1.5`) and
   keeps its own proportion with `PreserveAspectFit`, so the rows stay
   even and a cover of another proportion letterboxes instead of being
   cropped; the art decodes at about twice its displayed width, never at
   the stored resolution, so a large library does not keep hundreds of
   full-size covers in memory.
5. One slider, contextual to the view: `Icon`/`Banner` in the list and
   the column count in the cards; its label and value follow
   `viewMode`. The View popup has a fixed width, so the slider's
   implicit width cannot widen it. The slider writes through `onMoved`
   and re-reads the page state when the popup opens or the view changes,
   because a QML binding on `value` is severed by dragging.

## Consequences

- At 1440 with 1.5 scale (960 logical px) the default four columns give
  cards of about 226 logical px; a docked drawer narrows the content and
  the user raises the count to 3 if it feels tight.
- Two columns on a very wide window make very large cards; there is no
  upper width cap now, and the 2:3 frame makes them tall.
- A game without banner art keeps the uniform banner row height but no
  background art; the icon slot still shows the square icon.
- Banner rows are 8 grid units tall, so a long library scrolls more in
  that mode; the art keeps its proportion and is not stretched.
- The art covers only the start of the Game cell; the name continues
  onto the plain column area, and the scrim dims the art under the text.
- The status badge and the issue badge remain in the list and the
  cards; the icons glyphs are gone with the view.
- `viewMode`, the art choice and the column count persist in `[ui]`
  and are written as they change; the rows and cards restore on the next
  start.
