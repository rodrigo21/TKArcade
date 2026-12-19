import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

// Selective, on-demand import of Steam and itch.io collections as Views
// filters. Only source collections not imported yet are listed; removal
// lives on each row in the Views popover.
DialogWindow {
    id: collectionsDialog
    objectName: "collectionsDialog"
    title: qsTr("Import Collections")
    width: Kirigami.Units.gridUnit * 42
    acceptText: qsTr("Import")
    acceptEnabled: selected.length > 0

    property var rows: []
    property var selected: []
    signal importFinished(string message)

    function openFor(parentWindow) {
        rows = gameModel.collectionRows()
        selected = []
        open(parentWindow)
    }

    function toggle(key) {
        var keys = selected.slice()
        var index = keys.indexOf(key)
        if (index >= 0) {
            keys.splice(index, 1)
        } else {
            keys.push(key)
        }
        selected = keys
    }

    onAccepted: {
        var report = gameModel.importCollections(selected)
        importFinished(report)
        close()
    }

    Controls.Label {
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        text: qsTr("Check the Collections to Add to Views.")
    }
    Controls.ScrollView {
        objectName: "collectionsList"
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        visible: collectionsDialog.rows.length > 0
        Layout.preferredHeight: Math.min(list.implicitHeight, Kirigami.Units.gridUnit * 22)
        clip: true
        Item {
            width: parent.width
            implicitHeight: list.implicitHeight
            ColumnLayout {
                id: list
                width: parent.width
                spacing: Kirigami.Units.smallSpacing
                Repeater {
                    model: collectionsDialog.rows
                    delegate: Controls.CheckBox {
                        required property var modelData
                        required property int index
                        objectName: "collectionChoice_" + index
                        Layout.fillWidth: true
                        text: qsTr("%1 (%2) — %3").arg(modelData.name)
                            .arg(modelData.count).arg(modelData.sourceLabel)
                        checked: collectionsDialog.selected.indexOf(String(modelData.key)) >= 0
                        onClicked: collectionsDialog.toggle(String(modelData.key))
                    }
                }
            }
        }
    }
    Controls.Label {
        Layout.fillWidth: true
        visible: collectionsDialog.rows.length === 0
        opacity: 0.7
        wrapMode: Text.WordWrap
        text: qsTr("No Available Collections.")
    }
}
