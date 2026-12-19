import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

// Rename, apply or delete the saved smart views. The Views popover opens
// this manager; inline name fields rename on Enter/focus-out.
DialogWindow {
    id: manager
    objectName: "viewsManager"
    title: qsTr("Manage Views")
    width: Kirigami.Units.gridUnit * 38
    minimumHeight: Kirigami.Units.gridUnit * 14
    acceptVisible: false
    rejectText: qsTr("Close")
    bodyFillHeight: true

    property var rows: []
    signal applyRequested(string name)

    function reload() {
        rows = gameModel.savedViews()
    }

    Controls.Label {
        Layout.fillWidth: true
        visible: manager.rows.length === 0
        wrapMode: Text.WordWrap
        text: qsTr("No Saved Views")
    }
    ListView {
        objectName: "viewsManagerList"
        visible: manager.rows.length > 0
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.preferredHeight: Math.min(contentHeight, Kirigami.Units.gridUnit * 22)
        clip: true
        model: manager.rows
        delegate: RowLayout {
            required property var modelData
            required property int index
            width: ListView.view ? ListView.view.width : 0
            spacing: Kirigami.Units.smallSpacing
            Controls.TextField {
                objectName: "viewRename_" + index
                Layout.fillWidth: true
                text: modelData.name
                onEditingFinished: {
                    if (text.trim() !== modelData.name) {
                        gameModel.renameView(modelData.name, text)
                        manager.reload()
                    }
                }
            }
            Controls.Button {
                objectName: "viewApply_" + index
                text: qsTr("Apply")
                onClicked: {
                    manager.close()
                    manager.applyRequested(modelData.name)
                }
            }
            Controls.Button {
                objectName: "viewDelete_" + index
                text: qsTr("Delete")
                onClicked: {
                    gameModel.deleteView(modelData.name)
                    manager.reload()
                }
            }
        }
    }
}
