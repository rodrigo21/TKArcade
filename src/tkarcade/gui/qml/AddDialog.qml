import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import QtQuick.Window
import org.kde.kirigami as Kirigami

// Add game entry point (widgets AddSourceDialog parity): pick the
// source, then run its flow — Steam picker opens settings for the
// AppID, Local chooses a single game (runtime + Profile, then settings)
// or a folder scan (type filters + Profile, then FolderScanDialog).
// Modal window like the rest.
Window {
    id: addGameDialog
    objectName: "addGameDialog"
    title: qsTr("Add Game")
    modality: Qt.WindowModal
    // Widgets AddSourceDialog: a short QDialog sized to its rows and the
    // button box; the Steam list scrolls once it would pass 20 gridUnits.
    readonly property real steamListCap: Kirigami.Units.gridUnit * 20
    // Width follows the widest "name [appid]" so nothing is clipped,
    // capped to 90% of the screen; Local keeps the dialog
    // width the widgets used.
    readonly property real screenCap: screen ? screen.width * 0.9
                                             : Kirigami.Units.gridUnit * 80
    FontMetrics {
        id: addMetrics
        font: Kirigami.Theme.defaultFont
    }
    function contentWidth() {
        var widest = 0
        for (var i = 0; i < steamRows.length; i++) {
            widest = Math.max(widest, addMetrics.advanceWidth(steamRows[i].text))
        }
        for (var j = 0; j < itchRows.length; j++) {
            widest = Math.max(widest, addMetrics.advanceWidth(itchRows[j].text))
        }
        // Radio indicator, padding and the scroll bar.
        return widest + Kirigami.Units.gridUnit * 3
    }
    minimumWidth: Kirigami.Units.gridUnit * 20
    minimumHeight: Kirigami.Units.gridUnit * 8
    width: sourceBox.currentIndex === 2
        ? Kirigami.Units.gridUnit * 26
        : Math.min(screenCap,
                   Math.max(minimumWidth, contentWidth() + body.anchors.margins * 2))
    // The body margins are 12px per side; the old largeSpacing * 2 (8px
    // per side) left the body 8px short and squeezed the Steam list.
    height: Math.max(minimumHeight, body.implicitHeight + body.anchors.margins * 2)
    visible: false
    color: Kirigami.Theme.backgroundColor

    property var page: null
    property var steamRows: []
    property int steamIndex: 0
    property var itchRows: []
    property int itchIndex: 0
    // Values behind runtimeTypeBox, in the same order as its labels.
    readonly property var runtimes: ["native", "umu", "wine"]
    // Local flow: single manual setup vs folder scan; scan kind filters.
    property string localMode: "single"
    property var scanKinds: ["native", "windows"]
    property var profileChoices: []

    function open() {
        transientParent = Controls.ApplicationWindow.window
        gameModel.watchDialogKeys(addGameDialog)
        sourceBox.currentIndex = 0
        runtimeTypeBox.currentIndex = 0
        localMode = "single"
        scanKinds = ["native", "windows"]
        profileChoices = gameModel.globalProfiles()
        profileBox.currentIndex = 0
        loadSteam()
        loadItch()
        visible = true
    }

    function selectedRuntime() {
        var index = runtimeTypeBox.currentIndex
        return (index >= 0 && index < runtimes.length) ? runtimes[index] : "native"
    }

    function selectedProfile() {
        var index = profileBox.currentIndex
        return (index >= 0 && index < profileChoices.length)
            ? profileChoices[index] : "Default"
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
        if (kept.length !== scanKinds.length) {
            scanKinds = kept
        }
    }

    function loadSteam() {
        var rows = gameModel.scanCandidates()
        var fresh = []
        for (var i = 0; i < rows.length; i++) {
            fresh.push({"text": rows[i][1] + " [" + rows[i][0] + "]", "data": rows[i][0]})
        }
        steamRows = fresh
        steamIndex = 0
    }

    function loadItch() {
        var rows = gameModel.itchCandidates()
        var fresh = []
        for (var i = 0; i < rows.length; i++) {
            var row = rows[i]
            var label = row.title
            if (row.problem !== "")
                label = label + " — " + row.problem
            fresh.push({"text": label, "data": row.id, "enabled": row.enabled})
        }
        itchRows = fresh
        itchIndex = 0
    }

    function firstEnabled(rows) {
        for (var i = 0; i < rows.length; i++) {
            if (rows[i].enabled !== false)
                return i
        }
        return -1
    }

    function accept() {
        if (sourceBox.currentIndex === 0) {
            if (steamRows.length === 0) {
                if (page !== null) {
                    page.notify(qsTr("Every Steam Game Is Already Configured."))
                }
                addGameDialog.close()
                return
            }
            var index = steamIndex
            var item = index >= 0 && index < steamRows.length ? steamRows[index] : null
            var appid = item !== null ? item.data : ""
            addGameDialog.close()
            if (appid !== "" && page !== null) {
                page.openGameSettings(appid)
            }
            return
        }
        if (sourceBox.currentIndex === 1) {
            var at = firstEnabled(itchRows)
            if (at < 0) {
                if (page !== null) {
                    var hint = gameModel.itchHint()
                    page.notify(hint !== ""
                        ? hint
                        : qsTr("No Installed itch.io Game Can Be Added."))
                }
                addGameDialog.close()
                return
            }
            var picked = itchIndex >= 0 && itchIndex < itchRows.length
                ? itchRows[itchIndex] : null
            if (picked === null || picked.enabled === false)
                picked = itchRows[at]
            var storeId = picked !== null ? picked.data : ""
            addGameDialog.close()
            if (storeId !== "" && page !== null) {
                page.openItchGameSettings(storeId)
            }
            return
        }
        if (localMode === "scan") {
            if (scanKinds.length === 0) {
                return
            }
            var kinds = scanKinds.slice()
            var profile = selectedProfile()
            addGameDialog.close()
            if (page !== null) {
                page.openFolderScan(kinds, profile)
            }
            return
        }
        addGameDialog.close()
        if (page !== null) {
            page.openNewGameSettings(selectedRuntime(), gameModel.newLocalDraft(selectedProfile()))
        }
    }

    ColumnLayout {
        id: body
        anchors.fill: parent
        // Widgets QDialog layout margin: 12px (Breeze uses 10).
        anchors.margins: Kirigami.Units.smallSpacing * 3
        spacing: Kirigami.Units.smallSpacing
        focus: true
        // Enter hits the default button like the widgets QDialog (an open
        // popup's accept first, else ours); a focused TextArea keeps Return.
        Keys.onReturnPressed: (event) => {
            event.accepted = true
            gameModel.pressDefault(addGameDialog, ["addConfirm"])
        }
        Controls.Label {
            text: qsTr("What Kind of Game Is This?")
        }
        AppComboBox {
            id: sourceBox
            objectName: "addSource"
            Layout.fillWidth: true
            model: [qsTr("Steam Game"), qsTr("itch.io Game"), qsTr("Local Game")]
        }
        ColumnLayout {
            objectName: "addLocalMode"
            visible: sourceBox.currentIndex === 2
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            Controls.RadioButton {
                objectName: "addLocalSingle"
                Layout.fillWidth: true
                text: qsTr("Single Game")
                checked: addGameDialog.localMode === "single"
                onCheckedChanged: {
                    if (checked) {
                        addGameDialog.localMode = "single"
                    }
                }
            }
            Controls.RadioButton {
                objectName: "addLocalScan"
                Layout.fillWidth: true
                text: qsTr("Scan Folder…")
                checked: addGameDialog.localMode === "scan"
                onCheckedChanged: {
                    if (checked) {
                        addGameDialog.localMode = "scan"
                    }
                }
            }
        }
        Controls.Label {
            text: qsTr("Runtime")
            visible: sourceBox.currentIndex === 2 && addGameDialog.localMode === "single"
        }
        AppComboBox {
            id: runtimeTypeBox
            objectName: "addRuntime"
            visible: sourceBox.currentIndex === 2 && addGameDialog.localMode === "single"
            Layout.fillWidth: true
            // Same three choices as Settings, in the same order.
            model: [
                qsTr("Native"),
                qsTr("UMU"),
                qsTr("Wine")
            ]
        }
        Controls.Label {
            text: qsTr("Scan For")
            visible: sourceBox.currentIndex === 2 && addGameDialog.localMode === "scan"
        }
        ColumnLayout {
            objectName: "addScanKinds"
            visible: sourceBox.currentIndex === 2 && addGameDialog.localMode === "scan"
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            Controls.CheckBox {
                objectName: "addScanNative"
                Layout.fillWidth: true
                text: qsTr("Native")
                checked: addGameDialog.hasScanKind("native")
                onCheckedChanged: addGameDialog.setScanKind("native", checked)
            }
            Controls.CheckBox {
                objectName: "addScanWindows"
                Layout.fillWidth: true
                text: qsTr("Windows (.exe)")
                checked: addGameDialog.hasScanKind("windows")
                onCheckedChanged: addGameDialog.setScanKind("windows", checked)
            }
        }
        Controls.Label {
            objectName: "addScanKindWarning"
            visible: sourceBox.currentIndex === 2 && addGameDialog.localMode === "scan"
                     && addGameDialog.scanKinds.length === 0
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            color: Kirigami.Theme.negativeTextColor
            text: qsTr("Choose at Least One Game Type.")
        }
        Controls.Label {
            text: qsTr("Profile:")
            visible: sourceBox.currentIndex === 2
        }
        AppComboBox {
            id: profileBox
            objectName: "addProfile"
            visible: sourceBox.currentIndex === 2
            Layout.fillWidth: true
            model: addGameDialog.profileChoices
        }
        Item {
            id: steamArea
            objectName: "addSteamGame"
            visible: sourceBox.currentIndex === 0
            Layout.fillWidth: true
            Layout.fillHeight: true
            // The implicit height feeds the window binding; the cap keeps
            // a long library scrollable instead of stretching the dialog.
            implicitHeight: Math.min(addGameDialog.steamListCap, steamColumn.implicitHeight)
            Controls.ScrollView {
                anchors.fill: parent
                clip: true
                ColumnLayout {
                    id: steamColumn
                    objectName: "addSteamColumn"
                    width: Math.max(parent.width, implicitWidth)
                    spacing: Kirigami.Units.smallSpacing
                    Repeater {
                        model: addGameDialog.steamRows
                        Controls.RadioButton {
                            required property var modelData
                            required property int index
                            text: modelData.text
                            checked: addGameDialog.steamIndex === index
                            onToggled: {
                                if (checked) {
                                    addGameDialog.steamIndex = index
                                }
                            }
                        }
                    }
                }
            }
        }
        Item {
            id: itchArea
            objectName: "addItchGame"
            visible: sourceBox.currentIndex === 1
            Layout.fillWidth: true
            Layout.fillHeight: true
            implicitHeight: Math.min(addGameDialog.steamListCap, itchColumn.implicitHeight)
            Controls.ScrollView {
                anchors.fill: parent
                clip: true
                ColumnLayout {
                    id: itchColumn
                    objectName: "addItchColumn"
                    width: Math.max(parent.width, implicitWidth)
                    spacing: Kirigami.Units.smallSpacing
                    Repeater {
                        objectName: "addItchRepeater"
                        model: addGameDialog.itchRows
                        Controls.RadioButton {
                            required property var modelData
                            required property int index
                            text: modelData.text
                            enabled: modelData.enabled !== false
                            checked: addGameDialog.itchIndex === index
                            onToggled: {
                                if (checked) {
                                    addGameDialog.itchIndex = index
                                }
                            }
                        }
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Item {
                Layout.fillWidth: true
            }
            Controls.Button {
                objectName: "addConfirm"
                text: qsTr("OK")
                // QDialogButtonBox(Ok | Cancel): accept first, default.
                highlighted: true
                enabled: !(sourceBox.currentIndex === 2
                          && addGameDialog.localMode === "scan"
                          && addGameDialog.scanKinds.length === 0)
                onClicked: addGameDialog.accept()
            }
            Controls.Button {
                objectName: "addCancel"
                text: qsTr("Cancel")
                onClicked: addGameDialog.close()
            }
        }
    }
}
