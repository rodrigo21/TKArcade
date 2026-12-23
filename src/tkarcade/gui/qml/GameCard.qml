import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

// One game as a gallery-style card: artwork banner, name, played and
// source lines, Play action. The parent sets `selected` (CardsLayout
// has no currentIndex); click selects, the Play action launches,
// right-click opens the menu, middle-click the settings.
// Game-prefixed required properties bind straight to the model roles.
Kirigami.Card {
    id: gameCard
    objectName: "gameCard"
    required property string gameName
    required property string gameId
    required property string gamePlayed
    required property string gameOrigin
    required property string gameTier
    required property string gameTierBg
    required property string gameTierFg
    required property string gameIcon
    required property string gameCover
    required property bool gameRunning
    required property string gameIssueLevel
    required property string gameIssuesTip
    required property string gameStatus
    required property string gameStatusBg
    required property string gameStatusFg
    required property bool gameHidden
    required property bool gameFavorite
    required property int gameSection
    property bool selected: false
    property bool hiddenMuted: false
    // Preferences → Library: the hover tooltip shows the background art.
    // Preferences → Library: the footer text sits on the backdrop art.
    property bool boldText: false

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



    signal playRequested(string gid)
    signal rowTapped(string gid, int modifiers)
    signal menuRequested(string gid)
    signal settingsRequested(string gid)
    signal terminateRequested(string gid)
    signal validateRequested(string gid)

    // The grid pins the column width; a lone card must not stretch over
    // the empty columns.
    property real cardWidth: 0
    Layout.preferredWidth: cardWidth
    Layout.maximumWidth: cardWidth

    banner {
        objectName: "cardBanner"
        opacity: gameCard.hiddenMuted ? 0.55 : 1
        source: gameCover !== "" ? "file://" + gameCover
            : (gameIcon !== "" ? "file://" + gameIcon : "")
        // Every cover uses the same 2:3 frame, so the grid rows stay
        // even; the Card's header sizes itself from the banner's
        // implicitHeight, so the fixed frame has to replace that binding
        // (plain `height` is ignored).
        implicitHeight: gameCard.width * 1.5
        // Decode at roughly twice the display width: full-resolution
        // covers for hundreds of cards are the main memory cost.
        sourceSize.width: Math.round(gameCard.width * 2)
        // The frame is fixed, the art is not cropped: a cover of another
        // proportion letterboxes on the card background instead.
        fillMode: Image.PreserveAspectFit
        // Decoded off the UI thread: a grid of covers stays responsive.
        asynchronous: true
        title: gameName
        titleIcon: gameModel.iconName(["input-gamepad", "applications-games"])
        titleAlignment: Qt.AlignBottom | Qt.AlignLeft
    }
    contentItem: ColumnLayout {
        opacity: gameCard.hiddenMuted ? 0.68 : 1
        Controls.Label {
            objectName: "cardPlayed"
            Layout.fillWidth: true
            // The running game takes the slot the played time occupies.
            text: gameCard.gameRunning ? qsTr("Running") : gameCard.gamePlayed
            font.bold: gameCard.boldText
            color: gameCard.gameRunning ? Kirigami.Theme.positiveTextColor : Kirigami.Theme.textColor
            opacity: 0.7
            elide: Text.ElideRight
        }
        RowLayout {
            Layout.fillWidth: true
            Rectangle {
                visible: gameTier !== ""
                color: gameTier !== "" ? gameTierBg : "transparent"
                radius: 4
                Layout.preferredWidth: cardTierLabel.implicitWidth + Kirigami.Units.largeSpacing
                Layout.preferredHeight: cardTierLabel.implicitHeight + Kirigami.Units.smallSpacing
                Controls.Label {
                    id: cardTierLabel
                    anchors.centerIn: parent
                    text: gameCard.gameTier
                    font.bold: gameCard.boldText
                    color: gameCard.gameTierFg
                }
            }
            Controls.Label {
                objectName: "cardOrigin"
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignRight
                text: gameCard.gameOrigin
                font.bold: gameCard.boldText
                opacity: 0.7
                elide: Text.ElideRight
            }
        }
    }
    actions: [
        Kirigami.Action {
            objectName: "cardPlay"
            text: qsTr("Play")
            icon.name: "media-playback-start"
            onTriggered: gameCard.playRequested(gameCard.gameId)
        },
        Kirigami.Action {
            objectName: "cardTerminate"
            visible: gameCard.gameRunning
            text: qsTr("Terminate")
            icon.name: "process-stop"
            onTriggered: gameCard.terminateRequested(gameCard.gameId)
        }
    ]

    // Test-facing: the rendered Play action button. A Python childItems()
    // walk aborts on dead pooled delegates (docs/QML-NOTES.md); this walk
    // stays inside QML.
    function playButton() {
        function widest(items, best) {
            for (var i = 0; i < items.length; i++) {
                var item = items[i]
                if (item.text === qsTr("Play") && item.width > 20
                        && (best === null || item.width > best.width))
                    best = item
                best = widest(item.children || [], best)
            }
            return best
        }
        return widest(children, null)
    }

    Rectangle {
        anchors.fill: parent
        color: "transparent"
        border.width: gameCard.selected ? 2 : 0
        border.color: Kirigami.Theme.highlightColor
    }

    // Kirigami.Card emits clicked() with no event at all (no modifiers,
    // no button), so the gesture layer is split in two:
    // - a plain left click goes through the card itself, which reports
    //   no modifiers (plain selection), and
    // - this MouseArea takes the presses the card cannot describe: the
    //   context menu, the settings gesture (middle click) and Ctrl/Shift
    //   clicks. It only claims those, so an unmodified press still
    //   reaches the card and the footer's Play action (a full cover
    //   would swallow the button).
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
        onPressed: (mouse) => {
            mouse.accepted = mouse.button === Qt.RightButton
                || mouse.button === Qt.MiddleButton
                || (mouse.modifiers & (Qt.ControlModifier | Qt.ShiftModifier)) !== 0
        }
        onClicked: (mouse) => {
            if (mouse.button === Qt.RightButton) {
                gameCard.menuRequested(gameCard.gameId)
            } else if (mouse.button === Qt.MiddleButton) {
                gameCard.settingsRequested(gameCard.gameId)
            } else {
                gameCard.rowTapped(gameCard.gameId, mouse.modifiers)
            }
        }
    }

    // Validation badge, same glyph/colors as the table; declared after
    // the MouseArea so the tooltip hover sits above it.
    Kirigami.Icon {
        objectName: "cardIssueBadge"
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.margins: Kirigami.Units.smallSpacing
        visible: gameCard.gameIssueLevel !== ""
        Accessible.name: gameCard.gameIssuesTip
        source: gameCard.gameIssueLevel === "error"
            ? gameModel.iconName(["dialog-error", "dialog-warning"])
            : gameModel.iconName(["dialog-warning", "dialog-information"])
        color: gameCard.gameIssueLevel === "error"
            ? Kirigami.Theme.negativeTextColor
            : Kirigami.Theme.neutralTextColor
        width: Kirigami.Units.iconSizes.small
        height: width
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton
            cursorShape: Qt.PointingHandCursor
            onClicked: gameCard.validateRequested(gameCard.gameId)
        }
        HoverHandler {
            id: cardIssueHover
        }
        Controls.ToolTip {
            objectName: "cardIssueBadgeTip"
            visible: cardIssueHover.hovered
            text: gameCard.gameIssuesTip
        }
    }

    // Hidden-from-library marker, opposite the status badge.
    Rectangle {
        objectName: "cardHiddenBadge"
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.margins: Kirigami.Units.smallSpacing
        anchors.topMargin: gameCard.gameIssueLevel !== ""
            ? height + Kirigami.Units.smallSpacing * 2
            : Kirigami.Units.smallSpacing
        visible: gameCard.gameHidden
        width: Kirigami.Units.iconSizes.small + Kirigami.Units.smallSpacing * 2
        height: width
        radius: 4
        color: Kirigami.Theme.backgroundColor
        border.width: 1
        border.color: Kirigami.Theme.disabledTextColor
        Accessible.name: qsTr("Hidden Game")
        Kirigami.Icon {
            anchors.centerIn: parent
            source: gameModel.iconName(["view-hidden", "hide-symbolic", "password-show-off"])
            color: Kirigami.Theme.textColor
            width: Kirigami.Units.iconSizes.small
            height: width
        }
        Controls.ToolTip.text: qsTr("Hidden Game")
        Controls.ToolTip.visible: hiddenHover.hovered
        HoverHandler {
            id: hiddenHover
        }
    }

    // Favorite marker, stacked under the hidden badge in the same corner.
    Rectangle {
        objectName: "cardFavoriteBadge"
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.margins: Kirigami.Units.smallSpacing
        anchors.topMargin: Kirigami.Units.smallSpacing
            + (gameCard.gameIssueLevel !== "" ? width + Kirigami.Units.smallSpacing : 0)
            + (gameCard.gameHidden ? width + Kirigami.Units.smallSpacing : 0)
        visible: gameCard.gameFavorite
        width: Kirigami.Units.iconSizes.small + Kirigami.Units.smallSpacing * 2
        height: width
        radius: 4
        color: Kirigami.Theme.backgroundColor
        border.width: 1
        border.color: Kirigami.Theme.disabledTextColor
        Accessible.name: qsTr("Favorite")
        Kirigami.Icon {
            anchors.centerIn: parent
            source: gameModel.iconName(["starred", "starred-symbolic", "favorite"])
            // Gold instead of the theme highlight: a selected row uses it
            // as its background, and the card keeps the same marker.
            color: "#f5c542"
            width: Kirigami.Units.iconSizes.small
            height: width
        }
    }

    // Completion status, top-left so the validation badge keeps the
    // opposite corner.
    Rectangle {
        objectName: "cardStatusBadge"
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.margins: Kirigami.Units.smallSpacing
        Accessible.name: gameCard.statusLabel(gameCard.gameStatus)
        visible: gameCard.gameStatus !== ""
        width: cardStatusLabel.implicitWidth + Kirigami.Units.largeSpacing
        height: cardStatusLabel.implicitHeight + Kirigami.Units.smallSpacing
        radius: 4
        color: gameCard.gameStatusBg
        Controls.Label {
            id: cardStatusLabel
            objectName: "cardStatusBadgeLabel"
            anchors.centerIn: parent
            font.bold: true
            text: gameCard.statusLabel(gameCard.gameStatus)
            color: gameCard.gameStatusFg
        }
    }

    showClickFeedback: true
    onClicked: gameCard.rowTapped(gameCard.gameId, 0)
}
