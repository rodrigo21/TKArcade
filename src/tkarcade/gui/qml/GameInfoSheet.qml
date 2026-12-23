// Game info panel as a right-docked Kirigami.OverlaySheet.
//
// Opened by clicking the Game column (list) or the card (cards)
// while the info-panel preference is on. The header names the game;
// the body shows the banner/cover/background art (each thumb opens
// a centered viewer), the Details-tab metadata, play statistics,
// key paths, artwork status and the game's links, all read at open
// time from the model slots the menus and dialog already use. The
// footer plays (or stops) the game and opens its settings.
import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.OverlaySheet {
    id: sheet
    objectName: "gameInfoSheet"

    property string gameId: ""
    // Owning page, bound by the Loader in MainPage (ids are
    // file-scoped; the Configure button needs openGameSettings).
    property var page: null
    // The [ui] background_preview preference, bound by the owner: the
    // wide art shows inside the panel only when it allows previews.
    property bool showBackground: false

    property var detailRows: []
    // [label, value, action, arg]: action opens the path in the
    // file manager ("path") or the ProtonDB page ("protondb").
    property var playRows: []
    property var linkRows: []
    property string subtitle: ""
    property string statsText: ""
    property string artworkText: ""
    property string descriptionText: ""
    property string issuesText: ""
    property string tagsText: ""
    property string categoriesText: ""
    property string installSizeText: ""
    property string prefixSizeText: ""
    property bool pendingInstallSize: false
    property bool pendingPrefixSize: false
    property int sizePolls: 0
    property bool running: false
    property bool gameHidden: false
    property bool gameFavorite: false
    // Art URLs resolved in refresh(): slot calls in bindings are
    // not reactive, so visibility/sources bind to these instead.
    property string bannerUrl: ""
    readonly property bool viewerOpen: viewer.opened
    property string viewerKind: ""
    property string coverUrl: ""
    property string backgroundUrl: ""

    // Docked right, nearly full height: the template's centered
    // placement is overridden (its implicitHeight loop goes away
    // with the explicit y/height bindings).
    x: parent !== null ? parent.width - width - Kirigami.Units.smallSpacing : 0
    y: Kirigami.Units.smallSpacing
    height: parent !== null ? parent.height - Kirigami.Units.smallSpacing * 2 : implicitHeight

    onGameIdChanged: sheet.refresh()
    onClosed: if (page) page.restoreListFocus()

    Timer {
        objectName: "gameInfoSizePoller"
        interval: 300
        repeat: true
        running: sheet.opened && (sheet.pendingInstallSize || sheet.pendingPrefixSize)
        onTriggered: {
            sheet.sizePolls += 1
            var ready = false
            if (sheet.pendingInstallSize) {
                var installSize = gameModel.installSize(sheet.gameId, false)
                if (installSize !== "") {
                    ready = true
                }
            }
            if (sheet.pendingPrefixSize) {
                var prefixSize = gameModel.prefixSize(sheet.gameId, false)
                if (prefixSize !== "") {
                    ready = true
                }
            }
            if (ready) {
                sheet.sizePolls = 0
                sheet.refresh()
            } else if (sheet.sizePolls >= 100) {
                sheet.pendingInstallSize = false
                sheet.pendingPrefixSize = false
                sheet.sizePolls = 0
            }
        }
    }
    onOpened: {
        sheet.refresh()
        // The content grows during refresh (rows, sections), after
        // the template already parked the flickable at its origin;
        // park it back at the top once sizes settle.
        Qt.callLater(sheet.scrollToTop)
    }

    function scrollToTop() {
        var flick = sheet.findFlickable(sheet.contentItem)
        if (flick) {
            flick.contentY = flick.originY - flick.topMargin
        }
    }

    function findFlickable(item) {
        if (!item) {
            return null
        }
        if (item.hasOwnProperty("contentY") && item.hasOwnProperty("originY")) {
            return item
        }
        for (var i = 0; i < item.children.length; i++) {
            var found = sheet.findFlickable(item.children[i])
            if (found) {
                return found
            }
        }
        return null
    }

    function refresh() {
        bannerUrl = gameId !== "" ? gameModel.artworkPreview(gameId, "banner", "") : ""
        coverUrl = gameId !== "" ? gameModel.artworkPreview(gameId, "cover", "") : ""
        backgroundUrl = gameId !== "" ? gameModel.artworkPreview(gameId, "background", "") : ""
        bannerThumb.visible = bannerUrl !== ""
        coverThumb.visible = coverUrl !== ""
        backgroundThumb.visible = showBackground && backgroundUrl !== ""
        installSizeText = ""
        prefixSizeText = ""
        pendingInstallSize = false
        pendingPrefixSize = false
        sizePolls = 0
        if (gameId === "") {
            subtitle = ""
            statsText = ""
            artworkText = ""
            descriptionText = ""
            issuesText = ""
            tagsText = ""
            categoriesText = ""
            detailRows = []
            playRows = []
            linkRows = []
            running = false
            return
        }
        var rowNo = gameModel.rowForId(gameId)
        var row = rowNo >= 0 ? gameModel.rowData(rowNo) : ({})
        gameHidden = row.gameHidden === true
        gameFavorite = row.gameFavorite === true
        var statusWord = {
            "abandoned": qsTr("Abandoned"),
            "beaten": qsTr("Beaten"),
            "completed": qsTr("Completed"),
            "not_played": qsTr("Not Played"),
            "on_hold": qsTr("On Hold"),
            "plan_to_play": qsTr("Plan to Play"),
            "played": qsTr("Played"),
            "playing": qsTr("Playing")
        }
        var headParts = []
        if (row.gameOrigin) {
            headParts.push(row.gameOrigin)
        }
        if (row.gamePlatform) {
            headParts.push(row.gamePlatform)
        }
        if (row.gameStatus) {
            headParts.push(statusWord[row.gameStatus] ?? row.gameStatus)
        }
        subtitle = headParts.join(" · ")

        var stats = gameModel.playStats(gameId)
        statsText = stats && stats.runs > 0
            ? (row.gameLastPlayed && row.gameLastPlayed !== "—"
                ? qsTr("%1 sessions · Played %2 · Last %3")
                    .arg(stats.runs).arg(stats.total).arg(row.gameLastPlayed)
                : qsTr("%1 sessions · Played %2").arg(stats.runs).arg(stats.total))
            : ""

        tagsText = ""
        categoriesText = ""
        var game = null
        try {
            game = gameModel.loadGame(gameId)
        } catch (e) {
            game = null
        }
        descriptionText = game && game.description ? String(game.description) : ""

        var actions = gameModel.contextActions(gameId)
        var rows = []
        function add(label, value) {
            if (value) {
                rows.push([label, value])
            }
        }
        if (game) {
            add(qsTr("Developer"), game.developer)
            add(qsTr("Publisher"), game.publisher)
            add(qsTr("Genre"), game.genre)
            add(qsTr("Released"), game.date)
            add(qsTr("Added"), row.gameInstalledAt && row.gameInstalledAt !== "—"
                ? row.gameInstalledAt : "")
            add(qsTr("Version"), game.version)
            add(qsTr("Age Rating"), game.age_ratings && game.age_ratings.length > 0
                ? game.age_ratings.join(", ") : "")
            var regionWord = {
                "eu": qsTr("Europe"), "jp": qsTr("Japan"),
                "us": qsTr("USA"), "world": qsTr("World")
            }
            add(qsTr("Region"), regionWord[game.region] ?? game.region)
            add(qsTr("Status"), statusWord[game.status] ?? game.status)
            tagsText = game.tags && game.tags.length > 0 ? game.tags.join(", ") : ""
            categoriesText = game.categories && game.categories.length > 0
                ? game.categories.join(", ") : ""
            add(qsTr("Steam AppID"), game.steam_appid)
            add(qsTr("VNDB ID"), game.vndb_id)
            add(qsTr("IGDB ID"), game.igdb_id)
        }
        detailRows = rows

        var prows = []
        function addPlay(label, value, action, arg) {
            if (value) {
                prows.push([label, value, action, arg !== undefined ? arg : value])
            }
        }
        if (row.gameRuntime) {
            addPlay(qsTr("Runtime"), String(row.gameRuntime))
        }
        addPlay(qsTr("ProtonDB"), row.gameTier, "protondb", "")
        if (actions.install) {
            var installSize = gameModel.installSize(gameId, false)
            if (installSize === "") {
                pendingInstallSize = true
            } else if (installSize !== "-") {
                installSizeText = installSize
            }
        }
        if (actions.prefix) {
            var prefixSize = gameModel.prefixSize(gameId, false)
            if (prefixSize === "") {
                pendingPrefixSize = true
            } else {
                prefixSizeText = prefixSize
            }
        }
        var installValue = actions.install && installSizeText !== ""
            ? actions.install + " (" + installSizeText + ")" : actions.install
        addPlay(qsTr("Install Folder"), installValue, "path", actions.install)
        var prefixValue = actions.prefix && prefixSizeText !== ""
            ? actions.prefix + " (" + prefixSizeText + ")" : actions.prefix
        addPlay(qsTr("Prefix"), prefixValue, "path", actions.prefix)
        addPlay(qsTr("Shader Cache"), actions.shader_size ? actions.shader + " (" + actions.shader_size + ")" : actions.shader,
            actions.shader ? "path" : "", actions.shader)
        playRows = prows

        issuesText = row.gameIssueLevel ? String(row.gameIssuesTip ?? "") : ""

        var panel = gameModel.artworkPanel(gameId, "")
        var artParts = []
        if (panel.status) {
            var artStatusWord = {
                "own": qsTr("Complete"),
                "partial": qsTr("Partial"),
                "none": qsTr("None"),
                "cleared": qsTr("Cleared")
            }
            artParts.push(artStatusWord[panel.status] ?? panel.status)
        }
        if (panel.provider) {
            var providerWord = {
                "steam": qsTr("Steam"),
                "sgdb": qsTr("SteamGridDB"),
                "igdb": qsTr("IGDB"),
                "vndb": qsTr("VNDB")
            }
            artParts.push(providerWord[panel.provider] ?? panel.provider)
        }
        artworkText = artParts.join(" · ")

        var links = []
        if (game && game.links) {
            for (var i = 0; i < game.links.length; i++) {
                links.push(game.links[i])
            }
        }
        linkRows = links
        running = gameModel.isRunning(gameId)
    }

    function openArtwork(kind) {
        viewerKind = kind
        viewerImage.source = gameModel.artworkPreview(gameId, kind, "")
        viewer.open()
    }

    function cycleArtwork(dir) {
        var kinds = []
        if (bannerUrl !== "") {
            kinds.push("banner")
        }
        if (coverUrl !== "") {
            kinds.push("cover")
        }
        if (showBackground && backgroundUrl !== "") {
            kinds.push("background")
        }
        if (kinds.length === 0) {
            return
        }
        var idx = kinds.indexOf(viewerKind)
        var next = kinds[((idx < 0 ? 0 : idx) + dir + kinds.length) % kinds.length]
        openArtwork(next)
    }

    // One label/value row for the Details and Play sections.
    // A third field names the click action ("path" opens the value
    // in the file manager, "protondb" opens the tier page); rows
    // with an action get a hover wash and a trailing icon so the
    // clickability is visible.
    Component {
        id: detailRowDelegate

        Item {
            required property var modelData
            Layout.fillWidth: true
            implicitHeight: detailRowLayout.implicitHeight
            visible: modelData[1] !== ""

            readonly property bool actionable: modelData.length > 2 && modelData[2] !== ""

            function runRowAction() {
                if (modelData[2] === "path") {
                    gameModel.openPath(modelData[3])
                } else if (modelData[2] === "protondb") {
                    gameModel.openProtonDB(sheet.gameId, "")
                }
            }

            Rectangle {
                anchors.fill: parent
                radius: Kirigami.Units.smallSpacing
                color: Kirigami.Theme.highlightColor
                opacity: actionable && (rowHover.hovered || rowMouse.activeFocus) ? 0.12 : 0
            }
            HoverHandler {
                id: rowHover
            }
            RowLayout {
                id: detailRowLayout
                anchors.fill: parent
                spacing: Kirigami.Units.largeSpacing

                Controls.Label {
                    text: modelData[0]
                    opacity: 0.7
                    font: Kirigami.Theme.smallFont
                }
                Controls.Label {
                    Layout.fillWidth: true
                    text: modelData[1]
                    elide: Text.ElideRight
                }
                Kirigami.Icon {
                    visible: actionable
                    source: modelData[2] === "path"
                        ? gameModel.iconName(["document-open", "folder-open"])
                        : gameModel.iconName(["open-link", "launch"])
                    Layout.preferredWidth: Kirigami.Units.iconSizes.small
                    Layout.preferredHeight: Kirigami.Units.iconSizes.small
                    opacity: 0.7
                }
            }
            MouseArea {
                id: rowMouse
                anchors.fill: parent
                enabled: actionable
                activeFocusOnTab: actionable
                cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                onClicked: runRowAction()
                Keys.onReturnPressed: runRowAction()
                Keys.onEnterPressed: runRowAction()
                Keys.onSpacePressed: runRowAction()
            }
        }
    }

    header: ColumnLayout {
        spacing: Kirigami.Units.smallSpacing

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            Kirigami.Heading {
                objectName: "gameInfoName"
                Layout.fillWidth: true
                level: 2
                type: Kirigami.Heading.Type.Primary
                elide: Text.ElideRight
                text: sheet.gameId !== ""
                    ? (gameModel.gameNames([sheet.gameId])[0] ?? sheet.gameId) : ""
            }
            Controls.ToolButton {
                objectName: "infoFavorite"
                checkable: true
                checked: sheet.gameFavorite
                display: Controls.AbstractButton.IconOnly
                icon.name: sheet.gameFavorite ? "starred" : "non-starred"
                onClicked: {
                    gameModel.setFavorites([sheet.gameId], checked)
                    sheet.refresh()
                }
                Controls.ToolTip.text: sheet.gameFavorite
                    ? qsTr("Remove from Favorites") : qsTr("Add to Favorites")
                Controls.ToolTip.visible: hovered
            }
            Controls.ToolButton {
                objectName: "infoHidden"
                checkable: true
                checked: sheet.gameHidden
                display: Controls.AbstractButton.IconOnly
                icon.name: sheet.gameHidden
                    ? gameModel.iconName(["view-hidden", "hide-symbolic", "password-show-off"])
                    : gameModel.iconName(["view-visible", "visibility", "show-symbolic", "hide-symbolic"])
                Accessible.name: sheet.gameHidden ? qsTr("Unhide Game") : qsTr("Hide Game")
                onClicked: {
                    var msg = gameModel.setHiddenGames([sheet.gameId], checked)
                    if (sheet.page && msg !== "") {
                        sheet.page.notify(msg)
                    }
                    if (gameModel.rowForId(sheet.gameId) < 0) {
                        sheet.close()
                        return
                    }
                    sheet.refresh()
                }
                Controls.ToolTip.text: sheet.gameHidden ? qsTr("Unhide Game") : qsTr("Hide Game")
                Controls.ToolTip.visible: hovered
            }
        }
        Controls.Label {
            objectName: "gameInfoSubtitle"
            visible: sheet.subtitle !== ""
            text: sheet.subtitle
            opacity: 0.7
            font: Kirigami.Theme.smallFont
            elide: Text.ElideRight
        }
    }

    ColumnLayout {
        // The template widths the sheet from the preferred width:
        // ~38% of the window, never below a readable floor.
        Layout.preferredWidth: parent !== null
            ? Math.max(Kirigami.Units.gridUnit * 40, parent.width * 0.38) : Kirigami.Units.gridUnit * 40
        spacing: Kirigami.Units.largeSpacing

        // Art gallery: banner and cover always, background only when
        // the preference allows previews. Clicking a thumb opens the
        // centered viewer with the full picture.
        RowLayout {
            spacing: Kirigami.Units.largeSpacing
            Layout.fillWidth: true

            Item {
                id: bannerThumb
                Layout.fillWidth: true
                implicitHeight: bannerColumn.implicitHeight

                ColumnLayout {
                    id: bannerColumn
                    anchors.fill: parent
                    spacing: Kirigami.Units.smallSpacing

                    Image {
                        id: bannerImage
                        objectName: "gameInfoBanner"
                        Layout.fillWidth: true
                        Layout.preferredHeight: Kirigami.Units.gridUnit * 5
                        source: sheet.bannerUrl
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                    }
                    Controls.Label {
                        Layout.alignment: Qt.AlignHCenter
                        text: qsTr("Banner")
                        font: Kirigami.Theme.smallFont
                        opacity: 0.7
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    activeFocusOnTab: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: sheet.openArtwork("banner")
                    Keys.onReturnPressed: sheet.openArtwork("banner")
                    Keys.onEnterPressed: sheet.openArtwork("banner")
                    Keys.onSpacePressed: sheet.openArtwork("banner")
                }
            }

            Item {
                id: coverThumb
                Layout.fillWidth: true
                implicitHeight: coverColumn.implicitHeight

                ColumnLayout {
                    id: coverColumn
                    anchors.fill: parent
                    spacing: Kirigami.Units.smallSpacing

                    Image {
                        id: coverImage
                        objectName: "gameInfoCover"
                        Layout.fillWidth: true
                        Layout.preferredHeight: Kirigami.Units.gridUnit * 8
                        source: sheet.coverUrl
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                    }
                    Controls.Label {
                        Layout.alignment: Qt.AlignHCenter
                        text: qsTr("Cover")
                        font: Kirigami.Theme.smallFont
                        opacity: 0.7
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    activeFocusOnTab: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: sheet.openArtwork("cover")
                    Keys.onReturnPressed: sheet.openArtwork("cover")
                    Keys.onEnterPressed: sheet.openArtwork("cover")
                    Keys.onSpacePressed: sheet.openArtwork("cover")
                }
            }

            Item {
                id: backgroundThumb
                Layout.fillWidth: true
                implicitHeight: backgroundColumn.implicitHeight

                ColumnLayout {
                    id: backgroundColumn
                    anchors.fill: parent
                    spacing: Kirigami.Units.smallSpacing

                    Image {
                        id: backgroundImage
                        objectName: "gameInfoBackground"
                        Layout.fillWidth: true
                        Layout.preferredHeight: Kirigami.Units.gridUnit * 6
                        source: sheet.backgroundUrl
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                    }
                    Controls.Label {
                        Layout.alignment: Qt.AlignHCenter
                        text: qsTr("Background")
                        font: Kirigami.Theme.smallFont
                        opacity: 0.7
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    activeFocusOnTab: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: sheet.openArtwork("background")
                    Keys.onReturnPressed: sheet.openArtwork("background")
                    Keys.onEnterPressed: sheet.openArtwork("background")
                    Keys.onSpacePressed: sheet.openArtwork("background")
                }
            }
        }

        Controls.Label {
            objectName: "gameInfoArtwork"
            visible: sheet.artworkText !== ""
            Layout.alignment: Qt.AlignHCenter
            text: qsTr("Artwork: %1").arg(sheet.artworkText)
            font: Kirigami.Theme.defaultFont
        }

        Kirigami.Card {
            visible: sheet.gameId !== ""
            Layout.fillWidth: true
            contentItem: ColumnLayout {
                spacing: Kirigami.Units.largeSpacing

                Kirigami.Heading {
                    visible: sheet.descriptionText !== "" || sheet.detailRows.length > 0
                    level: 4
                    type: Kirigami.Heading.Type.Normal
                    text: qsTr("Details")
                }

                Controls.Label {
                    objectName: "gameInfoDescription"
                    visible: sheet.descriptionText !== ""
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: sheet.descriptionText
                }

                Controls.Label {
                    objectName: "gameInfoIssues"
                    visible: sheet.issuesText !== ""
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    color: Kirigami.Theme.negativeTextColor
                    text: sheet.issuesText
                }

                Repeater {
                    model: sheet.detailRows
                    delegate: detailRowDelegate
                }

                // Tags and categories open their assignment pickers (the
                // same CategoryPicker the bulk actions use, scoped to this
                // one game by the page). Value elides; the row is the click
                // target.
                Item {
                    objectName: "gameInfoTags"
                    visible: sheet.gameId !== ""
                    Layout.fillWidth: true
                    implicitHeight: tagsRow.implicitHeight

                    Rectangle {
                        anchors.fill: parent
                        radius: Kirigami.Units.smallSpacing
                        color: Kirigami.Theme.highlightColor
                        opacity: tagsMouse.containsMouse || tagsMouse.activeFocus ? 0.12 : 0
                    }
                    RowLayout {
                        id: tagsRow
                        anchors.fill: parent
                        spacing: Kirigami.Units.largeSpacing

                        Controls.Label {
                            text: qsTr("Tags")
                            opacity: 0.7
                            font: Kirigami.Theme.smallFont
                        }
                        Controls.Label {
                            Layout.fillWidth: true
                            text: sheet.tagsText !== "" ? sheet.tagsText : qsTr("None")
                            elide: Text.ElideRight
                        }
                        Kirigami.Icon {
                            source: gameModel.iconName(["open-link", "launch"])
                            Layout.preferredWidth: Kirigami.Units.iconSizes.small
                            Layout.preferredHeight: Kirigami.Units.iconSizes.small
                            opacity: 0.7
                        }
                    }
                    MouseArea {
                        id: tagsMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        activeFocusOnTab: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: if (sheet.page) sheet.page.openPanelTags()
                        Keys.onReturnPressed: if (sheet.page) sheet.page.openPanelTags()
                        Keys.onEnterPressed: if (sheet.page) sheet.page.openPanelTags()
                        Keys.onSpacePressed: if (sheet.page) sheet.page.openPanelTags()
                    }
                }
                Item {
                    objectName: "gameInfoCategories"
                    visible: sheet.gameId !== ""
                    Layout.fillWidth: true
                    implicitHeight: categoriesRow.implicitHeight

                    Rectangle {
                        anchors.fill: parent
                        radius: Kirigami.Units.smallSpacing
                        color: Kirigami.Theme.highlightColor
                        opacity: categoriesMouse.containsMouse || categoriesMouse.activeFocus ? 0.12 : 0
                    }
                    RowLayout {
                        id: categoriesRow
                        anchors.fill: parent
                        spacing: Kirigami.Units.largeSpacing

                        Controls.Label {
                            text: qsTr("Categories")
                            opacity: 0.7
                            font: Kirigami.Theme.smallFont
                        }
                        Controls.Label {
                            Layout.fillWidth: true
                            text: sheet.categoriesText !== "" ? sheet.categoriesText : qsTr("None")
                            elide: Text.ElideRight
                        }
                        Kirigami.Icon {
                            source: gameModel.iconName(["open-link", "launch"])
                            Layout.preferredWidth: Kirigami.Units.iconSizes.small
                            Layout.preferredHeight: Kirigami.Units.iconSizes.small
                            opacity: 0.7
                        }
                    }
                    MouseArea {
                        id: categoriesMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        activeFocusOnTab: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: if (sheet.page) sheet.page.openPanelCategories()
                        Keys.onReturnPressed: if (sheet.page) sheet.page.openPanelCategories()
                        Keys.onEnterPressed: if (sheet.page) sheet.page.openPanelCategories()
                        Keys.onSpacePressed: if (sheet.page) sheet.page.openPanelCategories()
                    }
                }

            }
        }

        Kirigami.Card {
            visible: sheet.statsText !== "" || sheet.playRows.length > 0
            Layout.fillWidth: true
            contentItem: ColumnLayout {
                spacing: Kirigami.Units.largeSpacing

                Kirigami.Heading {
                    level: 4
                    type: Kirigami.Heading.Type.Normal
                    text: qsTr("Play")
                }

                Controls.Label {
                    objectName: "gameInfoStats"
                    visible: sheet.statsText !== ""
                    text: sheet.statsText
                    font: Kirigami.Theme.defaultFont
                }

                Repeater {
                    model: sheet.playRows
                    delegate: detailRowDelegate
                }
            }
        }

        Kirigami.Card {
            visible: sheet.linkRows.length > 0
            Layout.fillWidth: true
            contentItem: ColumnLayout {
                spacing: Kirigami.Units.largeSpacing

                Kirigami.Heading {
                    level: 4
                    type: Kirigami.Heading.Type.Normal
                    text: qsTr("Links")
                }

                Flow {
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.smallSpacing

                    Repeater {
                        model: sheet.linkRows
                        Controls.ToolButton {
                            required property var modelData
                            text: modelData.name || modelData.url
                            icon.name: gameModel.iconName(["internet-web-browser", "launch"])
                            display: Controls.AbstractButton.TextBesideIcon
                            onClicked: gameModel.openLink(modelData.url)
                        }
                    }
                }
            }
        }

        // Bottom breathing room so the last card never sits flush
        // against the flickable's end (its border clipped at 900p).
        Item {
            Layout.fillWidth: true
            implicitHeight: Kirigami.Units.largeSpacing
        }
    }

    // Centered full-size viewer for one art kind (click a thumb).
    Controls.Dialog {
        id: viewer
        objectName: "gameInfoViewer"
        anchors.centerIn: Controls.Overlay.overlay
        modal: true
        closePolicy: Controls.Popup.CloseOnEscape | Controls.Popup.CloseOnPressOutside
        padding: Kirigami.Units.largeSpacing
        implicitWidth: Math.min(viewerImage.implicitWidth + padding * 2,
            Controls.Overlay.overlay ? Controls.Overlay.overlay.width * 0.9 : viewerImage.implicitWidth + padding * 2)
        implicitHeight: Math.min(viewerImage.implicitHeight + padding * 2,
            Controls.Overlay.overlay ? Controls.Overlay.overlay.height * 0.85 : viewerImage.implicitHeight + padding * 2)

        Shortcut {
            sequence: "Left"
            context: Qt.WindowShortcut
            enabled: viewer.opened
            onActivated: sheet.cycleArtwork(-1)
        }
        Shortcut {
            sequence: "Right"
            context: Qt.WindowShortcut
            enabled: viewer.opened
            onActivated: sheet.cycleArtwork(1)
        }

        Image {
            id: viewerImage
            objectName: "gameInfoViewerImage"
            anchors.fill: parent
            anchors.margins: Kirigami.Units.largeSpacing
            fillMode: Image.PreserveAspectFit
            asynchronous: true
        }
    }

    footer: RowLayout {
        spacing: Kirigami.Units.largeSpacing

        Item {
            Layout.fillWidth: true
        }
        Controls.Button {
            objectName: "gameInfoPlay"
            text: sheet.running ? qsTr("Stop") : qsTr("Play")
            icon.name: sheet.running
                ? gameModel.iconName(["media-playback-stop", "process-stop"])
                : gameModel.iconName(["media-playback-start", "media-playback-start-symbolic"])
            enabled: sheet.gameId !== ""
            onClicked: {
                if (sheet.running) {
                    gameModel.terminate(sheet.gameId)
                } else {
                    gameModel.play(sheet.gameId)
                }
                sheet.close()
            }
        }
        Controls.Button {
            objectName: "gameInfoConfigure"
            text: qsTr("Configure")
            icon.name: gameModel.iconName(["document-properties", "configure"])
            enabled: sheet.gameId !== ""
            onClicked: {
                var gid = sheet.gameId
                sheet.close()
                if (sheet.page) {
                    sheet.page.openGameSettings(gid)
                }
            }
        }
    }
}
