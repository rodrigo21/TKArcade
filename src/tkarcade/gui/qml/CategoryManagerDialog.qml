import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import QtQuick.Window
import org.kde.kirigami as Kirigami

// Every category on record with its icon and game count, plus the
// maintenance actions: Edit (icon and games), Rename and Delete.
// Categories outlive their game tags, so rows with a (0) count stay
// listed here until deleted.
DialogWindow {
    id: manager
    title: qsTr("Edit Categories")
    acceptVisible: false
    rejectText: qsTr("Close")
    bodyFillHeight: true

    property var rows: []
    // Canonical casing of the row being renamed or deleted.
    property string target: ""
    property string message: ""
    // The initial width follows the longest row, because a category is
    // user data and three buttons cost room. The cap is half the screen,
    // like the tag manager.
    readonly property real maximumContentWidth:
        Screen.availableWidth > 0 ? Screen.availableWidth * 0.5 : Kirigami.Units.gridUnit * 60
    // Window margins, the scroll bar and the row icon.
    readonly property real chromeWidth:
        Kirigami.Units.gridUnit * 2 + Kirigami.Units.smallSpacing * 6
    width: Math.min(manager.maximumContentWidth,
        Math.max(manager.minimumWidth, list.implicitWidth + manager.chromeWidth))

    signal editRequested(string name)

    function reload() {
        var cats = gameModel.allCategories()
        var counts = gameModel.categoryCounts()
        var icons = gameModel.categoryIcons()
        var out = []
        for (var i = 0; i < cats.length; i++) {
            out.push({
                "name": cats[i],
                "icon": icons[cats[i]] || "folder",
                "count": counts[cats[i]] || 0
            })
        }
        rows = out
    }

    function startRename(name) {
        manager.target = name
        renameField.text = name
        renameDialog.open(manager)
    }

    function startDelete(name, count) {
        manager.target = name
        deleteConfirm.question = count > 0
            ? qsTr("Delete %1 and Remove It from %2 Game(s)?").arg(
                name).arg(count)
            : qsTr("Delete %1?").arg(name)
        deleteConfirm.open(manager)
    }

    onVisibleChanged: {
        if (visible) {
            message = ""
            manager.reload()
        }
    }

    Connections {
        target: gameModel
        function onRefreshed() {
            if (manager.visible) {
                manager.reload()
            }
        }
    }

    Controls.Label {
        Layout.fillWidth: true
        visible: manager.message !== ""
        wrapMode: Text.WordWrap
        text: manager.message
    }
    Controls.ScrollView {
        objectName: "categoryManagerList"
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        visible: manager.rows.length > 0
        Layout.preferredHeight: Math.min(list.implicitHeight,
            Kirigami.Units.gridUnit * 16)
        clip: true
        Item {
            width: parent.width
            implicitHeight: list.implicitHeight
            ColumnLayout {
                id: list
                width: parent.width
                spacing: Kirigami.Units.smallSpacing
                Repeater {
                    model: manager.rows
                    delegate: RowLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: Kirigami.Units.smallSpacing
                        Kirigami.Icon {
                            source: modelData.icon
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                        }
                        Controls.Label {
                            Layout.fillWidth: true
                            objectName: "categoryManagerName_" + modelData.name
                            text: qsTr("%1 (%2)").arg(modelData.name).arg(modelData.count)
                            elide: Text.ElideRight
                        }
                        Controls.Button {
                            objectName: "categoryEdit_" + modelData.name
                            text: qsTr("Edit")
                            onClicked: manager.editRequested(modelData.name)
                        }
                        Controls.Button {
                            objectName: "categoryRename_" + modelData.name
                            text: qsTr("Rename")
                            onClicked: manager.startRename(modelData.name)
                        }
                        Controls.Button {
                            objectName: "categoryDelete_" + modelData.name
                            text: qsTr("Delete")
                            onClicked: manager.startDelete(modelData.name, modelData.count)
                        }
                    }
                }
            }
        }
    }

    // Windows cannot be ColumnLayout children: this zero-size holder
    // keeps the prompts out of the body layout.
    Item {
        DialogWindow {
            id: renameDialog
            objectName: "categoryRenameDialog"
            title: qsTr("Rename Category")
            width: Kirigami.Units.gridUnit * 24
            Controls.TextField {
                id: renameField
                objectName: "categoryRenameField"
                Layout.fillWidth: true
                onAccepted: renameDialog.accepted()
            }
            onAccepted: {
                manager.message = gameModel.renameCategory(manager.target,
                    renameField.text.trim())
                renameDialog.close()
            }
        }
        ConfirmDialog {
            id: deleteConfirm
            objectName: "categoryManagerDeleteConfirm"
            acceptText: qsTr("Delete")
            onAccepted: {
                manager.message = gameModel.deleteCategory(manager.target)
                deleteConfirm.close()
            }
        }
    }
}
