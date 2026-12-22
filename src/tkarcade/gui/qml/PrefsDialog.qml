import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import QtQuick.Window
import org.kde.kirigami as Kirigami
import org.kde.kirigami.layouts as KirigamiLayouts

// Preferences: a separate modal window like the widgets QDialog
// (resizable, transient on the main window). `open()` keeps the old
// Dialog call sites working; `close()` is the native Window one.
// Five tabs split the old mixing: General, Library, Artwork, Runtime and
// Tray. Runtime keeps its four titled sections. The pages are separate,
// so switching the shell back to a sidebar changes no content.
Window {
    id: prefsDialog
    objectName: "prefsDialog"
    title: qsTr("Preferences")
    modality: Qt.WindowModal
    // The form keeps its 30-grid-unit minimum, the width the widest
    // translated row needs; the tabs add no width above it.
    minimumWidth: Kirigami.Units.gridUnit * 30
    // The height stays fixed like the game dialog: a StackLayout reports
    // its tallest page, so a content-driven height would jump on every
    // page switch.
    minimumHeight: Kirigami.Units.gridUnit * 24
    width: Kirigami.Units.gridUnit * 34
    height: Kirigami.Units.gridUnit * 30
    visible: false
    color: Kirigami.Theme.backgroundColor

    property var values: ({})
    property var loadedValues: ({})
    property string loadedSnapshot: ""
    property var backupInfo: ({"count": 0, "bytes": 0})
    property var cacheInfo: ({})
    property var page: null
    property var langCodes: []
    // The page re-reads display preferences after a successful save: the
    // backdrop and hover preview live in the games page, not this dialog.
    signal saved()
    // The interface catalog is installed before the QML loads, so a
    // language change only applies on the next start.
    signal languageChanged()
    // Runtime archive downloads: one entry per layer, fed by the model
    // signals so the dialog keeps its state across reopenings.
    property var archiveBusy: ({"dxvk": false, "vkd3d": false})
    property var archiveStatus: ({"dxvk": "", "vkd3d": ""})
    property var archiveDirs: gameModel.runtimeArchiveDirs()
    // Which row asked the native picker, so its result lands in one place.
    property string pendingPick: ""
    // Re-encode Existing Artwork: the worker runs one pass at a time.
    property bool reencodeBusy: false
    property string reencodeStatus: ""

    Connections {
        target: gameModel
        function onBrowseFinished(picked) {
            if (prefsDialog.pendingPick === "") {
                return
            }
            if (prefsDialog.pendingPick === "prefixBase" && picked !== "") {
                prefixBaseField.text = picked
                prefsDialog.setPref("prefixBase", picked)
            }
            prefsDialog.pendingPick = ""
        }
    }

    function setArchiveState(kind, busy, message) {
        var busyCopy = {}
        var statusCopy = {}
        for (var k in archiveBusy) {
            busyCopy[k] = archiveBusy[k]
            statusCopy[k] = archiveStatus[k]
        }
        busyCopy[kind] = busy
        statusCopy[kind] = message
        archiveBusy = busyCopy
        archiveStatus = statusCopy
    }

    Connections {
        target: gameModel
        function onArchiveProgress(kind, message) {
            prefsDialog.setArchiveState(kind, true, message)
        }
        function onArchiveFinished(kind, message) {
            prefsDialog.setArchiveState(kind, false, message === "" ? qsTr("Installed.") : message)
        }
        function onArtworkReencoded(message) {
            prefsDialog.reencodeBusy = false
            prefsDialog.reencodeStatus = message
        }
        function onCacheInfoReady(artwork, manual, providers) {
            prefsDialog.cacheInfo = ({ "artwork": artwork, "manual": manual,
                "providers": providers })
        }
    }

    function open() {
        transientParent = Controls.ApplicationWindow.window
        gameModel.watchDialogKeys(prefsDialog)
        markSaved()
        visible = true
    }

    // The Wine/Proton managers persist their keys as they act, not on this
    // dialog's Save; leave them out of the draft comparison.
    function prefsSnapshot() {
        var copy = {}
        for (var k in values) {
            if (k === "wineVersions" || k === "wineDefault"
                    || k === "protonDefault") {
                continue
            }
            copy[k] = values[k]
        }
        return JSON.stringify(copy)
    }

    function markSaved() {
        loadedSnapshot = prefsSnapshot()
        loadedValues = JSON.parse(JSON.stringify(values))
    }

    function hasUnsavedChanges() {
        return prefsSnapshot() !== loadedSnapshot
    }

    function marksPref(key) {
        return JSON.stringify(values[key]) !== JSON.stringify(loadedValues[key])
    }

    function markPref(key, text) {
        return marksPref(key) ? "● " + text : text
    }

    function askCloseDirty() {
        if (prefsUnsavedConfirm.visible) {
            return
        }
        prefsUnsavedConfirm.askUnsaved(prefsDialog)
    }

    function discardAndClose() {
        markSaved()
        close()
    }

    onClosing: function (close) {
        if (!hasUnsavedChanges()) {
            return
        }
        close.accepted = false
        askCloseDirty()
    }

    function saveAndClose() {
        // The Wine manager saves its list on every action; take those
        // keys fresh so Save cannot write stale ones.
        var fresh = gameModel.loadPrefs()
        var oldLanguage = fresh.language ?? "system"
        setPref("wineVersions", fresh.wineVersions ?? "")
        setPref("wineDefault", fresh.wineDefault ?? "")
        setPref("protonDefault", fresh.protonDefault ?? "")
        if (!gameModel.savePrefs(values)) {
            if (page !== null) {
                page.notify(qsTr("Could Not Save Preferences."))
            }
            return false
        }
        var newLanguage = values.language ?? "system"
        markSaved()
        saved()
        close()
        if (newLanguage !== oldLanguage) {
            languageChanged()
        }
        return true
    }

    function load() {
        values = gameModel.loadPrefs()
        archiveBusy = ({"dxvk": false, "vkd3d": false})
        archiveStatus = ({"dxvk": "", "vkd3d": ""})
        reencodeBusy = false
        reencodeStatus = ""
        quickSpin.value = values.trayQuickCount ?? 5
        qualitySpin.value = values.artworkQuality ?? 85
        trashDaysSpin.value = values.trashDays ?? 30
        backupInfo = gameModel.importBackupInfo()
        cacheInfo = gameModel.cacheInfo()
        var opts = gameModel.languageOptions()
        langCodes = []
        var labels = []
        for (var i = 0; i < opts.length; i++) {
            langCodes.push(opts[i][0])
            labels.push(opts[i][1])
        }
        langCombo.model = labels
        var at = langCodes.indexOf(values.language ?? "system")
        langCombo.currentIndex = at >= 0 ? at : 0
        markSaved()
    }

    function setPref(key, value) {
        var copy = {}
        for (var k in values) {
            copy[k] = values[k]
        }
        copy[key] = value
        values = copy
    }

    Shortcut {
        objectName: "prefsSaveShortcut"
        sequence: "Ctrl+S"
        context: Qt.WindowShortcut
        enabled: prefsDialog.visible
        onActivated: prefsDialog.saveAndClose()
    }

    ColumnLayout {
        id: body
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
            gameModel.pressDefault(prefsDialog, ["prefsSave"])
        }
        Controls.TabBar {
            id: tabBar
            objectName: "prefsTabs"
            Layout.fillWidth: true
            Controls.TabButton {
                text: qsTr("General")
            }
            Controls.TabButton {
                text: qsTr("Library")
            }
            Controls.TabButton {
                text: qsTr("Artwork")
            }
            Controls.TabButton {
                text: qsTr("Runtime")
            }
            Controls.TabButton {
                text: qsTr("Tray")
            }
        }
        StackLayout {
            objectName: "prefsStack"
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: tabBar.currentIndex
            Controls.ScrollView {
                clip: true
                objectName: "prefsGeneralScroll"
                Layout.fillWidth: true
                Layout.fillHeight: true
                // ScrollView takes its scrollable size from the content's
                // implicitHeight; a plain Item has none, so sizing the
                // wrapper with `height:` leaves contentHeight at -1 and the
                // content is squeezed into the viewport (nothing scrolls).
                Item {
                    width: parent.width
                    implicitHeight: generalColumn.implicitHeight
                    ColumnLayout {
                        id: generalColumn
                        objectName: "prefsGeneralColumn"
                        width: parent.width
                        spacing: Kirigami.Units.largeSpacing
                        SectionBox {
                            title: prefsDialog.markPref("language", qsTr("Language"))
                            Layout.fillWidth: true
                            AppComboBox {
                                id: langCombo
                                objectName: "prefsLanguage"
                                Layout.fillWidth: true
                                onActivated: (index) => prefsDialog.setPref(
                                    "language", prefsDialog.langCodes[index] || "system")
                                Controls.ToolTip.text: qsTr("Takes Effect on Restart.")
                                Controls.ToolTip.visible: hovered
                            }
                        }
                        SectionBox {
                            title: qsTr("Game Dialogs")
                            Layout.fillWidth: true
                            Controls.CheckBox {
                                objectName: "prefsShowPreview"
                                Layout.fillWidth: true
                                text: prefsDialog.markPref("showPreview", qsTr("Show Launch Command Preview"))
                                checked: prefsDialog.values.showPreview ?? true
                                onClicked: prefsDialog.setPref("showPreview", checked)
                                Controls.ToolTip.text: qsTr("Live Preview Box at the Bottom of Game Dialogs.")
                                Controls.ToolTip.visible: hovered
                            }
                        }
                    }
                }
            }
            Controls.ScrollView {
                clip: true
                objectName: "prefsLibraryScroll"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Item {
                    width: parent.width
                    implicitHeight: libraryColumn.implicitHeight
                    ColumnLayout {
                        id: libraryColumn
                        objectName: "prefsLibraryColumn"
                        width: parent.width
                        spacing: Kirigami.Units.largeSpacing
                        property real labelWidth: prefsLibraryForm.naturalLabelWidth
                        SectionBox {
                            title: qsTr("Library")
                            Layout.fillWidth: true
                            WidgetsFormLayout {
                                id: prefsLibraryForm
                                labelWidth: libraryColumn.labelWidth
                                Layout.fillWidth: true
                                Controls.CheckBox {
                                    objectName: "prefsBackgroundPreview"
                                    text: prefsDialog.markPref("backgroundPreview", qsTr("Background Art in the Info Panel"))
                                    checked: prefsDialog.values.backgroundPreview ?? false
                                    onClicked: prefsDialog.setPref("backgroundPreview", checked)
                                    Controls.ToolTip.text: qsTr("Shows the Selected Game's Background Art Inside the Info Panel.")
                                    Controls.ToolTip.visible: hovered
                                }
                                Controls.CheckBox {
                                    id: backdropCheck
                                    objectName: "prefsLibraryBackdrop"
                                    text: prefsDialog.markPref("libraryBackdrop", qsTr("Background Behind the Library"))
                                    checked: prefsDialog.values.libraryBackdrop ?? false
                                    onClicked: prefsDialog.setPref("libraryBackdrop", checked)
                                    Controls.ToolTip.text: qsTr("Draws the Selected Game's Background Art Behind the Game List.")
                                    Controls.ToolTip.visible: hovered
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "backdropVisibility", qsTr("Visibility:"))
                                    Controls.Slider {
                                        id: backdropSlider
                                        objectName: "prefsBackdropVisibility"
                                        Layout.fillWidth: true
                                        enabled: backdropCheck.checked
                                        from: 10
                                        to: 60
                                        stepSize: 5
                                        value: prefsDialog.values.backdropVisibility ?? 30
                                        onMoved: prefsDialog.setPref("backdropVisibility", Math.round(value))
                                        Controls.ToolTip.text: qsTr("How Strongly the Background Art Shows Through the Theme Dim.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Label {
                                        text: qsTr("%1%").arg(Math.round(backdropSlider.value))
                                    }
                                }
                                Controls.CheckBox {
                                    objectName: "prefsBackdropBold"
                                    text: prefsDialog.markPref("backdropBold", qsTr("Bold Library Text"))
                                    checked: prefsDialog.values.backdropBold ?? false
                                    onClicked: prefsDialog.setPref("backdropBold", checked)
                                    Controls.ToolTip.text: qsTr("Uses a Heavier Font in the List and Cards.")
                                    Controls.ToolTip.visible: hovered
                                }
                                Controls.SpinBox {
                                    id: trashDaysSpin
                                    objectName: "prefsTrashDays"
                                    from: 0
                                    to: 3650
                                    onValueModified: prefsDialog.setPref("trashDays", value)
                                    Controls.ToolTip.text: qsTr("How Long Removed Games Stay Restorable. 0 Deletes Immediately.")
                                    Controls.ToolTip.visible: hovered
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "trashDays", qsTr("Keep Removed Games (Days):"))
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: qsTr("Import Backups:")
                                    Controls.Label {
                                        objectName: "prefsImportBackupsInfo"
                                        Layout.fillWidth: true
                                        elide: Text.ElideRight
                                        text: qsTr("%1 Backup(s) · %2 MB").arg(
                                            prefsDialog.backupInfo.count ?? 0).arg(
                                            ((prefsDialog.backupInfo.bytes ?? 0) / 1048576).toFixed(1))
                                    }
                                    Controls.Button {
                                        objectName: "prefsImportBackupsClear"
                                        text: qsTr("Clear")
                                        enabled: (prefsDialog.backupInfo.count ?? 0) > 0
                                        onClicked: clearBackupsConfirm.open(prefsDialog)
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: qsTr("Caches:")
                                    Controls.Label {
                                        objectName: "prefsCacheInfo"
                                        Layout.fillWidth: true
                                        elide: Text.ElideRight
                                        text: qsTr("Artwork %1 MB · Manual %2 MB · Provider %3 MB").arg(
                                            ((prefsDialog.cacheInfo.artwork ?? 0) / 1048576).toFixed(1)).arg(
                                            ((prefsDialog.cacheInfo.manual ?? 0) / 1048576).toFixed(1)).arg(
                                            ((prefsDialog.cacheInfo.providers ?? 0) / 1048576).toFixed(1))
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "cacheBudgetMb", qsTr("Cache Budget:"))
                                    Controls.CheckBox {
                                        objectName: "prefsCacheBudgetEnabled"
                                        text: qsTr("Limit Cache Size")
                                        checked: (prefsDialog.values.cacheBudgetMb ?? 0) > 0
                                        onClicked: prefsDialog.setPref(
                                            "cacheBudgetMb",
                                            checked ? Math.max(prefsDialog.values.cacheBudgetMb ?? 0, 1024) : 0)
                                        Controls.ToolTip.text: qsTr("Oldest Downloaded Artwork and Provider Entries Are Removed Once the Total Passes the Budget. Manual Artwork Is Never Removed.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.SpinBox {
                                        objectName: "prefsCacheBudgetMb"
                                        enabled: (prefsDialog.values.cacheBudgetMb ?? 0) > 0
                                        from: 0
                                        to: 65536
                                        stepSize: 128
                                        value: prefsDialog.values.cacheBudgetMb ?? 0
                                        onValueModified: prefsDialog.setPref("cacheBudgetMb", value)
                                    }
                                    Controls.Label {
                                        text: qsTr("MB")
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Controls.ScrollView {
                clip: true
                objectName: "prefsArtworkScroll"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Item {
                    width: parent.width
                    implicitHeight: artworkColumn.implicitHeight
                    ColumnLayout {
                        id: artworkColumn
                        objectName: "prefsArtworkColumn"
                        width: parent.width
                        spacing: Kirigami.Units.largeSpacing
                        property real labelWidth: Math.max(
                            prefsArtworkSourceForm.naturalLabelWidth,
                            prefsKeysForm.naturalLabelWidth,
                            prefsStoredForm.naturalLabelWidth)
                        SectionBox {
                            objectName: "prefsArtworkSourceSection"
                            title: qsTr("Artwork Source")
                            Layout.fillWidth: true
                            WidgetsFormLayout {
                                id: prefsArtworkSourceForm
                                labelWidth: artworkColumn.labelWidth
                                Layout.fillWidth: true
                                AppComboBox {
                                    id: artSourceCombo
                                    objectName: "prefsArtworkSource"
                                    Layout.fillWidth: true
                                    model: [
                                        { "text": qsTr("Steam (Official)"), "data": "steam" },
                                        { "text": qsTr("SteamGridDB (Community)"), "data": "sgdb" },
                                        { "text": qsTr("IGDB (Community)"), "data": "igdb" },
                                        { "text": qsTr("VNDB (Visual Novels)"), "data": "vndb" }
                                    ]
                                    textRole: "text"
                                    valueRole: "data"
                                    onActivated: (index) => prefsDialog.setPref(
                                        "artworkSource", model[index].data)
                                    // The form is filled from a property, not by the
                                    // combo itself: a binding keeps the row in step
                                    // with the stored value (and restores itself after
                                    // the user picks another entry).
                                    Binding {
                                        target: artSourceCombo
                                        property: "currentIndex"
                                        value: Math.max(0, ["steam", "sgdb", "igdb", "vndb"].indexOf(
                                            prefsDialog.values.artworkSource ?? "steam"))
                                    }
                                    Controls.ToolTip.text: qsTr("Steam Assets Are the Official Ones; SteamGridDB and IGDB Are Community Artwork. Their Keys Live in the API Keys Section. VNDB Covers Visual Novels and Needs No Key. Fetch Artwork Re-Downloads With the Chosen Source.")
                                    Controls.ToolTip.visible: hovered
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "artworkSource", qsTr("Artwork Source:"))
                                }
                                Controls.CheckBox {
                                    objectName: "prefsHideExplicit"
                                    text: prefsDialog.markPref("hideExplicitArtwork", qsTr("Hide Explicit Artwork"))
                                    checked: prefsDialog.values.hideExplicitArtwork ?? false
                                    onClicked: prefsDialog.setPref("hideExplicitArtwork", checked)
                                    Controls.ToolTip.text: qsTr("Skip the Images VNDB and SteamGridDB Flag as Explicit or Violent. Downloads Only: Artwork Already Stored Stays. IGDB and Steam Offer No Flags.")
                                    Controls.ToolTip.visible: hovered
                                }
                            }
                        }
                        SectionBox {
                            objectName: "prefsApiKeysSection"
                            title: qsTr("API Keys")
                            Layout.fillWidth: true
                            WidgetsFormLayout {
                                id: prefsKeysForm
                                labelWidth: artworkColumn.labelWidth
                                Layout.fillWidth: true
                                Controls.TextField {
                                    objectName: "prefsSgdb"
                                    Layout.fillWidth: true
                                    echoMode: Controls.TextField.Password
                                    placeholderText: qsTr("Free Key from steamgriddb.com")
                                    text: prefsDialog.values.sgdbApiKey ?? ""
                                    onTextChanged: {
                                        if (prefsDialog.values.sgdbApiKey !== text) {
                                            prefsDialog.setPref("sgdbApiKey", text)
                                        }
                                    }
                                    Controls.ToolTip.text: qsTr("SteamGridDB API Key for Community Artwork.")
                                    Controls.ToolTip.visible: hovered
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "sgdbApiKey", qsTr("SteamGridDB Key:"))
                                }
                                Controls.TextField {
                                    objectName: "prefsIgdbClientId"
                                    Layout.fillWidth: true
                                    placeholderText: qsTr("Twitch Application Client ID")
                                    text: prefsDialog.values.igdbClientId ?? ""
                                    onTextChanged: {
                                        if (prefsDialog.values.igdbClientId !== text) {
                                            prefsDialog.setPref("igdbClientId", text)
                                        }
                                    }
                                    Controls.ToolTip.text: qsTr("IGDB Reads a Free Twitch Application: Client ID From dev.twitch.tv, Which Asks for an OAuth Redirect URL; Any Public HTTPS Address Works, This App Never Redirects.")
                                    Controls.ToolTip.visible: hovered
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "igdbClientId", qsTr("IGDB Client ID:"))
                                }
                                Controls.TextField {
                                    objectName: "prefsIgdbClientSecret"
                                    Layout.fillWidth: true
                                    echoMode: Controls.TextField.Password
                                    placeholderText: qsTr("Twitch Application Client Secret")
                                    text: prefsDialog.values.igdbClientSecret ?? ""
                                    onTextChanged: {
                                        if (prefsDialog.values.igdbClientSecret !== text) {
                                            prefsDialog.setPref("igdbClientSecret", text)
                                        }
                                    }
                                    Controls.ToolTip.text: qsTr("IGDB Client Secret: Kept in the Preferences File, Never Sent Anywhere Else.")
                                    Controls.ToolTip.visible: hovered
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "igdbClientSecret", qsTr("IGDB Client Secret:"))
                                }
                            }
                        }
                        SectionBox {
                            objectName: "prefsStoredImagesSection"
                            title: qsTr("Stored Images")
                            Layout.fillWidth: true
                            WidgetsFormLayout {
                                id: prefsStoredForm
                                labelWidth: artworkColumn.labelWidth
                                Layout.fillWidth: true
                                AppComboBox {
                                    id: artworkFormatCombo
                                    objectName: "prefsArtworkFormat"
                                    Layout.fillWidth: true
                                    model: [
                                        { "text": qsTr("Auto (Best Available)"), "data": "auto" },
                                        { "text": qsTr("AVIF"), "data": "avif" },
                                        { "text": qsTr("WebP"), "data": "webp" },
                                        { "text": qsTr("JPEG (No Transparency)"), "data": "jpeg" },
                                        { "text": qsTr("PNG (Lossless)"), "data": "png" }
                                    ]
                                    textRole: "text"
                                    valueRole: "data"
                                    onActivated: (index) => prefsDialog.setPref(
                                        "artworkFormat", model[index].data)
                                    Binding {
                                        target: artworkFormatCombo
                                        property: "currentIndex"
                                        value: Math.max(0, ["auto", "avif", "webp", "jpeg", "png"].indexOf(
                                            prefsDialog.values.artworkFormat ?? "auto"))
                                    }
                                    Controls.ToolTip.text: qsTr("Every Stored Image Is Written in This Format: Pasted URLs, Picked Files, Icons Extracted From .exe Files and Provider Downloads. Auto Prefers AVIF, Then WebP at Quality 90, Then JPEG at 90, Then PNG; Icons Never Use JPEG.")
                                    Controls.ToolTip.visible: hovered
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "artworkFormat", qsTr("Format:"))
                                }
                                Controls.SpinBox {
                                    id: qualitySpin
                                    objectName: "prefsArtworkQuality"
                                    from: 1
                                    to: 100
                                    enabled: (prefsDialog.values.artworkFormat ?? "auto") !== "png"
                                    onValueModified: prefsDialog.setPref("artworkQuality", value)
                                    Controls.ToolTip.text: qsTr("Quality for the Lossy Formats. Auto Uses It for AVIF and Keeps 90 for the WebP/JPEG Fallbacks.")
                                    Controls.ToolTip.visible: hovered
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "artworkQuality", qsTr("Quality:"))
                                }
                                Controls.Label {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 0
                                    wrapMode: Text.WordWrap
                                    opacity: 0.75
                                    text: qsTr("New Artwork: %1").arg(gameModel.artworkFormatDescription(
                                        prefsDialog.values.artworkFormat ?? "auto",
                                        prefsDialog.values.artworkQuality ?? 85))
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: qsTr("Existing Artwork:")
                                    Controls.Button {
                                        objectName: "prefsReencode"
                                        text: qsTr("Re-encode…")
                                        enabled: !prefsDialog.reencodeBusy
                                        onClicked: reencodeConfirm.open(prefsDialog)
                                        Controls.ToolTip.text: qsTr("Rewrite Every Stored Image in the Current Format. The Originals Are Replaced.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Label {
                                        Layout.fillWidth: true
                                        Layout.preferredWidth: 0
                                        wrapMode: Text.WordWrap
                                        opacity: 0.75
                                        text: prefsDialog.reencodeStatus
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Controls.ScrollView {
                clip: true
                objectName: "prefsRuntimeScroll"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Item {
                    width: parent.width
                    implicitHeight: runtimeColumn.implicitHeight
                    ColumnLayout {
                        id: runtimeColumn
                        objectName: "prefsRuntimeColumn"
                        width: parent.width
                        spacing: Kirigami.Units.largeSpacing
                        property real labelWidth: Math.max(
                            prefsPrefixForm.naturalLabelWidth,
                            prefsWineProtonForm.naturalLabelWidth,
                            prefsGraphicsForm.naturalLabelWidth,
                            prefsBrowserForm.naturalLabelWidth,
                            prefsDownloadsForm.naturalLabelWidth)
                        SectionBox {
                            objectName: "prefsPrefixSection"
                            title: qsTr("Prefix")
                            Layout.fillWidth: true
                            WidgetsFormLayout {
                                id: prefsPrefixForm
                                objectName: "prefsPrefixForm"
                                labelWidth: runtimeColumn.labelWidth
                                Layout.fillWidth: true
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "prefixBase", qsTr("Prefix Base:"))
                                    Controls.TextField {
                                        id: prefixBaseField
                                        objectName: "prefsPrefixBase"
                                        Layout.fillWidth: true
                                        placeholderText: qsTr("Default: $XDG_DATA_HOME/tkarcade/prefixes")
                                        text: prefsDialog.values.prefixBase ?? ""
                                        onTextChanged: {
                                            if (prefsDialog.values.prefixBase !== text) {
                                                prefsDialog.setPref("prefixBase", text)
                                            }
                                        }
                                        Controls.ToolTip.text: qsTr("Local Games Use <base>/<Game ID> Unless the Game Overrides the Path.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Button {
                                        objectName: "prefsPrefixBaseBrowse"
                                        text: qsTr("Browse…")
                                        onClicked: {
                                            prefsDialog.pendingPick = "prefixBase"
                                            gameModel.pickDir(qsTr("Prefix Base"), qsTr("Select"))
                                        }
                                    }
                                }
                            }
                        }
                        SectionBox {
                            objectName: "prefsWineProtonSection"
                            title: qsTr("Wine & Proton")
                            Layout.fillWidth: true
                            WidgetsFormLayout {
                                id: prefsWineProtonForm
                                labelWidth: runtimeColumn.labelWidth
                                Layout.fillWidth: true
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    KirigamiLayouts.FormData.label: qsTr("Wine Versions:")
                                    Controls.Label {
                                        objectName: "prefsWineDefault"
                                        Layout.fillWidth: true
                                        elide: Text.ElideRight
                                        text: (prefsDialog.values.wineDefault ?? "") === ""
                                            ? qsTr("Wine From PATH")
                                            : prefsDialog.values.wineDefault
                                        Controls.ToolTip.text: qsTr("New Local Games Use This Build. Manage the List to Add or Remove Installs.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Button {
                                        objectName: "prefsWineManage"
                                        text: qsTr("Manage…")
                                        onClicked: wineVersionsDialog.openFor(prefsDialog)
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    KirigamiLayouts.FormData.label: qsTr("Proton:")
                                    Controls.Label {
                                        objectName: "prefsProtonDefault"
                                        Layout.fillWidth: true
                                        elide: Text.ElideRight
                                        text: (prefsDialog.values.protonDefault ?? "") === ""
                                            ? qsTr("First Installed")
                                            : prefsDialog.values.protonDefault
                                        Controls.ToolTip.text: qsTr("Local Games Preselect This Build. Steam Games Keep Steam's Own Choice.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Button {
                                        objectName: "prefsManageProton"
                                        text: qsTr("Manage…")
                                        onClicked: protonVersionsDialog.openFor(prefsDialog)
                                    }
                                }
                            }
                        }
                        SectionBox {
                            objectName: "prefsGraphicsSection"
                            title: qsTr("Graphics Layers")
                            Layout.fillWidth: true
                            WidgetsFormLayout {
                                id: prefsGraphicsForm
                                labelWidth: runtimeColumn.labelWidth
                                Layout.fillWidth: true
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    KirigamiLayouts.FormData.label: qsTr("DXVK:")
                                    Controls.Label {
                                        objectName: "prefsDxvkDefault"
                                        Layout.fillWidth: true
                                        elide: Text.ElideRight
                                        text: (prefsDialog.values.dxvkDefault ?? "") === ""
                                            ? qsTr("Newest Installed")
                                            : prefsDialog.values.dxvkDefault
                                        Controls.ToolTip.text: qsTr("New Games Preselect This Version. Manage the List to Download or Remove Builds.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Button {
                                        objectName: "prefsManageDxvk"
                                        text: qsTr("Manage Versions…")
                                        onClicked: runtimeManagerDialog.openFor(prefsDialog, "dxvk")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    KirigamiLayouts.FormData.label: qsTr("vkd3d-proton:")
                                    Controls.Label {
                                        objectName: "prefsVkd3dDefault"
                                        Layout.fillWidth: true
                                        elide: Text.ElideRight
                                        text: (prefsDialog.values.vkd3dDefault ?? "") === ""
                                            ? qsTr("Newest Installed")
                                            : prefsDialog.values.vkd3dDefault
                                        Controls.ToolTip.text: qsTr("New Games Preselect This Version. Manage the List to Download or Remove Builds.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Button {
                                        objectName: "prefsManageVkd3d"
                                        text: qsTr("Manage Versions…")
                                        onClicked: runtimeManagerDialog.openFor(prefsDialog, "vkd3d")
                                    }
                                }
                            }
                        }
                        SectionBox {
                            objectName: "prefsWebBrowserSection"
                            title: qsTr("Web Browser")
                            Layout.fillWidth: true
                            WidgetsFormLayout {
                                id: prefsBrowserForm
                                objectName: "prefsBrowserForm"
                                labelWidth: runtimeColumn.labelWidth
                                Layout.fillWidth: true
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "webBrowser", qsTr("Browser:"))
                                    Controls.TextField {
                                        objectName: "prefsWebBrowser"
                                        Layout.fillWidth: true
                                        placeholderText: qsTr("System Opener")
                                        text: prefsDialog.values.webBrowser ?? ""
                                        onTextChanged: {
                                            if (prefsDialog.values.webBrowser !== text) {
                                                prefsDialog.setPref("webBrowser", text)
                                            }
                                        }
                                        Controls.ToolTip.text: qsTr("Command or Path Used to Open HTML Games. Empty Uses the System Opener.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                }
                            }
                        }
                        SectionBox {
                            objectName: "prefsDownloadsSection"
                            title: qsTr("Downloads")
                            Layout.fillWidth: true
                            WidgetsFormLayout {
                                id: prefsDownloadsForm
                                labelWidth: runtimeColumn.labelWidth
                                Layout.fillWidth: true
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "downloadMirror", qsTr("Download Mirror:"))
                                    Controls.TextField {
                                        objectName: "prefsDownloadMirror"
                                        Layout.fillWidth: true
                                        placeholderText: qsTr("Empty Uses GitHub Directly")
                                        text: prefsDialog.values.downloadMirror ?? ""
                                        onTextChanged: {
                                            if (prefsDialog.values.downloadMirror !== text) {
                                                prefsDialog.setPref("downloadMirror", text)
                                            }
                                        }
                                        Controls.ToolTip.text: qsTr("https:// Prefix Prepended to GitHub Download URLs.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Controls.ScrollView {
                clip: true
                objectName: "prefsTrayScroll"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Item {
                    width: parent.width
                    implicitHeight: trayColumn.implicitHeight
                    ColumnLayout {
                        id: trayColumn
                        objectName: "prefsTrayColumn"
                        width: parent.width
                        spacing: Kirigami.Units.largeSpacing
                        property real labelWidth: prefsTrayForm.naturalLabelWidth
                        SectionBox {
                            title: qsTr("Tray")
                            Layout.fillWidth: true
                            WidgetsFormLayout {
                                id: prefsTrayForm
                                labelWidth: trayColumn.labelWidth
                                Layout.fillWidth: true
                                Controls.CheckBox {
                                    id: trayCheck
                                    objectName: "prefsTray"
                                    text: prefsDialog.markPref("trayEnable", qsTr("Enable Status Bar Icon"))
                                    checked: prefsDialog.values.trayEnable ?? false
                                    onClicked: prefsDialog.setPref("trayEnable", checked)
                                    Controls.ToolTip.text: qsTr("Keep TKArcade in the System Tray.")
                                    Controls.ToolTip.visible: hovered
                                }
                                AppComboBox {
                                    objectName: "prefsTrayIcon"
                                    Layout.fillWidth: true
                                    enabled: trayCheck.checked
                                    model: [qsTr("Normal"), qsTr("Monochrome")]
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "trayIcon", qsTr("Tray Icon Style:"))
                                    currentIndex: prefsDialog.values.trayIcon === "mono" ? 1 : 0
                                    onActivated: (index) => prefsDialog.setPref(
                                        "trayIcon", index === 1 ? "mono" : "normal")
                                }
                                Controls.CheckBox {
                                    text: prefsDialog.markPref("minimizeToTray", qsTr("Minimize to Tray"))
                                    enabled: trayCheck.checked
                                    checked: prefsDialog.values.minimizeToTray ?? false
                                    onClicked: prefsDialog.setPref("minimizeToTray", checked)
                                }
                                Controls.CheckBox {
                                    text: prefsDialog.markPref("closeToTray", qsTr("Close to Tray"))
                                    enabled: trayCheck.checked
                                    checked: prefsDialog.values.closeToTray ?? false
                                    onClicked: prefsDialog.setPref("closeToTray", checked)
                                }
                                Controls.CheckBox {
                                    objectName: "prefsCloseToTrayOnGameStart"
                                    text: prefsDialog.markPref("closeToTrayOnGameStart",
                                        qsTr("Close to Tray When a Game Starts"))
                                    enabled: trayCheck.checked
                                    checked: prefsDialog.values.closeToTrayOnGameStart ?? false
                                    onClicked: prefsDialog.setPref(
                                        "closeToTrayOnGameStart", checked)
                                }
                                Controls.CheckBox {
                                    id: quickCheck
                                    text: prefsDialog.markPref("trayQuickLaunch",
                                        qsTr("Show Recent Games in Tray Menu"))
                                    enabled: trayCheck.checked
                                    checked: prefsDialog.values.trayQuickLaunch ?? false
                                    onClicked: prefsDialog.setPref("trayQuickLaunch", checked)
                                    Controls.ToolTip.text: qsTr("Launch Recent Games Through Steam (steam:// URL).")
                                    Controls.ToolTip.visible: hovered
                                }
                                Controls.SpinBox {
                                    id: quickSpin
                                    objectName: "prefsQuickCount"
                                    from: 1
                                    to: 10
                                    enabled: trayCheck.checked && quickCheck.checked
                                    onValueModified: prefsDialog.setPref("trayQuickCount", value)
                                    Controls.ToolTip.text: qsTr("How Many Recent Games to List.")
                                    Controls.ToolTip.visible: hovered
                                    KirigamiLayouts.FormData.label: prefsDialog.markPref(
                                        "trayQuickCount", qsTr("Recent Games:"))
                                }
                            }
                        }
                    }
                }
            }
        }
        RowLayout {
            id: footer
            Layout.fillWidth: true
            Item {
                Layout.fillWidth: true
            }
            Controls.Button {
                objectName: "prefsSave"
                text: qsTr("Save")
                // QDialogButtonBox(Save | Cancel): accept first, default.
                highlighted: true
                onClicked: prefsDialog.saveAndClose()
            }
            Controls.Button {
                objectName: "prefsCancel"
                text: qsTr("Cancel")
                onClicked: prefsDialog.close()
            }
        }
    }

    RuntimeManagerDialog {
        id: runtimeManagerDialog
    }

    ProtonVersionsDialog {
        id: protonVersionsDialog
        onListChanged: {
            var fresh = gameModel.loadPrefs()
            prefsDialog.setPref("protonDefault", fresh.protonDefault ?? "")
        }
    }

    WineVersionsDialog {
        id: wineVersionsDialog
        onListChanged: {
            var fresh = gameModel.loadPrefs()
            prefsDialog.setPref("wineVersions", fresh.wineVersions ?? "")
            prefsDialog.setPref("wineDefault", fresh.wineDefault ?? "")
        }
    }

    ConfirmDialog {
        id: clearBackupsConfirm
        title: qsTr("Clear Import Backups")
        question: qsTr("Delete Every Automatic Pre-Import Backup? This Cannot Be Undone.")
        acceptText: qsTr("Clear")
        onAccepted: {
            var n = gameModel.clearImportBackups()
            prefsDialog.backupInfo = gameModel.importBackupInfo()
            if (page !== null) {
                page.notify(qsTr("Cleared %1 Backup(s).").arg(n))
            }
            clearBackupsConfirm.close()
        }
    }

    ConfirmDialog {
        id: reencodeConfirm
        title: qsTr("Re-encode Artwork")
        question: qsTr("Rewrite Every Stored Artwork Image as %1?").arg(
            gameModel.artworkFormatDescription(
                prefsDialog.values.artworkFormat ?? "auto",
                prefsDialog.values.artworkQuality ?? 85))
        detail: qsTr("The Originals Are Replaced by Lossy Copies and Cannot Be Restored, and the Current Preferences Are Saved First. Manual Images Can Be Picked Again; Downloaded Art Comes Back With Fetch Artwork.")
        acceptText: qsTr("Re-encode")
        onAccepted: {
            if (!gameModel.savePrefs(prefsDialog.values)) {
                if (page !== null) {
                    page.notify(qsTr("Could Not Save Preferences."))
                }
                return
            }
            prefsDialog.saved()
            prefsDialog.markSaved()
            prefsDialog.reencodeBusy = true
            prefsDialog.reencodeStatus = qsTr("Re-encoding Artwork…")
            gameModel.reencodeArtwork()
        }
    }

    ConfirmDialog {
        id: prefsUnsavedConfirm
        objectName: "prefsUnsavedConfirm"
        onSaved: {
            prefsUnsavedConfirm.close()
            prefsDialog.saveAndClose()
        }
        onAccepted: {
            prefsUnsavedConfirm.close()
            prefsDialog.discardAndClose()
        }
    }
}
