import QtQuick

// One row-click handler per table cell: manual selection keeps
// Ctrl/Shift behavior identical everywhere (the view itself selects
// nothing). Double-click plays, right-click opens the game menu,
// middle-click opens the settings (widgets eventFilter parity).
//
// Takes gid + page explicitly: QML ids are file-scoped, so a bare
// `gamesPage` reference here resolves to nothing (clicks silently
// die). Context properties (gameFilter, gameModel) are fine as-is.
MouseArea {
    required property string gid
    required property var page
    // The Game column (and cards): a click also schedules the info
    // panel when the preference allows it (MainPage.scheduleInfoPanel
    // guards); a double-click cancels it and plays instead.
    property bool opensInfo: false
    anchors.fill: parent
    acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
    onClicked: (mouse) => {
        if (TKARCADE_DEBUG_CLICKS === "1") {
            console.log("RowClickHandler clicked gid=" + gid + " button=" + mouse.button)
        }
        if (gid === "") {
            return
        }
        if (mouse.button === Qt.RightButton) {
            page.openGameMenu(gid)
        } else if (mouse.button === Qt.MiddleButton) {
            page.openGameSettings(gid)
        } else {
            page.tapGame(gid, mouse.modifiers)
            if (opensInfo) {
                page.scheduleInfoPanel(gid)
            }
        }
    }
    onDoubleClicked: (mouse) => {
        if (mouse.button === Qt.LeftButton && gid !== "") {
            page.cancelInfoPanel()
            gameModel.play(gid)
        }
    }
}
