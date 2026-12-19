# Real-display checks

Status: the last full pass was 2026-12-10 on Plasma Wayland (remote
900p session over waypipe), items 1–11 all ok, with two environment
notes: item 7 was verified on the installed 1.5.0 (the venv profile's
software scenegraph does not draw `MultiEffect`), and item 11 ran on
the maintainer's real 47-game library copied to a throwaway profile
(RSS flat across List/Cards switches), not a 500-game profile. The
descriptions were refreshed on 2026-12-08 for the six-tab game dialog,
Search Data, the current tray menu and the itch.io origin. Item 12 (Web
Browser preference) was verified separately on 2026-12-17 in English
and pt_BR. The two
failures of the first pass (stacked Launch rows, shell ignoring the
language) are fixed. Items 7–11 were added on that date. The v1.7.0
release checks ran on 2026-12-18 in English and pt_BR (`scripts/display-check.sh`)
and were all ok. Runbook for
the items offscreen tests cannot verdict.

The QML suite asserts geometry, state and dispatch on `QT_QPA_PLATFORM=
offscreen`. That cannot answer "does the tray menu appear under the
icon on Plasma Wayland", "are the settings rows really on one line",
"does the pt_BR catalog fit in the buttons". Those need one look each.

## Running the pass

```sh
scripts/display-check.sh                 # English, 3 seeded games
scripts/display-check.sh --lang pt_BR    # item 5
scripts/display-check.sh --keep          # reuse the profile afterwards
```

The script builds a throwaway profile (`XDG_CONFIG_HOME` and friends
inside it, `TMPDIR` too, so the single-instance socket is its own) and
seeds three games: `check-native`, `check-wine` (game type Wine) and
`check-category` (category `Testing`, platform `PC`, a real PNG cover
and banner). Your `~/.config/tkarcade` is never read or written.

`TKARCADE_OPEN=<surface>` opens one dialog at launch instead of hunting
through the menus:

| value | opens |
| --- | --- |
| `settings` | game settings for the selected row |
| `settings:<appid>` | game settings for that game |
| `artwork:<appid>` | the same window on the Artwork/Notes tab |
| `defaults` | the Global Defaults editor |
| `add` | the Add Game dialog |
| `category` | the Categories section in the sidebar (expands it) |
| `prefs` | Preferences |
| `about` | About |

Record each result in the table at the end. Screenshot **only on
failure**, attached to the follow-up item; a passing pass needs no
artifacts.

## 1. Tray menu

Highest risk: it is the one path with no offscreen substitute for the
host's own behaviour.

Preparo: default profile (`tray_enable` on), Plasma Wayland.

1. Launch; the icon appears in the tray.
2. Left click: the window toggles (hidden → shown and raised, shown →
   hidden).
3. Right click: the menu appears **under the icon**, not at the cursor
   corner, not on another monitor.
4. Entries: Show/Hide, Profiles…, Preferences…, About…, Quit.
5. Keyboard: the menu takes focus; arrows move, Enter activates, Esc
   dismisses.
6. Click outside: dismisses, no stray window left behind.
7. Quit exits the process (not just hides the window).

Accept: menu positioned under the icon, focus and keyboard navigation
work, dismissal clean, labels translated in the pt_BR pass (item 5).

Fails if: the menu opens at (0,0) or under the wrong monitor, right
click does nothing, or Quit leaves the process alive.

Where: `gui/tray.py` (the `QMenu`, `setContextMenu`, `aboutToShow`),
`kirigami_app.py:_tray_callbacks`, `gui/model.py` (`trayAction`,
`trayRecentGames`). The native menu is deliberate: Plasma's SNI host
never delivers `activated(Context)` without an exported context menu,
so the earlier QML menu could not open at all.

Next if it fails: the QML-popup fallback is already ruled out by that
measurement; fix the native path (placement from `QCursor.pos()`,
rebuilt entries) in its own branch, and keep the offscreen coverage in
`tests/test_tray.py` unchanged.

## 2. Settings window layout

Preparo: `TKARCADE_OPEN=settings:check-native`.

