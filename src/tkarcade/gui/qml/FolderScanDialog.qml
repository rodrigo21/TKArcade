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
    property real measuredNameWidth: 0
    property real measuredStatusWidth: 0
    property real measuredPathHeaderWidth: 0

    function openFor(parentWindow) {
        rows = []
        checked = []
        hint = ""
        message = ""
        scanning = false
        depthSpin.value = 2
        scanKinds = ["native", "windows"]
        profileChoices = gameModel.globalProfiles()
        profileBox.currentIndex = 0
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

    function measureLabel(sizer, text) {
        sizer.text = String(text || "")
        return sizer.implicitWidth
    }

    function measureHeader(text) {
        return measureLabel(headerSizer, text)
    }

    function updateColumnWidths() {
        var spacing = Kirigami.Units.smallSpacing
        var icon = Kirigami.Units.iconSizes.small
        var nameW = measureHeader(qsTr("Game"))
        var statusW = measureHeader(qsTr("Status"))
        var pathHeaderW = measureHeader(qsTr("Executable Path"))
        for (var i = 0; i < rows.length; i++) {
            var row = rows[i]
            nameSizer.text = row.name + " [" + row.runtime + "]"
            nameW = Math.max(nameW, nameSizer.implicitWidth)
            if (row.already_added === true) {
                statusW = Math.max(statusW,
                    measureLabel(statusSizer, qsTr("In Library")) + spacing + icon)
            } else if (row.problem) {
                statusW = Math.max(statusW,
                    measureLabel(smallStatusSizer, String(row.problem)))
            }
            if (row.folder_duplicate === true) {
                statusW = Math.max(statusW,
                    measureLabel(smallStatusSizer, qsTr("Possible Duplicate"))
                        + spacing + icon)
            }
        }
        measuredNameWidth = Math.ceil(nameW)
        measuredStatusWidth = Math.ceil(statusW)
        measuredPathHeaderWidth = Math.ceil(pathHeaderW)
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
                var row = scanDialog.rows[i]
                if (row.enabled !== false && row.folder_duplicate !== true) {
                    all.push(row.path)
                }
            }
            scanDialog.checked = all
            scanDialog.updateColumnWidths()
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
        id: scanScroll
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        clip: true
        contentWidth: availableWidth
        ColumnLayout {
            id: listColumn
            objectName: "folderScanList"
            width: scanScroll.availableWidth
            spacing: Kirigami.Units.smallSpacing
            readonly property real availableWidth: Math.max(0, width - 2 * spacing)
            readonly property real maxNameWidth: availableWidth * 0.4
            readonly property real maxStatusWidth: availableWidth * 0.35
            readonly property real nameColumnWidth: Math.min(
                scanDialog.measuredNameWidth, maxNameWidth)
            readonly property real statusColumnWidth: Math.min(
                scanDialog.measuredStatusWidth, maxStatusWidth)
            readonly property real pathColumnWidth: Math.max(
                scanDialog.measuredPathHeaderWidth,
                availableWidth - nameColumnWidth - statusColumnWidth)

            RowLayout {
                objectName: "folderScanHeader"
                visible: scanDialog.rows.length > 0
                Layout.fillWidth: true
                spacing: listColumn.spacing
                Controls.Label {
                    objectName: "folderScanHeaderGame"
                    Layout.preferredWidth: listColumn.nameColumnWidth
                    Layout.maximumWidth: listColumn.nameColumnWidth
                    font.bold: true
                    opacity: 0.75
                    elide: Text.ElideRight
                    text: qsTr("Game")
                }
                Controls.Label {
                    objectName: "folderScanHeaderStatus"
                    Layout.preferredWidth: listColumn.statusColumnWidth
                    Layout.maximumWidth: listColumn.statusColumnWidth
                    font.bold: true
                    opacity: 0.75
                    elide: Text.ElideRight
                    text: qsTr("Status")
                }
                Controls.Label {
                    objectName: "folderScanHeaderPath"
                    Layout.preferredWidth: listColumn.pathColumnWidth
                    Layout.maximumWidth: listColumn.pathColumnWidth
                    font.bold: true
                    opacity: 0.75
                    elide: Text.ElideRight
                    text: qsTr("Executable Path")
                }
            }
            Repeater {
                model: scanDialog.rows
                delegate: RowLayout {
                    id: candidateRow
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    spacing: listColumn.spacing
                    Controls.CheckBox {
                        objectName: "folderScanItem_" + candidateRow.index
                        Layout.fillWidth: true
                        Layout.preferredWidth: listColumn.nameColumnWidth
                        Layout.maximumWidth: listColumn.nameColumnWidth
                        Layout.minimumWidth: 0
                        enabled: candidateRow.modelData.enabled !== false
                        checked: scanDialog.checked.indexOf(candidateRow.modelData.path) >= 0
                        text: candidateRow.modelData.name + " [" + candidateRow.modelData.runtime + "]"
                        onToggled: scanDialog.toggle(candidateRow.modelData.path, checked)
                    }
                    ColumnLayout {
                        objectName: "folderScanStatus_" + candidateRow.index
                        Layout.preferredWidth: listColumn.statusColumnWidth
                        Layout.maximumWidth: listColumn.statusColumnWidth
                        Layout.minimumWidth: 0
                        spacing: Kirigami.Units.smallSpacing / 2
                        RowLayout {
                            visible: candidateRow.modelData.already_added === true
                            Layout.fillWidth: true
                            spacing: Kirigami.Units.smallSpacing
                            Controls.Label {
                                objectName: "folderScanExisting_" + candidateRow.index
                                visible: candidateRow.modelData.already_added === true
                                text: qsTr("In Library")
                                opacity: 0.7
                            }
                            Kirigami.Icon {
                                objectName: "folderScanExistingIcon_" + candidateRow.index
                                visible: candidateRow.modelData.already_added === true
                                source: gameModel.iconName(["dialog-information", "dialog-warning"])
                                color: Kirigami.Theme.textColor
                                opacity: 0.7
                                Layout.alignment: Qt.AlignVCenter
                                Layout.preferredWidth: Kirigami.Units.iconSizes.small
                                Layout.preferredHeight: Kirigami.Units.iconSizes.small
                                Layout.minimumWidth: Kirigami.Units.iconSizes.small
                                Layout.minimumHeight: Kirigami.Units.iconSizes.small
                                HoverHandler {
                                    id: candidateHover
                                }
                                Controls.ToolTip {
                                    visible: candidateHover.hovered
                                    text: qsTr("Already in the Library as %1").arg(
                                        String(candidateRow.modelData.already_as || ""))
                                }
                            }
                        }
                        Controls.Label {
                            objectName: "folderScanProblem_" + candidateRow.index
                            visible: candidateRow.modelData.already_added !== true
                                && candidateRow.modelData.problem !== ""
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            font: Kirigami.Theme.smallFont
                            opacity: 0.75
                            text: String(candidateRow.modelData.problem || "")
                        }
                        RowLayout {
                            objectName: "folderScanDuplicate_" + candidateRow.index
                            visible: candidateRow.modelData.folder_duplicate === true
                            Layout.fillWidth: true
                            spacing: Kirigami.Units.smallSpacing
                            Kirigami.Icon {
                                visible: candidateRow.modelData.folder_duplicate === true
                                source: gameModel.iconName(["dialog-warning", "dialog-information"])
                                color: Kirigami.Theme.neutralTextColor
                                Layout.alignment: Qt.AlignVCenter
                                Layout.preferredWidth: Kirigami.Units.iconSizes.small
                                Layout.preferredHeight: Kirigami.Units.iconSizes.small
                                Layout.minimumWidth: Kirigami.Units.iconSizes.small
                                Layout.minimumHeight: Kirigami.Units.iconSizes.small
                                HoverHandler {
                                    id: duplicateHover
                                }
                                Controls.ToolTip {
                                    visible: duplicateHover.hovered
                                    text: qsTr("Another Executable for This Game Is in This Folder.")
                                }
                            }
                            Controls.Label {
                                objectName: "folderScanDuplicateLabel_" + candidateRow.index
                                visible: candidateRow.modelData.folder_duplicate === true
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                font: Kirigami.Theme.smallFont
                                opacity: 0.75
                                text: qsTr("Possible Duplicate")
                            }
                        }
                    }
                    Controls.Label {
                        objectName: "folderScanPath_" + candidateRow.index
                        Layout.preferredWidth: listColumn.pathColumnWidth
                        Layout.maximumWidth: listColumn.pathColumnWidth
                        Layout.minimumWidth: 0
                        elide: Text.ElideMiddle
                        font: Kirigami.Theme.smallFont
                        opacity: 0.75
                        text: candidateRow.modelData.path
                    }
                }
            }
        }
    }

    Controls.CheckBox {
        id: nameSizer
        visible: false
    }

    Controls.Label {
        id: headerSizer
        visible: false
        font.bold: true
    }

    Controls.Label {
        id: statusSizer
        visible: false
    }

    Controls.Label {
        id: smallStatusSizer
        visible: false
        font: Kirigami.Theme.smallFont
    }
}
