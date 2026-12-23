import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

// Saved config versions of one game: pick a snapshot, see the unified
// diff against the live config, and restore it (the live config is
// snapshotted first, so a restore is always reversible).
DialogWindow {
    id: historyDialog
    objectName: "configHistoryDialog"
    title: qsTr("Version History")
    width: Kirigami.Units.gridUnit * 42
    height: Kirigami.Units.gridUnit * 28
    acceptVisible: false
    rejectText: qsTr("Close")
    bodyFillHeight: true

    property string appid: ""
    property var rows: []
    property string selected: ""
    property string previewText: ""
    property string message: ""

    function openFor(id, parentWindow) {
        appid = String(id || "")
        selected = ""
        message = ""
        rows = []
        previewText = ""
        reload()
        open(parentWindow)
    }

    function reload() {
        rows = JSON.parse(JSON.stringify(gameModel.configHistory(appid)))
        var stillThere = false
        for (var i = 0; i < rows.length; i++) {
            if (rows[i].name === selected) {
                stillThere = true
                break
            }
        }
        if (!stillThere) {
            selected = rows.length > 0 ? rows[0].name : ""
        }
        loadPreview()
    }

    function loadPreview() {
        previewText = selected === ""
            ? "" : gameModel.configHistoryDiff(appid, selected)
    }

    Controls.Label {
        Layout.fillWidth: true
        visible: historyDialog.rows.length === 0
        wrapMode: Text.WordWrap
        text: qsTr("No Saved Versions.")
    }
    ListView {
        objectName: "historyList"
        visible: historyDialog.rows.length > 0
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(contentHeight, Kirigami.Units.gridUnit * 8)
        clip: true
        model: historyDialog.rows
        delegate: Controls.ItemDelegate {
            required property var modelData
            objectName: "historyRow_" + modelData.name
            width: ListView.view ? ListView.view.width : 0
            highlighted: historyDialog.selected === modelData.name
            text: modelData.when + " · " + modelData.reason + " · " + modelData.bytes + " B"
            onClicked: {
                historyDialog.selected = modelData.name
                historyDialog.loadPreview()
            }
        }
    }
    Controls.ScrollView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        clip: true
        Controls.TextArea {
            objectName: "historyDiff"
            readOnly: true
            selectByMouse: true
            wrapMode: Text.NoWrap
            font.family: "monospace"
            text: historyDialog.previewText
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Controls.Button {
            objectName: "historyRestore"
            text: qsTr("Restore")
            enabled: historyDialog.selected !== ""
            onClicked: {
                var msg = gameModel.restoreConfigVersion(
                    historyDialog.appid, historyDialog.selected)
                historyDialog.message = msg
                historyDialog.reload()
            }
        }
        Controls.Label {
            objectName: "historyMessage"
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: historyDialog.message
        }
    }
}