1. Every tab: Details, Execution, Commands, Performance, Display,
   System. Artwork and Notes live in Search Data now, not in this
   dialog.
2. Rows read label left, field right, on one line — the same shape as
   the widgets `QFormLayout` the QML replaced.
3. Resize the window narrower and taller: no clipped labels, no field
   running past the edge.
4. Long lists (Proton versions, wine tools, profiles) scroll inside the
   window instead of growing it past the screen.
5. Footer preview follows the `show_preview` preference; the
   display-check profile turns it on. Expanding it does not push the
   tabs out of reach.
6. Dialogs open hugging their content; resizing one hands the extra
   height to its list or text area (prefixes and winetricks verb
   pickers, bulk environment editor, differences report) instead of
   leaving it empty above the buttons.

Accept: one line per row, aligned columns, window height follows the
current tab.

Fails if: a label sits above its field, fields start at different x
positions across rows, or the window opens taller than the screen.

Where: `qml/WidgetsFormLayout.qml`, `qml/GameSettings.qml` (TabBar at
`settingsTabs`).

## 3. Table and header

Preparo: the seeded profile; `check-category` carries a category and a
platform so those columns have content.

1. The default columns Game, Release Date, Origin, Platform, Played,
   Last Played and Installed show their values; use the Columns dialog
   for Category, Version and the rest.
2. Drag a header title past the threshold: the column moves; a plain tap
   still sorts by it.
3. Drag a header edge: the column resizes; double-click autofits.
4. Restart: column order, widths and hidden columns survive (they live
   in `preferences.toml` as `column_order`, `column_widths`,
   `hidden_columns`).
5. Columns dialog: toggling a column takes effect immediately.

Accept: reorder/resize/autofit feel like the widgets header, taps still
sort, everything persists.

Fails if: a drag also fires the sort, a resize jumps on release, or the
order resets after a restart.

Where: `qml/MainPage.qml` (header, `MouseArea` drag), `qml/ColumnsDialog.qml`,
`gui/model.py` (column order/width slots).

## 4. Category and Artwork views

Preparo: `TKARCADE_OPEN=category`, then `TKARCADE_OPEN=artwork:check-category`.

1. Category: the expanded sidebar shows an Origins section (All Games,
   Steam, itch.io, Local, each with its icon), a separator, and below it
   a Categories section with the `Edit Categories` action (gear and
   label) first, framed by separator lines, then `All Categories (3)`
   and `Testing (1)` with its folder icon; clicking `Testing`
   highlights it and filters the table, clicking it again clears it.
2. The gear opens the manager (one row per stored category, icon
   and count); its Edit opens the editor with `check-category` checked,
   the icon button opens KDE's icon picker, and Delete asks first and
   removes the category from the game and the sidebar. Unchecking the
   game and accepting instead leaves `Testing (0)` listed, and
   re-adding it restores the count.
3. Artwork: Search Data opens on its Artwork tab (the old settings tab
   no longer exists); the seeded cover and banner render as images, not
   a broken icon placeholder, with Fetch Artwork and Clear.
4. The Set Categories dialog is sized to the window, not a fixed
   rectangle; a long category list scrolls, and making the window taller
   grows the list (likewise the manager and editor windows) instead of
   leaving blank space above the buttons.
5. The Add button beside Categories on the Details tab opens the same
   checkable list and writes the picked names into the field.

Accept: images render at the right aspect, the filter applies, no
placeholder for the seeded art, and the chosen icon reaches its
sidebar row.

Fails if: thumbnails stay empty (path resolution), the section hides
while the store lists `Testing`, the icon picker leaves the row without
an icon, or the dialog opens at the wrong size on a scaled display.

Where: `qml/main.qml` (Origins and Categories drawer sections, separator
and manager/editor wiring), `qml/MainPage.qml` (Set Categories action),
`qml/CategoryPicker.qml` (shared checkable list),
`qml/CategoryManagerDialog.qml` and `qml/CategoryEditorDialog.qml`
(category list, game checklist, icon and delete), `qml/GameSettings.qml`
(categories field, Add button and the Search Data window).

## 5. pt_BR catalog in situ

