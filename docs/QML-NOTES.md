# Kirigami/QML rules (hard-won, do not regress)

Rules learnt the hard way while building the Kirigami shell. Read the
relevant entries before touching QML; every one of them fixed a real
failure. `AGENTS.md` links here.

- Repeater models must stay JS arrays end to end: a QVariantList
  injected from Python (e.g. via setProperty) lays out at zero
  width on Qt 6.11. All QML writers build fresh JS arrays.
- Row clicks need modifiers (Ctrl/Shift multi-select): QEventPoint
  carries none, so rows use MouseArea (below the content, accepted
  Left|Right) instead of TapHandler.
- QML tests: never walk childItems() blindly (aborts on dead
  pooled/delegate wrappers) and never use findChildren for
  Repeater-nested items (QObject tree misses them). Navigate known
  structure only (objectName'd column roots + direct cells),
  match cells by parent modelData, and pump frames until delegates
  settle (Repeater columns instantiate asynchronously).
- Addon table cells do not wrap for tests: assert through the
  selectionModel, header component props and measured metrics
  (contentHeight/rowCount), never through delegate objects.
- `QSortFilterProxyModel.sort()` updates the proxy but QtQuick's
  TableView does not re-request its rows on the resulting layout change
  (measured: the view stayed one order behind while the proxy and the
  sort arrow were already correct). Any code that changes the sort must
  call `forceLayout()` on the view afterwards; the header test asserts
  the rendered row order, not only the proxy.
- Table delegates bind the Loader-provided `model` roles directly
  (`model.gameIcon`, never `rowData(row)` which desyncs on sort);
  `model` is null transiently, so every dereference needs optional
  chaining plus fallback (`model?.gameIcon ?? ""`).
- `selectedIds` is the only source of truth for selection. The TableView
  is a write-only mirror: hiding it drops its selection and it clears the
  selection again when it comes back (measured), so `onViewModeChanged`
  re-applies `selectedIds` through `applySelectionToTable` with
  `Qt.callLater` once the view has settled, and nothing reads the
  selection model back. The icons → cards → list switches all pass
  through it; the widgets had a single view, so there is no reference
  behaviour to copy (found while giving the views keyboard navigation).
- `Kirigami.Card.clicked()` carries no mouse event and exposes no
  `acceptedButtons`: the cards view keeps plain selection on `clicked()`
  and takes the context menu plus Ctrl/Shift clicks from a `MouseArea`
  that claims only those presses (`onPressed: mouse.accepted = ...`),
  leaving plain presses to the card and the footer's Play action. A full
  cover swallows Play (guarded by `test_card_play_button_clickable`),
  and anchoring that MouseArea above the footer is not an option: Qt
  refuses anchors to a non-sibling item and `z: -1` lands under the card
  background, which eats the press.
- A `Controls.ToolTip` attached to a control shows an empty bubble when
  `visible` is bound to `hovered` while `text` may be empty (the title
  buttons outside compact mode, Played cells without sessions). Bind
  `visible` to `hovered` and to the condition that produces the text.
- A ComboBox `textRole` must match the model shape: a plain string list
  keeps the default empty role, while `{text, data}` rows use
  `textRole: "text"`. A role the model lacks blanks both the closed
  field and the popup rows (the Profile selector, measured offscreen).
- The desktop `ComboBox` sizes its popup from the longest item, not from
  the field (`org.kde.desktop` sets `Menu.implicitWidth` in a loop), so a
  narrow list opens a narrow popup. Use `AppComboBox`, which pins
  `popup.width` to the control width; every combo in the app uses it.
- A QQC2 `ComboBox` popup is an item inside the window on Fusion and the
  offscreen platform, and the styles cap it at the parent window's
  height: a small dialog showed only its first three rows. The choice
  prompts are not separate windows: they open as a modal
  `Controls.Popup` over the large Search Data, settings or library
  window, where the combo list has room (`choicePrompt.openFor()`, the
  env preset popup and the Clone Settings popup). The editor game picker
  has no large host (its settings window is created after the pick), so
  it lists the games directly in its own window instead of using a
  combo.
- Never give a non-editable `ComboBox` a custom `contentItem` in the
  desktop style: its `background` is a `StyleItem` that already paints
  `displayText` with the native style, so a `Label` in `contentItem`
  draws the same string a second time a pixel off (the Manage Versions
  release combo showed doubled glyphs). The style does not elide that
  text either, so shorten `displayText` itself (a `TextMetrics` with
  `elide: Text.ElideRight`) and keep the full value in the tooltip.
- The desktop `Button` has no `contentItem` either: its `StyleItem`
  background paints `text` with the native style, so adding a
  `contentItem` draws the label twice (the Search Data Tags button
  showed `Action + 17 Tag(s)` overlapped). Set `text` and let the
  style paint and elide it. Fusion, the offscreen default, defines a
  contentItem and hides the bug: check a new button with
  `QT_QUICK_CONTROLS_STYLE=org.kde.desktop`.
- The title row works from one budget (`available` = window width minus
  `titleReserve` minus the row's gaps): `filterWidth` is capped at
  `available - buttons - issues` and the two elastics share the rest, so
  the row can never grow past its slot and wrap the actions row out of
  the header. It did at 1280 once the issues checkbox landed: the old cap
  (`width - reserve - 2 * buttons`) left the gaps out of the sum. A
  control added beside the filter enters `fixedWidth`; read its width
  through `Binding { target: titleRow; property: ... }` placed after it,
  because a direct id reference in the row's own binding evaluates before
  the child exists and logs a `ReferenceError`. The issues checkbox drops
  its label below 1000 px: the label costs the filter ~90 px.
- A drawer section is `Kirigami.Action { expandible: true }` carrying
  `children`: the GlobalDrawer paints the header plus the children
  inline when expanded and a popup when collapsed. Rebuild dynamic
  children by assigning a fresh JS array of `Component.createObject`
  actions to `children` (the list notify updates the drawer's
  Repeaters and any `visible: children.length > N` binding). The
  `children` list holds raw pointers and does not root the created
  objects: `createObject` products are JavaScript-owned, so keep the
  batch in a `property var` and `destroy()` the previous one after the
  reassignment — otherwise the engine's GC nulls the list entries at
  the next cycle and the drawer's rows go blank with "Cannot read
  property 'icon' of null" warnings. Give each created action an
  `objectName`: `QQmlListProperty` has no PySide converter, so tests
  reach the children by name, never through the `children` property.
  The section header has no trailing action slot (the expanded header
  is an internal `ListSectionHeader`): the closest is a child action
  rendered at the left margin, labeled or label-less with `text: ""`
  and a `tooltip`; keep it first so a long child list cannot bury it.
  The delegate applies one action font to every row (1.3x only for
  expandible headers), so a per-action smaller font is not available;
  do not try to inject a button into the header, the drawer rebuilds
  the delegate.
- The `GlobalDrawer` is a Kirigami `OverlayDrawer`: it already ships an
  edge resize handle. Set `interactiveResizeEnabled: true` and restore
  the saved size into `preferredSize` (never `width`/`implicitWidth`);
  the handle writes `preferredSize` while dragged, and the app persists
  it when `interactiveResizing` turns false. `maximumSize` is
  `min(80% of the window, 25 * gridUnit)` by default: a wider floor is
  silently capped there (a 28-unit request stopped at 450 px).
- The drawer paints a nested action's label without eliding it, so one
  long user category widens the whole sidebar. Elide the text before it
  reaches the Action (`TextMetrics.elidedText`), keeping the ` (N)` count
  outside the elided name and the full label in `Kirigami.Action.tooltip`.
  Derive the name budget from the drawer's **real** width (`width - 7 *
  gridUnit` for icon, paddings and the count) and rebuild the actions
  once the width settles (the width animates): a budget from the stored
  value elides the label twice (`…A… …`) and can clip the count.
- `CategoryPicker.qml` is that checkable list, shared by the library's
  Set Categories action, the GameSettings Add button and the game's tag
  picker: callers set `catRows` (`{name, state}`) and `newCategories`,
  then `open()`, and connect `onPicked(names)`; OK joins checked plus
  typed names and closes. `rowPrefix` and `addObjectName` keep the
  categories and tags instances apart; `fitContent` sizes the tag window
  from its longest row (two columns when they fit, one otherwise, capped
  at 60 grid units or 80% of the screen). Tests drive it through those
  properties, never the checkboxes
  (`onToggled` is user-only); two instances live in the window tree, so
  find the dialog first (`bulkCatsDialog`, `settingsCatsPicker`) and
  read its properties. Delegates write `catRows[index].state`, never
  `modelData.state`: the Repeater hands out copies, so the latter left
  the owner array untouched and unchecking never removed the category.
  Cover the toggle with a real `QTest.mouseClick`, not `setProperty`.
- An unfocused `Controls.Popup` still counts as open for
  `watchDialogKeys`' Escape filter (`_popup_open`), so the window stops
  closing on Escape while the popup is up. A popup that never takes
  focus (the tag picker's completer) must close itself from its owner
  field's `Keys.onEscapePressed`, or Escape does nothing at all.
- `mapToItem` in a property binding reads (0,0) before the layout pass
  and never re-evaluates: it registers no dependency on the ancestors'
  x/y (proved with a minimal popup that stayed at 0,0 while an
  imperative `mapToItem` returned the right point). Anchor a popup by
  making the anchor item its `parent`, so `x`/`y` are local, or compute
  the point imperatively when it opens.
- `destroy()` is deferred to the next event-loop pass: after a drawer
  rebuild flush it (`QCoreApplication.sendPostedEvents(None,
  QEvent.Type.DeferredDelete)`) before asserting, or `findChild`
  returns the old action and the destroyed objectNames survive a cycle.
- A separator row in a drawer is a plain `Kirigami.Action { separator:
  true }`; give it an objectName if a test reads it. The GlobalDrawer
  delegate hides icon and label and paints `Primitives.Separator`.
- `IconDialog` comes from `org.kde.iconthemes` (no Python binding): its
  `iconName` is a read-only output, connect `onIconNameChanged` (it
  also fires with "" when the dialog closes — ignore that) and never
  assign it. Reading the dialog from Python has no converter, so tests
  assert the chosen icon on the model/config instead.
- `Kirigami.BannerImage` derives its height from the image aspect, and
  `CardsLayout` stretches every card in a row to the tallest. Keep that
  aspect and set `banner.fillMode: Image.PreserveAspectFit`: a forced
  landscape frame with the default `PreserveAspectCrop` cut ~70% of a
  portrait cover (and most of a square icon). A card without art just
  carries blank surface from the row stretch; do not force a frame
  height to hide it.
- `Kirigami.CardsLayout` defaults to `maximumColumns: 2` and derives its
  columns from `minimumColumnWidth`/`maximumColumnWidth` heuristics, not
  from a requested count. A user-controlled count needs a plain
  `GridLayout { columns: n }` with `Layout.fillWidth` cards (measured
  when the cards view gained Cards per Row).
- A `Flickable` (and therefore `TableView`/`GridView`) draws no scroll
  bar on its own: attach `Controls.ScrollBar.vertical` (or
  `.horizontal`) with `policy: AsNeeded`. An attached vertical bar
  floats over the last column; the list puts the bar in a `RowLayout`
  sibling instead, bound to `visibleArea`, so it reserves its strip.
  The cards keep the attached bar and add a right margin for it.
- `Controls.ScrollView` manages its content x/y itself: never position
  content with `x` or anchors (silently reset, no warning) — wrap in a
  plain Item and center inside that instead. Scrolling needs the
  content's **implicit** size: the wrapper must carry `implicitHeight`
  (a plain Item has none), else the ScrollView sizes the content to the
  viewport, `contentHeight` stays -1 and nothing scrolls at all.
- Dialog windows are sized, never a fixed rectangle: the width follows
  the widgets reference (r240, measured off the system install) and the
  height the body content plus the body margins, with lists capped so a
  long list scrolls instead of growing the window; a stacked page reads
  the **current** page's implicit height (a `StackLayout` reports its
  tallest child, so the backup-file page would stay as tall as an STL
  list loaded earlier). A height that follows Repeater-built content
  means the ScrollView syncs its content size a layout pass **after**
  the window is mapped: tests wait (`QTest.qWait`) before asserting
  `contentHeight`.
- Preferences has five tabs (General 0, Library 1, Artwork 2, Runtime
  3, Tray 4) over a `StackLayout`: a test that measures a tab switches
  the current index to it first, as the first tab is the only one laid
  out at load.
- QML cannot track `rowCount()` in a binding: it reads no property for
  the dependency engine. The empty state binds to
  `gameFilter.filteredCount`, a `Property` with `notify` fed by the
  proxy's insert/remove/reset/layout signals; the footer uses it too.
- A live log viewer polls instead of using `QFileSystemWatcher`: the
  wrapper log rotates, replacing the inode. Poll the tail on a short
  timer while the dialog is visible and Follow is on; never load the
  whole file.
- Icon-only controls need an `Accessible.name`; a tooltip alone is not
  read by screen readers. The header, artwork, column and lock controls
  set it, and the status/issue badges expose their tooltip text.
- `QSortFilterProxyModel` owns a numeric `sortRole` property: a custom
  `sortRole` on the model shadows it and QML reads 0. Library sort state
  uses `librarySortRole` / `librarySortDescending`, and `sortBy`
  invalidates after changing the custom role (same-order `sort()` alone
  does not reorder).
- A full-size `Item` overlay carrying its own `HoverHandler` swallows
  hover from the siblings painted below it. The library's row preview
  used to sit above the game-name cell, so the status and validation
  badge tooltips never opened in the list. Hang the preview handler off
  the cell (an ancestor) and declare the overlay below the content;
  popups still paint above it. `nameCell.badgeHovered` keeps the two
  tooltips from opening together.
- A dialog that lists names the user typed (tags, categories) sizes
  its width from the longest row with a documented cap: half the screen
  for the tag manager, 60 grid units or 80% of the screen for the
  picker and the tag filter. A list that can grow also caps its height
  (24 grid units, or half the screen for the filter), and a caller that
  needs a roomier window raises `DialogWindow`'s floor with
  `minimumHeight`. The default 24 grid units elides real data at first
  paint.
- `DialogWindow`'s body column does not fill the window by default
  (`height` hugs the content), so a capped list or text area would stay
  put when the user resizes the window and leave the extra height empty
  above the buttons. A dialog whose body holds one opts in with
  `bodyFillHeight: true` on the window plus `Layout.fillHeight: true`
  on the scrollable control (`Layout.minimumHeight: 0` too on a
  `ScrollView`): the initial height still hugs the content and only the
  resize hands the extra height to the control. A regression case resizes
  the Edit Categories manager and asserts its list grew
  (`test_library_category_editor`).
- Dialog bodies use `Kirigami.Units.smallSpacing * 3` (12px) as the
  layout margin, matching the widgets `QDialog`/`QMessageBox` (10px
  under Breeze, 11px offscreen). Do not "fix" it back to `largeSpacing`
  or `smallSpacing * 2`: both are 8px in this Kirigami (`gridUnit` 18).
- A layout item's maximum size defaults to its implicit size, so a
  collapsed `SectionBox` (frame hidden, title checkbox the only visible
  child) shrinks to the checkbox unless the maximum hint is widened:
  the component sets `Layout.maximumWidth: Number.POSITIVE_INFINITY`
  itself, hosts still ask for `Layout.fillWidth: true`.
- A wrapped `Label` that is a bare `FormLayout` item feeds its whole
  unwrapped line into the grid's implicit width: the form then overflows
  the frame and pushes the right-hand buttons past the window edge at the
  612 px minimum (measured on the Runtime tab's Prefix section, where the
  prefix hint grew the grid to 691 px inside a 572 px frame). Put such a
  label in a `RowLayout` with `Layout.preferredWidth: 0` and
  `Layout.minimumWidth: 0` on the label; the row's implicit width is then
  zero and the grid can shrink.
- QQC2 `onToggled` fires on user interaction only (unlike QWidgets):
  react to programmatic `setProperty("checked", ...)` (tests included)
  with `onCheckedChanged` instead.
- QQC2 menu entries keep their layout height when `visible: false` (the
  menu skips nothing): collapse conditional entries with
  `height: visible ? implicitHeight : 0` or the menu paints blank rows
  (29px per item, separator 3px, measured offscreen).
- A QML binding that calls a model method is evaluated once, before the
  shell registers its callbacks, and never updates: re-read such state in
  the popup's `onAboutToShow` (where the dynamic entries are rebuilt).
- QML tests wait with `QTest.qWait`, not bare `processEvents()` loops:
  layout passes need wall-clock time, and a few hundred tight iterations
  can all run inside one millisecond on an idle machine while starving
  under load (a case flaked inside `makepkg`'s check).
- `XDG_CACHE_HOME` is isolated per test (`tests/conftest.py`) so the QML
  disk cache never leaks between cases — but never disable the disk
  cache itself: layout breaks without it.
- A test that runs `edit.main()` or `kirigami_app.main()` in process
  pins `QT_QUICK_CONTROLS_STYLE` in `os.environ` for the rest of the
  session (the QML driver's children then inherit the desktop style and
  style-sensitive cases flip inside the full suite) — save/restore the
  variable explicitly in an autouse fixture; `monkeypatch.delenv` on an
  already-absent var registers no undo and does not undo `main()`'s write.
- `Kirigami.Dialog` overlays never finish their enter fade offscreen
  (they render invisible): synthetic clicks don't reach their buttons —
  open them via clicks and drive accepts with direct calls instead.
  After `close()`, assert `opened` (not `visible`, which lingers
  through the exit transition), and never click the next control right
  away: the fading overlay swallows the click silently and the failure
  surfaces in an unrelated assertion. `_click()` in
  `tests/kirigami_qml_cases.py` polls the window hit test (walking
  `childAt` down the tree, it only reports one level) until the control
  is the visible target, then clicks — use it in settings/dialog cases.
- Every shell dialog is a `Window` of its own: `ConfirmDialog.qml` for
  confirmations, `DialogWindow.qml` for inputs and reports (a body, an
  accept button and a Close/Cancel), never a `Kirigami.Dialog` popup.
  Qt closes the window on Escape through `watchDialogKeys` and on a click
  outside (a modal window ignores the parent), and `visible` is
  immediate, so the fade dance above does not apply. A confirmation that
  needs a body of its own (the leftover checklist) passes it as
  `extraContent`; a dialog body declares its children directly
  (`DialogWindow`'s default property targets the body column). Tests
  reach a dialog with `_confirm_window(qgui_app, name)` (a lookup in
  `topLevelWindows()`, like `_settings_window`), never through the
  owner's item tree: a dialog declared inside another window's QML is
  still a QObject child of it (so `findChild` finds the window and even
  its items), but only the top-level lookup tells a mapped dialog from a
  dead popup wrapper. Hold that window in a variable: PySide's
  `topLevelWindows()` wrapper owns it, and letting the temporary drop
  invalidates the window and every item under it.
- A `DialogWindow` body uses the default property, so a prompt window a
  subclass needs (a rename box, a confirmation) cannot be a direct body
  child: keep it inside a zero-size `Item` in the body, or the layout
  tries to place the `Window` (`Cannot assign QObject* to QWindow*` at
  load, and the dialog never opens).
- A `CheckBox` in a dialog body needs `Layout.fillWidth: true` to wrap
  its label: the desktop style wraps the content item, but an
  unconstrained control keeps its one-line text width and overruns the
  window (the leftover prefix row, caught by the screenshot check).
- `StackLayout` children do not auto-fill: every tab needs explicit
  `Layout.fillWidth/Height`, else it collapses to implicit size.
- Settings and dialogs mirror the widgets QDialog layout in pure QML
  (`SectionBox` gives the QGroupBox look: centered title above a framed
  panel, `checkable` mirrors `setCheckable`; each panel computes its own
  right-aligned label column through `WidgetsFormLayout`; section
  checkboxes are centered; the button box keeps Diff/Reset on the left,
  accept/cancel on the right). QQC2's `Controls.GroupBox` in the desktop
  style puts the title inside the frame at the top-left — not the
  widgets look. Layout rule, not a toolkit one: QtWidgets stays out of
  the tree (`tests/test_no_widgets.py` defines the allowed names).
- The reference for that layout is the retired QtWidgets shell, archived
  at tag `widgets-2026-10-06`; the dialog metrics were measured against
  the maintainer's r240 build, which lives outside the repo. Read the
  archived code instead of trusting memory or a copy pasted into a note:
  `git show widgets-2026-10-06:src/tkarcade/gui/main_window.py`.
- Every dialog button row copies the KDE `QDialogButtonBox` layout:
  Help/Reset/action buttons lead, the accept button then the reject come
  last, and the whole cluster is right-aligned (spacer first) with the
  accept button `highlighted`. Check the real layout with a
  `QDialogButtonBox` under `QT_QPA_PLATFORMTHEME=kde` before guessing —
  the offscreen default lays the same roles out differently.
- Every widgets-style form is a `WidgetsFormLayout`, never a plain
  `KirigamiLayouts.FormLayout`: Kirigami sizes its grid to the form's
  natural width and centers it, so a wide dialog shows a hole left of
  the labels and fields stuck at their implicit width. Our subclass
  binds the implicit width to the actual one, so the field column takes
  the remaining space (a widgets QFormLayout) and `Layout.fillWidth`
  fields reach the panel edge.
- One label column per tab. Sections are separate forms, so each would
  size its own label column and the fields of a "Prefix" frame start a
  few pixels left of a "Runtime" one. `twinFormLayouts` (Kirigami 5.53+)
  is **not** the fix: with `WidgetsFormLayout`'s `implicitWidth: width`
  and the unlabeled checkbox rows in the mix, the shared column inflates
  instead of agreeing (measured offscreen: a `Prefix` field went from
  133 to 210 px in the Steam dialog, and `DXVK:` sat 78 px right of
  `Runtime:`). Instead each tab's `ColumnLayout` declares
  `labelWidth: Math.max(<form>.naturalLabelWidth, ...)` and every form in
  it binds that value: `WidgetsFormLayout` pins Kirigami's internal grid
  (leading spacer min/pref/max, buddies' maximum width) — there is no
  public API for the column. `naturalLabelWidth` recomputes Kirigami's
  own width with `Math.ceil` per visible non-section buddy because
  `buddiesImplicitWidth` truncates to an int and leaves a 1 px gap. The
  field column's preferred width is the form width minus the label
  column, so QGridLayout's surplus sharing cannot grow the label column
  past its maximum; `onWidthChanged` reapplies it on resize.
  The Commands tab's Pre/Post form has a single form and keeps its
  natural column; each Preferences page (General, Library, Artwork,
  Runtime, Tray) takes the maximum over its own forms; the tab's
  environment table builds one row per variable dynamically.

- Pushed pages slide in: QML tests must `QTest.qWait` for the PageRow
  transition before synthetic clicks, or clicks land mid-slide.
- Separate modal windows outlive their test's main window by event
  rounds: `_load_main` closes straggler top-levels so title lookups
  (`topLevelWindows()`) never match a foreign window.
- Fixed bottom blocks shrink `StackLayout` tabs: if tab content grows
  past the window, `ScrollView` clip swallows synthetic clicks silently
  (identical geometry, no warnings). Keep the default window tall enough
  that tab controls stay above the fold offscreen.
- The header title row sizes its filter from the buttons' real widths,
  never from a guess: translated labels are wider than English and a
  wide window shows them (text buttons above 1600px). The
  `titleDelegate` is a `Component`, so its button ids are invisible at
  page scope — the measurement belongs inside the row. Pre-fix, pt_BR at
  the maximized 1440p/1.5 width (~1700px) hid the whole actions row
  (view, Columns, Preferences, hamburger) in Kirigami's overflow; the
  subprocess case in `test_kirigami_app.py` pins the desktop style and a
  larger font.
- The actions row's separators are `ToolSeparator`s with
  `orientation: Qt.Vertical`. In Qt 6.12 `horizontal` and `vertical` are
  read-only mirrors, so assigning either fails at load; `MenuSeparator`
  is a horizontal line and does not work inside a `RowLayout`.
- Content windows (settings and friends) are separate modal `Window`s
  (`WindowModal`, transient on the main window): resizable, no PageRow
  tiling surprises. Tests drive them through `topLevelWindows()` by
  title, clicking on the window itself.
- The shell builds a `QApplication`, on purpose: on Plasma the platform
  theme supplies the tray icon through a `KStatusNotifierItem`, whose
  constructor creates a `QMenu` — a `QWidget` — so a `QGuiApplication`
  aborts the process inside `QSystemTrayIcon.show()` ("Cannot create a
  QWidget without `QApplication`"). Do not "clean" it back. The tray
  context menu is a native `QMenu` in `gui/tray.py`: the Plasma SNI host
  only shows a menu the app exports through `setContextMenu()` and never
  delivers `activated(Context)` without one, so a QML menu could not be
  opened from the tray at all. `QSystemTrayIcon` and `QMenu` in
  `gui/tray.py`, plus `QApplication` in `gui/kirigami_app.py`, are the
  only QtWidgets names the tree may import (`tests/test_no_widgets.py`
  defines done). The native menu skips invisible actions outright, so
  conditional entries (recents separators, Global Defaults) are simply
  left out — the blank-row collapse QQC2 needs does not apply here.
  Recents and Global Defaults rebuild on `aboutToShow`; the host
  positions the menu under the icon, so no `geometry()`/`QCursor.pos()`
  plumbing to `popup()`. Zero QtWidgets would need a hand-rolled
  StatusNotifierItem + `com.canonical.dbusmenu` (~400 lines, no new
  dependency); PyKF6's `KStatusNotifierItem` still wants `QMenu` and a
  `QApplication`, so it is dominated and adds an ABI-matched runtime
  dependency. Qt documents `QSystemTrayIcon` on Linux as a
  StatusNotifierItem client, so both land in the same place on the
  desktop; only the hand-rolled one buys module purity. Its labels are
  the only Python-translatable strings, in a `TrayMenu` context: system
  `lupdate6` reads Python natively and writes `{expr}` placeholders
  where the retired `pylupdate6` wrote `{}` — adjust by hand, the
  extraction itself is clean.
- Kirigami's ApplicationWindow ships a built-in Quit action bound to
  the quit sequence that calls `close()` (not quit): clear
  `quitAction.shortcut` at startup or Ctrl+Q closes-to-tray instead
  of quitting.
- The shell is single-instance: `kirigami_app.single_instance()` listens
  on `$TMPDIR/tkarcade-gui-<uid>` (QtNetwork) and a second launch pings
  "show" and exits 0 before building any UI; `show_requested()` brings
  the window back from the tray. Do not add a second window path.
- A `Window` declared inside another one never shows while the
  enclosing window is hidden (`visible = true` and `show()` both no-op,
  Qt 6.12). The standalone editor (`Editor.qml`) therefore creates its
  windows with `createObject(null)` and keeps them in JS properties
  (no QObject parent); the shell's own windows are nested and only ever
  shown while the main window is visible.

## Test driver

`tests/test_kirigami_qml.py` runs `kirigami_qml_cases.py` in short-lived
`pytest` subprocesses (the whole file aborts in one process on Qt 6.12
GC teardown); a batch that aborts re-runs its swallowed cases as a
group, isolating the one case that stops the group, and a case counts as
passed once its `PASSED` line printed (a teardown segfault after it is
expected).

- Fast loop without QML (~30s): `pytest tests/ -q -m "not qml"`, which
  `scripts/check.sh` runs. Full run (~2 min on 4 cores): `pytest
  tests/ -q`. The
  marker covers exactly one node, `test_qml_suite_isolated`, so a check
  run ends with "1 deselected" — expected, not a skipped case: that node
  is the driver that runs every QML case in subprocesses.
- QML source wiring checks (Ctrl+Q, Escape and Enter in every dialog)
  live in `tests/test_qml_static.py`, in the fast suite: they only read
  the `.qml` files and need no Qt instance, so they cost milliseconds.
- Fast QML loop while iterating:
  `pytest tests/kirigami_qml_cases.py -o python_files="*.py" -k <keyword>`
  runs the matching cases in one process, in seconds (e.g.
  `-k "settings or prefs"`). Run the full driver once, on the diff that
  goes to approval.
- Never wrap a `Controls.Menu` from Python: not the object itself
  (`findChild(QObject, "hamburgerMenu")`, `children()`), and not through
  a `findChildren(QObject)` walk over a window that contains one. The
  wrapper poisons PySide 6.12 for the rest of the process: once that
  engine is destroyed, the next engine's items cannot all be wrapped, so
  `findChild` returns None (measured: `test_prefs_toolbar_button_opens`
  then `test_issue_badge_shows_severity` in one process, where the table
  delegate lost `runningIndicator` and `issueBadge`; the driver used to
  hide it by re-running the failed case alone). Read popup state from
  QML instead — `gameMenuOpen`/`headerMenuOpen` on the page,
  `menuOpen`/`menuEntryTexts` on the burger, `profileMenuOpen` on the
  settings window — and MenuItem objects by objectName. Walk a window
  with `findChildren(QQuickItem)`, never `findChildren(QObject)`: a
  Menu is a QObject, not an Item, so the typed walk skips it. The
  shell's own key routing follows the same rule: `model.py`'s Escape
  filter looks for a visible `QQuickPopupItem` instead of scanning the
  popup objects.
- Knobs: `TKARCADE_QML_BATCH` (cases per subprocess; default 8 serial,
  10 up to four workers, 2 above) and `TKARCADE_QML_WORKERS` (default one
  per CPU, capped at 8). Parallel runs can flake timing-sensitive cases
  under load: set `TKARCADE_QML_WORKERS=1` to force serial.
- `pytest -v -rP tests/test_kirigami_qml.py` prints one line per
  finished batch with its wall time; the `-git` PKGBUILD runs it that
  way so a slow build names the culprit (plus `--show-capture=stdout`:
  plain `-rP` also dumps the captured log/stderr of every passing
  test).
- Failures are bounded: the assertion shows a tail per case and the
  `/tmp/tkarcade-qml-fail-*.log` path with the full output.
- Single case:
  `pytest "tests/kirigami_qml_cases.py::<name>" -o python_files="*.py"`.
- Kirigami header actions overflow silently: when the title area
  plus the actions row exceed the header width, the actions row is
  dropped whole (`visible: false`, no overflow affordance with a
  custom `titleDelegate`). Any toolbar change can tip it over. The
  icons row therefore lives inside our own title row, whose width
  math subtracts the row's measured `implicitWidth` (via a
  `Binding`, like the issues checkbox) instead of Kirigami's
  actions machinery. A session without a resolvable icon theme
  (remote Wayland) also blanks every glyph while the buttons stay
  clickable; `kirigami_app._ensure_icon_theme` probes once at
  startup and only then adds the standard search path / fallback
  theme names, leaving healthy sessions untouched.
- `Kirigami.OverlaySheet` emits binding-loop warnings
  (`implicitHeight` against its own `y`, and `shortHeaderMargins`
  in its close button) merely by being instantiated with a
  header. Instantiate it lazily behind a `Loader` (with
  `anchors.fill: parent`, or it positions against a 0×0 box),
  size it from the content's `Layout.preferredWidth/Height`, and
  expect the `shortHeaderMargins` loop on open — it is in
  `OFFSCREEN_NOISE` for the tests. Right-docking overrides
  `x`/`y`/`height` explicitly, which also breaks the template's
  implicit-height cycle.
- `kf.kirigami.layouts: Could not create delegate for ToolBarLayout`
  plus `Object or context destroyed during incubation` appears
  sporadically during use (view switches, drawer toggles) and is
  not reproducible offscreen: it is the upstream incubation abort
  when a delegate is destroyed mid-creation. Harmless — the
  delegate is recreated; only revisit if it gains a pattern.
