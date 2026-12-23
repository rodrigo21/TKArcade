import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

// Managed Wine prefixes overview: each managed prefix path with the games
// sharing it, its size and a button to open the folder. Sizes walk the
// directories in a worker; the cached rows show first and update when the
// walk lands.
DialogWindow {
    id: prefixesDialog
    objectName: "prefixesDialog"
    title: qsTr("Prefixes")
    width: Kirigami.Units.gridUnit * 46
    minimumWidth: Kirigami.Units.gridUnit * 32
    height: Kirigami.Units.gridUnit * 30
    acceptVisible: false
    rejectText: qsTr("Close")
    bodyFillHeight: true

    property var rows: []

    function openFor(parentWindow) {
        rows = JSON.parse(JSON.stringify(gameModel.prefixOverview()))
        open(parentWindow)
    }

    Connections {
        target: gameModel
        function onPrefixOverviewReady(newRows) {
            if (prefixesDialog.visible) {
                prefixesDialog.rows = JSON.parse(JSON.stringify(newRows))
            }
        }
    }

    Controls.Label {
        Layout.fillWidth: true
        visible: prefixesDialog.rows.length === 0
        wrapMode: Text.WordWrap
        text: qsTr("No Managed Prefixes.")
    }
    Controls.ScrollView {
        visible: prefixesDialog.rows.length > 0
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        clip: true
        ColumnLayout {
            width: parent.width
            spacing: Kirigami.Units.largeSpacing
            Repeater {
                model: prefixesDialog.rows
                RowLayout {
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.largeSpacing
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: Kirigami.Units.smallSpacing
                        Controls.Label {
                            objectName: "prefixPath_" + index
                            Layout.fillWidth: true
                            elide: Text.ElideMiddle
                            font.bold: true
                            text: modelData.path
                        }
                        Controls.Label {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            font: Kirigami.Theme.smallFont
                            opacity: 0.8
                            text: modelData.count === 1
                                ? String(modelData.games[0] || "")
                                : qsTr("Shared by %1 Games: %2").arg(modelData.count).arg(
                                    modelData.games.join(", "))
                        }
                        Controls.Label {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            font: Kirigami.Theme.smallFont
                            opacity: 0.7
                            text: modelData.exists
                                ? (modelData.shared
                                    ? qsTr("%1 · Shared").arg(modelData.size)
                                    : String(modelData.size))
                                : qsTr("Missing")
                        }
                    }
                    Controls.Button {
                        objectName: "prefixOpen_" + index
                        text: qsTr("Open Folder")
                        enabled: modelData.exists
                        onClicked: gameModel.openPath(modelData.path)
                    }
                }
            }
        }
    }
}