Preparo: `scripts/display-check.sh --lang pt_BR` (the language comes from
`preferences.language`, not from `LANG`).

1. Main window: header, drawer, context menus, empty-state text.
2. Settings: every tab label and every field label.
3. Dialogs: Add (including the `itch.io Game` source), Category,
   Artwork, Preferences, About.
4. Tray menu (Python `TrayMenu` context).

Accept: no truncated or ellipsised button text, accents and casing
correct, English only where it is a proper noun or tool name (`wine`,
`umu-run`, `winetricks`, `MangoHud`, `DXVK`).

Fails if: a label clips, a string stayed English that should not, or a
`%1`-style placeholder is missing from the translation.

Where: `src/tkarcade/translations/tkarcade_pt_BR.ts`,
`scripts/refresh-translations.sh` (refuses to write a `.qm` while a
message stays flagged unfinished).

## 6. Audio sink picker

Preparo: Settings → System, with PipeWire or PulseAudio running.

1. Open the output-sink combo.
2. The entries show human descriptions, with the node name as fallback
   when the server reports no description.
3. Selecting one saves the node name (check `[audio] sink` in the game
   TOML) and the launch routes to it.

Accept: descriptions in the list, node name in the config.

Fails if: the list shows raw node names only, or the saved value is the
description.

Where: `backends/audio.py` (`list_sinks`, long-form parse),
`qml/GameSettings.qml` (audio combo).

## 7. Backdrop blur

Preparo: a game with background or banner art, Preferences → Library
with `library_backdrop` on and Visibility at 30–60%.

1. Select the game: the sharp aspect-fit picture sits on a blurred
   copy that fills the page (no black bars, no hard edge).
2. Switch the selection: the blurred fill follows without flashes or
   stale pixels.
3. Change the Visibility slider and reopen: the dim changes, the blur
   stays.

Accept: the fill behind the sharp picture is blurred and continuous on
the real GPU.

Fails if: the fill stays flat/black (the `MultiEffect` path did not
run), the sharp picture is cropped, or banding/artefacts appear.

Where: `qml/MainPage.qml` (backdrop items), `decisions/background-fit.md`;
offscreen software scenegraph does not draw `MultiEffect`.

## 8. VNDB Release Cover

Preparo: a visual novel with `[metadata] vndb_id` and a picked release
(`vndb_release`); open `TKARCADE_OPEN=artwork:<appid>` and run Fetch
Artwork in Search Data.

1. The cover candidates list the visual novel's image first and the
   picked release's packaging front (**Release Cover**) after it.
2. The automatic pick stays the visual novel image; picking Release
   Cover downloads it as the cover.
3. Clearing `vndb_release` removes the Release Cover candidate.

Accept: the release front appears only with a picked release, after the
VN image, with the correct preview.

Where: `decisions/artwork-vndb-release.md`, `gui/model.py` artwork
candidates.

## 9. Long combos in the large windows

Preparo: a local game on Wine/UMU with a few installed versions.

1. Settings → Runtime/Compatibility/Display: open the Wine build,
   Proton, DXVK, vkd3d, language and release combos one by one.
2. Each popup fits the screen, scrolls when long and does not run under
   the footer; the selected row is visible on open.

Accept: every long list opens complete.

Fails if: a combo opens clipped to a few rows, overflows the window, or
cannot reach the last entry.

Where: `qml/AppComboBox.qml`, `qml/GameSettings.qml`; the offscreen
window height differs.

## 10. Views, bold and identity locks

Preparo: the seeded profile, or the real library.

1. List Art: Icon and Banner; the banner shows at 2.14:1 in the Game
   column, 8 grid units tall, name over it, no stretch.
2. Cards: four columns by default, 2:3 frames, covers not cropped;
   changing Cards per Row reflows the grid.
3. Preferences → Library → **Bold Library Text** with the backdrop
   off: name and columns are heavier.
4. View → the popup is 180 px wide, "Cards per Row: N", no clipping.
5. Restart: view, list art and column count come back.
6. Identity: Game ID and Game Name padlocks are closed; unlocking
   allows editing; a locked ID ignores a name edit; Steam games show no
   padlock.

