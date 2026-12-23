import QtQuick
import QtQml
import QtQml.Models as QQmlModels
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Controls as Controls
import QtQuick.Effects
import org.kde.kirigami as Kirigami
import org.kde.kirigami.layouts as KL

// Games page: search + view split-button on top, the selected view
// below (details list or gallery-style cards), counts at the bottom.
// Plain Page (not ScrollablePage): ScrollablePage adopts a single
// Flickable child, so the switchable views need explicit geometry
// instead. Art kind, card columns and sort live in the arrow popup.
Kirigami.Page {
    id: gamesPage
    objectName: "gamesPage"
    // Focus-chain quit: fires even where the Shortcut map stays silent.
    // Ctrl+A only reaches here when the focused item did not take it (a
    // text field selects its own text first).
    Keys.onPressed: (event) => {
        if (event.key === Qt.Key_Q && (event.modifiers & Qt.ControlModifier)) {
            event.accepted = true
            Qt.quit()
        } else if (event.matches(StandardKey.SelectAll)) {
            event.accepted = true
            gamesPage.selectAllGames()
        } else if (event.key === Qt.Key_E && (event.modifiers & Qt.ControlModifier)) {
            event.accepted = true
            if (gamesPage.primarySelected !== "") {
                gamesPage.openGameSettings(gamesPage.primarySelected)
            }
        } else if (event.key === Qt.Key_R && (event.modifiers & Qt.ControlModifier)) {
            event.accepted = true
            gameModel.reload()
        }
    }
    title: qsTr("Games")
    // Title slot carries buttons + filter (TKS has no title text): a
    // plain RowLayout honors fillWidth, so the filter stays centered
    // while the actions row (view icons) pins right at any width.
    titleDelegate: RowLayout {
        id: titleRow
        // Content-sized (no fill/preferred tug-of-war with the toolbar):
        // fixed elastics + fixed filter keep geometry identical at any
        // width, so nothing ever hides or overflows.
        spacing: Kirigami.Units.smallSpacing
        // The filter cap follows the real button widths. A fixed guess
        // left translated labels (wider than English) pushing the
        // actions row into overflow; the ids live in this Component,
        // so the page scope cannot measure them.
        property real buttonsWidth: btnPlay.implicitWidth + btnAdd.implicitWidth + btnEdit.implicitWidth + btnRemove.implicitWidth
        // The issues checkbox is a fixed item beside the filter. Its width
        // comes from the Binding below the checkbox: a direct id reference
        // here evaluates before the child exists and logs a ReferenceError.
        property real issuesWidth: 0
        // The tag filter joins the icon-only buttons in compact mode, so
        // its width stays small enough for the filter beside it.
        property real tagWidth: 0
        property real viewsWidth: 0
        // What the title slot has for this row: the window minus the room
        // the actions row keeps and the gaps between the row's items.
        // Everything below works from this one number, so the row can never
        // grow past its slot (which wraps the actions row out of the header).
        property real available: gamesPage.width - iconsWidth - gamesPage.titleReserve - 10 * Kirigami.Units.smallSpacing
        property real fixedWidth: buttonsWidth + issuesWidth + tagWidth + viewsWidth
        property real iconsWidth: 0
        // The 120 floor yields only when the row would overrun its slot:
        // a narrow field beats Kirigami pushing the actions row away.
        property int filterWidth: Math.max(120, Math.min(gamesPage.titleFilterWant, available - fixedWidth))
        property real slack: Math.max(0, available - fixedWidth - filterWidth)
        // The pair shares the slack; the left one also absorbs the buttons
        // width, so the filter sits centered instead of pushed right.
        readonly property real spacerAWidth: Math.max(0, (slack - buttonsWidth) / 2)
        Controls.ToolButton {
            id: btnPlay
            objectName: "titlePlay"
            // Play becomes Stop while the selected game's launcher runs,
            // and the tooltip names that game.
            text: gamesPage.primaryRunning ? qsTr("Stop") : actionPlay.text
            icon.name: gamesPage.primaryRunning ? gameModel.iconName(["media-playback-stop", "process-stop"]) : actionPlay.icon.name
            display: gamesPage.compactToolbar ? Controls.AbstractButton.IconOnly : Controls.AbstractButton.TextBesideIcon
            Controls.ToolTip.text: gamesPage.primaryRunning ? qsTr("Stop %1").arg(gamesPage.primaryRunningName) : (gamesPage.compactToolbar ? text : "")
            Controls.ToolTip.visible: hovered && (gamesPage.primaryRunning || gamesPage.compactToolbar)
            onClicked: gamesPage.primaryRunning ? gameModel.terminate(gamesPage.primarySelected) : gamesPage.playSelected()
        }
        Controls.ToolButton {
            id: btnAdd
            objectName: "titleAdd"
            text: actionAdd.text
            icon.name: actionAdd.icon.name
            display: gamesPage.compactToolbar ? Controls.AbstractButton.IconOnly : Controls.AbstractButton.TextBesideIcon
            Controls.ToolTip.text: gamesPage.compactToolbar ? text : ""
            Controls.ToolTip.visible: hovered && gamesPage.compactToolbar
            onClicked: addGameDialog.open()
        }
        Controls.ToolButton {
            id: btnEdit
            objectName: "titleEdit"
            text: actionEdit.text
            icon.name: actionEdit.icon.name
            display: gamesPage.compactToolbar ? Controls.AbstractButton.IconOnly : Controls.AbstractButton.TextBesideIcon
            Controls.ToolTip.text: gamesPage.compactToolbar ? text : ""
            Controls.ToolTip.visible: hovered && gamesPage.compactToolbar
            onClicked: gamesPage.openSettingsForSelection()
        }
        Controls.ToolButton {
            id: btnRemove
            objectName: "titleRemove"
            text: actionRemove.text
            icon.name: actionRemove.icon.name
            display: gamesPage.compactToolbar ? Controls.AbstractButton.IconOnly : Controls.AbstractButton.TextBesideIcon
            Controls.ToolTip.text: gamesPage.compactToolbar ? text : ""
            Controls.ToolTip.visible: hovered && gamesPage.compactToolbar
            onClicked: gamesPage.openRemoveDialog()
        }
        Item {
            objectName: "toolbarSpacerA"
            // Smaller twin: equal elastics center the filter B/2 off (the
            // buttons width pushes it right), so the left one absorbs the
            // buttons width back out. The pair shares the slack, so a
            // narrow window simply has no slack to share.
            implicitWidth: titleRow.spacerAWidth
        }
        Kirigami.SearchField {
            id: searchField
            objectName: "searchField"
            Component.onCompleted: gamesPage.searchFieldItem = searchField
            // Page-based (never our own row width: that loops). Narrow
            // pages get a shorter filter so the icons still fit.
            // Shared with the elastics below (single source of truth).
            implicitWidth: titleRow.filterWidth
            placeholderText: qsTr("Filter by Name or ID…")
            Controls.ToolTip.text: qsTr("Operators: tag:, category:, status:, origin:, runtime:, tier:, favorite:, played:>10h")
            Controls.ToolTip.visible: hovered && text === ""
            onTextChanged: gameFilter.textQuery = text
            // Esc clears the text first (filter empties); a second
            // press on the empty field drops focus back to the page.
            Keys.onEscapePressed: (event) => {
                if (text !== "") {
                    text = ""
                } else {
                    focus = false
                    gameTable.forceActiveFocus()
                }
                event.accepted = true
            }
            Keys.onReturnPressed: {
                gameTable.forceActiveFocus()
            }
            Keys.onDownPressed: {
                gameTable.forceActiveFocus()
            }
        }
        Controls.ToolButton {
            id: viewsButton
            objectName: "viewsButton"
            text: qsTr("Views")
            icon.name: gameModel.iconName(["view-filter", "view-list-details", "bookmarks"])
            display: gamesPage.compactToolbar
                ? Controls.AbstractButton.IconOnly : Controls.AbstractButton.TextBesideIcon
            highlighted: gameFilter.activeView !== ""
            Controls.ToolTip.text: qsTr("Views and Advanced Filters")
            Controls.ToolTip.visible: hovered && gamesPage.compactToolbar
            Component.onCompleted: gamesPage.viewsButtonItem = viewsButton
            onClicked: viewsPopup.open()
        }
        Binding {
            target: titleRow
            property: "viewsWidth"
            value: viewsButton.implicitWidth + Kirigami.Units.smallSpacing
        }
        Controls.ToolButton {
            id: tagFilterButton
            objectName: "tagFilterButton"
            visible: gameModel.hasTags
            text: qsTr("Tags")
            icon.name: gameModel.iconName(["tag", "tag-symbolic", "tag-places"])
            display: gamesPage.compactToolbar ? Controls.AbstractButton.IconOnly : Controls.AbstractButton.TextBesideIcon
            highlighted: gameFilter.tagKeys.length > 0
            Controls.ToolTip.text: qsTr("Filter by Tags")
            Controls.ToolTip.visible: hovered && gamesPage.compactToolbar
            Component.onCompleted: gamesPage.tagFilterItem = tagFilterButton
            onClicked: tagFilterPopup.open()
        }
        Binding {
            target: titleRow
            property: "tagWidth"
            value: tagFilterButton.visible
                ? tagFilterButton.implicitWidth + Kirigami.Units.smallSpacing : 0
        }
        Controls.CheckBox {
            id: issuesOnlyCheck
            objectName: "issuesOnlyCheck"
            // The label costs ~90px: below 1000 the box keeps the space for
            // the filter and the tooltip names it.
            text: gamesPage.width >= 1000 ? qsTr("With Issues Only") : ""
            checked: gameFilter.issuesOnly
            onToggled: gameFilter.issuesOnly = checked
            Controls.ToolTip.text: qsTr("With Issues Only")
            Controls.ToolTip.visible: hovered && text === ""
        }
        Binding {
            target: titleRow
            property: "issuesWidth"
            value: issuesOnlyCheck.implicitWidth + Kirigami.Units.smallSpacing
        }
        Item {
            objectName: "toolbarSpacerB"
            // Larger twin (see spacerA). Zeroed on tiny pages with
            // its twin.
            implicitWidth: Math.max(0, titleRow.slack - titleRow.spacerAWidth)
        }
        Binding {
            target: titleRow
            property: "iconsWidth"
            value: iconsRow.implicitWidth
        }

        RowLayout {
        id: iconsRow
        objectName: "toolbarIcons"
        Layout.minimumWidth: implicitWidth
        spacing: 0
        Component.onCompleted: {
            // titleDelegate scope hides ids from the page: publish
            // for popups that anchor on these items.
            gamesPage.viewArrowItem = viewArrow
            gamesPage.toolbarIconsItem = iconsRow
        }
        Controls.ToolButton {
            id: viewButton
            objectName: "viewButton"
            icon.name: gamesPage.viewIcon()
            Accessible.name: qsTr("Switch Library View")
            HoverHandler { id: viewButtonHover }
            Controls.ToolTip {
                objectName: "viewButtonTip"
                text: qsTr("Switch Library View")
                visible: viewButtonHover.hovered
            }
            onClicked: gamesPage.cycleView()
        }
        Controls.ToolButton {
            id: viewArrow
            objectName: "viewArrow"
            text: "▼"
            Accessible.name: qsTr("View Options")
            HoverHandler { id: viewArrowHover }
            Controls.ToolTip {
                objectName: "viewArrowTip"
                text: qsTr("View Options")
                visible: viewArrowHover.hovered
            }
            // Deferred past the release: opening synchronously
            // lets the same release dismiss the popup instantly.
            onClicked: Qt.callLater(viewOptions.open)
        }
        Controls.ToolButton {
            objectName: "columnsButton"
            icon.name: gameModel.iconName(["view-column", "view-split-left-right", "configure"])
            Accessible.name: qsTr("Configure Columns")
            HoverHandler { id: columnsButtonHover }
            Controls.ToolTip {
                objectName: "columnsButtonTip"
                text: qsTr("Configure Columns")
                visible: columnsButtonHover.hovered
            }
            onClicked: gamesPage.openDialog(columnsDialog)
        }
        Controls.ToolButton {
            objectName: "infoPanelButton"
            icon.name: gameModel.iconName(["dialog-information", "view-info", "help-about"])
            checkable: true
            checked: gamesPage.infoPanel
            Accessible.name: qsTr("Game Info Panel")
            HoverHandler { id: infoPanelButtonHover }
            Controls.ToolTip {
                objectName: "infoPanelButtonTip"
                text: qsTr("Game Info Panel")
                visible: infoPanelButtonHover.hovered
            }
            onClicked: {
                gamesPage.infoPanel = checked
                gameModel.savePrefs({infoPanel: checked})
                if (!checked && infoSheetLoader.item) {
                    infoSheetLoader.item.close()
                }
            }
        }
        Controls.ToolSeparator {
            orientation: Qt.Vertical
        }
        Controls.ToolButton {
            objectName: "defaultsButton"
            icon.name: gameModel.iconName(["bookmarks", "document-properties", "settings-configure"])
            Accessible.name: qsTr("Profiles")
            HoverHandler { id: defaultsButtonHover }
            Controls.ToolTip {
                objectName: "defaultsButtonTip"
                text: qsTr("Profiles")
                visible: defaultsButtonHover.hovered
            }
            onClicked: gamesPage.openDefaultsSettings()
        }
        Controls.ToolButton {
            objectName: "prefsButton"
            icon.name: gameModel.iconName(["preferences-system", "configure", "settings-configure"])
            Accessible.name: qsTr("Preferences")
            HoverHandler { id: prefsButtonHover }
            Controls.ToolTip {
                objectName: "prefsButtonTip"
                text: qsTr("Preferences")
                visible: prefsButtonHover.hovered
            }
            onClicked: {
                prefsDialog.load()
                prefsDialog.open()
            }
        }
        Controls.ToolSeparator {
            orientation: Qt.Vertical
        }
        Controls.ToolButton {
            objectName: "hamburgerButton"
            icon.name: gameModel.iconName(["overflow-menu", "application-menu"])
            Accessible.name: qsTr("More Actions")
            HoverHandler { id: hamburgerButtonHover }
            Controls.ToolTip {
                objectName: "hamburgerButtonTip"
                text: qsTr("More Actions")
                visible: hamburgerButtonHover.hovered
            }
            // Test-facing state: tests never wrap the Menu in
            // Python (docs/QML-NOTES.md), so the popup reports
            // itself and its entries here.
            readonly property bool menuOpen: hamburgerMenu.visible
            readonly property var menuEntryTexts: {
                var texts = []
                for (var i = 0; i < hamburgerMenu.count; ++i) {
                    var entry = hamburgerMenu.itemAt(i)
                    texts.push(entry ? entry.text : "")
                }
                return texts
            }
            // Same release-dismiss race as above.
            onClicked: Qt.callLater(hamburgerMenu.popup)
            Controls.Menu {
                            id: hamburgerMenu
                            objectName: "hamburgerMenu"
                            // Library first: whole-library data and
                            // the launch history, then the per-game
                            // tools, the maintenance entries and the
                            // app entries.
                            Controls.MenuItem {
                                objectName: "menuAddSteam"
                                visible: gameModel.unconfiguredSteamCount > 0
                                text: qsTr("Add Steam Games (%1)…").arg(
                                    gameModel.unconfiguredSteamCount)
                                onTriggered: steamBatchDialog.openFor(
                                    Controls.ApplicationWindow.window)
                            }
                            Controls.MenuItem {
                                objectName: "menuScanFolder"
                                text: qsTr("Scan Folder…")
                                onTriggered: gamesPage.openFolderScan()
                            }
                            Controls.MenuItem {
                                objectName: "menuPrefixes"
                                text: qsTr("Prefixes…")
                                onTriggered: prefixesDialog.openFor(
                                    Controls.ApplicationWindow.window)
                            }
                            Controls.MenuItem {
                                objectName: "menuImport"
                                text: qsTr("Import...")
                                onTriggered: importDialog.open()
                            }
                            Controls.MenuItem {
                                objectName: "menuImportCollections"
                                text: qsTr("Import Collections…")
                                onTriggered: gamesPage.openCollectionsDialog()
                            }
                            Controls.MenuItem {
                                objectName: "menuExport"
                                text: qsTr("Export...")
                                onTriggered: {
                                    gamesPage.exportAppids = []
                                    exportArtworkCheck.checked = false
                                    exportDialog.open(Controls.ApplicationWindow.window)
                                }
                            }
                            Controls.MenuItem {
                                objectName: "menuHistory"
                                text: qsTr("History...")
                                onTriggered: gamesPage.openHistory()
                            }
                            Controls.Menu {
                                objectName: "menuHiddenGames"
                                title: qsTr("Hidden Games")
                                Controls.MenuItem {
                                    objectName: "menuHiddenHide"
                                    text: qsTr("Don't Show")
                                    checkable: true
                                    checked: gameModel.hiddenGamesMode === "hide"
                                    onTriggered: gamesPage.setHiddenGamesMode("hide")
                                }
                                Controls.MenuItem {
                                    objectName: "menuHiddenSeparate"
                                    text: qsTr("Show Hidden Last")
                                    checkable: true
                                    checked: gameModel.hiddenGamesMode === "separate"
                                    onTriggered: gamesPage.setHiddenGamesMode("separate")
                                }
                                Controls.MenuItem {
                                    objectName: "menuHiddenOnly"
                                    text: qsTr("Only Hidden")
                                    checkable: true
                                    checked: gameModel.hiddenGamesMode === "only"
                                    onTriggered: gamesPage.setHiddenGamesMode("only")
                                }
                            }
                            Controls.MenuSeparator {
                            }
                            // Widgets Tools menu, same order: Validate
                            // Game leads the tool entries.
                            Controls.MenuItem {
                                objectName: "menuValidate"
                                text: qsTr("Validate Game")
                                onTriggered: {
                                    if (gamesPage.selectedIds.length === 0) {
                                        gamesPage.notify(qsTr("Select a Game First."))
                                        return
                                    }
                                    gamesPage.openValidateDialog(gamesPage.selectedIds[0])
                                }
                            }
                            Controls.MenuItem {
                                objectName: "menuValidateAll"
                                text: qsTr("Validate All Games")
                                onTriggered: gamesPage.openValidateAllDialog()
                            }
                            Controls.MenuItem {
                                text: qsTr("Open Ludusavi...")
                                onTriggered: {
                                    var msg = gameModel.openLudusavi()
                                    if (msg !== "") {
                                        gamesPage.notify(msg)
                                    }
                                }
                            }
                            Controls.MenuItem {
                                text: qsTr("Open Logs Folder")
                                onTriggered: {
                                    if (!gameModel.openPath(gameModel.logsDir())) {
                                        gamesPage.notify(qsTr("Could Not Open the Logs Folder."))
                                    }
                                }
                            }
                            Controls.MenuItem {
                                objectName: "menuCopyDiagnostics"
                                text: qsTr("Copy Diagnostics")
                                onTriggered: gamesPage.notify(
                                    gameModel.copyText(
                                        gameModel.diagnosticsText(gamesPage.primarySelected)))
                            }
                            Controls.MenuSeparator {
                            }
                            // Library maintenance: whole-library edits,
                            // not per-game tools.
                            Controls.MenuItem {
                                text: qsTr("Clean Up Leftovers...")
                                onTriggered: {
                                    var rows = gamesPage.freshRows(
                                        gameModel.orphanedLeftovers())
                                    if (rows.length === 0) {
                                        gamesPage.notify(qsTr("No Leftovers Found."))
                                        return
                                    }
                                    cleanupDialog.rows = rows
                                    gamesPage.openDialog(cleanupDialog)
                                }
                            }
                            Controls.MenuItem {
                                objectName: "menuRemovedGames"
                                text: qsTr("Restore Removed Games...")
                                onTriggered: {
                                    trashDialog.reload()
                                    if (trashDialog.rows.length === 0) {
                                        gamesPage.notify(qsTr("No Removed Games in the Trash."))
                                        return
                                    }
                                    gamesPage.openDialog(trashDialog)
                                }
                            }
                            Controls.MenuItem {
                                objectName: "menuRemoveUninstalled"
                                text: qsTr("Remove Uninstalled Games...")
                                onTriggered: {
                                    var ids = gameModel.uninstalledGames()
                                    if (ids.length === 0) {
                                        gamesPage.notify(qsTr("No Uninstalled Games Found."))
                                        return
                                    }
                                    removeMissingDialog.targets = ids
                                    gamesPage.openDialog(removeMissingDialog)
                                }
                            }
                            Controls.MenuItem {
                                text: qsTr("Reload")
                                onTriggered: {
                                    gameModel.reload()
                                    gamesPage.ensureSelection()
                                }
                            }
                            Controls.MenuSeparator {
                            }
                            Controls.MenuItem {
                                objectName: "menuHelp"
                                text: qsTr("Help...")
                                onTriggered: helpDialog.open()
                            }
                            Controls.MenuItem {
                                text: qsTr("About...")
                                onTriggered: aboutDialog.open()
                            }
                            Controls.MenuSeparator {
                            }
                            Controls.MenuItem {
                                text: qsTr("Quit")
                                onTriggered: Qt.quit()
                            }
                        }
        }
    }
    }
    // Flush against the window toolbar, like plasma-systemmonitor.
    topPadding: 0
    leftPadding: 0
    rightPadding: 0
    bottomPadding: 0

    property string viewMode: "list"
    // List art: "icon" (square 32 px) or "banner" (wide, the Lutris
    // look); the banner falls back to the icon when the game has none.
    property string listArt: "icon"
    // Cards per row, chosen in the View menu (2..6).
    property int cardColumns: 4
    // Exact column width: a GridLayout stretches a lone card over the
    // empty columns, so the width is computed and pinned per card.
    readonly property real cardWidth: Math.max(
        Kirigami.Units.gridUnit * 6,
        (cardGrid.width - Kirigami.Units.largeSpacing * (cardColumns + 2)
            - (cardVBar.visible ? cardVBar.width : 0))
            / Math.max(1, cardColumns))
    // Footer and content height beyond the 2:3 banner; every card shares it.
    readonly property real cardHeight: cardWidth * 1.5 + Kirigami.Units.gridUnit * 4.8
    // Full-width Hidden Games header band above the hidden card group.
    readonly property real hiddenHeaderHeight: Kirigami.Units.gridUnit * 2
    readonly property var gameView: gameFilter.viewModel
    // TableView caches its row heights: the banner mode doubles them.
    // Deferred: a direct forceLayout() runs before the delegates rebind
    // their implicitHeight and caches the old height again.
    onListArtChanged: {
        Qt.callLater(gameTable.forceLayout)
        gameModel.saveLibraryView(viewMode, listArt, cardColumns)
    }
    onCardColumnsChanged: {
        gamesPage.syncViewColumns()
        gameModel.saveLibraryView(viewMode, listArt, cardColumns)
    }
    property var selectedIds: []
    readonly property var localSelectedIds: gameModel.localGameIds(selectedIds)
    readonly property var selectedHiddenIds: {
        var hidden = gameModel.hiddenIds
        var out = []
        for (var i = 0; i < selectedIds.length; ++i) {
            if (hidden.indexOf(selectedIds[i]) >= 0) {
                out.push(selectedIds[i])
            }
        }
        return out
    }
    readonly property var selectedVisibleIds: {
        var hidden = gameModel.hiddenIds
        var out = []
        for (var i = 0; i < selectedIds.length; ++i) {
            if (hidden.indexOf(selectedIds[i]) < 0) {
                out.push(selectedIds[i])
            }
        }
        return out
    }
    readonly property var selectedFavoriteIds: {
        var favs = gameModel.favoriteIds
        var out = []
        for (var i = 0; i < selectedIds.length; ++i) {
            if (favs.indexOf(selectedIds[i]) >= 0) {
                out.push(selectedIds[i])
            }
        }
        return out
    }
    readonly property var selectedNonFavoriteIds: {
        var favs = gameModel.favoriteIds
        var out = []
        for (var i = 0; i < selectedIds.length; ++i) {
            if (favs.indexOf(selectedIds[i]) < 0) {
                out.push(selectedIds[i])
            }
        }
        return out
    }
    // Display preferences own their own copies: the games page outlives
    // the Preferences dialog, which announces a successful save.
    property bool libraryBackdrop: false
    property bool backgroundPreview: false
    // Info panel toggle ([ui] info_panel); the sheet itself is
    // GameInfoSheet.qml, opened from the Game column/card click.
    property bool infoPanel: false
    // Percent of the picture that shows through the theme dim.
    property int backdropVisibility: 30
    property bool backdropBold: false
    // Bold text across the library (list and cards), independent of the
    // backdrop; headers and gutters keep their own weight.
    readonly property bool boldLibraryText: backdropBold
    // Bumped when stored art changes, so the backdrop binding reloads.
    property int artworkRevision: 0
    // The selected game's wide art ("" when the pref is off, nothing is
    // selected, or the game has no art).
    readonly property string backdropUrl: {
        var _revision = artworkRevision
        return libraryBackdrop && primarySelected !== ""
            ? gameModel.artworkPreview(primarySelected, "background", "") : ""
    }
    property string anchorId: ""
    // Set by a user-cleared selection: background refreshes must not
    // re-select the first row behind the user's back.
    property bool selectionCleared: false
    property int hoveredRow: -1
    readonly property bool onlyHiddenEmpty:
        gameModel.hiddenGamesMode === "only" && gameModel.hiddenIds.length === 0
    property string sortRole: gameFilter.librarySortRole
    property bool sortDescending: gameFilter.librarySortDescending
    property string notice: ""
    // Sticky status line (widgets QLabel): "Launched X." stayed until the
    // next message, while `notice` is the transient one.
    property string statusMessage: ""
    property var appDrawer: null
    property var viewArrowItem: null
    property var toolbarIconsItem: null
    property var tagFilterItem: null
    property var viewsButtonItem: null
    property var searchFieldItem: null
    property bool recentSortActive: false
    property string preRecentSortRole: ""
    property bool preRecentSortDescending: false
    // Narrow windows show the four action buttons icon-only so the
    // filter and view icons still fit. Window-based (not page-based):
    // a collapsed drawer must not flip narrow windows back to text.
    property bool compactToolbar: (Controls.ApplicationWindow.window?.width ?? 0) < 1600
    // Title-row geometry (single source of truth). The icons row
    // lives inside the title row and its measured width comes out
    // of `available` there; this reserve is only the drawer handle
    // room in overlay mode, where the drawer button joins the
    // header. The filter clamps with a fit cap so the corner never
    // overflows.
    property int titleReserve: (gamesPage.appDrawer && gamesPage.appDrawer.modal && !gamesPage.appDrawer.collapsible) ? 48 : 0
    property int titleFilterWant: Math.min(1200, Math.max(300, gamesPage.width * 0.5))

    onViewModeChanged: {
        gamesPage.syncViewColumns()
        gameModel.saveLibraryView(viewMode, listArt, cardColumns)
        if (viewMode === "list") {
            // `selectedIds` is the only source of truth: the TableView clears
            // its selection model while it is hidden and clears it again when
            // it comes back (measured), so the mirror is re-applied once the
            // view has settled and never read back.
            Qt.callLater(gamesPage.applySelectionToTable)
        }
    }

    function syncViewColumns() {
        if (gameView) {
            gameView.columns = viewMode === "cards" ? cardColumns : 0
        }
    }

    function applySelectionToTable() {
        gameTable.selectionModel.clearSelection()
        for (var i = 0; i < selectedIds.length; i++) {
            var row = gameView.indexOf(selectedIds[i])
            if (row >= 0) {
                gameTable.selectionModel.select(
                    gameView.proxyIndex(row),
                    QQmlModels.ItemSelectionModel.Select | selectFlags())
            }
        }
        if (selectedIds.length > 0) {
            var first = gameView.indexOf(selectedIds[0])
            if (first >= 0) {
                gameTable.selectionModel.setCurrentIndex(
                    gameView.proxyIndex(first),
                    QQmlModels.ItemSelectionModel.NoUpdate)
            }
        }
    }

    function notify(text) {
        notice = text
        noticeTimer.restart()
    }

    // Completion status is stored as a stable code; the views own the
    // translated label and the color, like the other display strings.
    function statusLabel(code) {
        switch (code) {
        case "abandoned": return qsTr("Abandoned")
        case "beaten": return qsTr("Beaten")
        case "completed": return qsTr("Completed")
        case "not_played": return qsTr("Not Played")
        case "on_hold": return qsTr("On Hold")
        case "plan_to_play": return qsTr("Plan to Play")
        case "played": return qsTr("Played")
        case "playing": return qsTr("Playing")
        default: return ""
        }
    }

    function statusGlyph(code) {
        switch (code) {
        case "abandoned": return "✕"
        case "beaten": return "✓"
        case "completed": return "★"
        case "not_played": return "○"
        case "on_hold": return "Ⅱ"
        case "plan_to_play": return "◷"
        case "played": return "◐"
        case "playing": return "▶"
        default: return ""
        }
    }



    Timer {
        id: noticeTimer
        interval: 5000
        onTriggered: gamesPage.notice = ""
    }

    function viewIcon() {
        if (viewMode === "cards") {
            return "view-grid"
        }
        return "view-list-details"
    }

    // With the panel open (modal), Up/Down walk the games and the
    // sheet follows the selection; the table never sees the keys.
    Shortcut {
        objectName: "infoPanelPrev"
        sequence: "Up"
        context: Qt.ApplicationShortcut
        enabled: infoSheetLoader.item !== null && infoSheetLoader.item.opened
            && !infoSheetLoader.item.viewerOpen
        onActivated: gamesPage.moveInfoPanelSelection(-1)
    }
    Shortcut {
        objectName: "infoPanelNext"
        sequence: "Down"
        context: Qt.ApplicationShortcut
        enabled: infoSheetLoader.item !== null && infoSheetLoader.item.opened
            && !infoSheetLoader.item.viewerOpen
        onActivated: gamesPage.moveInfoPanelSelection(1)
    }
    Shortcut {
        objectName: "infoPanelEscape"
        sequence: "Esc"
        context: Qt.ApplicationShortcut
        // ApplicationShortcut: fires regardless of which item has focus.
        // The sheet template's CloseOnEscape does not reach a
        // Loader-hosted sheet, so the page takes Escape itself.
        enabled: infoSheetLoader.item !== null && infoSheetLoader.item.opened
            && !infoSheetLoader.item.viewerOpen
        onActivated: infoSheetLoader.item.close()
    }
    Shortcut {
        objectName: "helpShortcut"
        sequence: "F1"
        context: Qt.ApplicationShortcut
        onActivated: helpDialog.open()
    }
    Shortcut {
        objectName: "viewShortcutList"
        sequence: "Ctrl+1"
        onActivated: gamesPage.viewMode = "list"
    }
    Shortcut {
        objectName: "viewShortcutCards"
        sequence: "Ctrl+2"
        onActivated: gamesPage.viewMode = "cards"
    }
    Shortcut {
        objectName: "reloadShortcut"
        sequence: "F5"
        onActivated: gameModel.reload()
    }
    Shortcut {
        objectName: "prefsShortcut"
        sequence: "Ctrl+,"
        onActivated: {
            prefsDialog.load()
            prefsDialog.open()
        }
    }
    Shortcut {
        objectName: "commandPaletteShortcut"
        sequence: "Ctrl+K"
        onActivated: commandPalette.openPalette()
    }

    function openPalette() {
        commandPalette.openPalette()
    }

    function cycleView() {
        viewMode = viewMode === "list" ? "cards" : "list"
    }

    // Empty-state helpers: a filtered library is not an empty library.
    function filtersActive() {
        return gameFilter.textQuery !== ""
            || gameFilter.issuesOnly
            || gameFilter.sourceKey !== "all"
            || gameFilter.categoryKey !== ""
            || gameFilter.tagKeys.length > 0
            || gameFilter.statusKey !== ""
            || gameFilter.runtimeKey !== ""
            || gameFilter.historyOnly
            || gameFilter.favoritesOnly
            || gameFilter.collectionKey !== ""
            || gameFilter.activeView !== ""
    }

    function viewCriteria() {
        return {
            "origin": gameFilter.sourceKey,
            "category": gameFilter.categoryKey,
            "collection": gameFilter.collectionKey,
            "tags": gameFilter.tagKeys.slice(),
            "tag_match_any": gameFilter.tagMatchAny,
            "issues": gameFilter.issuesOnly,
            "status": gameFilter.statusKey,
            "runtime": gameFilter.runtimeKey,
            "history": gameFilter.historyOnly,
            "favorites": gameFilter.favoritesOnly
        }
    }

    function applyCriteria(c) {
        gameFilter.sourceKey = String(c.origin || "all")
        gameFilter.categoryKey = String(c.category || "")
        gameFilter.tagMatchAny = c.tag_match_any === true
        gameFilter.tagKeys = (c.tags || []).slice()
        gameFilter.issuesOnly = c.issues === true
        gameFilter.statusKey = String(c.status || "")
        gameFilter.runtimeKey = String(c.runtime || "")
        gameFilter.historyOnly = c.history === true
        gameFilter.favoritesOnly = c.favorites === true
        gameFilter.collectionKey = String(c.collection || "")
    }

    function rememberRecentSort() {
        if (!recentSortActive) {
            preRecentSortRole = sortRole
            preRecentSortDescending = sortDescending
            recentSortActive = true
        }
    }

    function leaveRecentSort() {
        if (!recentSortActive) {
            return
        }
        recentSortActive = false
        gameFilter.sortBy(preRecentSortRole || "gameName", preRecentSortDescending)
        gameTable.forceLayout()
    }

    function applyRecent() {
        rememberRecentSort()
        applyCriteria({
            "origin": "all",
            "category": "",
            "collection": "",
            "tags": [],
            "tag_match_any": false,
            "issues": false,
            "status": "",
            "runtime": "",
            "history": true,
            "favorites": false
        })
        gameFilter.sortBy("gameLastPlayed", true)
        gameTable.forceLayout()
        gameFilter.activeView = "__recent"
    }

    function applySavedView(name) {
        var rows = gameModel.savedViews()
        var found = null
        for (var i = 0; i < rows.length; i++) {
            if (String(rows[i].name) === String(name)) {
                found = rows[i]
                break
            }
        }
        if (found === null) {
            return
        }
        leaveRecentSort()
        applyCriteria(found)
        gameFilter.activeView = String(found.name)
        gameTable.forceLayout()
    }

    function applyCollection(key) {
        var found = false
        var rows = gameModel.importedCollections()
        for (var i = 0; i < rows.length; i++) {
            if (String(rows[i].key) === String(key)) {
                found = true
                break
            }
        }
        if (!found) {
            return
        }
        leaveRecentSort()
        applyCriteria({
            "origin": "all",
            "category": "",
            "collection": String(key),
            "tags": [],
            "tag_match_any": false,
            "issues": false,
            "status": "",
            "runtime": "",
            "history": false,
            "favorites": false
        })
        gameFilter.activeView = "__collection:" + String(key)
        gameTable.forceLayout()
    }

    function applyCustomCriteria(c) {
        leaveRecentSort()
        var merged = {
            "origin": c.origin,
            "category": c.category,
            "collection": c.collection || "",
            "tags": gameFilter.tagKeys.slice(),
            "tag_match_any": gameFilter.tagMatchAny,
            "issues": c.issues,
            "status": c.status,
            "runtime": c.runtime,
            "history": c.history,
            "favorites": c.favorites
        }
        applyCriteria(merged)
        gameFilter.activeView = ""
        gameTable.forceLayout()
    }

    function openFolderScan() {
        folderScanDialog.openFor(Controls.ApplicationWindow.window)
    }

    function openAdvancedFilters() {
        if (gamesPage.viewsButtonItem !== null) {
            // No focused popup stays open under the dialog.
            tagFilterPopup.close()
        }
        filterDialog.openFor(Controls.ApplicationWindow.window)
    }

    function openSaveViewDialog() {
        saveViewDialog.openSave()
    }

    function openCollectionsDialog() {
        collectionsDialog.openFor(Controls.ApplicationWindow.window)
    }

    function clearFilters() {
        leaveRecentSort()
        gameFilter.textQuery = ""
        gameFilter.issuesOnly = false
        gameFilter.tagKeys = []
        gameFilter.tagMatchAny = false
        gameFilter.categoryKey = ""
        gameFilter.sourceKey = "all"
        gameFilter.statusKey = ""
        gameFilter.runtimeKey = ""
        gameFilter.historyOnly = false
        gameFilter.favoritesOnly = false
        gameFilter.collectionKey = ""
        gameFilter.activeView = ""
        if (gamesPage.searchFieldItem !== null) {
            gamesPage.searchFieldItem.text = ""
        }
    }

    function issueReportText(reports) {
        var blocks = []
        for (var i = 0; i < reports.length; i++) {
            var lines = reports[i].issues.map(function(issue) {
                return "• " + issue
            })
            blocks.push(reports[i].name + "\n" + lines.join("\n"))
        }
        return blocks.join("\n\n")
    }

    function setSort(role, descending) {
        gameFilter.sortBy(role, descending)
        // QSortFilterProxyModel.sort() does not make TableView re-request
        // its rows (measured: the view stays one order behind). Force the
        // layout so the first click already shows the new order.
        gameTable.forceLayout()
    }

    function toggleSort(role) {
        if (sortRole === role) {
            setSort(role, !sortDescending)
        } else {
            setSort(role, false)
        }
    }

    function selectFlags() {
        return QQmlModels.ItemSelectionModel.Rows
    }

    function tableRowHeight() {
        return Kirigami.Units.gridUnit * 2
    }

    // Qt item views scrollTo() only reveal an off-screen row, and by the
    // least amount. Centering on every selection moved the clicked row out
    // from under the cursor, so a double-click's second click landed on a
    // different game. Mouse paths never scroll; the keyboard pairs this
    // with tableSelectAndReveal().
    function ensureTableRowVisible(row) {
        var h = tableRowHeight()
        var top = h * row
        var maxY = Math.max(0, gameTable.contentHeight - gameTable.height)
        if (top < gameTable.contentY) {
            gameTable.contentY = Math.min(maxY, top)
        } else if (top + h > gameTable.contentY + gameTable.height) {
            gameTable.contentY = Math.min(maxY, top + h - gameTable.height)
        }
    }

    // Keyboard parity with QTableView: select, then bring the row into
    // view.
    function firstGameRow() {
        for (var i = 0; i < gameView.count(); ++i) {
            if (gameView.idAt(i) !== "") {
                return i
            }
        }
        return -1
    }

    function lastGameRow() {
        for (var i = gameView.count() - 1; i >= 0; --i) {
            if (gameView.idAt(i) !== "") {
                return i
            }
        }
        return -1
    }

    // Keyboard parity with QTableView: select, then bring the row into
    // view.
    function tableSelectAndReveal(row) {
        if (row < 0 || row >= gameView.count() || gameView.idAt(row) === "") {
            return
        }
        tableSingleSelect(row)
        ensureTableRowVisible(row)
    }

    function tableSingleSelect(row) {
        if (row < 0 || row >= gameView.count() || gameView.idAt(row) === "") {
            return
        }
        var gid = gameView.idAt(row)
        selectedIds = [gid]
        selectionCleared = false
        anchorId = gid
        var index = gameView.proxyIndex(row)
        gameTable.selectionModel.setCurrentIndex(
            index,
            QQmlModels.ItemSelectionModel.ClearAndSelect | selectFlags())
    }

    function tableToggleRow(row) {
        if (row < 0 || row >= gameView.count() || gameView.idAt(row) === "") {
            return
        }
        var index = gameView.proxyIndex(row)
        gameTable.selectionModel.setCurrentIndex(
            index, QQmlModels.ItemSelectionModel.Toggle | selectFlags())
    }

    function tableRangeSelect(row) {
        var anchor = gameView.indexOf(anchorId)
        if (anchor < 0 || row < 0 || row >= gameView.count() || gameView.idAt(row) === "") {
            return
        }
        var from = Math.min(anchor, row)
        var to = Math.max(anchor, row)
        var range = []
        var rows = []
        for (var r = from; r <= to; r++) {
            var id = gameView.idAt(r)
            if (id !== "") {
                range.push(id)
                rows.push(r)
            }
        }
        selectedIds = range
        selectionCleared = false
        gameTable.selectionModel.clearSelection()
        for (var s = 0; s < rows.length; s++) {
            gameTable.selectionModel.select(
                gameView.proxyIndex(rows[s]),
                QQmlModels.ItemSelectionModel.Select | selectFlags())
        }
        gameTable.selectionModel.setCurrentIndex(
            gameView.proxyIndex(row), QQmlModels.ItemSelectionModel.NoUpdate)
    }

    function tablePageRows() {
        // Qt item views page by the rows that fit the viewport.
        return Math.max(1, Math.floor(gameTable.height / tableRowHeight()))
    }

    function moveTableSelectionPage(delta) {
        moveTableSelection(delta * tablePageRows())
    }

    function moveTableSelection(delta) {
        var currentRow = -1
        if (viewMode === "list") {
            var current = gameTable.selectionModel.currentIndex
            if (current !== undefined && current.valid && gameView.idAt(current.row) !== "") {
                currentRow = current.row
            }
        }
        if (currentRow < 0 && selectedIds.length > 0) {
            currentRow = gameView.indexOf(selectedIds[0])
        }
        var step = delta < 0 ? -1 : 1
        var remaining = Math.abs(delta)
        var target = currentRow >= 0 && gameView.idAt(currentRow) !== "" ? currentRow : -1
        while (remaining > 0) {
            var next = target < 0
                ? (step > 0 ? 0 : gameView.count() - 1)
                : target + step
            while (next >= 0 && next < gameView.count() && gameView.idAt(next) === "") {
                next += step
            }
            if (next < 0 || next >= gameView.count()) {
                break
            }
            target = next
            remaining -= 1
        }
        if (target >= 0 && target < gameView.count() && gameView.idAt(target) !== "") {
            tableSelectAndReveal(target)
        }
    }

    function select(gid) {
        selectedIds = [gid]
        selectionCleared = false
        anchorId = gid
        syncIndexes(gid)
    }

    // Ctrl+A (widgets QTableView/QListWidget parity): every row the filter
    // shows. The table mirror takes the whole set through
    // applySelectionToTable.
    function selectAllGames() {
        var ids = []
        for (var i = 0; i < gameView.count(); i++) {
            var id = gameView.idAt(i)
            if (id !== "") {
                ids.push(id)
            }
        }
        selectedIds = ids
        selectionCleared = false
        anchorId = ids.length > 0 ? ids[0] : ""
        if (viewMode === "list") {
            applySelectionToTable()
        }
    }

    // Clicking outside the rows drops the selection: the widgets
    // QTableView cleared its selection on a viewport click that hit no
    // model index. Called from the table's and the grid's empty area.
    function clearSelection() {
        selectedIds = []
        selectionCleared = true
        anchorId = ""
        if (gameTable.selectionModel !== null) {
            gameTable.selectionModel.clearSelection()
        }
    }

    function syncIndexes(gid) {
        var row = gameView.indexOf(gid)
        if (gamesPage.viewMode === "list") {
            tableSingleSelect(row)
        }
    }

    function toggleSelect(gid) {
        var kept = []
        for (var i = 0; i < selectedIds.length; i++) {
            if (selectedIds[i] !== gid) {
                kept.push(selectedIds[i])
            }
        }
        if (kept.length === selectedIds.length) {
            kept.push(gid)
        }
        selectedIds = kept
        selectionCleared = kept.length === 0
        anchorId = gid
        if (gamesPage.viewMode === "list") {
            tableToggleRow(gameView.indexOf(gid))
        }
    }

    function extendSelect(gid) {
        var anchor = gameView.indexOf(anchorId)
        var target = gameView.indexOf(gid)
        if (anchor < 0 || target < 0) {
            select(gid)
            return
        }
        if (gamesPage.viewMode === "list") {
            tableRangeSelect(target)
            return
        }
        var from = Math.min(anchor, target)
        var to = Math.max(anchor, target)
        var range = []
        for (var row = from; row <= to; row++) {
            var id = gameView.idAt(row)
            if (id !== "") {
                range.push(id)
            }
        }
        selectedIds = range
        selectionCleared = false
    }

    function tapGame(gid, mods) {
        if (mods & Qt.ControlModifier) {
            toggleSelect(gid)
        } else if (mods & Qt.ShiftModifier) {
            extendSelect(gid)
        } else {
            select(gid)
        }
    }

    function ensureSelection() {
        // The page owns the selection: keep the ids the model still has
        // (nothing is read back from the table's selection model) and put
        // the table mirror back when the list view is the one on screen.
        var kept = []
        for (var i = 0; i < selectedIds.length; i++) {
            if (gameView.indexOf(selectedIds[i]) >= 0) {
                kept.push(selectedIds[i])
            }
        }
        selectedIds = kept
        if (selectedIds.length === 0 && !selectionCleared && gameView.count() > 0) {
            var first = firstGameRow()
            if (first >= 0) {
                select(gameView.idAt(first))
            }
        } else if (viewMode === "list") {
            gamesPage.applySelectionToTable()
        }
    }

    function playSelected() {
        if (selectedIds.length === 0) {
            gamesPage.notify(qsTr("Select a Game First."))
            return
        }
        gameModel.play(selectedIds[0])
    }

    // Enter key path: launching asks first (mouse double-click and
    // the Play button stay instant).
    property string playConfirmGid: ""

    function playSelectedConfirmed() {
        if (selectedIds.length === 0) {
            gamesPage.notify(qsTr("Select a Game First."))
            return
        }
        if (primaryRunning) {
            gamesPage.notify(qsTr("Already Running: %1").arg(primaryRunningName))
            return
        }
        playConfirmGid = selectedIds[0]
        gamesPage.openDialog(playConfirmDialog)
    }

    // Game whose info panel is open; the panel's Tags/Categories
    // rows assign against it (single-game bulk-picker scope).
    property string infoPanelGid: ""

    // A Game-column click schedules the panel; a double-click (play)
    // cancels it. Opening on the first click would put the modal
    // sheet over the second press and swallow the double-click.
    property string pendingInfoGid: ""

    Timer {
        id: infoPanelTimer
        interval: 300
        repeat: false
        onTriggered: gamesPage.openInfoPanel(gamesPage.pendingInfoGid)
    }

    function scheduleInfoPanel(gid) {
        if (!infoPanel || gid === "") {
            return
        }
        pendingInfoGid = gid
        infoPanelTimer.restart()
    }

    function refreshTrashDialog() {
        trashDialog.reload()
        if (trashDialog.rows.length === 0) {
            trashDialog.close()
        }
    }

    function cancelInfoPanel() {
        infoPanelTimer.stop()
        pendingInfoGid = ""
    }

    function openInfoPanel(gid) {
        if (!infoPanel || gid === "") {
            return
        }
        infoPanelGid = gid
        // Lazy: the sheet (and its template bindings) only exist
        // once the panel is actually used.
        infoSheetLoader.active = true
        infoSheetLoader.item.gameId = gid
        infoSheetLoader.item.open()
    }

    function refreshInfoPanel() {
        if (infoSheetLoader.item) {
            infoSheetLoader.item.refresh()
        }
    }

    // Closing the panel (Esc, X, footer actions, toggle) must hand
    // keyboard focus back to the library view, or arrows die there.
    function restoreListFocus() {
        if (viewMode === "cards") {
            cardGrid.forceActiveFocus()
        } else {
            gameTable.forceActiveFocus()
        }
    }

    function moveInfoPanelSelection(delta) {
        moveTableSelection(delta)
        infoPanelGid = primarySelected
        if (infoSheetLoader.item) {
            infoSheetLoader.item.gameId = infoPanelGid
            infoSheetLoader.item.refresh()
        }
    }

    function openPanelCategories() {
        var cats = gameModel.allCategories()
        var counts = gameModel.categoryPresence([infoPanelGid])
        var rows = []
        for (var i = 0; i < cats.length; i++) {
            rows.push({
                "name": cats[i],
                "state": counts[cats[i]] > 0 ? 2 : 0
            })
        }
        panelCatsDialog.hint = qsTr("Check the Categories for This Game. New Ones Go in the Field Below.")
        panelCatsDialog.catRows = rows
        panelCatsDialog.newCategories = ""
        gamesPage.openDialog(panelCatsDialog)
    }

    function openPanelTags() {
        var tags = gameModel.allTags()
        var counts = gameModel.tagPresence([infoPanelGid])
        var colors = gameModel.tagColors()
        var rows = []
        for (var i = 0; i < tags.length; i++) {
            rows.push({
                "name": tags[i],
                "state": counts[tags[i]] > 0 ? 2 : 0,
                "color": colors[tags[i]] || ""
            })
        }
        panelTagsDialog.hint = qsTr("Check the Tags for This Game. New Ones Go in the Field Below.")
        panelTagsDialog.catRows = rows
        panelTagsDialog.newCategories = ""
        gamesPage.openDialog(panelTagsDialog)
    }

    function openSettingsForSelection() {
        if (selectedIds.length === 0) {
            gamesPage.notify(qsTr("Select a Game First."))
            return
        }
        gamesPage.openGameSettings(selectedIds[0])
    }

    // Every shell dialog is a separate modal window on the main one
    // (ConfirmDialog.qml, DialogWindow.qml).
    function openDialog(dialog) {
        dialog.open(Controls.ApplicationWindow.window)
    }

    function openIdRename(gid) {
        gamesPage.idRenameTarget = gid
        idRenameField.text = gid
        idRenameError.text = ""
        gamesPage.openDialog(idRenameDialog)
    }


    function openRemoveDialog() {
        if (selectedIds.length === 0) {
            gamesPage.notify(qsTr("Select Games First."))
            return
        }
        gamesPage.openDialog(removeDialog)
    }

    property string cloneSrc: ""
    property var cloneRows: []
    property string cloneDest: ""
    property var resetRows: []

    function openCloneDialog(gid) {
        cloneSrc = gid
        var rows = gameModel.cloneTargets(gid)
        var fresh = []
        for (var i = 0; i < rows.length; i++) {
            fresh.push(rows[i][1] + " [" + rows[i][0] + "]")
        }
        cloneRows = fresh
        cloneDialog.open()
    }

    function openResetDialog() {
        if (selectedIds.length === 0) {
            gamesPage.notify(qsTr("Select Games First."))
            return
        }
        resetRows = selectedIds.slice()
        gamesPage.openDialog(resetDialog)
    }

    function openBulkCats() {
        if (selectedIds.length === 0) {
            gamesPage.notify(qsTr("Select Games First."))
            return
        }
        var cats = gameModel.allCategories()
        var counts = gameModel.categoryPresence(selectedIds)
        var rows = []
        for (var i = 0; i < cats.length; i++) {
            var count = counts[cats[i]] || 0
            rows.push({
                "name": cats[i],
                "state": count === selectedIds.length ? 2 : (count > 0 ? 1 : 0)
            })
        }
        bulkCatsDialog.hint = qsTr("Check the Categories to Apply. New Ones Go in the Field Below. Applies to %1 Game(s).").arg(
            selectedIds.length)
        bulkCatsDialog.catRows = rows
        bulkCatsDialog.newCategories = ""
        gamesPage.openDialog(bulkCatsDialog)
    }

    function openBulkTags() {
        if (selectedIds.length === 0) {
            gamesPage.notify(qsTr("Select Games First."))
            return
        }
        var tags = gameModel.allTags()
        var counts = gameModel.tagPresence(selectedIds)
        var colors = gameModel.tagColors()
        var rows = []
        for (var i = 0; i < tags.length; i++) {
            var count = counts[tags[i]] || 0
            rows.push({
                "name": tags[i],
                "state": count === selectedIds.length ? 2 : (count > 0 ? 1 : 0),
                "color": colors[tags[i]] || ""
            })
        }
        bulkTagsDialog.hint = qsTr("Check the Tags to Apply. New Ones Go in the Field Below. Applies to %1 Game(s).").arg(
            selectedIds.length)
        bulkTagsDialog.catRows = rows
        bulkTagsDialog.newCategories = ""
        gamesPage.openDialog(bulkTagsDialog)
    }

    // Batch Download Metadata: the window lists the selection, resolves it
    // in the background and applies only the checked rows.
    function openBulkMetadata() {
        if (selectedIds.length === 0) {
            gamesPage.notify(qsTr("Select Games First."))
            return
        }
        bulkMetadataDialog.reset(selectedIds.slice())
        bulkMetadataDialog.open(Controls.ApplicationWindow.window)
    }

    function acceptClone() {
        var dest = cloneBox.editText.trim()
        if (dest === "") {
            return
        }
        var msg = gameModel.cloneGameTo(cloneSrc, dest, false)
        if (msg === "OVERWRITE") {
            cloneDest = dest
            gamesPage.openDialog(overwriteDialog)
            return
        }
        if (msg !== "") {
            gamesPage.notify(msg)
        }
        cloneDialog.close()
    }

    property string validateGid: ""
    property string validateName: ""
    property var validateIssues: []
    property string validateReportText: ""
    property var validateAllReports: []
    property string validateAllText: ""

    function openValidateDialog(gid) {
        validateGid = gid
        var report = gameModel.validateReport(gid)
        validateName = report.name ?? gid
        validateIssues = report.issues ?? []
        if (validateIssues.length === 0) {
            gamesPage.notify(qsTr("No Issues Found for %1.").arg(validateName))
            return
        }
        validateReportText = issueReportText([
            { "name": validateName, "issues": validateIssues }
        ])
        validateDialog.open(Controls.ApplicationWindow.window)
    }

    function openValidateAllDialog() {
        var reports = gameModel.validateAllReports()
        if (reports.length === 0) {
            gamesPage.notify(qsTr("No Issues Found."))
            return
        }
        validateAllReports = reports
        validateAllText = issueReportText(reports)
        validateAllDialog.open(Controls.ApplicationWindow.window)
    }

    property string menuGid: ""
    property string idRenameTarget: ""
    property string menuSteamAppId: ""
    property string menuProtonDBAppId: ""
    property string menuInstall: ""
    property string menuPrefix: ""
    property bool menuPrefixApplicable: false
    property string menuShader: ""
    property string menuShaderSize: ""
    property bool menuIsSteam: false
    // Toolbar Stop target: the first selected game while its launcher is
    // still running. runningIds is the notifying half of isRunning(), so
    // the button repaints as soon as the record appears or goes.
    readonly property string primarySelected: selectedIds.length > 0 ? selectedIds[0] : ""
    readonly property bool primaryRunning: primarySelected !== "" && gameModel.runningIds.indexOf(primarySelected) >= 0
    readonly property string primaryRunningName: primaryRunning ? (gameModel.gameNames([primarySelected])[0] || primarySelected) : ""
    // Test-facing state: tests never wrap a Controls.Menu in Python (see
    // docs/QML-NOTES.md), so the open state is reported here.
    readonly property bool gameMenuOpen: gameMenu.visible
    // Test-facing: nested Menus are popups; both start closed when the
    // parent menu opens (a `visible` binding on them would force them open).
    readonly property bool gameMenuCopyOpen: gameMenuOpen && copyMenu.opened
    readonly property bool gameMenuOpenSubOpen: gameMenuOpen && openMenu.opened
    // Test-facing: top-level labels and the Copy submenu in menu order
    // (separators skipped). Reads selectedIds so dynamic labels refresh.
    readonly property var gameMenuEntryTexts: {
        var _dep = selectedIds.length
        var texts = []
        for (var i = 0; i < gameMenu.count; ++i) {
            var entry = gameMenu.itemAt(i)
            if (entry === null) {
                continue
            }
            var label = entry.text !== undefined && entry.text !== ""
                ? entry.text
                : (entry.title !== undefined ? entry.title : "")
            if (label !== "") {
                texts.push(label)
            }
        }
        return texts
    }
    readonly property bool headerMenuOpen: headerMenu.visible

    function openGameMenu(gid) {
        if (selectedIds.indexOf(gid) < 0) {
            select(gid)
        }
        menuGid = gid
        var actions = gameModel.contextActions(gid)
        menuIsSteam = actions.is_steam
        menuSteamAppId = actions.steam_appid
        menuProtonDBAppId = actions.protondb_appid
        menuInstall = actions.install
        menuPrefix = actions.prefix
        menuPrefixApplicable = actions.prefix_applicable
        menuShader = actions.shader
        menuShaderSize = actions.shader_size
        gameMenu.popup()
    }

    function reloadDisplayPrefs() {
        var prefs = gameModel.loadPrefs()
        libraryBackdrop = prefs.libraryBackdrop ?? false
        backgroundPreview = prefs.backgroundPreview ?? false
        infoPanel = prefs.infoPanel ?? false
        backdropVisibility = prefs.backdropVisibility ?? 30
        backdropBold = prefs.backdropBold ?? false
        viewMode = prefs.libraryView ?? "list"
        listArt = prefs.listArt ?? "icon"
        cardColumns = prefs.cardColumns ?? 4
    }

    Connections {
        target: prefsDialog
        function onSaved() {
            gamesPage.reloadDisplayPrefs()
        }
        function onLanguageChanged() {
            restartDialog.open(Controls.ApplicationWindow.window)
        }
    }

    Connections {
        target: gameModel
        // Stored art replaces a file behind the backdrop URL: reload it.
        function onArtworkStored() {
            gamesPage.artworkRevision += 1
        }
        function onExportFinished(message) {
            if (message !== "") {
                gamesPage.notify(message)
            }
        }
    }

    Component.onCompleted: {
        gamesPage.reloadDisplayPrefs()
        gamesPage.syncViewColumns()
        gamesPage.refreshColumnOrder()
        gamesPage.refreshColumnWidths()
        // Fresh profile (nothing fitted yet): show content, capped.
        if (gameFilter.columnWidthsJson() === "{}") {
            gameFilter.fitDefaults()
        }
        gameModel.fetchMissing()
        Qt.callLater(gamesPage.ensureSelection)
        if (TKARCADE_DEBUG_GEOMETRY === "1") {
            console.log("TKARCADE_GEOMETRY armed")
            geometryTimer.start()
        }
    }

    Timer {
        id: geometryTimer
        interval: 500
        repeat: true
        property int shots: 0
        onTriggered: {
            gamesPage.dumpGeometry()
            shots += 1
            if (shots >= 3) {
                stop()
            }
        }
    }

    function dumpGeometry() {
        var parts = []
        parts.push("table=" + gameTable.width + "x" + gameTable.height)
        for (var i = 0; i < headerRepeater.count; i++) {
            var cell = headerRepeater.itemAt(i)
            if (cell !== null) {
                parts.push(cell.logical + ":" + Math.round(cell.x) + "+" + Math.round(cell.width))
            }
        }
        var body = {}
        var stack = Array.prototype.slice.call(gameTable.children)
        while (stack.length > 0) {
            var item = stack.pop()
            if (item.row !== undefined && item.column !== undefined && item.row === 0
                    && body[item.column] === undefined && item.width > 0) {
                body[item.column] = Math.round(item.x) + "+" + Math.round(item.width)
            }
            var kids = item.children
            for (var k = 0; k < kids.length; k++) {
                stack.push(kids[k])
            }
        }
        var cols = Object.keys(body).sort(function(a, b) { return a - b })
        for (var c = 0; c < cols.length; c++) {
            parts.push("b" + cols[c] + ":" + body[cols[c]])
        }
        var bar = gamesPage.toolbarIconsItem !== null ? gamesPage.toolbarIconsItem.parent : null
        if (bar === null) {
            parts.push("bar=missing")
            console.log("TKARCADE_GEOMETRY " + parts.join(" "))
            return
        }
        var barbar = bar.parent
        var drawerW = gamesPage.appDrawer !== null ? Math.round(gamesPage.appDrawer.width) : -1
        parts.push("win=" + Math.round(gamesPage.width + (drawerW < 0 ? 0 : drawerW)))
        parts.push("bar=" + Math.round(barbar.width) + "/" + Math.round(bar.width))
        var counts = {}
        var kids = bar.children
        for (var d = 0; d < kids.length; d++) {
            var dit = kids[d]
            if (!dit.visible || !(dit.width > 0)) {
                continue
            }
            var label = dit.objectName
            if (label === "" && typeof dit.text === "string" && dit.text !== "") {
                label = dit.text
            }
            if (label === "") {
                var asText = String(dit)
                var paren = asText.indexOf("(")
                label = (paren > 0 ? asText.substring(0, paren) : asText) + "?button"
            }
            var key = label + "=" + Math.round(dit.x) + "+" + Math.round(dit.width)
            counts[key] = (counts[key] || 0) + 1
        }
        var seen = Object.keys(counts).sort()
        for (var s = 0; s < seen.length; s++) {
            var times = counts[seen[s]]
            parts.push("t:" + seen[s] + (times > 1 ? "x" + times : ""))
        }
        console.log("TKARCADE_GEOMETRY " + parts.join(" "))
    }

    Connections {
        target: gameView
        function onModelReset() {
            gamesPage.ensureSelection()
        }
    }

    Connections {
        target: gameFilter
        function onColumnsChanged() {
            gamesPage.refreshColumnOrder()
            gamesPage.fitGameColumn()
        }
        function onWidthsChanged() {
            gamesPage.refreshColumnWidths()
            gamesPage.fitGameColumn()
        }
        function onRowsInserted() {
            gamesPage.ensureSelection()
        }
        function onRowsRemoved() {
            gamesPage.ensureSelection()
        }
        function onModelReset() {
            gamesPage.ensureSelection()
        }
    }

    property string browsePurpose: ""
    property bool exportIncludeArtwork: false
    property var exportAppids: []

    Connections {
        target: gameModel
        function onBrowseFinished(picked) {
            if (gamesPage.browsePurpose === "") {
                return
            }
            if (picked === "") {
                // A cancelled picker must not arm the next Browse call.
                gamesPage.browsePurpose = ""
                return
            }
            if (gamesPage.browsePurpose === "exportSave") {
                var msg = gamesPage.exportAppids.length > 0
                    ? gameModel.startExportSelectedTarball(
                        picked, gamesPage.exportIncludeArtwork, gamesPage.exportAppids)
                    : gameModel.startExportTarball(picked, gamesPage.exportIncludeArtwork)
                if (msg !== "") {
                    gamesPage.notify(msg)
                }
                gamesPage.exportAppids = []
            }
            gamesPage.browsePurpose = ""
        }
        // Both deletes run in a worker; report when they land.
        function onShaderCacheCleared(appid, message) {
            gamesPage.notify(message)
        }
        function onLeftoversCleaned(count) {
            gamesPage.notify(qsTr("Cleaned Leftovers for %1 Game(s).").arg(count))
        }
        // The shader-cache size is walked off the GUI thread; fill the
        // open context menu in when it lands.
        function onShaderSizeReady(appid, size) {
            if (appid === gamesPage.menuGid) {
                gamesPage.menuShaderSize = size
            }
        }
    }

    // Terminate feedback: the launcher stops the game and the indicator
    // clears itself on the next poll.
    Connections {
        target: gameModel
        function onTerminateReported(ok, name, detail) {
            if (ok) {
                gamesPage.statusMessage = qsTr("Stopping %1...").arg(name)
            } else if (detail !== "") {
                gamesPage.notify(qsTr("Could Not Stop %1: %2").arg(name).arg(detail))
            } else {
                gamesPage.notify(qsTr("Could Not Stop %1.").arg(name))
            }
        }
    }

    // Launch reporting for every path (toolbar, menus, delegates, tray):
    // the widgets status line said "Launched X." and warned on a failed
    // handoff; the QML shell keeps the warnings transient.
    Connections {
        target: gameModel
        function onLaunchReported(ok, kind, name, detail) {
            if (ok) {
                gamesPage.statusMessage = qsTr("Launched %1.").arg(name)
                return
            }
            if (kind === "steam") {
                gamesPage.notify(qsTr("Could Not Ask Steam to Launch the Game."))
            } else if (detail !== "") {
                gamesPage.notify(qsTr("Could Not Launch %1: %2").arg(name).arg(detail))
            } else {
                gamesPage.notify(qsTr("Could Not Launch %1.").arg(name))
            }
        }
    }


    function columnVisible(logical) {
        if (logical === 2) {
            return gameFilter.showAppId
        }
        if (logical === 3) {
            return gameFilter.showPlayed
        }
        if (logical === 4) {
            return gameFilter.showTier
        }
        if (logical === 5) {
            return gameFilter.showOrigin
        }
        if (logical === 6) {
            return gameFilter.showLastPlayed
        }
        if (logical === 7) {
            return gameFilter.showPlatform
        }
        if (logical === 8) {
            return gameFilter.showRuntime
        }
        if (logical === 9) {
            return gameFilter.showWine
        }
        if (logical === 10) {
            return gameFilter.showInstallDir
        }
        if (logical === 11) {
            return gameFilter.showReleaseDate
        }
        if (logical === 12) {
            return gameFilter.showInstalled
        }
        if (logical === 13) {
            return gameFilter.showTags
        }
        return true
    }

    function columnSortRole(logical) {
        if (logical === 1) {
            return "gameName"
        }
        if (logical === 2) {
            return "gameId"
        }
        if (logical === 3) {
            return "gamePlayedSecs"
        }
        if (logical === 4) {
            return "gameTier"
        }
        if (logical === 5) {
            return "gameOrigin"
        }
        if (logical === 6) {
            return "gameLastSecs"
        }
        if (logical === 7) {
            return "gamePlatform"
        }
        if (logical === 8) {
            return "gameRuntime"
        }
        if (logical === 9) {
            return "gameWine"
        }
        if (logical === 10) {
            return "gameInstallDir"
        }
        if (logical === 11) {
            return "gameReleaseDate"
        }
        if (logical === 12) {
            return "gameInstalledAt"
        }
        if (logical === 13) {
            return "gameTags"
        }
        return ""
    }

    function sortGlyph(logical) {
        if (logical === 0 || columnSortRole(logical) !== sortRole) {
            return ""
        }
        return sortDescending ? "\u25BC" : "\u25B2"
    }

    function headerClicked(logical) {
        var role = columnSortRole(logical)
        if (role !== "") {
            toggleSort(role)
        }
    }

    function columnTitle(logical) {
        if (logical === 0) {
            // No title cell over the number gutter (TKS has none).
            return ""
        }
        if (logical === 1) {
            return qsTr("Game")
        }
        if (logical === 2) {
            return qsTr("Game ID")
        }
        if (logical === 3) {
            return qsTr("Played")
        }
        if (logical === 4) {
            return qsTr("ProtonDB")
        }
        if (logical === 5) {
            return qsTr("Origin")
        }
        if (logical === 6) {
            return qsTr("Last Played")
        }
        if (logical === 7) {
            return qsTr("Platform")
        }
        if (logical === 8) {
            return qsTr("Runtime")
        }
        if (logical === 9) {
            return qsTr("Wine")
        }
        if (logical === 10) {
            return qsTr("Install Dir")
        }
        if (logical === 11) {
            return qsTr("Release Date")
        }
        if (logical === 12) {
            return qsTr("Installed")
        }
        if (logical === 13) {
            return qsTr("Tags")
        }
        return ""
    }

    property var columnOrder: [0, 1, 11, 5, 7, 3, 6, 12, 8, 9, 13, 4, 2, 10] // JS mirror of the proxy
    // order (fresh JS array from JSON: QVariantList lays out at zero
    // width). Refreshed on start and on every columnsChanged.
    property var fittedColumnWidths: ({}) // logical -> px, same mirror rule
    property int fittedColumnWidthsRev: 0 // bumped with the mirror:
    // element reads on a var do not retrack reassignment alone
    property real columnShrink: 1.0 // <1 squeezes fixed columns to fit
    property int gameColumnWidth: 400

    function refreshColumnOrder() {
        columnOrder = JSON.parse(gameFilter.columnOrderJson())
    }

    function refreshColumnWidths() {
        fittedColumnWidths = JSON.parse(gameFilter.columnWidthsJson())
        fittedColumnWidthsRev += 1
    }

    // A QVariantList straight from the model lays out at zero width in a
    // Repeater: callers get a fresh JS array (docs/QML-NOTES.md).
    function freshRows(rows) {
        return JSON.parse(JSON.stringify(rows))
    }

    // Shared by Remove Game and Remove Uninstalled Games: delete the
    // configs, then offer the leftover cleanup for what they left behind.
    function removeTargets(targets) {
        var ids = targets.slice()
        var err = gameModel.removeGames(ids)
        if (err !== "") {
            gamesPage.notify(err)
        }
        var leftovers = gamesPage.freshRows(gameModel.leftoverData(ids))
        gamesPage.ensureSelection()
        if (leftovers.length > 0) {
            cleanupDialog.rows = leftovers
            gamesPage.openDialog(cleanupDialog)
        }
    }

    function headerCellX(logical) {
        // Cumulative offset in view order (hidden columns take no
        // space). Reads live widths every run; callers pin a rev
        // read so the binding reschedules on width changes.
        var x = 0
        var order = columnOrder
        for (var i = 0; i < order.length; i++) {
            if (order[i] === logical) {
                return x
            }
            x += tableColumnWidth(order[i])
        }
        return x
    }

    function autofitColumn(logical) {
        gameFilter.autofitColumn(logical)
    }

    function moveColumn(logical, dir) {
        gameFilter.moveColumn(logical, dir)
    }

    function dropColumn(logical, dx) {
        // Reorder by drag: convert the cell-local drag distance into a
        // drop slot in view order, then step-swap there (each step
        // persists through moveColumn).
        var from = columnOrder.indexOf(logical)
        if (from < 0) {
            return
        }
        var dropX = headerCellX(logical) + tableColumnWidth(logical) / 2 + dx
        var x = 0
        var to = columnOrder.length - 1
        for (var i = 0; i < columnOrder.length; i++) {
            var w = tableColumnWidth(columnOrder[i])
            if (dropX < x + w) {
                to = i
                break
            }
            x += w
        }
        var step = to > from ? 1 : -1
        var guard = columnOrder.length + 1
        while (from !== to && guard-- > 0) {
            gameFilter.moveColumn(logical, step)
            refreshColumnOrder()
            from = columnOrder.indexOf(logical)
        }
    }

    function resetColumns() {
        gameFilter.resetColumns()
        gameFilter.showAppId = false
        gameFilter.showPlayed = true
        gameFilter.showTier = false
        gameFilter.showOrigin = true
        gameFilter.showLastPlayed = true
        gameFilter.showPlatform = true
        gameFilter.showRuntime = false
        gameFilter.showWine = false
        gameFilter.showInstallDir = false
        gameFilter.showReleaseDate = true
        gameFilter.showInstalled = true
        gameFilter.showTags = false
    }

    function defaultColumnWidth(logical) {
        // Static fallback (px, unshrunk) for columns with no fitted
        // width. Single source of truth: baseColumnWidth feeds
        // columnWidthProvider (what the table renders), and the header
        // cells plus the delegate implicitWidth must match it exactly.
        // They diverged when the 6-11 library columns landed (the
        // header lumped them with 2/3 at 90px, the table used 80px), so
        // every such column shifted its title by 10px.
        if (logical === 2 || logical === 3) {
            return 90
        }
        if (logical === 4 || logical === 12) {
            return 110
        }
        if (logical === 11) {
            return 100
        }
        if (logical === 13) {
            return 140
        }
        return 80
    }

    function baseColumnWidth(logical) {
        // Unshrunk fitted-or-default (0 when hidden); game excluded,
        // it fills elastically with its fitted value as floor.
        if (!columnVisible(logical) || logical === 1) {
            return 0
        }
        if (logical === 0) {
            return 36
        }
        var fitted = gameFilter.columnWidth(logical)
        if (fitted > 0) {
            return fitted
        }
        return defaultColumnWidth(logical)
    }

    function tableColumnWidth(logical) {
        if (!columnVisible(logical)) {
            return 0
        }
        // Game always rides gameColumnWidth (fitted floor, fills rest).
        if (logical === 1) {
            return gameColumnWidth
        }
        return Math.max(24, baseColumnWidth(logical) * columnShrink)
    }

    function fitGameColumn() {
        if (gameTable.width <= 0) {
            return
        }
        var base = 0
        for (var l of [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]) {
            base += baseColumnWidth(l)
        }
        var gameFit = gameFilter.columnWidth(1)
        var gameMin = gameFit > 0 ? gameFit : 120
        var avail = gameTable.width - 36 - gameMin
        columnShrink = (base <= 0 || avail >= base) ? 1.0 : Math.max(0.15, avail / base)
        var fixed = 36
        for (var l2 of [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]) {
            // Hidden columns take no space (the 24px floor is for
            // visible narrow columns only).
            if (columnVisible(l2)) {
                fixed += Math.max(24, baseColumnWidth(l2) * columnShrink)
            }
        }
        gameColumnWidth = Math.max(gameMin, gameTable.width - fixed)
        gameTable.forceLayout()
    }

    // Trigger targets feeding the title buttons (labels/icons stay
    // in one place). Only the icons row lives in the actions toolbar.
    Kirigami.Action {
        id: actionPlay
        objectName: "actionPlay"
        text: qsTr("Play")
        icon.name: "media-playback-start"
        onTriggered: gamesPage.playSelected()
    }
    Kirigami.Action {
        id: actionAdd
        objectName: "actionAdd"
        text: qsTr("Add Game")
        icon.name: "list-add"
        onTriggered: addGameDialog.open()
    }
    Kirigami.Action {
        id: actionEdit
        objectName: "actionEdit"
        text: qsTr("Edit...")
        icon.name: "document-edit"
        onTriggered: gamesPage.openSettingsForSelection()
    }
    Kirigami.Action {
        id: actionRemove
        objectName: "actionRemove"
        text: qsTr("Remove")
        icon.name: "edit-delete"
        onTriggered: gamesPage.openRemoveDialog()
    }
    // View controls only: toolbarActionAlignment pins them right at any
    // window width; buttons + filter live in the title row.

    // Tags never reach the sidebar: this popup is the only tag filter.
    // Rows are rebuilt when it opens and while it is open after a refresh;
    // the checkboxes bind to gameFilter.tagKeys, so no row state is copied.
    Controls.Popup {
        id: tagFilterPopup
        objectName: "tagFilterPopup"
        parent: gamesPage.tagFilterItem
        y: gamesPage.tagFilterItem !== null
            ? gamesPage.tagFilterItem.height + Kirigami.Units.smallSpacing : 0
        closePolicy: Controls.Popup.CloseOnEscape | Controls.Popup.CloseOnPressOutside
        padding: Kirigami.Units.largeSpacing
        // A tag is user data: the width follows the longest row, capped
        // by the screen and by the window so a long tag never pushes the
        // popup past an edge. The window clamp also keeps the position
        // below inside the window.
        readonly property real maximumContentWidth: Math.min(
            Kirigami.Units.gridUnit * 60,
            Screen.availableWidth > 0 ? Screen.availableWidth * 0.8 : Kirigami.Units.gridUnit * 60)
        readonly property real windowWidth: Controls.ApplicationWindow.window
            ? Controls.ApplicationWindow.window.width : 0
        // The list gets at most half the screen height in total; the
        // chrome around it (title, hint, field, buttons, padding) is
        // about eight grid units, so the popup itself stays near that
        // cap.
        readonly property real listMaximumHeight: Math.max(
            Kirigami.Units.gridUnit * 6,
            Math.min(Kirigami.Units.gridUnit * 24,
                (Screen.availableHeight > 0 ? Screen.availableHeight * 0.5
                    : Kirigami.Units.gridUnit * 40) - Kirigami.Units.gridUnit * 8))
        FontMetrics {
            id: tagFilterMetrics
            font: Kirigami.Theme.defaultFont
        }
        readonly property real widestRow: {
            var widest = 0
            for (var i = 0; i < rows.length; i++) {
                widest = Math.max(widest, tagFilterMetrics.advanceWidth(
                    qsTr("%1 (%2)").arg(rows[i].name).arg(rows[i].count)))
            }
            return widest
        }
        width: Math.min(maximumContentWidth,
            windowWidth > 0 ? windowWidth - Kirigami.Units.smallSpacing * 2 : maximumContentWidth,
            Math.max(Kirigami.Units.gridUnit * 17,
                widestRow + Kirigami.Units.gridUnit * 2 + padding * 2))
        x: {
            if (gamesPage.tagFilterItem === null) {
                return 0
            }
            var anchor = gamesPage.tagFilterItem.mapToItem(null, 0, 0).x
            var wanted = gamesPage.tagFilterItem.width - width
            var leftLimit = -anchor
            var rightLimit = windowWidth > 0 ? windowWidth - anchor - width : wanted
            return Math.max(leftLimit, Math.min(wanted, rightLimit))
        }
        property var rows: []
        // The filter hides rows only: the checks write through
        // gameFilter.tagKeys, so a hidden selection survives.
        property alias filterText: tagFilterSearchField.text
        // Counts follow every filter. The reads below make the binding
        // re-run on a toggle; the rows it feeds never change, so the list
        // keeps its delegates and its scroll position.
        readonly property var counts: {
            gameFilter.tagKeys
            gameFilter.tagMatchAny
            gameFilter.textQuery
            gameFilter.sourceKey
            gameFilter.categoryKey
            gameFilter.issuesOnly
            gameFilter.favoritesOnly
            return gameFilter.tagCountsForFilter()
        }
        readonly property var visibleRows: {
            var query = filterText.trim().toLowerCase()
            var out = []
            for (var i = 0; i < rows.length; i++) {
                var name = String(rows[i].name || "")
                if (query === "" || name.toLowerCase().indexOf(query) >= 0) {
                    out.push(rows[i])
                }
            }
            return out
        }

        function sameRowList(oldRows, newRows) {
            if (oldRows.length !== newRows.length) {
                return false
            }
            for (var i = 0; i < oldRows.length; i++) {
                if (String(oldRows[i].name) !== String(newRows[i].name)
                        || String(oldRows[i].color || "") !== String(newRows[i].color || "")) {
                    return false
                }
                oldRows[i].count = newRows[i].count
                oldRows[i].checked = newRows[i].checked
            }
            return true
        }

        function reload() {
            var tags = gameModel.allTags()
            var counts = tagFilterPopup.counts
            var selected = gameFilter.tagKeys
            var colors = gameModel.tagColors()
            var out = []
            for (var i = 0; i < tags.length; i++) {
                out.push({
                    "name": tags[i],
                    "count": counts[String(tags[i]).toLowerCase()] || 0,
                    "color": colors[tags[i]] || "",
                    "checked": selected.indexOf(tags[i]) >= 0
                })
            }
            if (!tagFilterPopup.sameRowList(tagFilterPopup.rows, out)) {
                tagFilterPopup.rows = out
            }
        }

        onOpened: {
            tagFilterPopup.reload()
            tagFilterPopup.filterText = ""
        }

        Connections {
            target: gameModel
            function onRefreshed() {
                if (tagFilterPopup.visible) {
                    tagFilterPopup.reload()
                }
            }
        }

        contentItem: ColumnLayout {
            spacing: Kirigami.Units.smallSpacing
            Controls.Label {
                text: qsTr("Filter by Tags")
                font.bold: true
            }
            RowLayout {
                Layout.fillWidth: true
                Controls.Label {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    opacity: 0.7
                    wrapMode: Text.WordWrap
                    text: qsTr("Match Any Selected Tag")
                }
                Controls.Switch {
                    objectName: "tagFilterMatchAny"
                    checked: gameFilter.tagMatchAny
                    onToggled: gameFilter.tagMatchAny = checked
                }
            }
            Controls.TextField {
                id: tagFilterSearchField
                objectName: "tagFilterSearch"
                visible: tagFilterPopup.rows.length > 0
                Layout.fillWidth: true
                placeholderText: qsTr("Filter Tags")
            }
            ListView {
                id: tagFilterList
                objectName: "tagFilterList"
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(contentHeight, tagFilterPopup.listMaximumHeight)
                Layout.minimumHeight: 0
                clip: true
                model: tagFilterPopup.visibleRows
                Controls.ScrollBar.vertical: Controls.ScrollBar {
                    id: tagFilterBar
                    objectName: "tagFilterScroll"
                    policy: Controls.ScrollBar.AsNeeded
                }
                delegate: RowLayout {
                    required property var modelData
                    width: ListView.view
                        ? ListView.view.width - (tagFilterList.visibleArea.heightRatio < 1
                            ? tagFilterBar.width : 0)
                        : 100
                    spacing: Kirigami.Units.smallSpacing
                    Item {
                        Layout.preferredWidth: Kirigami.Units.gridUnit * 0.6
                        Layout.preferredHeight: Kirigami.Units.gridUnit * 0.6
                        Rectangle {
                            anchors.centerIn: parent
                            width: Kirigami.Units.gridUnit * 0.45
                            height: width
                            radius: width / 2
                            visible: String(modelData.color || "") !== ""
                            color: modelData.color || "transparent"
                        }
                    }
                    Controls.CheckBox {
                        objectName: "tagFilter_" + modelData.name
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        text: qsTr("%1 (%2)").arg(modelData.name).arg(
                            tagFilterPopup.counts[String(modelData.name).toLowerCase()] || 0)
                        checked: gameFilter.tagKeys.indexOf(modelData.name) >= 0
                        onToggled: {
                            var keys = gameFilter.tagKeys.slice()
                            var index = keys.indexOf(modelData.name)
                            if (checked && index < 0) {
                                keys.push(modelData.name)
                            } else if (!checked && index >= 0) {
                                keys.splice(index, 1)
                            }
                            gameFilter.tagKeys = keys
                        }
                    }
                }
            }
            Controls.Label {
                Layout.fillWidth: true
                visible: tagFilterPopup.visibleRows.length === 0
                opacity: 0.7
                text: tagFilterPopup.rows.length === 0
                    ? qsTr("No Tags") : qsTr("No Matching Tag.")
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Controls.Button {
                    objectName: "tagManage"
                    text: qsTr("Manage Tags…")
                    onClicked: {
                        tagFilterPopup.close()
                        tagsManager.open(Controls.ApplicationWindow.window)
                    }
                }
                Controls.Button {
                    objectName: "tagFilterClear"
                    text: qsTr("Clear")
                    enabled: gameFilter.tagKeys.length > 0
                    onClicked: gameFilter.tagKeys = []
                }
                Controls.Button {
                    text: qsTr("Close")
                    onClicked: tagFilterPopup.close()
                }
            }
        }
    }

    Controls.Popup {
        id: viewsPopup
        objectName: "viewsPopup"
        parent: gamesPage.viewsButtonItem
        y: gamesPage.viewsButtonItem !== null
            ? gamesPage.viewsButtonItem.height + Kirigami.Units.smallSpacing : 0
        width: Kirigami.Units.gridUnit * 19
        closePolicy: Controls.Popup.CloseOnEscape | Controls.Popup.CloseOnPressOutside
        padding: Kirigami.Units.largeSpacing
        property var rows: []
        property var collections: []
        function reload() {
            rows = gameModel.savedViews()
            collections = gameModel.importedCollections()
        }
        onOpened: {
            gameModel.syncImportedCollections()
            reload()
        }
        contentItem: ColumnLayout {
            spacing: Kirigami.Units.smallSpacing
            Controls.Label {
                text: qsTr("Views")
                font.bold: true
            }
            Controls.Button {
                objectName: "viewsRecent"
                Layout.fillWidth: true
                checkable: true
                checked: gameFilter.activeView === "__recent"
                text: qsTr("Recent")
                onClicked: {
                    gamesPage.applyRecent()
                    viewsPopup.close()
                }
            }
            Controls.Label {
                Layout.fillWidth: true
                visible: viewsPopup.rows.length > 0
                text: qsTr("Saved Views")
                opacity: 0.75
            }
            ListView {
                objectName: "viewsSavedList"
                visible: count > 0
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(contentHeight, Kirigami.Units.gridUnit * 16)
                clip: true
                model: viewsPopup.rows
                delegate: Controls.Button {
                    required property var modelData
                    required property int index
                    objectName: "viewsSaved_" + index
                    width: ListView.view ? ListView.view.width : 0
                    checkable: true
                    checked: gameFilter.activeView === modelData.name
                    text: modelData.name
                    onClicked: {
                        gamesPage.applySavedView(modelData.name)
                        viewsPopup.close()
                    }
                }
            }
            Controls.Label {
                Layout.fillWidth: true
                visible: viewsPopup.rows.length === 0
                opacity: 0.7
                text: qsTr("No Saved Views")
            }
            Controls.Label {
                Layout.fillWidth: true
                visible: viewsPopup.collections.length > 0
                text: qsTr("Collections")
                opacity: 0.75
            }
            ListView {
                objectName: "viewsCollectionsList"
                visible: count > 0
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(contentHeight, Kirigami.Units.gridUnit * 12)
                clip: true
                model: viewsPopup.collections
                delegate: RowLayout {
                    required property var modelData
                    required property int index
                    width: ListView.view ? ListView.view.width : 0
                    spacing: Kirigami.Units.smallSpacing
                    Controls.Button {
                        objectName: "viewsCollection_" + index
                        Layout.fillWidth: true
                        checkable: true
                        checked: gameFilter.collectionKey === modelData.key
                        text: qsTr("%1 (%2)").arg(modelData.name).arg(modelData.count)
                        onClicked: {
                            gamesPage.applyCollection(modelData.key)
                            viewsPopup.close()
                        }
                    }
                    Controls.ToolButton {
                        objectName: "viewsCollectionRefresh_" + index
                        Layout.preferredWidth: Kirigami.Units.gridUnit * 1.4
                        text: "↻"
                        Accessible.name: qsTr("Refresh from Source")
                        Controls.ToolTip.text: qsTr("Refresh from Source")
                        Controls.ToolTip.visible: hovered
                        onClicked: {
                            var msg = gameModel.refreshCollection(modelData.key)
                            gamesPage.notify(msg)
                            viewsPopup.reload()
                        }
                    }
                    Controls.ToolButton {
                        objectName: "viewsCollectionRemove_" + index
                        Layout.preferredWidth: Kirigami.Units.gridUnit * 1.4
                        text: "×"
                        Accessible.name: qsTr("Remove from Views")
                        Controls.ToolTip.text: qsTr("Remove from Views")
                        Controls.ToolTip.visible: hovered
                        onClicked: {
                            var msg = gameModel.removeCollection(modelData.key)
                            gamesPage.notify(msg)
                            viewsPopup.reload()
                        }
                    }
                }
            }
            Controls.Label {
                Layout.fillWidth: true
                visible: viewsPopup.collections.length === 0
                opacity: 0.7
                text: qsTr("No Imported Collections")
            }
            // Imported collections remove individually through each row's
            // small × button; the Import dialog only adds new ones.
            Controls.Button {
                objectName: "viewsImportCollections"
                Layout.fillWidth: true
                text: qsTr("Import Collections…")
                onClicked: {
                    viewsPopup.close()
                    gamesPage.openCollectionsDialog()
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Controls.Button {
                    objectName: "viewsAdvanced"
                    Layout.fillWidth: true
                    text: qsTr("Filters…")
                    onClicked: {
                        viewsPopup.close()
                        gamesPage.openAdvancedFilters()
                    }
                }
                Controls.Button {
                    objectName: "viewsSave"
                    Layout.fillWidth: true
                    text: qsTr("Save View…")
                    onClicked: {
                        viewsPopup.close()
                        gamesPage.openSaveViewDialog()
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Controls.Button {
                    objectName: "viewsManage"
                    Layout.fillWidth: true
                    text: qsTr("Manage Views…")
                    enabled: viewsPopup.rows.length > 0
                    onClicked: {
                        viewsPopup.close()
                        viewsManager.reload()
                        viewsManager.open(Controls.ApplicationWindow.window)
                    }
                }
                Controls.Button {
                    objectName: "viewsClear"
                    Layout.fillWidth: true
                    text: qsTr("Clear")
                    enabled: gamesPage.filtersActive()
                    onClicked: {
                        gamesPage.clearFilters()
                        viewsPopup.close()
                    }
                }
            }
        }
    }

    Controls.Popup {
        id: viewOptions
        objectName: "viewOptions"
        parent: viewArrowItem
        x: viewArrowItem !== null ? viewArrowItem.width - width : 0
        y: viewArrowItem !== null ? viewArrowItem.height + Kirigami.Units.smallSpacing : 0
        // Fixed and compact: the slider and the value in the title fit.
        width: Kirigami.Units.gridUnit * 10
        closePolicy: Controls.Popup.CloseOnEscape | Controls.Popup.CloseOnPressOutside
        padding: Kirigami.Units.smallSpacing * 2
        onOpened: viewZoomSlider.sync()
        contentItem: ColumnLayout {
            spacing: Kirigami.Units.smallSpacing
            Controls.Label {
                text: qsTr("View")
                font.bold: true
            }
            Controls.RadioButton {
                text: qsTr("List")
                icon.name: "view-list-details"
                checked: gamesPage.viewMode === "list"
                Controls.ButtonGroup.group: viewGroup
                onToggled: gamesPage.viewMode = "list"
            }
            Controls.RadioButton {
                text: qsTr("Cards")
                icon.name: "view-grid"
                checked: gamesPage.viewMode === "cards"
                Controls.ButtonGroup.group: viewGroup
                onToggled: gamesPage.viewMode = "cards"
            }
            Controls.Label {
                text: gamesPage.viewMode === "list"
                    ? qsTr("List Art: %1").arg(gamesPage.listArt === "banner"
                        ? qsTr("Banner") : qsTr("Icon"))
                    : qsTr("Cards per Row: %1").arg(gamesPage.cardColumns)
                font.bold: true
            }
            Controls.Slider {
                id: viewZoomSlider
                objectName: "zoomSlider"
                Layout.fillWidth: true
                from: gamesPage.viewMode === "list" ? 0 : 2
                to: gamesPage.viewMode === "list" ? 1 : 6
                stepSize: 1
                // Not a binding: a drag would sever it. Re-read the
                // page state whenever the popup opens or the view
                // changes, and write through onMoved.
                function sync() {
                    value = gamesPage.viewMode === "list"
                        ? (gamesPage.listArt === "banner" ? 1 : 0)
                        : gamesPage.cardColumns
                }
                Component.onCompleted: sync()
                onMoved: {
                    if (gamesPage.viewMode === "list") {
                        gamesPage.listArt = value >= 0.5 ? "banner" : "icon"
                    } else {
                        gamesPage.cardColumns = Math.round(value)
                    }
                }
            }
            Connections {
                target: gamesPage
                function onViewModeChanged() {
                    viewZoomSlider.sync()
                }
            }
            Controls.Label {
                text: qsTr("Sort By")
                font.bold: true
            }
            Controls.RadioButton {
                text: qsTr("Name")
                checked: gamesPage.sortRole === "gameName"
                Controls.ButtonGroup.group: sortGroup
                onToggled: gamesPage.setSort("gameName", gamesPage.sortDescending)
            }
            Controls.RadioButton {
                text: qsTr("Game ID")
                checked: gamesPage.sortRole === "gameId"
                Controls.ButtonGroup.group: sortGroup
                onToggled: gamesPage.setSort("gameId", gamesPage.sortDescending)
            }
            Controls.RadioButton {
                text: qsTr("Played")
                checked: gamesPage.sortRole === "gamePlayedSecs"
                Controls.ButtonGroup.group: sortGroup
                onToggled: gamesPage.setSort("gamePlayedSecs", gamesPage.sortDescending)
            }
            Controls.RadioButton {
                text: qsTr("ProtonDB")
                checked: gamesPage.sortRole === "gameTier"
                Controls.ButtonGroup.group: sortGroup
                onToggled: gamesPage.setSort("gameTier", gamesPage.sortDescending)
            }
            Controls.RadioButton {
                text: qsTr("Origin")
                checked: gamesPage.sortRole === "gameOrigin"
                Controls.ButtonGroup.group: sortGroup
                onToggled: gamesPage.setSort("gameOrigin", gamesPage.sortDescending)
            }
            Controls.CheckBox {
                text: qsTr("Reverse Order")
                checked: gamesPage.sortDescending
                onToggled: gamesPage.setSort(gamesPage.sortRole, checked)
            }
        }
        Controls.ButtonGroup {
            id: viewGroup
        }
        Controls.ButtonGroup {
            id: sortGroup
        }
    }

    Controls.Menu {
        id: gameMenu
        objectName: "gameMenu"
        // Groups, top to bottom: play, edit the game record (reset at
        // the end), clipboard/open verbs, tools and data, artifacts
        // (shortcut, export), and Remove alone at the end. Hidden
        // entries collapse to zero height so multi-selection leaves no
        // blank rows.
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuPlay"
            visible: gamesPage.selectedIds.length <= 1
            text: qsTr("Play")
            onTriggered: gameModel.play(gamesPage.menuGid)
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuTerminate"
            // runningIds is the notifying half: isRunning() is a plain call.
            visible: gamesPage.selectedIds.length <= 1
                && gameModel.runningIds.indexOf(gamesPage.menuGid) >= 0
            text: qsTr("Terminate")
            onTriggered: gameModel.terminate(gamesPage.menuGid)
        }
        Controls.MenuSeparator {
            height: visible ? implicitHeight : 0
            visible: gamesPage.selectedIds.length <= 1
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuEdit"
            visible: gamesPage.selectedIds.length <= 1
            text: qsTr("Edit Settings")
            onTriggered: gamesPage.openGameSettings(gamesPage.menuGid)
        }
        Controls.MenuItem {
            objectName: "menuApplyProfile"
            text: qsTr("Apply Profile…")
            visible: gamesPage.selectedIds.length > 0
            onTriggered: profileApplyDialog.openFor(gamesPage.selectedIds.slice())
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuClone"
            visible: gamesPage.selectedIds.length <= 1
            text: qsTr("Clone Settings To...")
            onTriggered: gamesPage.openCloneDialog(gamesPage.menuGid)
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuSetRuntime"
            visible: gamesPage.selectedIds.length > 0
                && gameModel.runtimeBulkKind(gamesPage.selectedIds) !== "mixed"
            text: qsTr("Set Runtime…")
            onTriggered: runtimeBulkDialog.openFor(gamesPage.selectedIds.slice())
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuChangeId"
            visible: !gamesPage.menuIsSteam && gamesPage.selectedIds.length <= 1
            text: qsTr("Change Game ID…")
            onTriggered: gamesPage.openIdRename(gamesPage.menuGid)
        }
        Controls.MenuItem {
            objectName: "menuCats"
            text: qsTr("Set Categories…")
            onTriggered: gamesPage.openBulkCats()
        }
        Controls.MenuItem {
            objectName: "menuTags"
            text: qsTr("Set Tags…")
            onTriggered: gamesPage.openBulkTags()
        }
        Controls.MenuItem {
            objectName: "menuBulkEdit"
            text: qsTr("Bulk Edit…")
            onTriggered: bulkEditDialog.openFor(gamesPage.selectedIds.slice())
        }
        Controls.MenuItem {
            objectName: "menuReset"
            text: qsTr("Reset to Global Defaults")
            onTriggered: gamesPage.openResetDialog()
        }
        Controls.MenuSeparator {
        }
        Controls.Menu {
            id: copyMenu
            objectName: "menuCopy"
            title: qsTr("Copy")
            // enabled, not visible: a nested Menu is a popup, so a
            // true `visible` binding forces it open over the parent.
            enabled: gamesPage.selectedIds.length <= 1
            Controls.MenuItem {
                height: visible ? implicitHeight : 0
                objectName: "menuCopyLaunch"
                visible: gamesPage.menuIsSteam
                text: qsTr("Copy Launch Options")
                onTriggered: gamesPage.notify(gameModel.copyText("tkarcade %command%"))
            }
            Controls.MenuItem {
                height: visible ? implicitHeight : 0
                objectName: "menuCopyCommand"
                visible: !gamesPage.menuIsSteam && gamesPage.selectedIds.length <= 1
                text: qsTr("Copy Launch Command")
                onTriggered: gamesPage.notify(
                    gameModel.copyText("tkarcade --game-id " + gamesPage.menuGid))
            }
            Controls.MenuItem {
                height: visible ? implicitHeight : 0
                objectName: "menuCopyId"
                visible: gamesPage.selectedIds.length <= 1
                text: qsTr("Copy Game ID")
                onTriggered: gamesPage.notify(
                    gameModel.copyText(gamesPage.menuGid))
            }
            Controls.MenuItem {
                height: visible ? implicitHeight : 0
                objectName: "menuCopySteamAppId"
                visible: gamesPage.menuIsSteam
                    && gamesPage.menuSteamAppId !== ""
                    && gamesPage.selectedIds.length <= 1
                text: qsTr("Copy Steam AppID")
                onTriggered: gamesPage.notify(
                    gameModel.copyText(gamesPage.menuSteamAppId))
            }
            Controls.MenuItem {
                height: visible ? implicitHeight : 0
                objectName: "menuCopyName"
                visible: gamesPage.selectedIds.length <= 1
                text: qsTr("Copy Game Name")
                onTriggered: {
                    var names = gameModel.gameNames([gamesPage.menuGid])
                    gamesPage.notify(gameModel.copyText(names[0]))
                }
            }
        }
        Controls.Menu {
            id: openMenu
            objectName: "menuOpen"
            title: qsTr("Open")
            // enabled, not visible: a nested Menu is a popup, so a
            // true `visible` binding forces it open over the parent.
            enabled: gamesPage.selectedIds.length <= 1
            Controls.MenuItem {
                height: visible ? implicitHeight : 0
                objectName: "menuInstall"
                visible: gamesPage.selectedIds.length <= 1
                enabled: gamesPage.menuInstall !== ""
                text: qsTr("Open Install Folder")
                onTriggered: {
                    if (!gameModel.openPath(gamesPage.menuInstall)) {
                        gamesPage.notify(qsTr("Could Not Open the Install Folder."))
                    }
                }
            }
            Controls.MenuItem {
                height: visible ? implicitHeight : 0
                objectName: "menuPrefix"
                visible: gamesPage.menuPrefixApplicable
                    && gamesPage.selectedIds.length <= 1
                enabled: gamesPage.menuPrefix !== ""
                text: qsTr("Open Prefix Folder")
                onTriggered: {
                    if (!gameModel.openPath(gamesPage.menuPrefix)) {
                        gamesPage.notify(qsTr("Could Not Open the Prefix Folder."))
                    }
                }
            }
            Controls.MenuItem {
                height: visible ? implicitHeight : 0
                objectName: "menuViewLogs"
                visible: gamesPage.selectedIds.length <= 1 && gamesPage.menuGid !== ""
                text: qsTr("View Logs…")
                onTriggered: logViewer.openFor(
                    gamesPage.menuGid,
                    gameModel.gameNames([gamesPage.menuGid])[0] || gamesPage.menuGid,
                    gamesPage)
            }
            Controls.MenuItem {
                height: visible ? implicitHeight : 0
                objectName: "menuProtonDB"
                visible: gamesPage.menuProtonDBAppId !== ""
                    && gamesPage.selectedIds.length <= 1
                text: qsTr("Open ProtonDB Page")
                onTriggered: gameModel.openProtonDB(gamesPage.menuGid)
            }
        }
        Controls.MenuSeparator {
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuPreviewLaunch"
            visible: gamesPage.selectedIds.length <= 1
            text: qsTr("Preview Launch…")
            onTriggered: launchPreviewDialog.openFor(gamesPage.menuGid)
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuValidate"
            visible: gamesPage.selectedIds.length <= 1
            text: qsTr("Validate Game")
            onTriggered: gamesPage.openValidateDialog(gamesPage.menuGid)
        }
        Controls.MenuItem {
            objectName: "menuDownloadMetadata"
            text: qsTr("Download Metadata…")
            onTriggered: gamesPage.openBulkMetadata()
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuShader"
            visible: gamesPage.menuIsSteam
                && gamesPage.selectedIds.length <= 1
            enabled: gamesPage.menuShader !== ""
            text: qsTr("Clear Shader Cache")
            onTriggered: gamesPage.openDialog(shaderDialog)
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuClearHistory"
            visible: gamesPage.selectedIds.length <= 1
            text: qsTr("Clear History")
            onTriggered: gamesPage.openDialog(historyDialog)
        }
        Controls.MenuSeparator {
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuDesktopShortcut"
            visible: gamesPage.localSelectedIds.length > 0
            text: qsTr("Shortcut…")
            onTriggered: {
                var ids = gamesPage.localSelectedIds
                var label = ids.length === 1
                    ? (gameModel.gameNames(ids)[0] || ids[0])
                    : qsTr("%1 Games").arg(ids.length)
                shortcutDialog.openFor(
                    ids, label, gamesPage, gamesPage.selectedIds.length - ids.length)
            }
        }
        Controls.MenuItem {
            objectName: "menuExportSelected"
            text: gamesPage.selectedIds.length === 1
                ? qsTr("Export Selected Game…")
                : qsTr("Export %1 Selected Games…").arg(gamesPage.selectedIds.length)
            onTriggered: {
                gamesPage.exportAppids = gamesPage.selectedIds.slice()
                exportArtworkCheck.checked = false
                exportDialog.open(Controls.ApplicationWindow.window)
            }
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuVersionHistory"
            visible: gamesPage.selectedIds.length === 1
            text: qsTr("Version History…")
            onTriggered: configHistoryDialog.openFor(
                gamesPage.selectedIds[0], Controls.ApplicationWindow.window)
        }
        Controls.MenuSeparator {
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuHide"
            visible: gamesPage.selectedVisibleIds.length > 0
            text: gamesPage.selectedVisibleIds.length <= 1
                ? qsTr("Hide Game")
                : qsTr("Hide %1 Games").arg(gamesPage.selectedVisibleIds.length)
            onTriggered: {
                var msg = gameModel.setHiddenGames(gamesPage.selectedVisibleIds, true)
                if (msg !== "") {
                    gamesPage.notify(msg)
                }
            }
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuUnhide"
            visible: gamesPage.selectedHiddenIds.length > 0
            text: gamesPage.selectedHiddenIds.length <= 1
                ? qsTr("Unhide Game")
                : qsTr("Unhide %1 Games").arg(gamesPage.selectedHiddenIds.length)
            onTriggered: {
                var msg = gameModel.setHiddenGames(gamesPage.selectedHiddenIds, false)
                if (msg !== "") {
                    gamesPage.notify(msg)
                }
            }
        }
        Controls.MenuItem {
            height: visible ? implicitHeight : 0
            objectName: "menuFavorite"
            visible: gamesPage.selectedIds.length > 0
            text: gamesPage.selectedNonFavoriteIds.length > 0
                ? qsTr("Add to Favorites")
                : qsTr("Remove from Favorites")
            onTriggered: {
                var adding = gamesPage.selectedNonFavoriteIds.length > 0
                var ids = adding
                    ? gamesPage.selectedNonFavoriteIds : gamesPage.selectedFavoriteIds
                var msg = gameModel.setFavorites(ids, adding)
                if (msg !== "") {
                    gamesPage.notify(msg)
                }
            }
        }
        Controls.MenuItem {
            objectName: "menuRemove"
            text: gamesPage.selectedIds.length === 1
                ? qsTr("Remove Game")
                : qsTr("Remove %1 Games").arg(gamesPage.selectedIds.length)
            onTriggered: gamesPage.openRemoveDialog()
        }
    }

    // Optional library backdrop: the selected game's wide art behind
    // every view. The full picture sits sharp and centered; a blurred,
    // cropped copy of the same picture fills the room around it, so the
    // art is never cut. The dim rectangle keeps the theme's text
    // readable on any picture; every layer ignores the pointer.
    Image {
        objectName: "libraryBackdropFill"
        anchors.fill: parent
        visible: gamesPage.backdropUrl !== ""
        source: gamesPage.backdropUrl
        // The copy is blurred: a small decode is enough and keeps the
        // per-selection GPU work down.
        sourceSize.width: 512
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        enabled: false
        layer.enabled: true
        layer.effect: MultiEffect {
            blurEnabled: true
            blur: 0.8
            blurMax: 64
        }
    }
    Image {
        objectName: "libraryBackdrop"
        anchors.fill: parent
        visible: gamesPage.backdropUrl !== ""
        source: gamesPage.backdropUrl
        // Decode at display size, not the art's natural resolution:
        // a 1920px-wide background costs several full-size textures
        // (sharp copy plus the blurred fill's FBOs) for no visible
        // gain beyond the window's own pixel width.
        sourceSize.width: Math.ceil(width * Screen.devicePixelRatio)
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        enabled: false
    }
    Rectangle {
        objectName: "libraryBackdropDim"
        anchors.fill: parent
        visible: gamesPage.backdropUrl !== ""
        color: Kirigami.Theme.backgroundColor
        opacity: 1 - gamesPage.backdropVisibility / 100
        enabled: false
    }

    // Flush rounded frame around the table (TKS look): no margins, so
    // its top edge never reads as a second header separator.
    Item {
        anchors.fill: parent
        visible: gamesPage.viewMode === "list"
        Rectangle {
            objectName: "listFrame"
            anchors.fill: parent
            color: "transparent"
            border.width: 1
            border.color: Kirigami.Theme.textColor
            opacity: 0.25
            radius: Kirigami.Units.smallSpacing / 2
        }
        // Gutter back strip, full table height: the framed number
        // column continues through rows and the empty area (TKS).
        // Declared below the table so delegates (and selection)
        // paint above it.
        Item {
            objectName: "gutterBackStrip"
            anchors.top: listLayout.top
            anchors.topMargin: tableHeader.height
            anchors.bottom: listLayout.bottom
            anchors.left: parent.left
            width: gamesPage.tableColumnWidth(0)
            Kirigami.Theme.colorSet: Kirigami.Theme.Button
            Kirigami.Theme.inherit: false
            Rectangle {
                anchors.fill: parent
                color: Kirigami.Theme.backgroundColor
            }
        }
        ColumnLayout {
            id: listLayout
            anchors.fill: parent
            spacing: 0

        Item {
            id: tableHeader
            objectName: "tableHeader"
            // Widgets parity: no table header over the empty state.
            visible: gameFilter.filteredCount > 0
            Layout.fillWidth: true
            Layout.preferredHeight: Kirigami.Units.gridUnit * 2
            clip: true
            Kirigami.Theme.colorSet: Kirigami.Theme.Button
            Kirigami.Theme.inherit: false
            Rectangle {
                // Full-bleed bar behind the titles (covers the row).
                anchors.fill: parent
                color: Kirigami.Theme.backgroundColor
            }
            Item {
                id: headerRow
                objectName: "headerRow"
                // Manual x per cell below (headerCellX): neither Row
                // nor RowLayout reschedules on child width edits.
                // Follows the table sideways so titles stay over
                // their columns when the bar scrolls past the edge.
                x: -gameTable.contentX
                anchors.top: parent.top
                anchors.bottom: parent.bottom
            Repeater {
                id: headerRepeater
                model: gamesPage.columnOrder
                delegate: Item {
                    required property int modelData
                    property int logical: modelData
                    objectName: "headerCell" + logical
                    // Manual tiling: positioners do not reschedule on
                    // child width edits, so x tracks the live widths.
                    x: {
                        gamesPage.fittedColumnWidthsRev
                        return gamesPage.headerCellX(logical)
                    }
                    // Plain width tracked live (see x above); kept out
                    // of any positioner on purpose.
                    width: {
                        gamesPage.fittedColumnWidthsRev
                        if (!columnVisible(logical)) {
                            return 0
                        }
                        if (logical === 0) {
                            return 36
                        }
                        // Game always rides gameColumnWidth (see above).
                        if (logical === 1) {
                            return gamesPage.gameColumnWidth
                        }
                        var fw = gamesPage.fittedColumnWidths[logical] || 0
                        var base = fw > 0 ? fw : gamesPage.defaultColumnWidth(logical)
                        return Math.max(24, base * gamesPage.columnShrink)
                    }
                    height: parent.height
                    visible: width > 0
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Kirigami.Units.smallSpacing
                        anchors.rightMargin: Kirigami.Units.smallSpacing
                        Controls.Label {
                            Layout.fillWidth: true
                            text: gamesPage.columnTitle(logical)
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            elide: Text.ElideRight
                            font.bold: true
                            color: Kirigami.Theme.textColor
                        }
                    }
                    // TKS-style sort mark: small, overlaid at the right
                    // edge, vertically centered, so the title stays put.
                    Controls.Label {
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.rightMargin: Kirigami.Units.smallSpacing
                        text: gamesPage.sortGlyph(logical)
                        visible: text !== ""
                        font: Kirigami.Theme.smallFont
                        color: Kirigami.Theme.textColor
                    }
                    Rectangle {
                        // No stub between gutter and game columns (TKS
                        // has no gutter column); the corner junction of
                        // header line and body line marks the edge.
                        visible: logical !== 0
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        width: 1
                        color: Kirigami.Theme.textColor
                        opacity: 0.18
                    }
                    MouseArea {
                        // Separator interaction: hover cursor, drag to
                        // resize, double-click to autofit. Accepts the
                        // press, so the cell TapHandler never sees this
                        // 9px strip (no sorting from the divider).
                        objectName: "headerDivider" + logical
                        visible: logical !== 0
                        z: 10
                        anchors.right: parent.right
                        anchors.rightMargin: -4
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        width: 9
                        acceptedButtons: Qt.LeftButton
                        hoverEnabled: true
                        cursorShape: Qt.SplitHCursor
                        preventStealing: true
                        property real dragStartX: 0
                        property int dragStartW: 0
                        // Double-click autofits on second press; the
                        // release that follows must not re-apply the
                        // drag position over it.
                        property bool autofitted: false
                        onPressed: (mouse) => {
                            dragStartX = mouse.x
                            dragStartW = gamesPage.tableColumnWidth(logical)
                        }
                        onPositionChanged: (mouse) => {
                            if (pressed) {
                                gameFilter.setColumnWidth(logical, Math.round(Math.max(40, dragStartW + mouse.x - dragStartX)))
                            }
                        }
                        onReleased: (mouse) => {
                            if (autofitted) {
                                autofitted = false
                                return
                            }
                            // Re-apply at release: the final move can
                            // coalesce behind the release event.
                            gameFilter.setColumnWidth(logical, Math.round(Math.max(40, dragStartW + mouse.x - dragStartX)))
                            gameFilter.saveColumnWidths()
                        }
                        // Double-click autofits (the TapHandler below
                        // never sees this strip: the press is ours).
                        onDoubleClicked: {
                            autofitted = true
                            gamesPage.autofitColumn(logical)
                        }
                    }
                    MouseArea {
                        // Title drag: press-move past the threshold reorders
                        // the column on release; a plain tap sorts instead
                        // (the old TapHandler folded in here so one gesture
                        // owns the press). Never from the divider strip.
                        objectName: "headerMove" + logical
                        anchors.fill: parent
                        anchors.rightMargin: 9
                        acceptedButtons: Qt.LeftButton
                        preventStealing: true
                        property real pressX: 0
                        property bool dragging: false
                        onPressed: (mouse) => {
                            pressX = mouse.x
                            dragging = false
                        }
                        onPositionChanged: (mouse) => {
                            if (pressed && !dragging && Math.abs(mouse.x - pressX) > 12) {
                                dragging = true
                            }
                        }
                        onReleased: (mouse) => {
                            if (!dragging) {
                                if (mouse.x < parent.width - 9) {
                                    gamesPage.headerClicked(logical)
                                }
                                return
                            }
                            dragging = false
                            gamesPage.dropColumn(logical, mouse.x - pressX)
                        }
                    }
                    MouseArea {
                        anchors.fill: parent
                        acceptedButtons: Qt.RightButton
                        onClicked: headerMenu.popup()
                    }
                }
            }
        }
        // Grid line under the header row, full width like the foot rule.
        Rectangle {
            objectName: "tableHeaderBottomLine"
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: Kirigami.Theme.textColor
            opacity: 0.18
        }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
        TableView {
            id: gameTable
            objectName: "gameTable"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: gameView
            // The view owns the arrow keys (the widgets QTableView had
            // focus): the built-in navigation would move the current
            // index behind the page's own selection bookkeeping.
            focus: gamesPage.viewMode === "list"
            keyNavigationEnabled: false
            // Drag/autofit can push content past the edge: an
            // as-needed bar brings the outer columns back.
            Controls.ScrollBar.horizontal: Controls.ScrollBar {
                objectName: "tableHScroll"
                policy: Controls.ScrollBar.AsNeeded
            }            selectionModel: QQmlModels.ItemSelectionModel {
                model: gameView
            }
            columnWidthProvider: function(column) {
                return gamesPage.tableColumnWidth(gameFilter.columnLogical(column))
            }
            delegate: Item {
                id: rowCell
                required property int row
                required property int column
                property int logical: gameFilter.columnLogical(column)
                readonly property int sectionKind: model?.gameSection ?? 0
                readonly property bool gameRow: sectionKind === 0
                readonly property bool hiddenMuted: gameRow && gameView.separateHidden
                    && (model?.gameHidden ?? false)
                readonly property bool hiddenDimmed: hiddenMuted && !isSelected
                implicitWidth: {
                    // Match the visible cell: text paints outside a wrong
                    // box, but clicks do not land. Keep in sync with the
                    // header widths above.
                    gamesPage.fittedColumnWidthsRev
                    if (!gamesPage.columnVisible(logical)) {
                        return 0
                    }
                    if (logical === 0) {
                        return 36
                    }
                    // Game always rides gameColumnWidth (see above).
                    if (logical === 1) {
                        return gamesPage.gameColumnWidth
                    }
                    var fw = gamesPage.fittedColumnWidths[logical] || 0
                    var base = fw > 0 ? fw : gamesPage.defaultColumnWidth(logical)
                    return Math.max(24, base * gamesPage.columnShrink)
                }
                implicitHeight: gamesPage.listArt === "banner"
                    ? Kirigami.Units.gridUnit * 8 : Kirigami.Units.gridUnit * 2
                // Selection highlighting reads page state directly:
                // selectedIds is the single source of truth and stays
                // reactive without any row index.
                property bool isSelected: gamesPage.selectedIds.indexOf(model?.gameId ?? "") >= 0
                // A banner row keeps the art visible under a translucent
                // selection instead of the solid highlight.
                readonly property bool hasBannerArt:
                    gamesPage.listArt === "banner" && (model?.gameBanner ?? "") !== ""
                // Full-width seam for the Hidden Games section row.
                Rectangle {
                    objectName: "hiddenGamesHeaderBand"
                    anchors.fill: parent
                    visible: rowCell.sectionKind === 1
                    color: Kirigami.Theme.alternateBackgroundColor
                    opacity: 0.55
                }
                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    height: 1
                    visible: rowCell.sectionKind === 1
                    color: Kirigami.Theme.textColor
                    opacity: 0.18
                }
                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 1
                    visible: rowCell.sectionKind === 1
                    color: Kirigami.Theme.textColor
                    opacity: 0.18
                }
                // The banner is the Game column's background, its own
                // proportion kept: 2.14:1 at the 8u row height. The cell
                // clips it at the column edge; the name starts over the
                // art, which a scrim keeps readable.
                Item {
                    anchors.fill: parent
                    visible: rowCell.gameRow && logical === 1
                        && gamesPage.listArt === "banner"
                        && (model?.gameBanner ?? "") !== ""
                    clip: true
                    Image {
                        objectName: "rowBannerBg"
                        width: rowCell.height * 2.14
                        height: rowCell.height
                        source: (model?.gameBanner ?? "") !== ""
                            ? "file://" + model.gameBanner : ""
                        fillMode: Image.PreserveAspectFit
                        sourceSize.height: Math.round(rowCell.height * 2)
                        asynchronous: true
                    }
                    Rectangle {
                        // The name starts over the art; the scrim covers
                        // only the banner area, so the rest of the column
                        // keeps the plain row background.
                        width: rowCell.height * 2.14
                        height: rowCell.height
                        color: Kirigami.Theme.backgroundColor
                        opacity: 0.5
                    }
                }
                // Hidden rows get a quiet wash so they read apart from the
                // visible group while staying in place for selection.
                Rectangle {
                    objectName: "rowHiddenTint"
                    anchors.fill: parent
                    visible: rowCell.hiddenMuted
                    color: Kirigami.Theme.alternateBackgroundColor
                    opacity: 0.45
                }
                // Running row: positive wash, so it reads on a dark theme.
                // Declared first so the selection and hover washes paint
                // over it; the outline lives in the name column.
                Rectangle {
                    objectName: "rowRunningTint"
                    anchors.fill: parent
                    visible: rowCell.gameRow && (model?.gameRunning ?? false)
                    color: Kirigami.Theme.positiveBackgroundColor
                    opacity: 0.55
                }
                Rectangle {
                    objectName: "rowSelectionTint"
                    anchors.fill: parent
                    visible: rowCell.gameRow && isSelected
                    color: Kirigami.Theme.highlightColor
                    opacity: rowCell.hasBannerArt ? 0.4 : 1
                }
                // TKS-style hover: light wash behind unselected rows.
                Rectangle {
                    anchors.fill: parent
                    visible: rowCell.gameRow && !isSelected && gamesPage.hoveredRow === row
                    color: Kirigami.Theme.highlightColor
                    opacity: 0.25
                }
                HoverHandler {
                    enabled: rowCell.gameRow
                    onHoveredChanged: {
                        if (hovered) {
                            gamesPage.hoveredRow = row
                        } else if (gamesPage.hoveredRow === row) {
                            gamesPage.hoveredRow = -1
                        }
                    }
                }
                // number gutter: vertical-header look (Button set,
                // like the column titles), clicks still select the row
                Item {
                    visible: rowCell.gameRow && logical === 0
                    anchors.fill: parent
                    Kirigami.Theme.colorSet: Kirigami.Theme.Button
                    Kirigami.Theme.inherit: false
                    Rectangle {
                        anchors.fill: parent
                        color: isSelected ? Kirigami.Theme.highlightColor
                            : (rowCell.hiddenMuted ? Kirigami.Theme.alternateBackgroundColor
                                : Kirigami.Theme.backgroundColor)
                    }
                    Rectangle {
                        anchors.fill: parent
                        visible: rowCell.gameRow && !isSelected && gamesPage.hoveredRow === row
                        color: Kirigami.Theme.highlightColor
                        opacity: 0.25
                    }
                    // The gutter paints its own opaque background, so the
                    // running wash needs a copy here.
                    Rectangle {
                        objectName: "rowRunningTintCell"
                        anchors.fill: parent
                        visible: rowCell.gameRow && !isSelected && (model?.gameRunning ?? false)
                        color: Kirigami.Theme.positiveBackgroundColor
                        opacity: 0.55
                    }
                    Controls.Label {
                        objectName: "rowNumber"
                        anchors.fill: parent
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        font.bold: true
                        color: isSelected ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
                        opacity: rowCell.hiddenDimmed ? 0.6 : 1
                        text: model?.gameRowNumber ?? (row + 1)
                    }
                    RowClickHandler {
                        page: gamesPage
                        gid: model?.gameId ?? ""
                    }
                }
                // game: icon plus name
                Item {
                    id: nameCell
                    visible: rowCell.gameRow && logical === 1
                    anchors.fill: parent
                    // The running frame overhangs into the gutter column,
                    // whose delegate is a sibling painted later: raise this
                    // cell while it shows, or the frame reads as a bracket.
                    z: (model?.gameRunning ?? false) ? 1 : 0
                    RowClickHandler {
                        page: gamesPage
                        gid: model?.gameId ?? ""
                        opensInfo: true
                    }
                    // Running frame: one outline from before the number to
                    // the end of the name column. The gutter is 36px wide,
                    // so x: -35 starts just inside it. It paints above the
                    // icon, so the outline stays unbroken.
                    Rectangle {
                        objectName: "rowRunningFrame"
                        visible: model?.gameRunning ?? false
                        z: 1
                        x: -35
                        width: parent.width + 35
                        height: parent.height - 4
                        anchors.verticalCenter: parent.verticalCenter
                        color: "transparent"
                        border.width: 2
                        border.color: Kirigami.Theme.positiveTextColor
                    }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Kirigami.Units.smallSpacing
                        spacing: Kirigami.Units.smallSpacing
                        Item {
                            // In banner mode the art is the row background,
                            // so the slot collapses; otherwise it holds the
                            // square icon.
                            readonly property bool useBanner:
                                gamesPage.listArt === "banner"
                                && (model?.gameBanner ?? "") !== ""
                            Layout.preferredWidth: useBanner ? 0 : 32
                            Layout.preferredHeight: 32
                            Layout.alignment: Qt.AlignVCenter
                            Image {
                                objectName: "rowIcon"
                                anchors.fill: parent
                                visible: !parent.useBanner && (model?.gameIcon ?? "") !== ""
                                opacity: rowCell.hiddenDimmed ? 0.55 : 1
                                source: visible ? "file://" + model?.gameIcon : ""
                                // Fill the 32x32 cell: official Steam art is
                                // the client icon (square) or a 460x215
                                // header, which would otherwise become a
                                // thin band with empty bars around it.
                                fillMode: Image.PreserveAspectCrop
                                sourceSize.width: 64
                                asynchronous: true
                            }
                            Kirigami.Icon {
                                anchors.centerIn: parent
                                visible: !parent.useBanner && (model?.gameIcon ?? "") === ""
                                opacity: rowCell.hiddenDimmed ? 0.55 : 1
                                source: gameModel.iconName(["input-gamepad", "applications-games"])
                                width: 20
                                height: 20
                            }
                        }
                        Controls.Label {
                            objectName: "gameNameCell"
                            Layout.fillWidth: true
                            verticalAlignment: Text.AlignVCenter
                            font.bold: gamesPage.boldLibraryText
                            text: model?.gameName ?? ""
                            color: gamesPage.selectedIds.indexOf(model?.gameId ?? '') >= 0 && !rowCell.hasBannerArt ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
                            opacity: rowCell.hiddenDimmed ? 0.6 : 1
                            elide: Text.ElideRight
                        }
                        // Completion status: the same colored disc and
                        // glyph as the icon view. Empty status hides it;
                        // the label lives in the tooltip.
                        Rectangle {
                            objectName: "statusBadge"
                            visible: (model?.gameStatus ?? "") !== ""
                            Layout.alignment: Qt.AlignVCenter
                            width: Kirigami.Units.iconSizes.small
                            height: width
                            radius: width / 2
                            opacity: rowCell.hiddenDimmed ? 0.6 : 1
                            color: model?.gameStatusBg ?? "transparent"
                            Accessible.name: gamesPage.statusLabel(model?.gameStatus ?? "")
                            StatusGlyph {
                                objectName: "statusGlyph"
                                anchors.fill: parent
                                glyph: gamesPage.statusGlyph(model?.gameStatus ?? "")
                                color: model?.gameStatusFg ?? Kirigami.Theme.textColor
                            }
                            HoverHandler {
                                id: statusBadgeHover
                            }
                            Controls.ToolTip {
                                objectName: "statusBadgeTip"
                                visible: statusBadgeHover.hovered
                                text: gamesPage.statusLabel(model?.gameStatus ?? "")
                            }
                        }
                        // Running indicator: a small play glyph, so the
                        // name column keeps its width for the name.
                        Kirigami.Icon {
                            objectName: "runningIndicator"
                            visible: model?.gameRunning ?? false
                            source: "media-playback-start"
                            color: Kirigami.Theme.positiveTextColor
                            Layout.preferredWidth: Kirigami.Units.iconSizes.small
                            Layout.preferredHeight: Kirigami.Units.iconSizes.small
                            Layout.alignment: Qt.AlignVCenter
                        }
                        // Validation badge: error (launch blocked or config
                        // not applied) beats warning (launch degraded).
                        Kirigami.Icon {
                            objectName: "issueBadge"
                            visible: (model?.gameIssueLevel ?? "") !== ""
                            Accessible.name: model?.gameIssuesTip ?? ""
                            source: model?.gameIssueLevel === "error"
                                ? gameModel.iconName(["dialog-error", "dialog-warning"])
                                : gameModel.iconName(["dialog-warning", "dialog-information"])
                            color: model?.gameIssueLevel === "error"
                                ? Kirigami.Theme.negativeTextColor
                                : Kirigami.Theme.neutralTextColor
                            Layout.preferredWidth: Kirigami.Units.iconSizes.small
                            Layout.preferredHeight: Kirigami.Units.iconSizes.small
                            Layout.alignment: Qt.AlignVCenter
                            MouseArea {
                                anchors.fill: parent
                                acceptedButtons: Qt.LeftButton
                                cursorShape: Qt.PointingHandCursor
                                onClicked: gamesPage.openValidateDialog(model?.gameId ?? "")
                            }
                            HoverHandler {
                                id: issueBadgeHover
                            }
                            Controls.ToolTip {
                                objectName: "issueBadgeTip"
                                visible: issueBadgeHover.hovered
                                text: model?.gameIssuesTip ?? ""
                            }
                        }
                        Rectangle {
                            objectName: "rowHiddenBadge"
                            visible: model?.gameHidden ?? false
                            Layout.alignment: Qt.AlignVCenter
                            Layout.preferredWidth: Kirigami.Units.iconSizes.small
                                + Kirigami.Units.smallSpacing * 2
                            Layout.preferredHeight: Kirigami.Units.iconSizes.small
                                + Kirigami.Units.smallSpacing * 2
                            radius: 4
                            color: Kirigami.Theme.backgroundColor
                            border.width: 1
                            border.color: Kirigami.Theme.disabledTextColor
                            Accessible.name: qsTr("Hidden Game")
                            Kirigami.Icon {
                                anchors.centerIn: parent
                                source: gameModel.iconName(
                                    ["view-hidden", "hide-symbolic", "password-show-off"])
                                color: Kirigami.Theme.textColor
                                width: Kirigami.Units.iconSizes.small
                                height: width
                            }
                            HoverHandler {
                                id: rowHiddenHover
                            }
                            Controls.ToolTip {
                                objectName: "rowHiddenBadgeTip"
                                visible: rowHiddenHover.hovered
                                text: qsTr("Hidden Game")
                            }
                        }
                        Kirigami.Icon {
                            objectName: "rowFavoriteBadge"
                            visible: model?.gameFavorite ?? false
                            Layout.alignment: Qt.AlignVCenter
                            Layout.preferredWidth: Kirigami.Units.iconSizes.small
                            Layout.preferredHeight: Kirigami.Units.iconSizes.small
                            source: gameModel.iconName(["starred", "starred-symbolic", "favorite"])
                            // Gold instead of the theme highlight: a selected
                            // row uses that color as its background.
                            color: "#f5c542"
                            Accessible.name: qsTr("Favorite")
                        }
                    }
                }
                // Section header row (separate hidden mode): a full-width
                // band with the game column carrying the title and count.
                Kirigami.Icon {
                    objectName: "hiddenGamesHeaderIcon"
                    visible: rowCell.sectionKind === 1 && logical === 1
                    anchors.left: parent.left
                    anchors.leftMargin: Kirigami.Units.smallSpacing
                    anchors.verticalCenter: parent.verticalCenter
                    source: gameModel.iconName(
                        ["view-hidden", "hide-symbolic", "password-show-off"])
                    color: Kirigami.Theme.textColor
                    width: Kirigami.Units.iconSizes.small
                    height: width
                }
                Controls.Label {
                    objectName: "hiddenGamesHeader"
                    visible: rowCell.sectionKind === 1 && logical === 1
                    anchors.fill: parent
                    anchors.leftMargin: Kirigami.Units.smallSpacing * 2
                        + Kirigami.Units.iconSizes.small
                    verticalAlignment: Text.AlignVCenter
                    font.bold: true
                    elide: Text.ElideRight
                    text: qsTr("Hidden Games") + " (" + gameView.hiddenCount + ")"
                }
                // plain text columns (App ID, Source and the library
                // columns: Last Played, Platform, Runtime, Wine, Install
                // Dir)
                Controls.Label {
                    objectName: "cellText" + logical
                    visible: rowCell.gameRow && [2, 5, 6, 7, 8, 9, 10, 11, 12, 13].indexOf(logical) >= 0
                    anchors.fill: parent
                    verticalAlignment: Text.AlignVCenter
                    leftPadding: Kirigami.Units.smallSpacing
                    font.bold: gamesPage.boldLibraryText
                    text: {
                        if (logical === 2) {
                            return model?.gameId ?? ""
                        }
                        if (logical === 5) {
                            return model?.gameOrigin ?? ""
                        }
                        if (logical === 6) {
                            return model?.gameLastPlayed ?? ""
                        }
                        if (logical === 7) {
                            return model?.gamePlatform ?? ""
                        }
                        if (logical === 8) {
                            return model?.gameRuntime ?? ""
                        }
                        if (logical === 9) {
                            return model?.gameWine ?? ""
                        }
                        if (logical === 10) {
                            return model?.gameInstallDir ?? ""
                        }
                        if (logical === 11) {
                            return model?.gameReleaseDate ?? ""
                        }
                        if (logical === 12) {
                            return model?.gameInstalledAt ?? ""
                        }
                        if (logical === 13) {
                            return (model?.gameTags ?? []).join(", ")
                        }
                        return ""
                    }
                    color: gamesPage.selectedIds.indexOf(model?.gameId ?? '') >= 0 && !rowCell.hasBannerArt ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
                    opacity: rowCell.hiddenDimmed ? 0.6 : 1
                    elide: Text.ElideRight
                    RowClickHandler {
                        page: gamesPage
                        gid: model?.gameId ?? ""
                    }
                    HoverHandler {
                        id: textColumnHover
                    }
                    // Truncated paths/tags: show the whole value.
                    Controls.ToolTip.visible: textColumnHover.hovered
                        && (logical === 10 || logical === 13) && text !== ""
                    Controls.ToolTip.text: text
                }
                // played (with session tooltip)
                Controls.Label {
                    visible: rowCell.gameRow && logical === 3
                    anchors.fill: parent
                    verticalAlignment: Text.AlignVCenter
                    leftPadding: Kirigami.Units.smallSpacing
                    font.bold: gamesPage.boldLibraryText
                    text: model?.gamePlayed ?? ""
                    color: gamesPage.selectedIds.indexOf(model?.gameId ?? '') >= 0 && !rowCell.hasBannerArt ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
                    opacity: rowCell.hiddenDimmed ? 0.6 : 1
                    elide: Text.ElideRight
                    RowClickHandler {
                        page: gamesPage
                        gid: model?.gameId ?? ""
                    }
                    HoverHandler {
                        id: playedHover
                    }
                    Controls.ToolTip.visible: playedHover.hovered && (model?.gamePlayedTip ?? "") !== ""
                    Controls.ToolTip.text: model?.gamePlayedTip ?? ""
                }
                // ProtonDB tier badge
                Controls.ToolButton {
                    visible: rowCell.gameRow && logical === 4
                    anchors.fill: parent
                    opacity: rowCell.hiddenDimmed ? 0.65 : 1
                    text: model?.gameTier ?? ""
                    font.bold: true
                    background: Rectangle {
                        color: isSelected ? Kirigami.Theme.highlightColor : ((model?.gameTier ?? "") !== "" ? model?.gameTierBg : "transparent")
                        radius: 4
                    }
                    contentItem: Controls.Label {
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        text: model?.gameTier ?? ""
                        color: gamesPage.selectedIds.indexOf(model?.gameId ?? '') >= 0 && !rowCell.hasBannerArt ? Kirigami.Theme.highlightedTextColor : ((model?.gameTier ?? "") !== "" ? model?.gameTierFg : Kirigami.Theme.textColor)
                        elide: Text.ElideRight
                    }
                    onClicked: gamesPage.select(model?.gameId ?? "")
                    onDoubleClicked: gameModel.openProtonDB(model?.gameId ?? "")
                    HoverHandler {
                        id: tierHover
                    }
                    Controls.ToolTip.visible: tierHover.hovered && (model?.gameTier ?? "") !== ""
                    Controls.ToolTip.text: qsTr("Open ProtonDB Page")
                }
                // source (logical 5 shares the plain label above)
            }
            Keys.onUpPressed: {
                gamesPage.moveTableSelection(-1)
            }
            Keys.onDownPressed: {
                gamesPage.moveTableSelection(1)
            }
            // Qt item-view keys (QTableView parity): Home/End and a page.
            // The Keys type has no home/end/page signals, so these arrive
            // through the generic handler.
            Keys.onPressed: (event) => {
                if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
                        && gamesPage.primarySelected !== "") {
                    event.accepted = true
                    if (event.modifiers & Qt.ControlModifier) {
                        gamesPage.openGameSettings(gamesPage.primarySelected)
                    } else if (event.modifiers & Qt.ShiftModifier) {
                        gamesPage.openInfoPanel(gamesPage.primarySelected)
                    } else {
                        gamesPage.playSelectedConfirmed()
                    }
                } else if (event.key === Qt.Key_Space && gamesPage.primarySelected !== "") {
                    event.accepted = true
                    gamesPage.openInfoPanel(gamesPage.primarySelected)
                } else if (event.key === Qt.Key_Delete && gamesPage.selectedIds.length > 0) {
                    event.accepted = true
                    gamesPage.openRemoveDialog()
                } else if (event.key === Qt.Key_F2 && gamesPage.primarySelected !== ""
                           && !gameModel.contextActions(gamesPage.primarySelected).is_steam) {
                    event.accepted = true
                    gamesPage.openIdRename(gamesPage.primarySelected)
                } else if (event.key === Qt.Key_Home) {
                    event.accepted = true
                    gamesPage.tableSelectAndReveal(gamesPage.firstGameRow())
                } else if (event.key === Qt.Key_End) {
                    event.accepted = true
                    gamesPage.tableSelectAndReveal(gamesPage.lastGameRow())
                } else if (event.key === Qt.Key_PageUp) {
                    event.accepted = true
                    gamesPage.moveTableSelectionPage(-1)
                } else if (event.key === Qt.Key_PageDown) {
                    event.accepted = true
                    gamesPage.moveTableSelectionPage(1)
                }
            }
            onWidthChanged: gamesPage.fitGameColumn()

            // Empty area of the viewport (below the last row): a tap there
            // drops the selection. A handler, not a MouseArea: the view's
            // Flickable swallows clicks on its own background, and a
            // Flickable's children live in the scrolling content (which
            // here is shorter than the viewport).
            TapHandler {
                objectName: "tableEmptyTap"
                onTapped: gamesPage.clearSelection()
            }
        }
        // A TableView is a Flickable: the vertical bar is a sibling in a
        // row so it reserves its own strip instead of floating over the
        // last column.
        Controls.ScrollBar {
            id: tableVBar
            objectName: "tableVScroll"
            orientation: Qt.Vertical
            Layout.fillHeight: true
            policy: Controls.ScrollBar.AsNeeded
            size: gameTable.visibleArea.heightRatio
            Binding {
                target: tableVBar
                property: "position"
                value: gameTable.visibleArea.yPosition
                when: !tableVBar.pressed
            }
            onPositionChanged: {
                if (tableVBar.pressed) {
                    gameTable.contentY = position
                        * Math.max(0, gameTable.contentHeight - gameTable.height)
                }
            }
        }
        }
        }
        // Foot rule above the status line: same hairline family as
        // the header lines (the status label reserves its padding).
        Rectangle {
            objectName: "tableFooterTopLine"
            anchors.left: listLayout.left
            anchors.right: listLayout.right
            anchors.bottom: listLayout.bottom
            height: 1
            color: Kirigami.Theme.textColor
            opacity: 0.18
        }
        // Gutter divider overlay: above delegates and highlight, never
        // scrolls; same box as the per-cell dividers ([gutter - 1, gutter]).
        Rectangle {
            objectName: "gutterFullLine"
            anchors.top: listLayout.top
            anchors.topMargin: tableHeader.height
            anchors.bottom: listLayout.bottom
            x: gamesPage.tableColumnWidth(0) - 1
            width: 1
            color: Kirigami.Theme.textColor
            opacity: 0.18
        }
    }
    Controls.Menu {
        id: headerMenu
        objectName: "headerMenu"
        Controls.MenuItem {
            text: qsTr("Show Game ID")
            checkable: true
            checked: gameFilter.showAppId
            onTriggered: gameFilter.showAppId = checked
        }
        Controls.MenuItem {
            text: qsTr("Show Played")
            checkable: true
            checked: gameFilter.showPlayed
            onTriggered: gameFilter.showPlayed = checked
        }
        Controls.MenuItem {
            text: qsTr("Show ProtonDB")
            checkable: true
            checked: gameFilter.showTier
            onTriggered: gameFilter.showTier = checked
        }
        Controls.MenuItem {
            text: qsTr("Show Origin")
            checkable: true
            checked: gameFilter.showOrigin
            onTriggered: gameFilter.showOrigin = checked
        }
        Controls.MenuItem {
            text: qsTr("Show Last Played")
            checkable: true
            checked: gameFilter.showLastPlayed
            onTriggered: gameFilter.showLastPlayed = checked
        }
        Controls.MenuItem {
            text: qsTr("Show Platform")
            checkable: true
            checked: gameFilter.showPlatform
            onTriggered: gameFilter.showPlatform = checked
        }
        Controls.MenuItem {
            text: qsTr("Show Runtime")
            checkable: true
            checked: gameFilter.showRuntime
            onTriggered: gameFilter.showRuntime = checked
        }
        Controls.MenuItem {
            text: qsTr("Show Wine")
            checkable: true
            checked: gameFilter.showWine
            onTriggered: gameFilter.showWine = checked
        }
        Controls.MenuItem {
            text: qsTr("Show Install Dir")
            checkable: true
            checked: gameFilter.showInstallDir
            onTriggered: gameFilter.showInstallDir = checked
        }
        Controls.MenuItem {
            text: qsTr("Show Release Date")
            checkable: true
            checked: gameFilter.showReleaseDate
            onTriggered: gameFilter.showReleaseDate = checked
        }
        Controls.MenuItem {
            text: qsTr("Show Installed")
            checkable: true
            checked: gameFilter.showInstalled
            onTriggered: gameFilter.showInstalled = checked
        }
        Controls.MenuItem {
            text: qsTr("Show Tags")
            checkable: true
            checked: gameFilter.showTags
            onTriggered: gameFilter.showTags = checked
        }
        Controls.MenuSeparator {
        }
        Controls.MenuItem {
            text: qsTr("Configure Columns…")
            onTriggered: gamesPage.openDialog(columnsDialog)
        }
        Controls.MenuItem {
            // Widgets header menu closed with Reset Columns.
            objectName: "menuResetColumns"
            text: qsTr("Reset Columns")
            onTriggered: gamesPage.resetColumns()
        }
    }
    Kirigami.PlaceholderMessage {
        anchors.centerIn: parent
        objectName: "emptyListMessage"
        visible: gamesPage.viewMode === "list" && gameFilter.filteredCount === 0
        text: gamesPage.onlyHiddenEmpty
            ? qsTr("No Hidden Games")
            : gameModel.totalCount === 0
                ? qsTr("No Games Configured Yet")
                : gamesPage.filtersActive() ? qsTr("No Games Match") : qsTr("No Games Yet")
        explanation: gamesPage.onlyHiddenEmpty
            ? qsTr("Hide a Game from Its Context Menu or Details to Find It Here.")
            : gameModel.totalCount === 0
                ? qsTr("1. Add a Steam Game · 2. Edit Its Settings · 3. Set Its Steam Launch Options to tkarcade %command%")
                : gamesPage.filtersActive()
                    ? qsTr("Clear the Filters to See the Rest of the Library.")
                    : qsTr("Add a Native Linux Game to Get Started.")
    }
    RowLayout {
        objectName: "emptyListActions"
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 80
        visible: gamesPage.viewMode === "list" && gameFilter.filteredCount === 0
            && gameModel.totalCount === 0 && !gamesPage.onlyHiddenEmpty
        Controls.Button {
            text: qsTr("Add Game...")
            onClicked: addGameDialog.open()
        }
        Controls.Button {
            objectName: "emptyImport"
            text: qsTr("Import...")
            onClicked: importDialog.open()
        }
        Controls.Button {
            text: qsTr("Copy Launch Options")
            onClicked: gamesPage.notify(gameModel.copyText("tkarcade %command%"))
        }
    }
    RowLayout {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 80
        visible: gameFilter.filteredCount === 0 && gameModel.totalCount > 0
            && gamesPage.filtersActive()
        Controls.Button {
            objectName: "emptyClearFilters"
            text: qsTr("Clear Filters")
            onClicked: gamesPage.clearFilters()
        }
    }

    // Virtualized grid: only the visible cards exist and decode their
    // art. A Repeater over the whole model decoded every cover and cost
    // hundreds of MB with a large library.
    GridView {
        id: cardGrid
        objectName: "cardLayout"
        anchors.fill: parent
        visible: gamesPage.viewMode === "cards"
        clip: true
        // Keyboard parity with the table: arrows move the shared
        // selection (the grid's own currentIndex stays unused),
        // Enter/Space open the info panel like a name-cell click.
        Keys.onPressed: (event) => {
            var delta = 0
            if (event.key === Qt.Key_Right) {
                delta = 1
            } else if (event.key === Qt.Key_Left) {
                delta = -1
            } else if (event.key === Qt.Key_Down) {
                delta = gamesPage.cardColumns
            } else if (event.key === Qt.Key_Up) {
                delta = -gamesPage.cardColumns
            } else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
                        && gamesPage.primarySelected !== "") {
                event.accepted = true
                if (event.modifiers & Qt.ControlModifier) {
                    gamesPage.openGameSettings(gamesPage.primarySelected)
                } else if (event.modifiers & Qt.ShiftModifier) {
                    gamesPage.openInfoPanel(gamesPage.primarySelected)
                } else {
                    gamesPage.playSelectedConfirmed()
                }
                return
            } else if (event.key === Qt.Key_Space && gamesPage.primarySelected !== "") {
                event.accepted = true
                gamesPage.openInfoPanel(gamesPage.primarySelected)
                return
            }
            if (delta !== 0) {
                event.accepted = true
                gamesPage.moveTableSelection(delta)
            }
        }
        model: gameView
        flow: GridView.LeftToRight
        // We own the arrow keys (Keys.onPressed above); the grid's
        // built-in navigation would fight over the selection.
        keyNavigationEnabled: false
        leftMargin: Kirigami.Units.largeSpacing
        topMargin: Kirigami.Units.largeSpacing
        bottomMargin: Kirigami.Units.largeSpacing
            + (gameView.separateHidden ? gamesPage.hiddenHeaderHeight : 0)
        cellWidth: gamesPage.cardWidth + Kirigami.Units.largeSpacing
        cellHeight: gamesPage.cardHeight + Kirigami.Units.largeSpacing
        Controls.ScrollBar.vertical: Controls.ScrollBar {
            id: cardVBar
            objectName: "cardVScroll"
            policy: Controls.ScrollBar.AsNeeded
        }
        // Keep the cards clear of the floating bar.
        rightMargin: Kirigami.Units.largeSpacing
            + (cardVBar.visible ? cardVBar.width : 0)
        onCountChanged: gamesPage.ensureSelection()
        delegate: GameCard {
            id: cardDelegate
            readonly property int sectionKind: gameSection
            hiddenMuted: sectionKind === 0 && gameHidden && gameView.separateHidden
            opacity: sectionKind === 2 ? 0 : 1
            enabled: sectionKind === 0
            transform: Translate {
                y: cardDelegate.sectionKind === 0 && cardDelegate.gameHidden
                    && gameView.separateHidden ? gamesPage.hiddenHeaderHeight : 0
            }
            width: gamesPage.cardWidth
            height: gamesPage.cardHeight
            cardWidth: gamesPage.cardWidth
            boldText: gamesPage.boldLibraryText
            selected: gamesPage.selectedIds.indexOf(gameId) >= 0
            onPlayRequested: (gid) => gameModel.play(gid)
            onRowTapped: (gid, mods) => {
                gamesPage.tapGame(gid, mods)
                gamesPage.scheduleInfoPanel(gid)
            }
            onMenuRequested: (gid) => gamesPage.openGameMenu(gid)
            onSettingsRequested: (gid) => gamesPage.openGameSettings(gid)
            onTerminateRequested: (gid) => gameModel.terminate(gid)
            onValidateRequested: (gid) => gamesPage.openValidateDialog(gid)
        }
    }
    // Full-width Hidden Games header between the visible and hidden card
    // groups (separate mode). Hidden cards are translated down by its
    // height; the GridView's bottom margin carries the same offset.
    Item {
        id: cardHeaderLayer
        anchors.fill: parent
        clip: true
        visible: cardGrid.visible && gameView.separateHidden
        readonly property real bandX: cardGrid.leftMargin
        readonly property real bandWidth:
            Math.max(0, cardGrid.width - cardGrid.leftMargin - cardGrid.rightMargin)
        readonly property real bandY: cardGrid.topMargin
            + Math.floor(gameView.hiddenStart / Math.max(1, gamesPage.cardColumns))
                * cardGrid.cellHeight
            - cardGrid.contentY
        Rectangle {
            objectName: "hiddenCardsHeaderBand"
            visible: cardGrid.visible && gameView.separateHidden
            x: cardHeaderLayer.bandX
            y: cardHeaderLayer.bandY
            width: cardHeaderLayer.bandWidth
            height: gamesPage.hiddenHeaderHeight
            color: Kirigami.Theme.alternateBackgroundColor
            opacity: 0.55
        }
        Rectangle {
            visible: cardGrid.visible && gameView.separateHidden
            x: cardHeaderLayer.bandX
            y: cardHeaderLayer.bandY
            width: cardHeaderLayer.bandWidth
            height: 1
            color: Kirigami.Theme.textColor
            opacity: 0.18
        }
        Rectangle {
            visible: cardGrid.visible && gameView.separateHidden
            x: cardHeaderLayer.bandX
            y: cardHeaderLayer.bandY + gamesPage.hiddenHeaderHeight - 1
            width: cardHeaderLayer.bandWidth
            height: 1
            color: Kirigami.Theme.textColor
            opacity: 0.18
        }
        Kirigami.Icon {
            objectName: "hiddenCardsHeaderIcon"
            visible: cardGrid.visible && gameView.separateHidden
            x: cardHeaderLayer.bandX + Kirigami.Units.smallSpacing
            y: cardHeaderLayer.bandY
                + (gamesPage.hiddenHeaderHeight - height) / 2
            source: gameModel.iconName(
                ["view-hidden", "hide-symbolic", "password-show-off"])
            color: Kirigami.Theme.textColor
            width: Kirigami.Units.iconSizes.small
            height: width
        }
        Controls.Label {
            objectName: "hiddenCardsHeader"
            visible: cardGrid.visible && gameView.separateHidden
            x: cardHeaderLayer.bandX + Kirigami.Units.smallSpacing * 2
                + Kirigami.Units.iconSizes.small
            y: cardHeaderLayer.bandY
            width: Math.max(0, cardHeaderLayer.bandWidth
                - Kirigami.Units.smallSpacing * 3 - Kirigami.Units.iconSizes.small)
            height: gamesPage.hiddenHeaderHeight
            verticalAlignment: Text.AlignVCenter
            font.bold: true
            elide: Text.ElideRight
            color: Kirigami.Theme.textColor
            text: qsTr("Hidden Games") + " (" + gameView.hiddenCount + ")"
        }
    }
    Kirigami.PlaceholderMessage {
        anchors.centerIn: parent
        objectName: "emptyCardsMessage"
        visible: gamesPage.viewMode === "cards" && gameFilter.filteredCount === 0
        text: gamesPage.onlyHiddenEmpty
            ? qsTr("No Hidden Games")
            : gameModel.totalCount === 0
                ? qsTr("No Games Yet")
                : gamesPage.filtersActive() ? qsTr("No Games Match") : qsTr("No Games Yet")
        explanation: gamesPage.onlyHiddenEmpty
            ? qsTr("Hide a Game from Its Context Menu or Details to Find It Here.")
            : gameModel.totalCount === 0 || !gamesPage.filtersActive()
                ? qsTr("Add a Native Linux Game to Get Started.")
                : qsTr("Clear the Filters to See the Rest of the Library.")
    }

    footer: RowLayout {
        Controls.Label {
            objectName: "statusLabel"
            // Clear the footer separator above and the window edge below;
            // left offset steps off the drawer divider tip.
            leftPadding: Kirigami.Units.smallSpacing
            topPadding: Kirigami.Units.smallSpacing
            bottomPadding: Kirigami.Units.smallSpacing
            text: {
                if (gamesPage.notice !== "") {
                    return gamesPage.notice
                }
                if (gamesPage.statusMessage !== "") {
                    return gamesPage.statusMessage
                }
                var base = qsTr("%1 Configured · %2 Steam Games Detected").arg(
                    gameModel.totalCount).arg(gameModel.steamDetectedCount)
                var filtered = gameFilter.textQuery !== ""
                    || gameFilter.issuesOnly
                    || gameFilter.sourceKey !== "all"
                    || gameFilter.categoryKey !== ""
                    || gameFilter.tagKeys.length > 0
                if (filtered) {
                    return base + qsTr(" · %1 Shown").arg(gameFilter.filteredCount)
                }
                return base
            }
        }
    }

    Loader {
        id: infoSheetLoader
        objectName: "gameInfoSheetLoader"
        // The sheet positions itself against its parent's size, so
        // the loader must span the page even at 0x0 content.
        anchors.fill: parent
        active: false
        asynchronous: false
        sourceComponent: GameInfoSheet {
            page: gamesPage
            showBackground: gamesPage.backgroundPreview
        }
    }

    ColumnsDialog {
        id: columnsDialog
        objectName: "columnsDialog"
        page: gamesPage
    }

    GameSettings {
        id: gameSettings
        onApplyProfileRequested: (appid) => profileApplyDialog.openFor([appid], gameSettings)
        onFinished: (outcome) => Qt.callLater(gamesPage.arrangeSettingsWindows)
    }

    Component {
        id: extraSettingsComponent
        GameSettings {}
    }

    property var extraSettings: []

    SteamBatchDialog {
        id: steamBatchDialog
        page: gamesPage
    }

    PrefixesDialog {
        id: prefixesDialog
    }

    FolderScanDialog {
        id: folderScanDialog
        page: gamesPage
    }

    AddDialog {
        id: addGameDialog
        page: gamesPage
    }

    ImportDialog {
        id: importDialog
        page: gamesPage
        onOpenSettingsRequested: (appid) => openGameSettings(appid)
    }

    ProfileApplyDialog {
        id: profileApplyDialog
        page: gamesPage
        onApplied: (ids) => {
            var wins = settingsWindowList()
            for (var i = 0; i < wins.length; ++i) {
                if (!wins[i].defaultsMode && ids.indexOf(wins[i].editAppid) >= 0) {
                    wins[i].reloadApplied()
                }
            }
        }
    }

    function settingsWindowList() {
        var out = []
        if (gameSettings.visible)
            out.push(gameSettings)
        for (var i = 0; i < extraSettings.length; ++i) {
            if (extraSettings[i] && extraSettings[i].visible)
                out.push(extraSettings[i])
        }
        return out
    }

    function findSettingsWindow(appid, defaults) {
        var wins = settingsWindowList()
        for (var i = 0; i < wins.length; ++i) {
            if (defaults) {
                if (wins[i].defaultsMode)
                    return wins[i]
            } else if (!wins[i].defaultsMode && wins[i].editAppid === appid) {
                return wins[i]
            }
        }
        return null
    }

    function focusSettingsWindow(win) {
        win.requestActivate()
        win.raise()
    }

    function createExtraSettings() {
        var win = extraSettingsComponent.createObject(null)
        win.page = gamesPage
        win.transientParent = Controls.ApplicationWindow.window
        win.applyProfileRequested.connect(function(appid) {
            profileApplyDialog.openFor([appid], win)
        })
        win.finished.connect(function(outcome) {
            removeExtraSettings(win)
        })
        extraSettings = extraSettings.concat([win])
        return win
    }

    function removeExtraSettings(win) {
        var idx = extraSettings.indexOf(win)
        if (idx >= 0) {
            var copy = extraSettings.slice()
            copy.splice(idx, 1)
            extraSettings = copy
        }
        Qt.callLater(function() {
            if (win)
                win.destroy()
            gamesPage.arrangeSettingsWindows()
        })
    }

    function allocateSettingsWindow() {
        if (!gameSettings.visible)
            return gameSettings
        return createExtraSettings()
    }

    function arrangeSettingsWindows() {
        var wins = settingsWindowList()
        for (var i = 0; i < wins.length; ++i) {
            wins[i].slotIndex = i
            wins[i].slotCount = wins.length
            wins[i].fitToScreen()
        }
    }

    Component.onDestruction: {
        for (var i = 0; i < extraSettings.length; ++i) {
            if (extraSettings[i])
                extraSettings[i].destroy()
        }
        extraSettings = []
    }

    function openGameSettings(appid) {
        var existing = findSettingsWindow(appid, false)
        if (existing !== null) {
            focusSettingsWindow(existing)
            return
        }
        var win = allocateSettingsWindow()
        win.page = gamesPage
        win.transientParent = Controls.ApplicationWindow.window
        win.openFor(appid)
        arrangeSettingsWindows()
    }

    function openNewGameSettings(runtimeType, draft) {
        var win = allocateSettingsWindow()
        win.page = gamesPage
        win.transientParent = Controls.ApplicationWindow.window
        win.openNew(runtimeType, draft)
        arrangeSettingsWindows()
    }

    function openItchGameSettings(storeId) {
        var win = allocateSettingsWindow()
        win.page = gamesPage
        win.transientParent = Controls.ApplicationWindow.window
        win.openNew("", gameModel.itchDraft(storeId))
        arrangeSettingsWindows()
    }

    // The Global Defaults editor (same window in defaults mode), reachable
    // from the tray and the header button like the widgets Settings menu.
    function openDefaultsSettings() {
        var existing = findSettingsWindow("", true)
        if (existing !== null) {
            focusSettingsWindow(existing)
            return
        }
        var win = allocateSettingsWindow()
        win.page = gamesPage
        win.transientParent = Controls.ApplicationWindow.window
        win.openDefaults()
        arrangeSettingsWindows()
    }

    function setHiddenGamesMode(mode) {
        gameModel.hiddenGamesMode = mode
        if (infoSheetLoader.item && infoPanelGid !== ""
                && gameFilter.indexOf(infoPanelGid) < 0) {
            infoSheetLoader.item.close()
        }
    }

    function openHistory() {
        historyView.rows = gameModel.historySummary()
        historyView.open()
    }

    function settingsOpen() {
        return settingsWindowList().length > 0
    }

    ConfirmDialog {
        id: playConfirmDialog
        objectName: "playConfirmDialog"
        title: qsTr("Play Game")
        question: qsTr("Play %1 Now?").arg(
            gameModel.gameNames([gamesPage.playConfirmGid])[0] ?? gamesPage.playConfirmGid)
        acceptText: qsTr("Play")
        onAccepted: {
            playConfirmDialog.close()
            gameModel.play(gamesPage.playConfirmGid)
        }
    }

    ConfirmDialog {
        id: removeDialog
        objectName: "removeDialog"
        title: qsTr("Remove Games")
        question: gamesPage.selectedIds.length === 1
            ? qsTr("Remove the Configuration for %1?").arg(
                gameModel.gameNames(gamesPage.selectedIds)[0])
            : qsTr("Remove the Configurations for %1 Games?").arg(
                gamesPage.selectedIds.length)
        acceptText: qsTr("Remove")
        onAccepted: {
            removeDialog.close()
            gamesPage.removeTargets(gamesPage.selectedIds)
        }
    }

    ConfirmDialog {
        id: removeMissingDialog
        objectName: "removeMissingDialog"
        title: qsTr("Remove Uninstalled Games")
        property var targets: []
        question: targets.length === 1
            ? qsTr("Remove the Configuration for %1?").arg(
                gameModel.gameNames(targets)[0])
            : qsTr("Remove the Configurations for %1 Uninstalled Games?").arg(
                targets.length)
        detail: targets.length > 1 ? gameModel.gameNames(targets).join("\n") : ""
        acceptText: qsTr("Remove")
        onAccepted: {
            removeMissingDialog.close()
            gamesPage.removeTargets(targets)
        }
    }

    AgeRatingPicker {
        id: bulkAgePicker
        objectName: "bulkAgePicker"
        onPicked: function(ratings) {
            bulkEditDialog.ageRatings = ratings
        }
    }

    DialogWindow {
        id: bulkEditDialog
        objectName: "bulkEditDialog"
        title: qsTr("Bulk Edit")
        width: Kirigami.Units.gridUnit * 34
        acceptText: qsTr("Apply")
        property var ids: []
        property var ageRatings: []

        function openFor(appids) {
            ids = (appids || []).slice()
            statusCheck.checked = false
            regionCheck.checked = false
            ageCheck.checked = false
            devCheck.checked = false
            pubCheck.checked = false
            statusBox.currentIndex = 0
            regionBox.currentIndex = 0
            devField.text = ""
            pubField.text = ""
            ageRatings = []
            open(Controls.ApplicationWindow.window)
        }

        onAccepted: {
            var map = {}
            if (statusCheck.checked) {
                map["status"] = String(statusBox.currentValue || "")
            }
            if (regionCheck.checked) {
                map["region"] = String(regionBox.currentValue || "")
            }
            if (ageCheck.checked) {
                map["age_ratings"] = bulkEditDialog.ageRatings.slice()
            }
            if (devCheck.checked) {
                map["developer"] = devField.text
            }
            if (pubCheck.checked) {
                map["publisher"] = pubField.text
            }
            gamesPage.notify(gameModel.bulkEdit(bulkEditDialog.ids, map))
            bulkEditDialog.close()
        }

        Controls.Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: qsTr("Check Only the Fields to Change on %1 Game(s). Checked Empty Fields Clear the Value.").arg(
                bulkEditDialog.ids.length)
        }
        Controls.CheckBox {
            id: statusCheck
            objectName: "bulkEditStatusCheck"
            text: qsTr("Status")
        }
        AppComboBox {
            id: statusBox
            objectName: "bulkEditStatus"
            Layout.fillWidth: true
            enabled: statusCheck.checked
            textRole: "text"
            valueRole: "data"
            model: [
                {"text": qsTr("Not Set"), "data": ""},
                {"text": qsTr("Abandoned"), "data": "abandoned"},
                {"text": qsTr("Beaten"), "data": "beaten"},
                {"text": qsTr("Completed"), "data": "completed"},
                {"text": qsTr("Not Played"), "data": "not_played"},
                {"text": qsTr("On Hold"), "data": "on_hold"},
                {"text": qsTr("Plan to Play"), "data": "plan_to_play"},
                {"text": qsTr("Played"), "data": "played"},
                {"text": qsTr("Playing"), "data": "playing"}
            ]
        }
        Controls.CheckBox {
            id: regionCheck
            objectName: "bulkEditRegionCheck"
            text: qsTr("Region")
        }
        AppComboBox {
            id: regionBox
            objectName: "bulkEditRegion"
            Layout.fillWidth: true
            enabled: regionCheck.checked
            textRole: "text"
            valueRole: "data"
            model: [
                {"text": qsTr("Not Set"), "data": ""},
                {"text": qsTr("Europe"), "data": "eu"},
                {"text": qsTr("Japan"), "data": "jp"},
                {"text": qsTr("USA"), "data": "us"},
                {"text": qsTr("World"), "data": "world"}
            ]
        }
        Controls.CheckBox {
            id: ageCheck
            objectName: "bulkEditAgeCheck"
            text: qsTr("Age Ratings")
        }
        RowLayout {
            Layout.fillWidth: true
            Controls.Button {
                objectName: "bulkEditAgeButton"
                Layout.fillWidth: true
                enabled: ageCheck.checked
                text: bulkEditDialog.ageRatings.length > 0
                    ? bulkEditDialog.ageRatings.join(", ") : qsTr("Not Set")
                onClicked: {
                    bulkAgePicker.groups = gameModel.ageRatingGroups()
                    bulkAgePicker.selected = bulkEditDialog.ageRatings.slice()
                    bulkAgePicker.showOthers = false
                    bulkAgePicker.open(bulkEditDialog)
                }
            }
        }
        Controls.CheckBox {
            id: devCheck
            objectName: "bulkEditDevCheck"
            text: qsTr("Developer")
        }
        Controls.TextField {
            id: devField
            objectName: "bulkEditDeveloper"
            Layout.fillWidth: true
            enabled: devCheck.checked
            placeholderText: qsTr("Empty Clears the Value")
        }
        Controls.CheckBox {
            id: pubCheck
            objectName: "bulkEditPubCheck"
            text: qsTr("Publisher")
        }
        Controls.TextField {
            id: pubField
            objectName: "bulkEditPublisher"
            Layout.fillWidth: true
            enabled: pubCheck.checked
            placeholderText: qsTr("Empty Clears the Value")
        }
    }

    DialogWindow {
        id: commandPalette
        objectName: "commandPalette"
        title: qsTr("Command Palette")
        width: Kirigami.Units.gridUnit * 38
        height: Kirigami.Units.gridUnit * 30
        acceptVisible: false
        rejectText: qsTr("Close")
        bodyFillHeight: true
        property var results: []
        property int currentIndex: -1

        function collectionLabel(id) {
            var key = id.slice(11)
            var rows = gameModel.importedCollections()
            for (var i = 0; i < rows.length; i++) {
                if (String(rows[i].key) === key) {
                    return qsTr("Collection: %1").arg(rows[i].name)
                }
            }
            return qsTr("Collection: %1").arg(key)
        }

        function actionLabel(id) {
            if (id.indexOf("view:") === 0) {
                return qsTr("View: %1").arg(id.slice(5))
            }
            if (id.indexOf("collection:") === 0) {
                return collectionLabel(id)
            }
            switch (id) {
            case "preferences": return qsTr("Preferences")
            case "add": return qsTr("Add Game")
            case "import": return qsTr("Import…")
            case "validateAll": return qsTr("Validate All Games")
            case "reload": return qsTr("Reload Library")
            case "viewList": return qsTr("List View")
            case "viewCards": return qsTr("Cards View")
            case "infoPanel": return qsTr("Toggle Info Panel")
            case "copyLaunch": return qsTr("Copy Launch Options")
            case "copyDiagnostics": return qsTr("Copy Diagnostics")
            case "openLogs": return qsTr("Open Logs Folder")
            case "advancedFilters": return qsTr("Advanced Filters…")
            case "saveFilter": return qsTr("Save Current Filter…")
            case "manageViews": return qsTr("Manage Views…")
            case "importCollections": return qsTr("Import Collections…")
            }
            return ""
        }

        function reload() {
            var raw = gameModel.paletteSearch(paletteSearch.text)
            var q = paletteSearch.text.trim().toLowerCase()
            var out = []
            for (var i = 0; i < raw.length; i++) {
                var row = raw[i]
                if (row.kind === "action") {
                    var label = actionLabel(row.id)
                    if (q === "" || label.toLowerCase().indexOf(q) >= 0) {
                        out.push({"kind": "action", "id": row.id, "label": label, "detail": ""})
                    }
                } else {
                    out.push(row)
                }
            }
            results = out
            currentIndex = out.length > 0 ? 0 : -1
        }

        function move(delta) {
            if (results.length === 0) {
                return
            }
            currentIndex = Math.max(0, Math.min(results.length - 1, currentIndex + delta))
        }

        function activateCurrent() {
            activate(false)
        }

        function activateCurrentEdit() {
            activate(true)
        }

        function activate(edit) {
            if (currentIndex < 0 || currentIndex >= results.length) {
                return
            }
            var row = results[currentIndex]
            commandPalette.close()
            if (row.kind === "game") {
                if (edit) {
                    gamesPage.openGameSettings(row.id)
                } else {
                    gameModel.play(row.id)
                }
                return
            }
            runAction(row.id)
        }

        function runAction(id) {
            if (id.indexOf("view:") === 0) {
                gamesPage.applySavedView(id.slice(5))
                return
            }
            if (id.indexOf("collection:") === 0) {
                gamesPage.applyCollection(id.slice(11))
                return
            }
            switch (id) {
            case "preferences":
                prefsDialog.load()
                prefsDialog.open()
                break
            case "add":
                addGameDialog.open()
                break
            case "import":
                importDialog.open()
                break
            case "validateAll":
                gamesPage.openValidateAllDialog()
                break
            case "reload":
                gameModel.reload()
                gamesPage.ensureSelection()
                break
            case "viewList":
                gamesPage.viewMode = "list"
                break
            case "viewCards":
                gamesPage.viewMode = "cards"
                break
            case "infoPanel":
                gamesPage.infoPanel = !gamesPage.infoPanel
                gameModel.savePrefs({infoPanel: gamesPage.infoPanel})
                break
            case "copyLaunch":
                if (gamesPage.primarySelected !== "") {
                    gamesPage.notify(gameModel.copyText("tkarcade %command%"))
                }
                break
            case "copyDiagnostics":
                gamesPage.notify(
                    gameModel.copyText(gameModel.diagnosticsText(gamesPage.primarySelected)))
                break
            case "openLogs":
                if (!gameModel.openPath(gameModel.logsDir())) {
                    gamesPage.notify(qsTr("Could Not Open the Logs Folder."))
                }
                break
            case "advancedFilters":
                gamesPage.openAdvancedFilters()
                break
            case "saveFilter":
                gamesPage.openSaveViewDialog()
                break
            case "manageViews":
                viewsManager.reload()
                viewsManager.open(Controls.ApplicationWindow.window)
                break
            case "importCollections":
                gamesPage.openCollectionsDialog()
                break
            }
        }

        function openPalette() {
            paletteSearch.text = ""
            reload()
            open(Controls.ApplicationWindow.window)
            paletteSearch.forceActiveFocus()
        }

        onVisibleChanged: if (visible) paletteSearch.forceActiveFocus()

        Controls.TextField {
            id: paletteSearch
            objectName: "paletteSearch"
            Layout.fillWidth: true
            placeholderText: qsTr("Search Games and Actions…")
            onTextChanged: commandPalette.reload()
            Keys.onEscapePressed: (event) => {
                commandPalette.close()
                event.accepted = true
            }
            Keys.onReturnPressed: (event) => {
                commandPalette.activate((event.modifiers & Qt.ControlModifier) !== 0)
                event.accepted = true
            }
            Keys.onDownPressed: (event) => {
                commandPalette.move(1)
                event.accepted = true
            }
            Keys.onUpPressed: (event) => {
                commandPalette.move(-1)
                event.accepted = true
            }
        }
        Controls.Label {
            objectName: "paletteEmpty"
            Layout.fillWidth: true
            visible: commandPalette.results.length === 0
            text: qsTr("No Matches")
        }
        ListView {
            objectName: "paletteList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            clip: true
            model: commandPalette.results
            currentIndex: commandPalette.currentIndex
            onCurrentIndexChanged: if (currentIndex >= 0 && count > 0) positionViewAtIndex(currentIndex, ListView.Contain)
            delegate: Rectangle {
                required property var modelData
                required property int index
                width: ListView.view ? ListView.view.width : 0
                height: Kirigami.Units.gridUnit * 1.8
                color: index === commandPalette.currentIndex
                    ? Kirigami.Theme.highlightColor : "transparent"
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Kirigami.Units.smallSpacing
                    anchors.rightMargin: Kirigami.Units.smallSpacing
                    Controls.Label {
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        text: modelData.label
                        color: index === commandPalette.currentIndex
                            ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
                    }
                    Controls.Label {
                        visible: (modelData.detail ?? "") !== ""
                        opacity: 0.65
                        elide: Text.ElideRight
                        text: modelData.detail ?? ""
                        color: index === commandPalette.currentIndex
                            ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    onClicked: {
                        commandPalette.currentIndex = index
                        commandPalette.activate(false)
                    }
                }
            }
        }
    }

    DialogWindow {
        id: runtimeBulkDialog
        objectName: "runtimeBulkDialog"
        title: qsTr("Set Runtime")
        width: Kirigami.Units.gridUnit * 34
        acceptText: qsTr("Apply")
        property var ids: []
        property string kind: "local"
        readonly property bool steamKind: kind === "steam"
        readonly property string runtimeValue: bulkRuntimeBox.currentValue
            || (steamKind ? "proton" : "native")

        function openFor(appids) {
            ids = (appids || []).slice()
            kind = gameModel.runtimeBulkKind(ids)
            bulkRuntimeBox.currentIndex = 0
            bulkSteamRuntimeBox.currentIndex = 0
            bulkToolField.text = ""
            open(Controls.ApplicationWindow.window)
        }

        onAccepted: {
            var msg = gameModel.applyRuntimeToGames(
                runtimeBulkDialog.ids,
                runtimeBulkDialog.runtimeValue,
                bulkToolField.text,
                bulkSteamRuntimeBox.currentValue || "")
            gamesPage.notify(msg)
            runtimeBulkDialog.close()
        }

        Controls.Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: runtimeBulkDialog.steamKind
                ? qsTr("Applies to %1 Steam Game(s); the Compat Tool Stays in Steam's Manager.").arg(
                    runtimeBulkDialog.ids.length)
                : qsTr("Applies to %1 Local Game(s); Prefix, Graphics and Audio Stay per Game.").arg(
                    runtimeBulkDialog.ids.length)
        }
        WidgetsFormLayout {
            Layout.fillWidth: true
            AppComboBox {
                id: bulkRuntimeBox
                objectName: "bulkRuntimeType"
                Layout.fillWidth: true
                textRole: "text"
                valueRole: "data"
                model: runtimeBulkDialog.steamKind
                    ? [{"text": qsTr("Proton"), "data": "proton"},
                       {"text": qsTr("Native (Steam Runtime)"), "data": "native"}]
                    : [{"text": qsTr("Native"), "data": "native"},
                       {"text": qsTr("UMU"), "data": "umu"},
                       {"text": qsTr("Wine"), "data": "wine"}]
                KL.FormData.label: qsTr("Runtime:")
            }
            AppComboBox {
                id: bulkSteamRuntimeBox
                objectName: "bulkSteamRuntime"
                Layout.fillWidth: true
                visible: runtimeBulkDialog.steamKind
                    && runtimeBulkDialog.runtimeValue === "native"
                textRole: "text"
                valueRole: "data"
                model: [
                    {"text": qsTr("Not Set"), "data": ""},
                    {"text": qsTr("Steam Linux Runtime 1.0 (scout)"), "data": "scout"},
                    {"text": qsTr("Steam Linux Runtime 2.0 (soldier)"), "data": "soldier"},
                    {"text": qsTr("Steam Linux Runtime 3.0 (sniper)"), "data": "sniper"},
                    {"text": qsTr("Steam Linux Runtime 4.0"), "data": "steamrt4"}
                ]
                KL.FormData.label: qsTr("Steam Runtime:")
            }
            Controls.TextField {
                id: bulkToolField
                objectName: "bulkRuntimeTool"
                Layout.fillWidth: true
                visible: !runtimeBulkDialog.steamKind
                    && (runtimeBulkDialog.runtimeValue === "wine"
                        || runtimeBulkDialog.runtimeValue === "umu")
                placeholderText: qsTr("Wine Build or Proton Name (Empty = Default)")
                KL.FormData.label: qsTr("Tool:")
            }
        }
    }

    ConfigHistoryDialog {
        id: configHistoryDialog
    }

    DialogWindow {
        id: launchPreviewDialog
        objectName: "launchPreviewDialog"
        title: qsTr("Launch Preview")
        width: Kirigami.Units.gridUnit * 42
        height: Kirigami.Units.gridUnit * 26
        acceptVisible: false
        rejectText: qsTr("Close")
        bodyFillHeight: true
        property string previewText: ""

        function openFor(appid) {
            var p = gameModel.launchPreview(appid)
            var lines = []
            var label = p.appid ?? appid
            if ((p.name ?? "") !== "") {
                label += " (" + p.name + ")"
            }
            lines.push("Game ID: " + label)
            if ((p.code ?? 0) !== 0) {
                lines.push("Unavailable (exit code " + p.code + "); Validate Game shows the reason.")
            }
            lines.push("Final: " + ((p.final ?? "") !== "" ? p.final : "(empty)"))
            var env = p.env ?? ({})
            var keys = Object.keys(env)
            for (var i = 0; i < keys.length; i++) {
                lines.push("Env: " + keys[i] + "=" + env[keys[i]])
            }
            var warns = p.warnings ?? []
            for (var w = 0; w < warns.length; w++) {
                lines.push("warn: " + warns[w])
            }
            previewText = lines.join("\n")
            open(Controls.ApplicationWindow.window)
        }

        RowLayout {
            Layout.fillWidth: true
            Controls.Button {
                objectName: "launchPreviewCopy"
                text: qsTr("Copy")
                onClicked: gamesPage.notify(
                    gameModel.copyText(launchPreviewDialog.previewText))
            }
            Item {
                Layout.fillWidth: true
            }
        }
        Controls.ScrollView {
            objectName: "launchPreviewScroll"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            clip: true
            Controls.TextArea {
                objectName: "launchPreviewText"
                readOnly: true
                selectByMouse: true
                wrapMode: Text.WordWrap
                text: launchPreviewDialog.previewText
            }
        }
    }

    DialogWindow {
        id: trashDialog
        objectName: "trashDialog"
        title: qsTr("Removed Games")
        width: Kirigami.Units.gridUnit * 38
        acceptVisible: false
        rejectText: qsTr("Close")
        property var rows: []

        function reload() {
            // JSON round-trip: a raw result list is a QVariantList, which
            // the Repeater does not expose as a JS array (QML-NOTES).
            rows = gamesPage.freshRows(gameModel.trashedGames())
        }

        function summary(row) {
            return qsTr("Removed %1 · %2 Day(s) Left").arg(row.removed).arg(row.days_left)
        }

        ColumnLayout {
            objectName: "trashList"
            Layout.fillWidth: true
            Controls.Label {
                objectName: "trashEmpty"
                Layout.fillWidth: true
                visible: trashDialog.rows.length === 0
                wrapMode: Text.WordWrap
                text: qsTr("No Removed Games in the Trash.")
            }
            Repeater {
                objectName: "trashRepeater"
                model: trashDialog.rows
                delegate: RowLayout {
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        Controls.Label {
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                            font.bold: true
                            text: modelData.name + " (" + modelData.appid + ")"
                        }
                        Controls.Label {
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                            font: Kirigami.Theme.smallFont
                            opacity: 0.7
                            text: trashDialog.summary(modelData)
                        }
                    }
                    Controls.Button {
                        objectName: "trashRestore" + index
                        text: qsTr("Restore")
                        onClicked: {
                            var msg = gameModel.restoreTrashedGame(modelData.file)
                            if (msg !== "") {
                                gamesPage.notify(msg)
                            }
                            gamesPage.refreshTrashDialog()
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Controls.Button {
                    objectName: "trashEmptyButton"
                    text: qsTr("Empty Trash")
                    enabled: trashDialog.rows.length > 0
                    onClicked: emptyTrashConfirm.open(trashDialog)
                }
                Item {
                    Layout.fillWidth: true
                }
            }
        }
    }

    ConfirmDialog {
        id: emptyTrashConfirm
        objectName: "emptyTrashConfirm"
        title: qsTr("Empty Trash")
        question: qsTr("Delete Every Removed Game Config? This Cannot Be Undone.")
        acceptText: qsTr("Delete")
        onAccepted: {
            var n = gameModel.emptyTrash()
            gamesPage.notify(qsTr("Deleted %1 Removed Game(s).").arg(n))
            trashDialog.reload()
            emptyTrashConfirm.close()
        }
    }

    ConfirmDialog {
        id: cleanupDialog
        objectName: "cleanupDialog"
        title: qsTr("Clean Up Leftovers")
        question: qsTr("These Games Were Removed but Still Have Profiles, Logs or Artwork:")
        acceptText: qsTr("Clean Selected")
        rejectText: qsTr("Keep All")
        property var rows: []
        property var picked: []
        property bool deletePrefixes: false

        function label(row) {
            return row.name + " (" + row.appid + ")"
        }

        function summary(row) {
            var parts = []
            if (row.profiles > 0) {
                parts.push(qsTr("%1 Profile(s)").arg(row.profiles))
            }
            if (row.session_log) {
                parts.push(qsTr("Session Log"))
            }
            if (row.proton_log) {
                parts.push(qsTr("Proton Log"))
            }
            if (row.history > 0) {
                parts.push(qsTr("%1 Session(s)").arg(row.history))
            }
            if ((row.artwork ?? 0) > 0) {
                var art = qsTr("%1 Artwork File(s) · %2 MB").arg(row.artwork).arg(
                    ((row.artwork_bytes ?? 0) / 1048576).toFixed(1))
                if ((row.artwork_latest ?? 0) > 0) {
                    art += qsTr(" · Newest %1").arg(
                        new Date(row.artwork_latest * 1000).toLocaleDateString())
                }
                parts.push(art)
            }
            if (row.prefix !== "") {
                parts.push(qsTr("Prefix"))
            }
            return parts.join(" · ")
        }

        function hasPrefix() {
            for (var i = 0; i < rows.length; i++) {
                if ((rows[i].prefix ?? "") !== "") {
                    return true
                }
            }
            return false
        }

        onRowsChanged: {
            var ids = []
            for (var i = 0; i < rows.length; i++) {
                ids.push(rows[i].appid)
            }
            picked = ids
            deletePrefixes = false
        }
        ColumnLayout {
            objectName: "cleanupList"
            Layout.fillWidth: true
            Repeater {
                model: cleanupDialog.rows
                delegate: ColumnLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    Controls.CheckBox {
                        objectName: "cleanupItem" + modelData.appid
                        Layout.fillWidth: true
                        text: cleanupDialog.label(modelData)
                        checked: cleanupDialog.picked.indexOf(modelData.appid) >= 0
                        onToggled: {
                            var kept = []
                            for (var i = 0; i < cleanupDialog.picked.length; i++) {
                                if (cleanupDialog.picked[i] !== modelData.appid) {
                                    kept.push(cleanupDialog.picked[i])
                                }
                            }
                            if (checked) {
                                kept.push(modelData.appid)
                            }
                            cleanupDialog.picked = kept
                        }
                    }
                    Controls.Label {
                        Layout.fillWidth: true
                        Layout.leftMargin: Kirigami.Units.gridUnit * 1.5
                        visible: text !== ""
                        text: cleanupDialog.summary(modelData)
                        font: Kirigami.Theme.smallFont
                        opacity: 0.7
                        wrapMode: Text.WordWrap
                    }
                }
            }
            Controls.CheckBox {
                objectName: "cleanupPrefixes"
                Layout.fillWidth: true
                visible: cleanupDialog.hasPrefix()
                text: qsTr("Also Delete the Proton/Wine Prefix (Large and Cannot Be Undone)")
                checked: cleanupDialog.deletePrefixes
                onToggled: cleanupDialog.deletePrefixes = checked
            }
        }
        onAccepted: {
            var n = gameModel.cleanLeftovers(
                cleanupDialog.picked, cleanupDialog.deletePrefixes)
            if (n >= 0) {
                gamesPage.notify(
                    qsTr("Cleaned Leftovers for %1 Game(s).").arg(n))
            } else {
                gamesPage.notify(qsTr("Cleaning Up the Prefixes…"))
            }
            cleanupDialog.close()
        }
    }

    ConfirmDialog {
        id: shaderDialog
        objectName: "shaderDialog"
        title: qsTr("Clear Shader Cache")
        question: qsTr("Delete %1 of Shader Cache for %2? Steam Rebuilds It on Demand.").arg(
            gamesPage.menuShaderSize).arg(gamesPage.menuGid)
        acceptText: qsTr("Delete")
        onAccepted: {
            var msg = gameModel.clearShaderCache(gamesPage.menuGid)
            if (msg !== "") {
                gamesPage.notify(msg)
            }
            shaderDialog.close()
        }
    }

    ConfirmDialog {
        id: historyDialog
        objectName: "historyDialog"
        title: qsTr("Clear History")
        question: qsTr("Clear Session History for %1? This Cannot Be Undone.").arg(
            gamesPage.menuGid)
        acceptText: qsTr("Clear")
        onAccepted: {
            var n = gameModel.clearHistory(gamesPage.menuGid)
            gamesPage.notify(qsTr("Cleared %1 Session(s).").arg(n))
            historyDialog.close()
        }
    }

    DialogWindow {
        id: idRenameDialog
        objectName: "gameIdRenameDialog"
        title: qsTr("Change Game ID")
        width: Kirigami.Units.gridUnit * 28
        Controls.Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: qsTr("Local Games Only. The Config, Profiles, Artwork, Logs and History Move to the New ID; Steam Shortcuts Keep Working.")
        }
        Controls.TextField {
            id: idRenameField
            objectName: "gameIdRenameField"
            Layout.fillWidth: true
            onAccepted: idRenameDialog.accepted()
        }
        Controls.Label {
            id: idRenameError
            objectName: "gameIdRenameError"
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: text !== ""
            color: Kirigami.Theme.negativeTextColor
        }
        onAccepted: {
            var result = gameModel.renameGameId(gamesPage.idRenameTarget, idRenameField.text)
            if (String(result.error || "") !== "") {
                idRenameError.text = result.error
                return
            }
            var newId = String(result.id || "")
            idRenameError.text = ""
            gamesPage.notify(qsTr("Game ID Changed to %1.").arg(newId))
            gamesPage.select(newId)
            idRenameDialog.close()
        }
    }

    ConfirmDialog {
        id: restartDialog
        objectName: "languageRestartDialog"
        title: qsTr("Restart TKArcade")
        question: qsTr("Restart TKArcade to Apply the New Language?")
        detail: qsTr("The Interface Language Changes Only on the Next Start.")
        acceptText: qsTr("Restart Now")
        rejectText: qsTr("Later")
        onAccepted: {
            close()
            gameModel.restartApp()
        }
    }

    DialogWindow {
        id: exportDialog
        objectName: "exportDialog"
        title: gamesPage.exportAppids.length > 0
            ? qsTr("Export %1 Game(s)").arg(gamesPage.exportAppids.length)
            : qsTr("Export Configurations")
        acceptText: qsTr("Export")
        Controls.Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: gamesPage.exportAppids.length > 0
            text: qsTr("Only the Selected Games, Their Profiles and Artwork Are Included; the Global Stores Travel Too.")
        }
        Controls.CheckBox {
            id: exportArtworkCheck
            objectName: "exportArtwork"
            Layout.fillWidth: true
            text: qsTr("Include Artwork")
            Controls.ToolTip.text: qsTr("Adds Every Stored Image and Its Provider Data. The Archive Gets Much Larger.")
            Controls.ToolTip.visible: hovered
        }
        Controls.Label {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            wrapMode: Text.WordWrap
            opacity: 0.75
            text: qsTr("Without Artwork the Archive Holds Only the Configs, Preferences, Profiles, Categories and Tags.")
        }
        Controls.Label {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            wrapMode: Text.WordWrap
            color: Kirigami.Theme.neutralTextColor
            text: qsTr("Preferences Travel With Any Saved API Keys. The Archive Is Saved With Owner-Only Permissions (0600); Do Not Share It.")
        }
        onAccepted: {
            gamesPage.exportIncludeArtwork = exportArtworkCheck.checked
            gamesPage.browsePurpose = "exportSave"
            gameModel.pickSavePath(
                gamesPage.exportAppids.length > 0
                    ? qsTr("Export Selected Games") : qsTr("Export Configurations"),
                qsTr("Save"),
                gamesPage.exportAppids.length > 0
                    ? "tkarcade-selected.tar.gz" : "tkarcade-configs.tar.gz")
        }
    }

    DialogWindow {
        id: validateDialog
        objectName: "validateDialog"
        title: qsTr("Validate Game: %1").arg(gamesPage.validateName)
        acceptVisible: false
        rejectText: qsTr("Close")
        leadingActions: Controls.Button {
            objectName: "validateCopy"
            text: qsTr("Copy Report")
            onClicked: gamesPage.notify(gameModel.copyText(gamesPage.validateReportText))
        }
        Controls.Label {
            objectName: "validateIssues"
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: gamesPage.validateIssues.map(function(issue) {
                return "• " + issue
            }).join("\n")
        }
    }

    DialogWindow {
        id: validateAllDialog
        objectName: "validateAllDialog"
        title: qsTr("Validation Report")
        width: Kirigami.Units.gridUnit * 36
        minimumHeight: Kirigami.Units.gridUnit * 24
        acceptVisible: false
        rejectText: qsTr("Close")
        leadingActions: Controls.Button {
            objectName: "validateAllCopy"
            text: qsTr("Copy Report")
            onClicked: gamesPage.notify(gameModel.copyText(gamesPage.validateAllText))
        }
        Controls.TextArea {
            objectName: "validateAllIssues"
            Layout.fillWidth: true
            Layout.preferredHeight: Kirigami.Units.gridUnit * 22
            readOnly: true
            wrapMode: Controls.TextArea.Wrap
            text: gamesPage.validateAllText
        }
    }

    // An overlay in the page, not a two-line window: the combo popup is
    // clamped to its parent window, so the page gives the game list room.
    Controls.Popup {
        id: cloneDialog
        objectName: "cloneDialog"
        parent: gamesPage
        modal: true
        dim: true
        focus: true
        padding: Kirigami.Units.gridUnit
        closePolicy: Controls.Popup.CloseOnEscape
        x: parent ? Math.max(0, (parent.width - width) / 2) : 0
        y: parent ? Math.max(0, (parent.height - height) / 2) : 0

        ColumnLayout {
            spacing: Kirigami.Units.smallSpacing
            Controls.Label {
                font.bold: true
                text: qsTr("Clone Settings")
            }
            Controls.Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("Clone into Game:")
            }
            AppComboBox {
                id: cloneBox
                objectName: "cloneBox"
                editable: true
                Layout.fillWidth: true
                Layout.preferredWidth: Kirigami.Units.gridUnit * 22
                model: gamesPage.cloneRows
            }
            RowLayout {
                Layout.fillWidth: true
                Item {
                    Layout.fillWidth: true
                }
                Controls.Button {
                    objectName: "cloneOk"
                    text: qsTr("Clone")
                    highlighted: true
                    onClicked: gamesPage.acceptClone()
                }
                Controls.Button {
                    text: qsTr("Cancel")
                    onClicked: cloneDialog.close()
                }
            }
        }
    }

    ConfirmDialog {
        id: overwriteDialog
        objectName: "overwriteDialog"
        title: qsTr("Clone Settings")
        question: qsTr("Overwrite the Saved Settings for %1?").arg(gamesPage.cloneDest)
        acceptText: qsTr("Overwrite")
        onAccepted: {
            var msg = gameModel.cloneGameTo(gamesPage.cloneSrc, gamesPage.cloneDest, true)
            if (msg !== "") {
                gamesPage.notify(msg)
            }
            overwriteDialog.close()
            cloneDialog.close()
        }
    }

    // Single-game counterparts of the bulk pickers, opened from
    // the info panel's Tags/Categories rows.
    CategoryPicker {
        id: panelCatsDialog
        objectName: "panelCatsDialog"
        title: qsTr("Categories")
        onPicked: function(rows) {
            gamesPage.notify(gameModel.applyCategories([gamesPage.infoPanelGid], rows))
            gamesPage.refreshInfoPanel()
        }
    }

    CategoryPicker {
        id: panelTagsDialog
        objectName: "panelTagsDialog"
        title: qsTr("Tags")
        searchable: true
        showColors: true
        filterPlaceholder: qsTr("Filter Tags")
        filterObjectName: "panelTagFilter"
        rowPrefix: "panelTagPick_"
        addObjectName: "panelTagAdd"
        onPicked: function(rows) {
            gamesPage.notify(gameModel.applyTags([gamesPage.infoPanelGid], rows))
            gamesPage.refreshInfoPanel()
        }
    }

    CategoryPicker {
        id: bulkCatsDialog
        objectName: "bulkCatsDialog"
        title: qsTr("Set Categories")
        onPicked: function(rows) {
            gamesPage.notify(gameModel.applyCategories(gamesPage.selectedIds, rows))
        }
    }

    CategoryPicker {
        id: bulkTagsDialog
        objectName: "bulkTagsDialog"
        title: qsTr("Set Tags")
        searchable: true
        showColors: true
        filterPlaceholder: qsTr("Filter Tags")
        filterObjectName: "bulkTagFilter"
        rowPrefix: "bulkTagPick_"
        addObjectName: "bulkTagAdd"
        onPicked: function(rows) {
            gamesPage.notify(gameModel.applyTags(gamesPage.selectedIds, rows))
        }
    }

    BulkMetadataDialog {
        id: bulkMetadataDialog
        onApplied: function(message) {
            gamesPage.notify(message)
        }
    }

    TagManagerDialog {
        id: tagsManager
    }

    FilterDialog {
        id: filterDialog
        onApplied: (criteria) => gamesPage.applyCustomCriteria(criteria)
    }

    ViewsDialog {
        id: viewsManager
        onApplyRequested: (name) => gamesPage.applySavedView(name)
    }

    CollectionsDialog {
        id: collectionsDialog
        onImportFinished: (message) => gamesPage.notify(message)
    }

    DialogWindow {
        id: saveViewDialog
        objectName: "saveViewDialog"
        title: qsTr("Save View")
        width: Kirigami.Units.gridUnit * 30
        acceptText: qsTr("Save")
        property string errorText: ""

        function openSave() {
            saveViewName.text = ""
            errorText = ""
            open(Controls.ApplicationWindow.window)
        }

        onAccepted: {
            var viewName = saveViewName.text.trim()
            if (viewName === "") {
                errorText = qsTr("Enter a View Name.")
                return
            }
            if (!gameModel.saveView(viewName, gamesPage.viewCriteria())) {
                errorText = qsTr("Could Not Save the View.")
                return
            }
            gameFilter.activeView = viewName
            gamesPage.notify(qsTr("Saved View '%1'.").arg(viewName))
            close()
        }

        Controls.Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: qsTr("Save the Current Filter Combination as a Named View.")
        }
        Controls.TextField {
            id: saveViewName
            objectName: "saveViewName"
            Layout.fillWidth: true
            placeholderText: qsTr("View Name")
        }
        Controls.Label {
            Layout.fillWidth: true
            visible: saveViewDialog.errorText !== ""
            wrapMode: Text.WordWrap
            color: Kirigami.Theme.negativeTextColor
            text: saveViewDialog.errorText
        }
    }

    ConfirmDialog {
        id: resetDialog
        objectName: "resetDialog"
        title: qsTr("Reset to Global Defaults")
        question: qsTr("Reset %1 Game(s) to the Global Defaults Template Now?").arg(
            gamesPage.resetRows.length)
        detail: qsTr("This Overwrites Their Saved Configs (Profiles Are Kept).")
        acceptText: qsTr("Reset")
        onAccepted: {
            gamesPage.notify(gameModel.resetGames(gamesPage.resetRows))
            resetDialog.close()
        }
    }

    HistoryView {
        id: historyView
    }

    PrefsDialog {
        id: prefsDialog
        page: gamesPage
    }

    LogViewerDialog {
        id: logViewer
    }

    ShortcutDialog {
        id: shortcutDialog
    }

    HelpDialog {
        id: helpDialog
    }

    AboutDialog {
        id: aboutDialog
    }
}
