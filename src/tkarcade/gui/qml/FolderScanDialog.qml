import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

// Scan a local folder for launchable game files and add the checked ones
// as local games. The walk runs in a worker (folderScanReady) down to the
// chosen recursion depth; candidates with problems or already configured
// paths start unchecked/disabled.
DialogWindow {
    id: scanDialog
    objectName: "folderScanDialog"
    title: qsTr("Scan Folder")
    width: Kirigami.Units.gridUnit * 46
    minimumWidth: Kirigami.Units.gridUnit * 32
    height: Kirigami.Units.gridUnit * 32
    acceptText: qsTr("Add Selected")
    rejectText: qsTr("Cancel")
    acceptEnabled: scanDialog.checked.length > 0 && !scanDialog.scanning
    bodyFillHeight: true

    property var page: null
    property var rows: []
    property var checked: []
    property string hint: ""
    property string message: ""
    property bool scanning: false
    property var scanKinds: ["native", "windows"]
    property var profileChoices: []

    function openFor(parentWindow, kinds, profile) {
        rows = []
        checked = []
        hint = ""
        message = ""
        scanning = false
        depthSpin.value = 2
        scanKinds = (kinds && kinds.length)
            ? kinds.slice() : ["native", "windows"]
        profileChoices = gameModel.globalProfiles()
        var wanted = String(profile || "Default")
        profileBox.currentIndex = Math.max(0, profileChoices.indexOf(wanted))
        open(parentWindow)
    }

    function hasScanKind(kind) {
        return scanKinds.indexOf(kind) >= 0
    }

    function setScanKind(kind, on) {
        var kept = scanKinds.slice()
        var at = kept.indexOf(kind)
        if (on && at < 0) {
            kept.push(kind)
        } else if (!on && at >= 0) {
            kept.splice(at, 1)
        }
        if (kept.length === scanKinds.length) {
            return
        }
        scanKinds = kept
        rows = []
        checked = []
        hint = ""
        message = ""
    }

    function selectedProfile() {
        var index = profileBox.currentIndex
        return (index >= 0 && index < profileChoices.length)
            ? profileChoices[index] : "Default"
    }

    function startScan() {
        var folder = folderField.text.trim()
        if (folder === "") {
            message = qsTr("Choose a Folder First.")
            return
        }
        if (scanKinds.length === 0) {
            message = qsTr("Choose at Least One Game Type.")
            return
        }
        message = ""
        hint = ""
        rows = []
        checked = []
        scanning = true
        var err = gameModel.scanFolder(folder, depthSpin.value, scanKinds.slice())
        if (err !== "") {
            scanning = false
            message = err
        }
    }

    function toggle(path, on) {
        var out = []
        for (var i = 0; i < checked.length; i++) {
            if (checked[i] !== path) {
                out.push(checked[i])
            }
        }
        if (on) {
            out.push(path)
        }
        checked = out
    }

    function selectedRows() {
        var out = []
        for (var i = 0; i < rows.length; i++) {
            if (checked.indexOf(rows[i].path) >= 0) {
                out.push(rows[i])
            }
        }
        return out
    }

    Connections {
        target: gameModel
        function onBrowseFinished(picked) {
            if (scanDialog.visible && picked !== "") {
                folderField.text = picked
            }
        }
        function onFolderScanReady(newRows, newHint) {
            if (!scanDialog.visible) {
                return
            }
            scanDialog.scanning = false
            scanDialog.rows = JSON.parse(JSON.stringify(newRows))
            scanDialog.hint = newHint
            var all = []
            for (var i = 0; i < scanDialog.rows.length; i++) {
                if (scanDialog.rows[i].enabled !== false) {
                    all.push(scanDialog.rows[i].path)
                }
            }
            scanDialog.checked = all
        }
    }

    onAccepted: {
        var msg = gameModel.addScannedGames(
            scanDialog.selectedRows(), scanDialog.selectedProfile())
        if (scanDialog.page !== null && msg !== "") {
            scanDialog.page.notify(msg)
        }
        close()
    }

    RowLayout {
        Layout.fillWidth: true
        Controls.TextField {
            id: folderField
            objectName: "folderScanPath"
            Layout.fillWidth: true
            placeholderText: qsTr("Folder to Scan")
        }
        Controls.Button {
            objectName: "folderScanBrowse"
            text: qsTr("Browse…")
            onClicked: gameModel.pickDir(qsTr("Choose Folder"), qsTr("Select"))
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Controls.Label {
            text: qsTr("Recursion Depth:")
        }
        Controls.SpinBox {
            id: depthSpin
            objectName: "folderScanDepth"
            from: 1
            to: 10
            value: 2
            enabled: !scanDialog.scanning
            Controls.ToolTip.text: qsTr("1 = Only the Chosen Folder; 2 = Plus One Sublevel.")
            Controls.ToolTip.visible: hovered
        }
        Item {
            Layout.fillWidth: true
        }
        Controls.Button {
            objectName: "folderScanStart"
            text: qsTr("Scan")
            enabled: !scanDialog.scanning
            onClicked: scanDialog.startScan()
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Controls.Label {
            text: qsTr("Profile:")
        }
        AppComboBox {
            id: profileBox
            objectName: "folderScanProfile"
            Layout.fillWidth: true
            model: scanDialog.profileChoices
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Controls.Label {
            text: qsTr("Scan For:")
        }
        Controls.CheckBox {
            objectName: "folderScanKindNative"
            Layout.fillWidth: true
            text: qsTr("Native")
            enabled: !scanDialog.scanning
            checked: scanDialog.hasScanKind("native")
            onCheckedChanged: scanDialog.setScanKind("native", checked)
        }
        Controls.CheckBox {
            objectName: "folderScanKindWindows"
            Layout.fillWidth: true
            text: qsTr("Windows (.exe)")
            enabled: !scanDialog.scanning
            checked: scanDialog.hasScanKind("windows")
            onCheckedChanged: scanDialog.setScanKind("windows", checked)
        }
    }
    Controls.Label {
        objectName: "folderScanMessage"
        Layout.fillWidth: true
        visible: text !== ""
        wrapMode: Text.WordWrap
        color: Kirigami.Theme.negativeTextColor
        text: scanDialog.message
    }
    Controls.Label {
        objectName: "folderScanHint"
        Layout.fillWidth: true
        visible: text !== ""
        wrapMode: Text.WordWrap
        opacity: 0.75
        text: scanDialog.scanning ? qsTr("Scanning…") : scanDialog.hint
    }
    Controls.ScrollView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        clip: true
        ColumnLayout {
            width: parent.width
            spacing: Kirigami.Units.smallSpacing
            Repeater {
                model: scanDialog.rows
                delegate: ColumnLayout {
                    id: candidateRow
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.smallSpacing / 2
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Kirigami.Units.smallSpacing
                        Controls.CheckBox {
                            objectName: "folderScanItem_" + candidateRow.index
                            Layout.fillWidth: true
                            enabled: candidateRow.modelData.enabled !== false
                            checked: scanDialog.checked.indexOf(candidateRow.modelData.path) >= 0
                            text: candidateRow.modelData.name + " [" + candidateRow.modelData.runtime + "]"
                            onToggled: scanDialog.toggle(candidateRow.modelData.path, checked)
                        }
                        Controls.Label {
                            Layout.fillWidth: true
                            elide: Text.ElideMiddle
                            font: Kirigami.Theme.smallFont
                            opacity: 0.75
                            text: candidateRow.modelData.path
                        }
                    }
                    Controls.Label {
                        Layout.fillWidth: true
                        visible: candidateRow.modelData.problem !== ""
                            || candidateRow.modelData.already_added === true
                        wrapMode: Text.WordWrap
                        font: Kirigami.Theme.smallFont
                        opacity: 0.75
                        text: candidateRow.modelData.already_added === true
                            ? qsTr("Already Added")
                            : String(candidateRow.modelData.problem || "")
                    }
                }
            }
        }
    }
}