Accept: all three surfaces match the offscreen screenshots at the real
DPI, and the choices survive a restart.

Where: `decisions/library-views.md`, `decisions/edit-locks.md`.

## 11. Memory with a large library

Preparo: the real library (500+ games) or a populated profile.

1. Start in List; note the process RSS after the window settles.
2. Switch to Cards; note RSS after the grid settles.
3. Change Cards per Row; switch back to List; RSS must not keep
   growing per switch.
4. Select a few games and open the info panel on some; neither
   the backdrop nor the panel leaks.

Accept: Cards stays close to List (benchmark offscreen: ~285 MB List,
~307 MB Cards with 12 delegates), no runaway growth when switching.

Fails if: RSS grows per card/page, or stays hundreds of MB above List.

Where: `qml/MainPage.qml` (GridView), `GameCard.qml` (`sourceSize`).

## 12. Web Browser preference

Preparo: `scripts/display-check.sh --lang pt_BR` (and the default
English profile); `TKARCADE_OPEN=prefs` opens Preferences → Runtime.

1. Runtime shows Web Browser between Graphics Layers and Downloads;
   `Navegador:`/`Browser:` aligns with the other labels, the field
   reaches the frame edge and the placeholder fits at the real DPI.
2. Enter a browser command or path, Save, reopen Preferences; the value
   persists. Clear it, Save; the placeholder returns.
3. With an itch.io HTML game listed in Add Game, a configured browser
   fills the executable field; a nonexistent command shows the problem
   and disables the row.

Accept: the section renders clean in both languages, the value
persists, and the configured or missing browser gives the expected Add
Game state.

Fails if: the section is missing, a row clips, Save drops the value, or
a missing configured browser falls back silently.

Where: `qml/PrefsDialog.qml`, `itch.py` (`_html_launch`);
`decisions/web-browser.md`.

## Results

| # | Item | Date | Result | Notes |
| --- | --- | --- | --- | --- |
| 1 | Tray menu | 2026-12-10 | ok | Native `QMenu` under the icon, keyboard navigation and Quit clean |
| 2 | Settings layout | 2026-12-10 | ok | Six tabs, one-line rows, resize and scrolling lists clean |
| 3 | Table and header | 2026-12-10 | ok | Drag/reorder/sort, resize, autofit; order/widths/hidden verified in preferences.toml and after relaunch |
| 4 | Category/Artwork | 2026-12-10 | ok | Sidebar sections, manager/editor, seeded art renders, dialog sizing |
| 5 | pt_BR in situ | 2026-12-10 | ok | Main window, settings, dialogs and tray menu clean, no clipping |
| 6 | Audio sink picker | 2026-12-10 | ok | Descriptions listed, node name saved |
| 7 | Backdrop blur | 2026-12-10 | ok | Verified on the installed 1.5.0; the venv profile's software scenegraph does not draw `MultiEffect` |
| 8 | VNDB Release Cover | 2026-12-10 | ok | Real VN (v61860) with picked release r147760 on a copied profile |
| 9 | Long combos | 2026-12-10 | ok | Wine/Proton/DXVK/vkd3d/language/release popups fit and scroll |
| 10 | Views, bold and locks | 2026-12-10 | ok | Banner, cards, bold, popup, restart persistence, identity padlocks |
| 11 | Memory, 47 games (real profile copy) | 2026-12-10 | ok | RSS flat across List/Cards/switch-back/select (828 MB venv build); 500-game volume not re-measured |
| 12 | Web Browser preference | 2026-12-17 | ok | English/pt_BR layout clean; value persists and clears; configured browser fills Add Game draft, missing command disables the row |
| 13 | v1.7.0 release pass (English + pt_BR) | 2026-12-18 | ok | Tray menu, seeded dialogs, header and pt_BR catalog; maintainer all ok |

Fill Result with `ok` or `failed`; a failure gets its own `TODO.md` item
(or branch) with the screenshot attached. When the pass is clean, remove
the **Real-display checks** bullet from `TODO.md` and keep this document
as the runbook for the next release.
