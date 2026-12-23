import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

// Add several unconfigured Steam games at once: every detected game not
// yet in the library is listed with a checkbox and added with the Global
// Defaults template on accept.
DialogWindow {
    id: batchDialog
    objectName: "steamBatchDialog"
    title: qsTr("Add Steam Games")
    width: Kirigami.Units.gridUnit * 34
    height: Kirigami.Units.gridUnit * 30
    acceptText: qsTr("Add Selected")
    rejectText: qsTr("Cancel")
    acceptEnabled: batchDialog.checked.length > 0
    bodyFillHeight: true

    property var page: null
    property var rows: []
    property var checked: []

    function openFor(parentWindow) {
        var raw = gameModel.scanCandidates()
        var fresh = []
        var all = []
        for (var i = 0; i < raw.length; i++) {
            fresh.push({"id": raw[i][0], "label": raw[i][1] + " [" + raw[i][0] + "]"})
            all.push(raw[i][0])
        }
        rows = fresh
        checked = all
        open(parentWindow)
    }

    function toggle(id, on) {
        var out = []
        for (var i = 0; i < checked.length; i++) {
            if (checked[i] !== id) {
                out.push(checked[i])
            }
        }
        if (on) {
            out.push(id)
        }
        checked = out
    }

    Controls.Label {
        Layout.fillWidth: true
        visible: batchDialog.rows.length === 0
        wrapMode: Text.WordWrap
        text: qsTr("Every Steam Game Is Already Configured.")
    }
    Controls.ScrollView {
        visible: batchDialog.rows.length > 0
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        clip: true
        ColumnLayout {
            width: parent.width
            spacing: Kirigami.Units.smallSpacing
            Repeater {
                model: batchDialog.rows
                Controls.CheckBox {
                    required property var modelData
                    objectName: "steamBatch_" + modelData.id
                    Layout.fillWidth: true
                    text: modelData.label
                    checked: batchDialog.checked.indexOf(modelData.id) >= 0
                    onToggled: batchDialog.toggle(modelData.id, checked)
                }
            }
        }
    }
    onAccepted: {
        var msg = gameModel.addSteamGames(batchDialog.checked)
        if (batchDialog.page !== null && msg !== "") {
            batchDialog.page.notify(msg)
        }
        close()
    }
}
