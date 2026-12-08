import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import QtQuick.Window
import org.kde.kirigami as Kirigami

// Session history: a separate modal window like the widgets QDialog
// (resizable, transient on the main window). `open()` keeps the old
// Dialog call sites working; `close()` is the native Window one.
Window {
    id: historyView
    objectName: "historyView"
    title: qsTr("Session History")
    modality: Qt.WindowModal
    minimumWidth: Kirigami.Units.gridUnit * 28
    minimumHeight: Kirigami.Units.gridUnit * 16
    width: Kirigami.Units.gridUnit * 36
    height: Kirigami.Units.gridUnit * 22
    visible: false
    color: Kirigami.Theme.backgroundColor

    property var rows: []

    // Column widths shared by the header and the delegates so the two
    // rows of labels stay aligned (widgets QTableWidget parity).
    readonly property int colLast: Kirigami.Units.gridUnit * 9
    readonly property int colInstalled: Kirigami.Units.gridUnit * 9
    readonly property int colRuns: Kirigami.Units.gridUnit * 4
    readonly property int colTotal: Kirigami.Units.gridUnit * 5
    readonly property int colFails: Kirigami.Units.gridUnit * 4

    function open() {
        transientParent = Controls.ApplicationWindow.window
        gameModel.watchDialogKeys(historyView)
        visible = true
    }

    function clearAll() {
        gameModel.clearAllHistory()
        rows = gameModel.historySummary()
    }

    // A session finishing while this window is open changes the log; the
    // model refresh notifies here instead of the view staying a snapshot.
    Connections {
        target: gameModel
        function onRefreshed() {
            if (historyView.visible) {
                historyView.rows = gameModel.historySummary()
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        // Widgets QDialog layout margin: 12px (Breeze uses 10).
        anchors.margins: Kirigami.Units.smallSpacing * 3
        spacing: Kirigami.Units.smallSpacing
        // Focus-chain quit (see MainPage): fires even where the
        // Shortcut map stays silent.
        Keys.onPressed: (event) => {
            if (event.key === Qt.Key_Q && (event.modifiers & Qt.ControlModifier)) {
                event.accepted = true
                Qt.quit()
            }
        }
        focus: true
        // Enter hits the default button like the widgets QDialog (an open
        // popup's accept first, else ours); a focused TextArea keeps Return.
        Keys.onReturnPressed: (event) => {
            event.accepted = true
            gameModel.pressDefault(historyView, ["historyClose"])
        }
        // Same scheme as the games table header: button-set background,
        // bold titles and a hairline closing the bar.
        Item {
            objectName: "historyHeader"
            Layout.fillWidth: true
            Layout.preferredHeight: Kirigami.Units.gridUnit * 2
            Kirigami.Theme.colorSet: Kirigami.Theme.Button
            Kirigami.Theme.inherit: false
            Rectangle {
                objectName: "historyHeaderBar"
                anchors.fill: parent
                color: Kirigami.Theme.backgroundColor
            }
            RowLayout {
                anchors.fill: parent
                // The bar sits beside the list, so the header gives up the
                // same strip and the columns keep lining up.
                anchors.rightMargin: historyVBar.visible ? historyVBar.width : 0
                spacing: Kirigami.Units.smallSpacing
                Controls.Label {
                    id: gameHeader
                    objectName: "historyHeaderGame"
                    Layout.fillWidth: true
                    text: qsTr("Game")
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    color: Kirigami.Theme.textColor
                }
                Controls.Label {
                    id: lastHeader
                    objectName: "historyHeaderLast"
                    Layout.preferredWidth: historyView.colLast
                    text: qsTr("Last Played")
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    color: Kirigami.Theme.textColor
                }
                Controls.Label {
                    id: installedHeader
                    objectName: "historyHeaderInstalled"
                    Layout.preferredWidth: historyView.colInstalled
                    text: qsTr("Installed")
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    color: Kirigami.Theme.textColor
                }
                Controls.Label {
                    id: runsHeader
                    objectName: "historyHeaderRuns"
                    Layout.preferredWidth: historyView.colRuns
                    text: qsTr("Sessions")
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    color: Kirigami.Theme.textColor
                }
                Controls.Label {
                    id: totalHeader
                    objectName: "historyHeaderTotal"
                    Layout.preferredWidth: historyView.colTotal
                    text: qsTr("Total Time")
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    color: Kirigami.Theme.textColor
                }
                Controls.Label {
                    id: failsHeader
                    objectName: "historyHeaderFails"
                    Layout.preferredWidth: historyView.colFails
                    text: qsTr("Failures")
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    color: Kirigami.Theme.textColor
                }
                Controls.Label {
                    id: actionsHeader
                    objectName: "historyHeaderActions"
                    Layout.preferredWidth: Kirigami.Units.gridUnit * 3
                    text: qsTr("Actions")
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    color: Kirigami.Theme.textColor
                }
            }
            // Cell rules, like the games table header. The labels are
            // laid out by the RowLayout, so the rules follow their right
            // edges instead of consuming width.
            Item {
                anchors.fill: parent
                Rectangle {
                    objectName: "historyHeaderSep"
                    x: gameHeader.x + gameHeader.width
                    width: 1
                    height: parent.height
                    color: Kirigami.Theme.textColor
                    opacity: 0.18
                }
                Rectangle {
                    objectName: "historyHeaderSep"
                    x: lastHeader.x + lastHeader.width
                    width: 1
                    height: parent.height
                    color: Kirigami.Theme.textColor
                    opacity: 0.18
                }
                Rectangle {
                    objectName: "historyHeaderSep"
                    x: installedHeader.x + installedHeader.width
                    width: 1
                    height: parent.height
                    color: Kirigami.Theme.textColor
                    opacity: 0.18
                }
                Rectangle {
                    objectName: "historyHeaderSep"
                    x: runsHeader.x + runsHeader.width
                    width: 1
                    height: parent.height
                    color: Kirigami.Theme.textColor
                    opacity: 0.18
                }
                Rectangle {
                    objectName: "historyHeaderSep"
                    x: totalHeader.x + totalHeader.width
                    width: 1
                    height: parent.height
                    color: Kirigami.Theme.textColor
                    opacity: 0.18
                }
                Rectangle {
                    objectName: "historyHeaderSep"
                    x: failsHeader.x + failsHeader.width
                    width: 1
                    height: parent.height
                    color: Kirigami.Theme.textColor
                    opacity: 0.18
                }
            }
            Rectangle {
                objectName: "historyHeaderBottomLine"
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
            ListView {
                id: historyRows
                objectName: "historyRows"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: historyView.rows
                delegate: RowLayout {
                    required property var modelData
                    width: ListView.view ? ListView.view.width : 100
                    spacing: Kirigami.Units.smallSpacing
                    Controls.Label {
                        objectName: "historyName"
                        Layout.fillWidth: true
                        text: modelData.name
                        elide: Text.ElideRight
                    }
                    Controls.Label {
                        Layout.preferredWidth: historyView.colLast
                        objectName: "historyLast"
                        text: modelData.last
                        opacity: 0.7
                        elide: Text.ElideRight
                    }
                    Controls.Label {
                        Layout.preferredWidth: historyView.colInstalled
                        objectName: "historyInstalled"
                        text: modelData.installed ?? ""
                        elide: Text.ElideRight
                    }
                    Controls.Label {
                        objectName: "historyRuns"
                        Layout.preferredWidth: historyView.colRuns
                        text: modelData.runs ?? ""
                        horizontalAlignment: Text.AlignRight
                    }
                    Controls.Label {
                        Layout.preferredWidth: historyView.colTotal
                        objectName: "historyTotal"
                        text: modelData.total ?? ""
                        horizontalAlignment: Text.AlignRight
                    }
                    Controls.Label {
                        objectName: "historyFails"
                        Layout.preferredWidth: historyView.colFails
                        text: modelData.fails ?? ""
                        horizontalAlignment: Text.AlignRight
                    }
                    Controls.ToolButton {
                        objectName: "historyClear"
                        Layout.preferredWidth: Kirigami.Units.gridUnit * 3
                        text: qsTr("Clear")
                        flat: false
                        onClicked: {
                            gameModel.clearHistory(modelData.appid)
                            historyView.rows = gameModel.historySummary()
                        }
                    }
                }
            }
            Controls.ScrollBar {
                id: historyVBar
                objectName: "historyRowsScroll"
                orientation: Qt.Vertical
                // AsNeeded fades the bar through its content opacity, so
                // the strip itself follows the ratio: a fitting list gives
                // it no width at all.
                readonly property bool needed: historyRows.visibleArea.heightRatio < 1
                visible: needed
                Layout.fillHeight: true
                Layout.preferredWidth: needed ? implicitWidth : 0
                policy: Controls.ScrollBar.AsNeeded
                size: historyRows.visibleArea.heightRatio
                Binding {
                    target: historyVBar
                    property: "position"
                    value: historyRows.visibleArea.yPosition
                    when: !historyVBar.pressed
                }
                onPositionChanged: {
                    if (historyVBar.pressed) {
                        historyRows.contentY = position
                            * Math.max(0, historyRows.contentHeight - historyRows.height)
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Controls.Button {
                objectName: "historyClearAll"
                text: qsTr("Clear History...")
                icon.name: "edit-delete"
                onClicked: clearAllDialog.open(historyView)
            }
            Item {
                Layout.fillWidth: true
            }
            Controls.Button {
                objectName: "historyClose"
                text: qsTr("Close")
                onClicked: historyView.close()
            }
        }
    }

    ConfirmDialog {
        id: clearAllDialog
        objectName: "historyClearAllDialog"
        title: qsTr("Clear History")
        question: qsTr("Clear All Session History? This Cannot Be Undone.")
        acceptText: qsTr("Clear")
        onAccepted: {
            historyView.clearAll()
            clearAllDialog.close()
        }
    }
}
