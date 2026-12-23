import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import QtQuick.Window
import org.kde.kirigami as Kirigami
import org.kde.kirigami.layouts as KirigamiLayouts

// Per-game settings window (widgets GameDialog parity, tab by tab:
// General and Notes first, the rest follow). A separate modal window
// like the widgets QDialog (resizable, centered on the main window via
// transientParent) — never embedded in the pageStack, never a popup;
// the text prompt below replaces QInputDialog for profile names.
Window {
    id: gameSettings
    objectName: "gameSettings"
    title: defaultsMode
        ? qsTr("Profiles — %1").arg(profileName || "Default")
        : (editAppid === ""
            ? qsTr("Add Game")
            : (loadedName !== ""
                ? qsTr("Game Settings — %1 (%2)").arg(loadedName).arg(editAppid)
                : qsTr("Game Settings (%1)").arg(editAppid)))
    modality: Qt.NonModal
    // The footer buttons must fit at minimum width (launch mode adds
    // Launch and Save & Launch); the 6 covers the ColumnLayout's 3-unit
    // margins on both sides.
    minimumWidth: Math.max(Kirigami.Units.gridUnit * 37,
        footerRow.implicitWidth + Kirigami.Units.smallSpacing * 6)
    minimumHeight: Kirigami.Units.gridUnit * 30
    // Fallback size until `fitToScreen` runs on open (a Window has no
    // screen when its bindings are first evaluated).
    width: Kirigami.Units.gridUnit * 42
    height: Kirigami.Units.gridUnit * 44
    visible: false
    color: Kirigami.Theme.backgroundColor

    property string editAppid: ""
    property bool defaultsMode: false
    // The Profiles window: defaultsMode edits the named preset instead of
    // the Default template. Default keeps the launch-only field set.
    property bool profileMode: false
    property string profileName: "Default"
    property var profileChoices: []

    // Ask the shell to open Apply Profile for this game.
    signal applyProfileRequested(string appid)
    // Name shown in the window title (widgets GameDialog set it once from
    // the Steam name / config name), not the live field text.
    property string loadedName: ""
    // Standalone CLI editor (gui/edit.py): the widgets GameDialog ran with
    // launch_mode/can_launch and offered Launch and Save & Launch.
    property bool launchMode: false
    property bool canLaunch: true
    // First-run prompt (gui/edit.py --first-run): open on this tab with the
    // runtime inferred from the launch command already selected.
    property int initialTab: 0
    property string preselectRuntime: ""
    // Tile position among the open settings windows (see tileRect).
    property int slotIndex: 0
    property int slotCount: 1
    // Bottom blocks, persisted in the preferences like the widgets
    // preview flag (toggled from their centered title checkboxes). They
    // start collapsed: reference material, not editing space.
    property bool previewVisible: false
    property bool depStatusVisible: false
    // The profile bar is a whole-config preset strip; a game may hide it
    // from the footer, and the choice persists like the two blocks above.
    // ProtonDB is a read-only badge on Details; the cache is global and
    // keyed by the game ID, and a double-click opens the page like the
    // library tier cell. A local game links its Steam store page in
    // [metadata] steam_appid, kept apart from the artwork source AppID.
    property string protonDBTier: ""
    property string protonDBBg: ""
    property string protonDBFg: ""
    // Search Data runs off-thread; its window owns the status line and the
    // candidate list.
    property bool searchBusy: false
    property string searchStatus: ""
    // Manual Ludusavi backup/restore (Saves section, System tab).
    property bool savesBusy: false
    property string savesMessage: ""
    // Provider the window reads from: steam, vndb or igdb.
    property string searchSource: ""
    // Preview rows for the provider answer: {key, field, list, locked} plus
    // {currentItems, newItems} (lists, one {"name", "checked"} per value) or
    // {current, next, choice} (scalars). Apply is the only writer, into the
    // fields; Save still writes the config.
    property var metadataRows: []
    // Provider page links from the last answer, appended to the Links
    // rows on Apply (by url; manual rows stay put). Not a preview row.
    property var pendingLinks: []
    // Title-search candidates the window lists: [{"id", "name"}].
    property var searchCandidates: []
    // VNDB releases under the identity: the fetched rows, the draft pick,
    // the language filter and the id the rows belong to.
    property var releaseRows: []
    property string releaseDraft: ""
    property string releaseFor: ""
    property bool releaseLoading: false
    property string languageFilter: ""
    // The opening lookup of a known Steam AppID falls back to a store
    // title search once when the store answers nothing.
    property bool steamAutoName: false
    // A Steam game derives its AppID; a local game links one in the field.
    // With an AppID there is nothing to find, so the query row stays out.
    readonly property bool steamIdentity: (fields.is_steam || false)
        || steamAppIdField.text.trim() !== ""
    // The Steam link search stays reachable even when an AppID is set: the
    // Details find button forces the query row.
    property bool searchQueryForced: false
    readonly property bool searchQueryVisible: searchQueryForced
        || !(searchSource === "steam" && steamIdentity)
    // Age ratings are a fixed-board checklist, stored as a list.
    property var ageRatings: []
    // Tags: editable on Details and distinct from the categories. The
    // picker edits the list; Save persists it, and Download Metadata fills
    // it in its preview like any other row.
    property var onlineTagList: []
    property string onlineTags: ""
    // [metadata] locked split into field names: a locked field is never
    // written by Download Metadata, even with the replace switch on.
    property var lockedFields: []
    // Identity edit locks: the fields listed here are UNLOCKED. An empty
    // list keeps the Game ID and the Game Name locked (the default).
    property var unlockedFields: []
    readonly property var editLockableFields: ["id", "name"]
    // Keys that carry a LockButton, mirroring config.LOCKABLE_FIELDS.
    readonly property var lockableFields: [
        "description", "developer", "publisher", "genre", "series",
        "age_ratings", "region", "status", "tag", "tags", "version", "date"
    ]
    readonly property bool allLocked: {
        for (var i = 0; i < lockableFields.length; i++) {
            if (lockedFields.indexOf(lockableFields[i]) < 0) {
                return false
            }
        }
        return true
    }
    // Wine/Proton only mean something for a Steam id (or the defaults
    // template): a local game has no compatdata prefix to edit.
    readonly property bool wineAvailable: (defaultsMode && !profileMode)
        || ((fields.is_steam || false) && editAppid !== "")
    // Local prefix applicability mirrors contextActions(): native has none.
    readonly property bool localWindowsRuntime: !wineAvailable
        && runtimeKind() !== "native" && runtimeKind() !== ""

    // Outcome of a closing action, for that standalone editor only:
    // "saved" | "launch" | "cancelled". The shell ignores it (no listener).
    signal finished(string outcome)
    property string lastLoaded: ""
    property string pendingProfile: ""
    property string pendingName: ""
    property string confirmPurpose: ""
    // Downgrade gate (widgets _newer_version): the source on screen was
    // written by a newer TKArcade, so Save/Reset ask first. pendingGate
    // remembers which action to retry once the user accepts.
    property bool newerVersion: false
    property string pendingGate: ""
    property string pendingBrowse: ""
    property bool audioSinksLoaded: false
    property var wineToolsData: []
    property var fields: ({})
    // Local Windows runtime (wine/umu) choices and graphics-layer status.
    property var protonChoices: []
    // Wine manager list: index 0 is the global default, the last is Custom.
    property var wineVersionNames: []
    property var wineVersionLabels: []
    property string wineDefaultName: ""
    // Friendly prefix-name picker (local Windows games).
    property var prefixChoices: []
    property string prefixHint: ""
    property string prefixSizeText: ""
    property string installSizeText: ""
    // The prefix path the dialog shows; Create acts on this one, not on
    // the saved config (the field may hold unsaved edits).
    property string prefixTarget: ""
    // The resolved prefix directory is on disk. Open/Clear… only make
    // sense then, and a local game using the default base has a prefix
    // even with an empty field.
    property bool prefixExists: false
    // Winetricks verbs: the prefix log (read-only) against the field, and
    // the `winetricks list-all` rows behind the picker.
    property var verbStatus: ({})
    property var verbCatalog: []
    property var verbFiltered: []
    property bool verbsLoading: false
    property var gfxInfo: ({})
    property string gfxStatus: ""
    property string gfxDxvkChoice: ""
    property string gfxVkd3dChoice: ""
    property string errorText: ""
    property string pendingPrompt: "" // "saveAs" | "clone" | ""
    property var dmodeModel: [{"text": "", "data": ""}]
    property string dmodeCurrent: ""
    property string pendingArg: ""
    // Last Fetch Artwork outcome. It outranks the computed status until
    // the next action, because the background refresh lands right after
    // and would otherwise replace "Artwork Downloaded" with the disk
    // state of the moment before the download.
    property string artResult: ""
    property string artIconPath: ""
    property string artCoverPath: ""
    property string artBannerPath: ""
    property string artBackgroundPath: ""
    // The art the views actually use for each kind, as a file:// URL, and
    // the token naming where it came from. Refreshed with the status line
    // below them (open, pick, fetch, clear).
    property string artPreviewIcon: ""
    property string artPreviewCover: ""
    property string artPreviewBanner: ""
    property string artPreviewBackground: ""
    property string artOriginIcon: ""
    property string artOriginCover: ""
    property string artOriginBanner: ""
    property string artOriginBackground: ""
    // Kind of the URL prompt currently open.
    property string artUrlKind: ""
    // Identity and source behind the open chooser: the confirm writes
    // them back and fills the kinds the source cannot serve.
    property string artGalleryProvider: ""
    property string artGalleryIgdb: ""
    property string artGalleryVndb: ""
    property string artGalleryGame: ""
    // One width for every button in the Artwork section (and the matching
    // spacer on the rows with fewer buttons), so the fields line up in a
    // column instead of each button taking its own text width.
    readonly property real artButtonWidth: Kirigami.Units.gridUnit * 6
    // Same column for the Runtime tab's two left-hand sections (Runtime
    // and Prefix): the style floors a button at 80 px, so without this the
    // only one following its label is "Winetricks…"/"Protontricks…" (86).
    readonly property real runtimeButtonWidth: Kirigami.Units.gridUnit * 6
    property string pendingPreset: ""
    property string ptLogDir: ""
    property var page: null
    // JSON of the draft the preview was built from (see
    // refreshPreviewIfStale); "" until the first refresh.
    property string previewSnapshot: ""
    // Clean draft baseline for the dirty check and changed-field markers.
    property var loadedValues: ({})
    property string changedSnapshot: ""
    property var changedFields: ({})
    // Widgets _is_dark_theme: the status marks pick their palette from it.
    readonly property bool statusDark: Kirigami.Theme.backgroundColor.hslLightness < 0.5

    // Enter in the settings body hits Save (the window-level route lives in
    // the Python key filter, gui/model.py). Each prompt is a separate window
    // (DialogWindow.qml) and handles Enter on its own accept button.

    // Half the usable screen wide, the whole usable height tall (the
    // panel/taskbar is out), centered: seven tabs and the artwork previews
    // no longer fit a small fixed window. Called on open, when the window
    // knows its screen.
    // One centered half-screen window; two split the work area left/right
    // when both fit; more (or a narrow screen) cascade. Returns
    // [x, y, width, height] relative to the usable area.
    function tileRect(aw, ah, index, count) {
        var minW = minimumWidth
        var minH = minimumHeight
        if (count <= 1) {
            var w = Math.max(minW, Math.round(aw / 2))
            var h = Math.max(minH, ah)
            return [Math.round((aw - w) / 2), Math.round((ah - h) / 2), w, h]
        }
        if (count === 2 && aw >= minW * 2) {
            var half = Math.floor(aw / 2)
            return [index === 0 ? 0 : aw - half, 0, half, Math.max(minH, ah)]
        }
        var cw = Math.max(minW, Math.round(aw / 2))
        var ch = Math.max(minH, ah)
        var offset = Kirigami.Units.gridUnit * 2
        if (count === 2) {
            return [
                Math.min(Math.round((aw - cw) / 2) + index * offset,
                    Math.max(0, aw - cw)),
                Math.round((ah - ch) / 2),
                cw,
                ch
            ]
        }
        return [
            Math.min(index * offset, Math.max(0, aw - cw)),
            Math.min(index * offset, Math.max(0, ah - ch)),
            cw,
            ch
        ]
    }

    function fitToScreen() {
        // The Screen attached property, not gameSettings.screen: the
        // window has no screen yet when the open path runs, and the
        // work area (panel/taskbar excluded) only exists there.
        var aw = Screen.availableWidth > 0 ? Screen.availableWidth : Screen.width
        var ah = Screen.availableHeight > 0 ? Screen.availableHeight : Screen.height
        var rect = tileRect(aw, ah, slotIndex, slotCount)
        width = rect[2]
        height = rect[3]
        x = Screen.virtualX + rect[0]
        y = Screen.virtualY + rect[1]
    }

    function openFor(appid) {
        editAppid = appid
        defaultsMode = false
        reload()
        errorText = ""
        tabBar.currentIndex = initialTab
        gameModel.watchDialogKeys(gameSettings)
        fitToScreen()
        visible = true
        // Re-run once mapped: the work area is only known after the
        // window lands on a screen.
        Qt.callLater(fitToScreen)
    }

    function openNew(runtimeType, draft) {
        editAppid = ""
        defaultsMode = false
        // A new Local game starts from the Global Defaults template (or the
        // profile-seeded draft the Add dialog passes), like every game
        // without its own file does at launch.
        fields = draft ? draft : gameModel.loadDefaults()
        // The Add dialog preselects the local runtime; empty leaves the
        // native default that pushToControls already applies.
        if (runtimeType)
            fields.runtime_type = runtimeType
        pushToControls()
        markClean()
        errorText = ""
        tabBar.currentIndex = 0
        gameModel.watchDialogKeys(gameSettings)
        fitToScreen()
        visible = true
        // Re-run once mapped: the work area is only known after the
        // window lands on a screen.
        Qt.callLater(fitToScreen)
    }

    function openProfiles(name) {
        name = name || "Default"
        profileChoices = gameModel.globalProfiles()
        if (profileChoices.indexOf(name) < 0) {
            name = "Default"
        }
        profileName = name
        profileMode = name !== "Default"
        defaultsMode = true
        editAppid = ""
        fields = gameModel.loadProfileEditor(name)
        pushToControls()
        profilesBox.currentIndex = Math.max(0, profileChoices.indexOf(name))
        markClean()
        refreshNewerFlag()
        errorText = ""
        // Details first: the profile's shared Details fields are the opener.
        tabBar.currentIndex = 0
        gameModel.watchDialogKeys(gameSettings)
        fitToScreen()
        visible = true
        Qt.callLater(fitToScreen)
    }

    function openDefaults() {
        openProfiles("Default")
    }

    // Close reporting a user outcome, for the standalone editor (gui/edit.py):
    // it becomes the JSON line the launcher reads. Guarded so a close that
    // Qt sends afterwards (window-manager X, Escape) cannot report twice.
    property bool outcomeReported: false

    function finish(outcome) {
        if (outcomeReported) {
            return
        }
        outcomeReported = true
        visible = false
        finished(outcome)
    }

    function askCloseDirty() {
        if (confirmDialog.visible && confirmPurpose === "closeDirty") {
            return
        }
        confirmPurpose = "closeDirty"
        confirmDialog.askUnsaved(gameSettings)
    }

    function requestClose() {
        if (hasUnsavedChanges()) {
            askCloseDirty()
            return
        }
        finish("cancelled")
    }

    onClosing: function (close) {
        // Window manager close / Escape: same as Cancel, never launch.
        if (outcomeReported) {
            return
        }
        if (hasUnsavedChanges()) {
            close.accepted = false
            askCloseDirty()
            return
        }
        outcomeReported = true
        finished("cancelled")
    }

    onVisibleChanged: {
        // Reopening after a close (the shell opens it many times) must
        // not be blocked by the previous outcome.
        if (visible) {
            outcomeReported = false
        }
    }

    function reload() {
        fields = gameModel.loadGame(editAppid)
        savesBusy = false
        savesMessage = ""
        pushToControls()
        markClean()
        refreshNewerFlag()
    }

    // Apply Profile wrote the saved config: reload and mark it clean.
    function reloadApplied() {
        reload()
    }

    // Widgets _refresh_newer_flag: the live file, the active profile file
    // or the Global Defaults template, whichever the dialog is showing.
    function refreshNewerFlag() {
        if (profileMode) {
            newerVersion = fields !== undefined && fields.newer === true
            return
        }
        newerVersion = gameModel.needsNewerApp(
            defaultsMode ? "" : editAppid, "")
    }

    // Read-only runtime row; tracks the Runtime combo so switching
    // clears it (Steam) or names the local Wine/umu runtime.
    function runtimeValues() {
        return (defaultsMode && !profileMode) || (fields.is_steam || false)
            ? ["proton", "native"]
            : ["native", "umu", "wine"]
    }

    // Visibility follows the kind, not the index, so the list order can move.
    function runtimeKind() {
        return runtimeValues()[runtimeTypeBox.currentIndex] || ""
    }

    // protontricks always targets Steam's own compatdata dir: a Steam game
    // with a custom [runtime] prefix takes winetricks instead.
    function usesProtontricks() {
        return gameSettings.wineAvailable && rtPrefixField.text.trim() === ""
    }

    // Steam Linux Runtime codes in the combo's order (index 0 = disabled).
    function steamRuntimeCodes() {
        return ["", "scout", "soldier", "sniper", "steamrt4"]
    }

    function steamRuntimeValue() {
        return gameSettings.steamRuntimeCodes()[srBox.currentIndex] || ""
    }

    // Installed: where umu keeps it. Not installed: umu downloads it on the
    // first launch, so this never blocks Save or Play.
    function steamRuntimeHintText() {
        var code = gameSettings.steamRuntimeValue()
        if (code === "") {
            return ""
        }
        var state = gameModel.steamRuntimeState(code)
        return state.installed === true
            ? qsTr("%1 Is Installed: %2").arg(state.label).arg(state.path)
            : qsTr("%1 Is Not Installed: umu Downloads It On First Launch.").arg(state.label)
    }

    // Stored [runtime] tool for wine: "" (the global default), a managed
    // entry name, or the raw path typed in the Custom row.
    function wineChoiceValue() {
        var i = wineVersionBox.currentIndex
        if (i <= 0) {
            return ""
        }
        if (i === wineVersionBox.count - 1) {
            return localWineField.text.trim()
        }
        return wineVersionBox.textAt(i)
    }

    function runtimeText() {
        if (defaultsMode || editAppid === "") {
            return ""
        }
        var kind = runtimeKind()
        if (!(fields.is_steam || false)) {
            if (kind === "wine") {
                var i = wineVersionBox.currentIndex
                if (i <= 0) {
                    return gameSettings.wineDefaultName !== ""
                        ? qsTr("Default: %1").arg(gameSettings.wineDefaultName)
                        : qsTr("Default: Wine From PATH")
                }
                if (i === wineVersionBox.count - 1) {
                    var custom = localWineField.text.trim()
                    return custom !== "" ? custom : qsTr("Custom Wine Path")
                }
                return wineVersionBox.textAt(i)
            }
            if (kind === "umu") {
                var i = protonBox.currentIndex
                if (i >= 0 && i < protonChoices.length) {
                    return qsTr("UMU: %1").arg(protonChoices[i].name)
                }
                return qsTr("UMU (Choose a Proton Install)")
            }
            var sr = gameSettings.steamRuntimeValue()
            return sr === ""
                ? qsTr("Native (No Runtime)")
                : qsTr("Native · %1").arg(gameModel.steamRuntimeState(sr).label)
        }
        if (kind === "native") {
            return qsTr("Native (No Proton)")
        }
        return gameModel.detectedRuntime(editAppid)
    }

    // Discovered Proton installs and the global Wine/prefix defaults.
    function refreshRuntime() {
        var opts = gameModel.runtimeOptions(editAppid)
        gameSettings.wineDefaultName = opts.wine_default || ""
        var wineEntries = opts.wine_versions || []
        var names = []
        var labels = [gameSettings.wineDefaultName !== ""
            ? qsTr("Default (%1)").arg(gameSettings.wineDefaultName)
            : qsTr("Default (Wine From PATH)")]
        for (var w = 0; w < wineEntries.length; w++) {
            names.push(wineEntries[w].name)
            labels.push(wineEntries[w].name)
        }
        labels.push(qsTr("Custom Path…"))
        gameSettings.wineVersionNames = names
        gameSettings.wineVersionLabels = labels
        rtPrefixField.placeholderText = gameSettings.wineAvailable
            ? qsTr("Empty = Steam Default")
            : ((opts.default_prefix || "") !== ""
                ? qsTr("Empty = %1").arg(opts.default_prefix)
                : qsTr("Empty = the Prefix Base in Preferences"))
        protonChoices = opts.protons || []
        protonBox.model = protonChoices.map(function(p) { return p.name })
        var savedKind = fields.runtime_type || ""
        var savedWine = savedKind === "wine" ? (fields.runtime_tool || "") : ""
        var wineIndex = 0
        if (savedWine !== "") {
            var at = names.indexOf(savedWine)
            wineIndex = at >= 0 ? at + 1 : labels.length - 1
        }
        wineVersionBox.currentIndex = wineIndex
        localWineField.text = wineIndex === labels.length - 1 ? savedWine : ""
        rtPrefixField.text = fields.runtime_prefix || ""
        exactPrefixCheck.checked = fields.runtime_prefix_exact === true
        localPrefixNameField.text = fields.runtime_prefix_name || ""
        var srIndex = gameSettings.steamRuntimeCodes().indexOf(fields.runtime_steam_runtime || "")
        srBox.currentIndex = srIndex > 0 ? srIndex : 0
        refreshPrefixHint()
        prefixSizeText = editAppid !== "" && !defaultsMode
            ? gameModel.prefixSize(editAppid, false) : ""
        installSizeText = editAppid !== "" && !defaultsMode
            ? gameModel.installSize(editAppid, false) : ""
        // runtime_tool is a Wine path or a Proton path depending on the kind.
        var chosen = (!gameSettings.wineAvailable && savedKind === "umu")
            ? (fields.runtime_tool || "") : ""
        var idx = -1
        for (var i = 0; i < protonChoices.length; i++) {
            if (protonChoices[i].path === chosen) {
                idx = i
                break
            }
        }
        if (idx < 0 && chosen === "" && protonChoices.length > 0) {
            var wanted = opts.proton_default || protonChoices[0].name
            for (var d = 0; d < protonChoices.length; d++) {
                if (protonChoices[d].name === wanted) {
                    idx = d
                    break
                }
            }
            if (idx < 0) {
                idx = 0
            }
        }
        protonBox.currentIndex = idx
        refreshGfx(true)
        runtimeField.text = runtimeText()
        steamRuntimeHint.text = steamRuntimeHintText()
    }

    // A local game's dir field is the base: the prefix itself is a
    // subfolder named after the game (or the explicit name). A Steam
    // game's field is the compatdata dir itself. Either way the hint
    // reports the path the launch really uses.
    function refreshPrefixHint() {
        if (editAppid === "") {
            prefixHint = ""
            prefixTarget = ""
            prefixExists = false
            return
        }
        var state = gameModel.prefixNameState(
            editAppid, localPrefixNameField.text, rtPrefixField.text, nameField.text,
            exactPrefixCheck.checked)
        prefixTarget = state.target
        prefixExists = state.exists === true
        var parts = []
        if (state.renamed === true) {
            parts.push(qsTr("Saved as: %1").arg(state.sanitized))
        }
        if ((state.shared || []).length > 0) {
            parts.push(qsTr("Shared with: %1").arg(state.shared.join(", ")))
        }
        // A Steam game with an empty field uses Steam's own compatdata
        // dir: nothing to report, and no derived path.
        if (state.target !== "") {
            parts.push(state.exists === true
                ? qsTr("Prefix: %1").arg(state.target)
                : qsTr("Created at Launch: %1").arg(state.target))
        }
        prefixHint = parts.join(" — ")
    }

    function openPrefixChoices() {
        // The picker lists the folders under the base this game uses: the
        // per-game field wins over the Preferences base.
        prefixChoices = gameModel.prefixChoices(editAppid, rtPrefixField.text.trim())
        prefixDialog.open(gameSettings)
    }

    // The prefix's winetricks.log versus the verbs field: what the field
    // names and the log does not installs at the next launch.
    function refreshInstalledVerbs() {
        if (editAppid === "") {
            verbStatus = ({})
            return
        }
        verbStatus = gameModel.installedVerbs(editAppid, rtVerbs.text)
    }

    function verbStatusText() {
        var installed = verbStatus.installed || []
        var pending = verbStatus.pending || []
        var text = installed.length > 0
            ? installed.join(", ")
            : qsTr("Nothing Installed in This Prefix Yet")
        if (pending.length > 0) {
            text = qsTr("%1 — Pending at Launch: %2").arg(text).arg(pending.join(", "))
        }
        return text
    }

    function openVerbPicker() {
        verbsLoading = true
        gameModel.requestVerbCatalog()
        verbFilterField.text = ""
        filterVerbs("")
        verbDialog.open(gameSettings)
    }

    function filterVerbs(text) {
        var needle = String(text || "").trim().toLowerCase()
        var rows = []
        for (var i = 0; i < verbCatalog.length; i++) {
            var row = verbCatalog[i]
            if (needle === ""
                || String(row.verb || "").toLowerCase().indexOf(needle) >= 0
                || String(row.description || "").toLowerCase().indexOf(needle) >= 0
                || String(row.category || "").toLowerCase().indexOf(needle) >= 0) {
                rows.push(row)
            }
        }
        verbFiltered = rows
    }

    // The field stays the single source of truth: the picker only appends.
    function addVerb(verb) {
        var current = String(rtVerbs.text || "").trim()
        var tokens = current === "" ? [] : current.split(/\s+/)
        if (tokens.indexOf(verb) >= 0) {
            return
        }
        rtVerbs.text = current === "" ? verb : current + " " + verb
        refreshInstalledVerbs()
    }

    function openVerbTool() {
        var message = gameModel.openWinetricksGui(editAppid)
        if (message !== "") {
            settingsError.text = message
        }
    }

    function openLudusaviTool() {
        var message = gameModel.openLudusavi()
        if (message !== "") {
            settingsError.text = message
        }
    }

    function sortedCategories(values) {
        var out = []
        var seen = {}
        for (var i = 0; i < values.length; i++) {
            var name = String(values[i] || "").trim()
            var key = name.toLowerCase()
            if (name === "" || seen[key]) {
                continue
            }
            seen[key] = true
            out.push(name)
        }
        out.sort(function(a, b) {
            var al = a.toLowerCase()
            var bl = b.toLowerCase()
            return al < bl ? -1 : (al > bl ? 1 : 0)
        })
        return out
    }

    // Rows are the categories in use plus the names already typed in the
    // field, checked when the field carries them (case-insensitive, like
    // the library filter). The list is alphabetical like the sidebar.
    function openCatsPicker() {
        var typed = String(catsField.text || "").split(",")
        var checkedKeys = {}
        for (var i = 0; i < typed.length; i++) {
            var name = typed[i].trim()
            if (name !== "") {
                checkedKeys[name.toLowerCase()] = true
            }
        }
        var names = sortedCategories(typed.concat(gameModel.allCategories()))
        var rows = []
        for (var k = 0; k < names.length; k++) {
            rows.push({
                "name": names[k],
                "state": checkedKeys[names[k].toLowerCase()] === true ? 2 : 0
            })
        }
        catsPicker.catRows = rows
        catsPicker.newCategories = ""
        catsPicker.open(gameSettings)
    }

    // The single-game pickers only use checks (2) and empties (0); the
    // partial state belongs to the bulk dialogs.
    function checkedNames(rows) {
        var names = []
        for (var i = 0; i < rows.length; i++) {
            if (rows[i].state > 0) {
                names.push(rows[i].name)
            }
        }
        return names
    }

    // Only whole tags that fit: a cut tag reads worse than a "+N" count,
    // and the picker shows the complete list. The button's icon and
    // padding take roughly two grid units.
    function tagSummary(button) {
        var count = onlineTagList.length
        if (count === 0) {
            return qsTr("Not Set")
        }
        var avail = Math.max(0, (button ? button.width : 0)
                                - Kirigami.Units.gridUnit * 3)
        var parts = []
        for (var i = 0; i < count; i++) {
            var next = parts.concat([onlineTagList[i]]).join(", ")
            var rest = count - i - 1
            var candidate = rest > 0 ? next + " +" + rest : next
            if (tagMetrics.advanceWidth(candidate) > avail) {
                if (parts.length === 0) {
                    return qsTr("%1 Tag(s)").arg(count)
                }
                break
            }
            parts.push(onlineTagList[i])
        }
        var left = count - parts.length
        return parts.join(", ") + (left > 0 ? " +" + left : "")
    }

    // The picker rows: the given checked names first, in their current
    // order, then the global store alphabetically. Store rows keep their
    // casing; unchecking removes the tag from the game but never from the
    // store.
    function tagPickerRows(checkedNames) {
        var keys = []
        var names = []
        var checked = []
        for (var i = 0; i < checkedNames.length; i++) {
            var name = String(checkedNames[i]).trim()
            if (name === "") {
                continue
            }
            var key = name.toLowerCase()
            if (keys.indexOf(key) >= 0) {
                continue
            }
            keys.push(key)
            names.push(name)
            checked.push(key)
        }
        var known = gameModel.allTags()
        for (var j = 0; j < known.length; j++) {
            if (keys.indexOf(String(known[j]).toLowerCase()) >= 0) {
                continue
            }
            keys.push(String(known[j]).toLowerCase())
            names.push(known[j])
        }
        var rows = []
        var colors = gameModel.tagColors()
        var colorKeys = {}
        for (var c in colors) {
            colorKeys[String(c).toLowerCase()] = colors[c]
        }
        for (var k = 0; k < names.length; k++) {
            rows.push({
                "name": names[k],
                "state": checked.indexOf(names[k].toLowerCase()) >= 0 ? 2 : 0,
                "color": colorKeys[String(names[k]).toLowerCase()] || ""
            })
        }
        return rows
    }

    // Trim, drop empties and dedupe case-insensitively; the first spelling
    // wins. Provider names and stored names both go through here.
    function uniqueNames(names) {
        var out = []
        var keys = []
        for (var i = 0; i < names.length; i++) {
            var name = String(names[i]).trim()
            if (name === "") {
                continue
            }
            var key = name.toLowerCase()
            if (keys.indexOf(key) >= 0) {
                continue
            }
            keys.push(key)
            out.push(name)
        }
        return out
    }

    // A joined field value split for the preview: ";" is the canonical
    // separator, a comma-only value is older data.
    function splitListItems(text) {
        var raw = String(text || "").trim()
        if (raw === "") {
            return []
        }
        return uniqueNames(raw.indexOf(";") >= 0 ? raw.split(";") : raw.split(","))
    }

    // One preview column: {"name", "checked"} per value, all checked.
    function previewItems(names) {
        var out = []
        var list = uniqueNames(names || [])
        for (var i = 0; i < list.length; i++) {
            out.push({ "name": list[i], "checked": true })
        }
        return out
    }

    // Copy one side so the Repeater rebuilds (docs/QML-NOTES.md).
    function copyPreviewItems(items) {
        var out = []
        for (var i = 0; i < (items || []).length; i++) {
            out.push({
                "name": items[i].name,
                "checked": items[i].checked,
                "existing": items[i].existing === true
            })
        }
        return out
    }

    // Rating label -> board name; an unknown label counts as its own board.
    function ratingBoards() {
        var groups = gameModel.ageRatingGroups()
        var boardOf = {}
        for (var g = 0; g < groups.length; g++) {
            var ratings = groups[g].ratings || []
            for (var r = 0; r < ratings.length; r++) {
                boardOf[String(ratings[r])] = String(groups[g].name)
            }
        }
        return boardOf
    }

    function ratingBoard(boardOf, label) {
        return boardOf[label] || label
    }

    // One board never carries two classifications: checking a value drops
    // the other side's same-board entry.
    function dropRivalBoard(items, checkedItems, boardOf) {
        for (var i = 0; i < items.length; i++) {
            for (var j = 0; j < checkedItems.length; j++) {
                if (checkedItems[j].checked
                        && ratingBoard(boardOf, items[i].name)
                            === ratingBoard(boardOf, checkedItems[j].name)) {
                    items[i].checked = false
                }
            }
        }
    }

    // In place, like the category picker: rebuilding the Repeater destroys
    // the checkbox that is handling its own click.
    function togglePreviewItem(key, side, index, checked) {
        for (var i = 0; i < metadataRows.length; i++) {
            var row = metadataRows[i]
            if (row.key !== key) {
                continue
            }
            var items = side === "current" ? row.currentItems : row.newItems
            if (index < 0 || index >= items.length) {
                return
            }
            items[index].checked = checked
            if (key !== "age_ratings" || !checked) {
                return
            }
            var boardOf = ratingBoards()
            var other = side === "current" ? row.newItems : row.currentItems
            var before = []
            for (var j = 0; j < other.length; j++) {
                before.push(other[j].checked)
            }
            dropRivalBoard(other, items, boardOf)
            for (var k = 0; k < other.length; k++) {
                if (other[k].checked !== before[k]) {
                    // Repaint the rival side; only a rating toggle lands here.
                    metadataRows = metadataRows.slice()
                    return
                }
            }
            return
        }
    }

    // The column checkbox above the rows: every list value of one side.
    function setAllPreviewItems(side, checked) {
        var boardOf = ratingBoards()
        var rows = metadataRows.slice()
        for (var i = 0; i < rows.length; i++) {
            var source = rows[i]
            if (!source.list) {
                continue
            }
            var currentItems = copyPreviewItems(source.currentItems)
            var newItems = copyPreviewItems(source.newItems)
            var items = side === "current" ? currentItems : newItems
            for (var j = 0; j < items.length; j++) {
                items[j].checked = checked
            }
            if (source.key === "age_ratings" && checked) {
                dropRivalBoard(side === "current" ? newItems : currentItems, items, boardOf)
            }
            rows[i] = {
                "key": source.key,
                "field": source.field,
                "list": true,
                "locked": source.locked,
                "currentItems": currentItems,
                "newItems": newItems
            }
        }
        metadataRows = rows
    }

    // In place for the same reason; the clicked box and its sibling keep
    // their own visual state.
    function choosePreviewScalar(key, side, checked) {
        for (var i = 0; i < metadataRows.length; i++) {
            var row = metadataRows[i]
            if (row.key !== key || row.list) {
                continue
            }
            row.choice = checked ? side : (row.choice === side ? "" : row.choice)
            return
        }
    }

    // Apply's list value: checked Current values first, then the checked
    // New ones, deduped case-insensitively; a New rating covers its board.
    function previewListResult(row) {
        var out = []
        var keys = []
        function push(name) {
            var key = String(name).toLowerCase()
            if (keys.indexOf(key) >= 0) {
                return
            }
            keys.push(key)
            out.push(name)
        }
        var boardOf = row.key === "age_ratings" ? ratingBoards() : {}
        var covered = {}
        var incoming = row.newItems || []
        for (var i = 0; i < incoming.length; i++) {
            if (incoming[i].checked && row.key === "age_ratings") {
                covered[ratingBoard(boardOf, incoming[i].name)] = true
            }
        }
        var current = row.currentItems || []
        for (var j = 0; j < current.length; j++) {
            if (!current[j].checked) {
                continue
            }
            if (row.key === "age_ratings" && covered[ratingBoard(boardOf, current[j].name)]) {
                continue
            }
            push(current[j].name)
        }
        for (var k = 0; k < incoming.length; k++) {
            if (incoming[k].checked) {
                push(incoming[k].name)
            }
        }
        return out
    }

    function openTagsPicker() {
        tagsPicker.catRows = gameSettings.tagPickerRows(onlineTagList)
        tagsPicker.newCategories = ""
        tagsPicker.open(gameSettings)
    }

    // The manager renamed or deleted names behind the open picker: keep
    // the checks in progress and rebuild from the current store.
    function tagPickerChecks() {
        var checked = []
        var keys = []
        for (var i = 0; i < tagsPicker.catRows.length; i++) {
            var row = tagsPicker.catRows[i]
            if (row.state <= 0) {
                continue
            }
            var key = String(row.name).toLowerCase()
            if (keys.indexOf(key) < 0) {
                keys.push(key)
                checked.push(row.name)
            }
        }
        return checked
    }

    function reloadTagsPicker() {
        tagsPicker.catRows = gameSettings.tagPickerRows(gameSettings.tagPickerChecks())
    }

    // A rename on disk must reach the dialog draft too: saving the old
    // name back would re-create it next to the new one.
    function renameTagInPicker(from, to) {
        var key = String(from).toLowerCase()
        var list = []
        var keys = []
        for (var i = 0; i < onlineTagList.length; i++) {
            var name = String(onlineTagList[i]).trim()
            if (name === "") {
                continue
            }
            if (name.toLowerCase() === key) {
                name = to
            }
            var nameKey = name.toLowerCase()
            if (keys.indexOf(nameKey) < 0) {
                keys.push(nameKey)
                list.push(name)
            }
        }
        gameSettings.onlineTagList = list
        gameSettings.onlineTags = list.join(", ")
        var checked = []
        for (var j = 0; j < tagsPicker.catRows.length; j++) {
            var row = tagsPicker.catRows[j]
            if (row.state <= 0) {
                continue
            }
            checked.push(String(row.name).toLowerCase() === key ? to : row.name)
        }
        tagsPicker.catRows = gameSettings.tagPickerRows(checked)
    }

    function deleteTagFromPicker(name) {
        var key = String(name).toLowerCase()
        var list = []
        for (var i = 0; i < onlineTagList.length; i++) {
            if (String(onlineTagList[i]).toLowerCase() !== key) {
                list.push(onlineTagList[i])
            }
        }
        gameSettings.onlineTagList = list
        gameSettings.onlineTags = list.join(", ")
        var checked = []
        for (var j = 0; j < tagsPicker.catRows.length; j++) {
            var row = tagsPicker.catRows[j]
            if (row.state > 0 && String(row.name).toLowerCase() !== key) {
                checked.push(row.name)
            }
        }
        tagsPicker.catRows = gameSettings.tagPickerRows(checked)
    }

    function openAgeRatings() {
        agePicker.groups = gameModel.ageRatingGroups()
        agePicker.selected = ageRatings.slice()
        agePicker.showOthers = false
        agePicker.open(gameSettings)
    }

    function gfxVersionRows(kind, selected) {
        var versions = (gfxInfo.versions || {})[kind] || []
        var fallback = (gfxInfo.defaults || {})[kind] || ""
        var rows = [{
            "text": fallback !== ""
                ? qsTr("Default (%1)").arg(fallback)
                : qsTr("Newest Installed"),
            "version": ""
        }]
        if (selected !== "" && versions.indexOf(selected) < 0) {
            rows.push({
                "text": qsTr("%1 (Not Installed)").arg(selected),
                "version": selected
            })
        }
        for (var i = 0; i < versions.length; i++) {
            rows.push({"text": versions[i], "version": versions[i]})
        }
        return rows
    }

    function gfxVersionIndex(rows, selected) {
        for (var i = 0; i < rows.length; i++) {
            if (rows[i].version === selected) {
                return i
            }
        }
        return 0
    }

    function gfxDxvkVersionValue() {
        return gfxDxvkVersion.currentValue || ""
    }

    function gfxVkd3dVersionValue() {
        return gfxVkd3dVersion.currentValue || ""
    }

    function gfxVersionAvailable(kind, selected) {
        if (selected === "") {
            return true
        }
        var versions = (gfxInfo.versions || {})[kind] || []
        return versions.indexOf(selected) >= 0
    }

    function refreshGfx(reset) {
        gfxInfo = gameModel.graphicsState(editAppid)
        if (reset === true) {
            gfxDxvk.checked = fields.graphics_dxvk === true
            var layer = fields.graphics_vkd3d || ""
            gfxVkd3dProton.checked = layer === "proton"
            gfxVkd3dWine.checked = layer === "wine"
            gfxDxvkChoice = fields.graphics_dxvk_version || ""
            gfxVkd3dChoice = fields.graphics_vkd3d_version || ""
        }
        // The combo emits currentIndexChanged while its model is assigned;
        // keep the saved choices in locals so that reset cannot erase them.
        var dxvkChoice = gfxDxvkChoice
        var vkd3dChoice = gfxVkd3dChoice
        var dxvkRows = gfxVersionRows("dxvk", dxvkChoice)
        var vkd3dRows = gfxVersionRows("vkd3d", vkd3dChoice)
        gfxDxvkVersion.model = dxvkRows
        gfxDxvkVersion.currentIndex = gfxVersionIndex(dxvkRows, dxvkChoice)
        gfxVkd3dVersion.model = vkd3dRows
        gfxVkd3dVersion.currentIndex = gfxVersionIndex(vkd3dRows, vkd3dChoice)
        gfxDxvkChoice = dxvkChoice
        gfxVkd3dChoice = vkd3dChoice
        gfxStatus = gfxStatusText()
    }

    function gfxVkd3dValue() {
        if (gfxVkd3dProton.checked) {
            return "proton"
        }
        return gfxVkd3dWine.checked ? "wine" : ""
    }

    function gfxStatusText() {
        var installed = gfxInfo.installed || {}
        var available = gfxInfo.available || {}
        var parts = []
        if (installed.dxvk) {
            parts.push("DXVK " + installed.dxvk)
        }
        if (installed.vkd3d) {
            parts.push("vkd3d-proton " + installed.vkd3d)
        }
        var text = parts.length > 0
            ? qsTr("In the Prefix: %1").arg(parts.join(", "))
            : qsTr("Nothing Installed in the Prefix Yet (Installed at Launch).")
        var dxvkChoice = gfxDxvkVersionValue()
        if (gfxDxvk.checked) {
            if (!available.dxvk) {
                text += " " + qsTr("No DXVK Version Is Installed.")
            } else if (!gfxVersionAvailable("dxvk", dxvkChoice)) {
                text += " " + qsTr("Selected %1 Version %2 Is Not Installed.")
                    .arg("DXVK").arg(dxvkChoice)
            }
        }
        var vkd3dChoice = gfxVkd3dVersionValue()
        if (gfxVkd3dValue() === "proton") {
            if (!available.vkd3d) {
                text += " " + qsTr("No vkd3d-proton Version Is Installed.")
            } else if (!gfxVersionAvailable("vkd3d", vkd3dChoice)) {
                text += " " + qsTr("Selected %1 Version %2 Is Not Installed.")
                    .arg("vkd3d-proton").arg(vkd3dChoice)
            }
        }
        return text
    }

    function protonChoicePath() {
        var i = protonBox.currentIndex
        if (i < 0 || i >= protonChoices.length) {
            return ""
        }
        return protonChoices[i].path || ""
    }

    function setWineDebug(value) {
        // Keep a hand-written WINEDEBUG value selectable: the combo has a
        // fixed set of presets, but saving another field must not drop it.
        var values = ptDebug.knownDebugValues.slice()
        var labels = ptDebug.knownDebugLabels.slice()
        var custom = String(value || "")
        if (custom !== "" && values.indexOf(custom) < 0) {
            values.push(custom)
            labels.push(custom)
        }
        ptDebug.debugValues = values
        ptDebug.model = labels
        ptDebug.currentIndex = Math.max(0, values.indexOf(custom))
    }

    function pushToControls() {
        var f = fields
        appidField.text = f.appid || ""
        nameField.text = (f.is_steam && editAppid !== "")
            ? (gameModel.gameNames([editAppid])[0] || editAppid)
            : (f.name || "")
        loadedName = nameField.text
        exeField.text = f.custom_executable || ""
        var types = runtimeValues()
        var typeIndex = types.indexOf(f.runtime_type || "")
        runtimeTypeBox.currentIndex = typeIndex >= 0
            ? typeIndex
            : ((f.is_steam || defaultsMode) ? -1 : 0)
        if (runtimeTypeBox.currentIndex < 0 && preselectRuntime !== "") {
            var preselected = types.indexOf(preselectRuntime)
            if (preselected >= 0) {
                runtimeTypeBox.currentIndex = preselected
            }
        }
        // Steam already knows how it runs the game (its compat mapping):
        // preselect that unless the launch command inferred something.
        if (runtimeTypeBox.currentIndex < 0 && !defaultsMode && (f.is_steam || false)) {
            var detected = types.indexOf(gameModel.detectedRuntimeKind(editAppid))
            if (detected >= 0) {
                runtimeTypeBox.currentIndex = detected
            }
        }
        runtimeField.text = runtimeText()
        prefixField.text = f.custom_prefix || ""
        argsField.text = f.launch_args || ""
        cwdField.text = f.launch_cwd || ""
        catsField.text = gameSettings.sortedCategories(f.categories || []).join(", ")
        hiddenCheck.checked = !!f.hidden
        favoriteCheck.checked = !!f.favorite
        versionField.text = f.version || ""
        dateField.text = f.date || ""
        tagField.text = f.tag || ""
        descriptionArea.text = f.description || ""
        developerField.text = f.developer || ""
        publisherField.text = f.publisher || ""
        genreField.text = f.genre || ""
        seriesField.text = f.series || ""
        onlineTagList = (f.tags || []).slice()
        onlineTags = onlineTagList.join(", ")
        ageRatings = (f.age_ratings || []).slice()
        lockedFields = String(f.locked || "").split(",").filter(function(name) {
            return name !== ""
        })
        unlockedFields = String(f.edit_unlocked || "").split(",").filter(function(name) {
            return name !== ""
        })
        regionBox.currentIndex = Math.max(0, regionBox.indexOfValue(f.region || ""))
        gameStatusBox.currentIndex = Math.max(0, gameStatusBox.indexOfValue(f.status || ""))
        steamAppIdField.text = f.steam_appid || ""
        vndbIdField.text = f.vndb_id || ""
        releaseDraft = f.vndb_release || ""
        releaseRows = []
        releaseFor = ""
        releaseLoading = false
        languageFilter = ""
        igdbIdField.text = f.igdb_id || ""
        searchBusy = false
        searchStatus = ""
        searchSource = ""
        searchCandidates = []
        metadataRows = []
        refreshProtonDB()
        artSourceField.text = f.art_source || ""
        var prefs = gameModel.loadPrefs()
        artProviderCombo.model = providerOptions(prefs.artworkSource || "steam")
        artProviderCombo.currentIndex = Math.max(0, artProviderCombo.indexOfValue(f.art_provider || ""))
        // A previous game's fetch message must not follow the dialog here.
        artResult = ""
        refreshArtStatus()
        menuCheck.checked = !!f.show_menu
        timeoutSpin.value = f.menu_timeout || 0
        notesArea.text = f.notes || ""
        settingsError.text = ""
        ppPre.text = f.pre_command || ""
        ppPreArgs.text = f.pre_args || ""
        ppPost.text = f.post_command || ""
        ppPostArgs.text = f.post_args || ""
        ppTimeout.value = f.pp_timeout || 60
        ppShell.checked = !!f.run_in_shell
        perfFeral.checked = !!f.gamemode_feral
        perfCachy.checked = !!f.gamemode_cachy
        dispOut.text = f.display_output || ""
        dispProv.currentIndex = {"auto": 0, "plasma": 1, "gnome": 2, "wlroots": 3, "x11": 4, "off": 5}[f.display_provider] ?? 0
        dmodeModel = [{"text": "", "data": ""}]
        dmodeBox.editText = f.display_mode || ""
        dmodeCurrent = ""
        dipSlider.value = f.dip_seconds || 8
        updateDip()
        gsEnable.checked = !!f.gamescope_enable
        gsArgs.text = f.gamescope_args || ""
        mhEnable.checked = !!f.mangohud_enable
        mhArgs.text = f.mangohud_args || ""
        refreshMangohudConfigs(f.mangohud_config || "")
        mhFps.value = f.mangohud_fps || 0
        rtEnable.checked = !!f.rt_enable
        rtArgs.text = f.rt_args || ""
        luEnable.checked = !!f.ludusavi_enable
        luRestore.checked = f.ludusavi_restore ?? true
        luBackup.checked = f.ludusavi_backup ?? true
        luName.text = f.ludusavi_name || ""
        luGui.checked = f.ludusavi_gui ?? true
        ntLaunch.checked = f.notify_on_launch ?? true
        seInhibit.checked = !!f.inhibit_idle
        blockInternet.checked = !!f.block_internet
        nlDisable.checked = !!f.nl_disable
        nlProv.currentIndex = {"auto": 0, "plasma": 1, "gnome": 2, "off": 3}[f.nl_provider] ?? 0
        logField.text = editAppid !== "" ? gameModel.gameLogFile(editAppid) : ""
        ptFresh.checked = !!f.fresh_prefix
        setAudioSinkValue(f.audio_sink || "")
        audioSinksLoaded = false
        refreshWineTools(f.runtime_tool || "")
        rtVerbs.text = f.winetricks_verbs || ""
        refreshInstalledVerbs()
        ptLog.checked = !!f.proton_log
        setWineDebug(f.winedebug || "")
        ptLogDir = editAppid !== "" ? gameModel.protonLogDir(editAppid) : ""
        previewVisible = prefs.showPreview ?? false
        depStatusVisible = prefs.showDependencyStatus ?? false
        setEnvRows(f.env_vars || [])
        setLinkRows(f.links || [])
        applyToolCheck(perfFeral, "gamemoderun")
        applyToolCheck(perfCachy, "game-performance")
        applyToolCheck(gsEnable, "gamescope")
        applyToolCheck(mhEnable, "mangohud")
        applyToolCheck(luEnable, "ludusavi")
        // After the availability pass, so the wrapper summary never
        // advertises a tool the command builder will skip (widgets
        // parity: gamemoderun missing -> GameMode stays out of the list).
        refreshRuntime()
        refreshPreview()
        // Opening the dialog is the one moment the Steam launch-options
        // scan runs (it reads the userdata files).
        refreshDependencyStatus(true)
        if (f.load_warning) {
            settingsError.text = f.load_warning
        }
    }

    function applyToolCheck(box, binary) {
        if (gameModel.toolAvailable(binary)) {
            box.enabled = true
            return
        }
        box.checked = false
        box.enabled = false
    }

    function collect() {
        var profiles = fields.profiles || []
        return {
            "name": nameField.text,
            "profile": fields.profile || "",
            "custom_executable": exeField.text,
            "runtime_type": runtimeValues()[runtimeTypeBox.currentIndex] || "",
            "show_menu": menuCheck.checked,
            "menu_timeout": timeoutSpin.value,
            "custom_prefix": prefixField.text,
            "launch_args": argsField.text,
            "launch_cwd": cwdField.text,
            "categories": gameSettings.sortedCategories(
                String(catsField.text || "").split(",")).join(", "),
            "hidden": !defaultsMode && hiddenCheck.checked,
            "favorite": !defaultsMode && favoriteCheck.checked,
            "version": versionField.text,
            "date": dateField.text,
            "tag": tagField.text,
            "description": descriptionArea.text,
            "developer": developerField.text,
            "publisher": publisherField.text,
            "genre": genreField.text,
            "series": seriesField.text,
            "age_ratings": ageRatings,
            "tags": onlineTagList,
            "region": String(regionBox.currentValue || ""),
            "status": String(gameStatusBox.currentValue || ""),
            "locked": lockedFields.join(","),
            "edit_unlocked": unlockedFields.join(","),
            // An unlocked ID lets a name edit move it; a locked one wins.
            "_auto_id": !gameSettings.editLocked("id"),
            "new_id": fields.new_id || "",
            "store_kind": fields.store_kind || "",
            "store_id": fields.store_id || "",
            "store_path": fields.store_path || "",
            "store_target": fields.store_target || "",
            "steam_appid": steamAppIdField.text,
            "vndb_id": vndbIdField.text,
            "vndb_release": vndbIdField.text.trim() !== "" ? releaseDraft : "",
            "igdb_id": igdbIdField.text,
            // The slots have no path field any more: use what the store
            // held at the last status refresh, so the preview poll never
            // reloads four configs per tick.
            "art_icon": artIconPath,
            "art_cover": artCoverPath,
            "art_banner": artBannerPath,
            "art_background": artBackgroundPath,
            "art_source": artSourceField.text,
            "art_provider": String(artProviderCombo.currentValue || ""),
            "notes": notesArea.text,
            "profiles": profiles,
            "env_vars": collectEnv(),
            "links": collectLinks(),
            "pre_command": ppPre.text,
            "pre_args": ppPreArgs.text,
            "post_command": ppPost.text,
            "post_args": ppPostArgs.text,
            "pp_timeout": ppTimeout.value,
            "run_in_shell": ppShell.checked,
            "gamemode_feral": perfFeral.checked,
            "gamemode_cachy": perfCachy.checked,
            "display_provider": ["auto", "plasma", "gnome", "wlroots", "x11", "off"][dispProv.currentIndex] || "auto",
            "display_output": dispOut.text,
            "display_mode": dmodeCurrentText(),
            "dip_seconds": dipSlider.value,
            "gamescope_enable": gsEnable.checked,
            "gamescope_args": gsArgs.text,
            "mangohud_enable": mhEnable.checked,
            "mangohud_args": mhArgs.text,
            "mangohud_config": mhConfigData(),
            "mangohud_fps": mhFps.value,
            "rt_enable": rtEnable.checked,
            "rt_args": rtArgs.text,
            "ludusavi_enable": luEnable.checked,
            "ludusavi_restore": luRestore.checked,
            "ludusavi_backup": luBackup.checked,
            "ludusavi_name": luName.text,
            "ludusavi_gui": luGui.checked,
            "notify_on_launch": ntLaunch.checked,
            "inhibit_idle": seInhibit.checked,
            "block_internet": blockInternet.checked,
            "nl_disable": nlDisable.checked,
            "nl_provider": ["auto", "plasma", "gnome", "off"][nlProv.currentIndex] || "auto",
            "fresh_prefix": ptFresh.checked,
            "audio_sink": audioSinkData(),
            "winetricks_verbs": rtVerbs.text,
            "proton_log": ptLog.checked,
            "winedebug": ptDebug.debugValues[ptDebug.currentIndex] || "",
            // One prefix key and one tool key; the origin decides how the
            // launcher reads them (Steam compatdata/compat tool vs full
            // WINEPREFIX/wine binary/PROTONPATH).
            "runtime_prefix": rtPrefixField.text,
            "runtime_prefix_exact": exactPrefixCheck.checked,
            "runtime_prefix_name": localPrefixNameField.text,
            "runtime_tool": gameSettings.wineAvailable
                ? wineToolData()
                : (gameSettings.runtimeKind() === "umu" ? protonChoicePath() : gameSettings.wineChoiceValue()),
            "runtime_steam_runtime": gameSettings.wineAvailable
                ? ""
                : (gameSettings.runtimeKind() === "native"
                    ? gameSettings.steamRuntimeValue() : ""),
            "graphics_dxvk": gfxDxvk.checked,
            "graphics_dxvk_version": gameSettings.gfxDxvkVersionValue(),
            "graphics_vkd3d": gfxVkd3dValue(),
            "graphics_vkd3d_version": gameSettings.gfxVkd3dVersionValue()
        }
    }

    function snapshot() {
        var current = collect()
        delete current.profiles
        return JSON.stringify(current)
    }

    function isDirty() {
        return (profileMode || !defaultsMode) && snapshot() !== lastLoaded
    }

    // Closing checks every mode, including the Default template.
    function hasUnsavedChanges() {
        return snapshot() !== lastLoaded
    }

    function markClean() {
        var cur = snapshot()
        lastLoaded = cur
        loadedValues = JSON.parse(cur)
        changedSnapshot = cur
        changedFields = ({})
    }

    function refreshChangedFields() {
        var cur = snapshot()
        if (cur === changedSnapshot) {
            return
        }
        changedSnapshot = cur
        var now = JSON.parse(cur)
        var out = {}
        for (var key in now) {
            if (JSON.stringify(now[key]) !== JSON.stringify(loadedValues[key])) {
                out[key] = true
            }
        }
        changedFields = out
    }

    function fieldChanged(key) {
        return changedFields[key] === true
    }

    function anyFieldChanged(keys) {
        for (var i = 0; i < keys.length; i++) {
            if (changedFields[keys[i]] === true) {
                return true
            }
        }
        return false
    }

    function markField(key, text) {
        return fieldChanged(key) ? "● " + text : text
    }

    function markFields(keys, text) {
        return anyFieldChanged(keys) ? "● " + text : text
    }

    function acceptConfirm() {
        if (confirmPurpose === "closeDirty") {
            confirmDialog.close()
            confirmPurpose = ""
            finish("cancelled")
            return
        } else if (confirmPurpose === "discardGlobal") {
            confirmDialog.close()
            openProfiles(pendingProfile)
        } else if (confirmPurpose === "deleteGlobal") {
            confirmDialog.close()
            if (gameModel.deleteGlobalProfile(profileName)) {
                openProfiles("Default")
            }
        } else if (confirmPurpose === "resetDefaults") {
            confirmDialog.close()
            var vals = gameModel.templateGame(editAppid)
            if (gameModel.saveGame(editAppid, vals) === "") {
                settingsError.text = qsTr("Could Not Reset the Game.")
                return
            }
            reload()
        } else if (confirmPurpose === "newerApp") {
            // Downgrade accepted: retry the action the gate interrupted.
            confirmDialog.close()
            newerVersion = false
            var gate = pendingGate
            pendingGate = ""
            if (gate === "save") {
                save()
            } else if (gate === "saveLaunch") {
                saveAndLaunch()
            } else if (gate === "reset") {
                resetDefaults()
            }
        } else if (confirmPurpose === "clearArtwork") {
            confirmDialog.close()
            clearFetchedArtwork()
        } else if (confirmPurpose === "clearPrefix") {
            confirmDialog.close()
            var msg = gameModel.clearCustomPrefix(editAppid)
            if (msg !== "" && msg.indexOf("Cleared") !== 0) {
                settingsError.text = msg
            }
        } else if (confirmPurpose === "createPrefix") {
            confirmDialog.close()
            var createdMsg = gameModel.ensurePrefix(editAppid, gameSettings.prefixTarget)
            if (createdMsg !== "") {
                settingsError.text = createdMsg
            } else {
                refreshPrefixHint()
            }
        }
        confirmPurpose = ""
    }

    function acceptConfirmSave() {
        if (confirmPurpose !== "closeDirty") {
            return
        }
        confirmDialog.close()
        confirmPurpose = ""
        save()
    }

    // Ask before downgrading a config written by a newer TKArcade
    // (widgets _confirm_newer_overwrite); acceptConfirm retries via
    // pendingGate.
    function askNewerOverwrite() {
        setupConfirm("newerApp", qsTr("Newer Configuration"),
            qsTr("%1 Saving Now Will Downgrade It and May Lose Settings. Continue?")
                .arg(qsTr("This Configuration Was Written by a Newer TKArcade.")),
            qsTr("OK"))
        confirmDialog.open(gameSettings)
    }

    // Per game: apply the Global Defaults *template* (widgets _on_reset),
    // written immediately -- a staged reset that Cancel silently discards
    // proved too easy to mistake for applied.
    function resetDefaults() {
        if (editAppid === "") {
            return
        }
        if (newerVersion) {
            pendingGate = "reset"
            askNewerOverwrite()
            return
        }
        var detail = isDirty()
            ? qsTr("Unsaved Changes Will Be Discarded.")
            : qsTr("This Overwrites the Saved Game Config.")
        setupConfirm("resetDefaults", qsTr("Reset Game"),
            qsTr("Reset This Game to the Global Defaults Template Now?"),
            qsTr("Reset"))
        confirmDialog.detail = detail
        confirmDialog.open(gameSettings)
    }

    // Defaults editor: built-in factory values, in memory only -- Cancel
    // discards them, Save writes defaults.toml (widgets _on_reset_factory).
    function resetFactoryFields() {
        fields = gameModel.factoryGame("")
        pushToControls()
    }

    function collectEnv() {
        var out = []
        for (var i = 0; i < envModel.count; i++) {
            var row = envModel.get(i)
            out.push({"key": row.key, "value": row.value})
        }
        return out
    }

    function setEnvRows(rows) {
        envForm.currentRow = -1
        envModel.clear()
        for (var i = 0; i < rows.length; i++) {
            envModel.append({"key": rows[i].key || "", "value": rows[i].value || ""})
        }
        // The widgets table always showed a row to type into; with no
        // variable saved, seed one empty row. An empty key is dropped on
        // save, so nothing is added until the user fills it in.
        if (envModel.count === 0) {
            envModel.append({"key": "", "value": ""})
        }
    }

    function collectLinks() {
        var out = []
        for (var i = 0; i < linksModel.count; i++) {
            var row = linksModel.get(i)
            out.push({"name": row.name, "url": row.url})
        }
        return out
    }

    function setLinkRows(rows) {
        pendingLinks = []
        linksModel.clear()
        for (var i = 0; i < rows.length; i++) {
            linksModel.append({"name": rows[i].name || "", "url": rows[i].url || ""})
        }
        // One blank row to type into, like the environment variables:
        // an empty url is dropped on save.
        if (linksModel.count === 0) {
            linksModel.append({"name": "", "url": ""})
        }
    }

    function envToText() {
        var lines = []
        for (var i = 0; i < envModel.count; i++) {
            var row = envModel.get(i)
            if (String(row.key).trim() !== "") {
                lines.push(String(row.key).trim() + "=" + row.value)
            }
        }
        return lines.join("\n")
    }

    function acceptBulk() {
        setEnvRows(gameModel.textToEnv(bulkArea.text))
        bulkDialog.close()
    }

    function openBulk() {
        bulkArea.text = envToText()
        bulkDialog.open(gameSettings)
    }

    function openPreset() {
        presetBox.model = gameModel.envPresetLabels()
        presetBox.currentIndex = 0
        presetDialog.open()
    }

    function acceptEnvPreset() {
        var name = gameModel.envPresetName(presetBox.currentText)
        if (name === "") {
            presetDialog.close()
            return
        }
        var mismatch = gameModel.envPresetMismatch(name, editAppid)
        if (mismatch !== "") {
            pendingPreset = name
            mismatchLabel.text = qsTr("Preset '%1' Is for %2.\nApply Anyway?").arg(name).arg(mismatch)
            mismatchDialog.open(gameSettings)
            return
        }
        applyEnvPresetByName(name)
    }

    function applyEnvPresetByName(name) {
        var res = gameModel.applyEnvPreset(collectEnv(), name)
        setEnvRows(res.rows || [])
        if ((res.added || 0) === 0) {
            settingsError.text = qsTr("Preset '%1': All Keys Already Present.").arg(name)
        }
        mismatchDialog.close()
        presetDialog.close()
    }

    function envRowCount() {
        return envModel.count
    }

    function setEnvRow(i, key, value) {
        if (i >= 0 && i < envModel.count) {
            envModel.setProperty(i, "key", key)
            envModel.setProperty(i, "value", value)
        }
    }

    function dispProviderValue() {
        return ["auto", "plasma", "gnome", "wlroots", "x11", "off"][dispProv.currentIndex] || "auto"
    }

    function dmodeCurrentText() {
        var item = dmodeModel[dmodeBox.currentIndex]
        if (item !== undefined && item.data !== "") {
            return item.data
        }
        return dmodeBox.editText.trim()
    }

    function updateDip() {
        var show = dmodeCurrent !== "" && gameModel.displayModesMatch(dmodeCurrentText(), dmodeCurrent)
        dipRow.visible = show
        dipNote.visible = show
    }

    function refreshMangohudConfigs(select) {
        var items = [{"text": qsTr("Default (MangoHud.conf)"), "data": ""}]
        var names = gameModel.mangohudConfigs()
        for (var i = 0; i < names.length; i++) {
            items.push({"text": names[i], "data": names[i]})
        }
        mhConf.model = items
        var idx = 0
        for (var j = 0; j < items.length; j++) {
            if (items[j].data !== "" && items[j].data === select) {
                idx = j
            }
        }
        mhConf.currentIndex = idx
    }

    function mhConfigData() {
        var item = mhConf.model[mhConf.currentIndex]
        return item !== undefined ? item.data : ""
    }

    function refreshWineTools(select) {
        var tools = gameModel.wineTools()
        wineToolsData = tools
        var items = [{"text": qsTr("(Steam Default)"), "data": ""}]
        var idx = 0
        for (var i = 0; i < tools.length; i++) {
            var label = tools[i][1] !== "" ? tools[i][0] + " (" + tools[i][1] + ")" : tools[i][0]
            items.push({"text": label, "data": tools[i][0]})
            if (tools[i][0] === select) {
                idx = i + 1
            }
        }
        if (select !== "" && idx === 0) {
            items.push({"text": qsTr("%1 (Not Installed)").arg(select), "data": select})
            idx = items.length - 1
        }
        wineToolBox.model = items
        wineToolBox.currentIndex = idx
    }

    function wineToolData() {
        var item = wineToolBox.model[wineToolBox.currentIndex]
        return item !== undefined ? item.data : ""
    }

    // The stored sink without asking pactl: opening the dialog must not
    // block on a stuck audio server. The System tab replaces it with the
    // real descriptions once.
    function setAudioSinkValue(select) {
        var items = [{"text": qsTr("(System Default)"), "data": ""}]
        if (select !== "") {
            items.push({"text": qsTr("%1 (Unavailable)").arg(select), "data": select})
        }
        auSinkBox.model = items
        auSinkBox.currentIndex = select === "" ? 0 : 1
    }

    function refreshAudioSinks(select) {
        var sinks = gameModel.audioSinks()
        var items = [{"text": qsTr("(System Default)"), "data": ""}]
        var idx = 0
        for (var i = 0; i < sinks.length; i++) {
            // The picker lists the human Description pactl reports; the
            // config keeps storing the node name (sinks[i][0]).
            items.push({"text": sinks[i][1] || sinks[i][0], "data": sinks[i][0]})
            if (sinks[i][0] === select) {
                idx = i + 1
            }
        }
        if (select !== "" && idx === 0) {
            items.push({"text": qsTr("%1 (Unavailable)").arg(select), "data": select})
            idx = items.length - 1
        }
        auSinkBox.model = items
        auSinkBox.currentIndex = idx
    }

    function audioSinkData() {
        var item = auSinkBox.model[auSinkBox.currentIndex]
        return item !== undefined ? item.data : ""
    }

    // The preview tile is this section's picker: clicking it opens the
    // file dialog for that kind (the executable row's Browse handler
    // stores the pick and refreshes the thumbnails).
    function pickArtwork(kind) {
        var titles = {
            "icon": qsTr("Icon Image"),
            "cover": qsTr("Cover Image"),
            "banner": qsTr("Banner Image"),
            "background": qsTr("Background Image")
        }
        pendingBrowse = "art:" + kind
        gameModel.pickPath(titles[kind], qsTr("Select"))
    }

    function clearArtwork(kind) {
        if (gameModel.clearArtwork(editAppid, kind)) {
            refreshArtStatus()
        }
    }

    // Child dialogs of the art tab: Search Data is modal over the game
    // dialog, so a picker or confirmation must be transient to it or it
    // can land behind the window that opened it.
    function artDialogParent() {
        return searchData.visible ? searchData : gameSettings
    }

    // The tile's link button: paste an image URL instead of picking a file.
    function openArtworkUrl(kind) {
        artUrlKind = kind
        urlError.text = ""
        urlField.text = ""
        urlPrompt.open(artDialogParent())
        urlField.forceActiveFocus()
    }

    function acceptArtworkUrl() {
        var link = urlField.text.trim()
        if (link === "") {
            urlError.text = qsTr("Paste the URL of an Image.")
            return
        }
        var err = gameModel.storeArtworkUrl(editAppid, artUrlKind, link)
        var messages = {
            "no-game": qsTr("Save the Game First."),
            "bad-url": qsTr("That Is Not a Complete http(s) URL.")
        }
        if (err !== "") {
            urlError.text = messages[err] || err
            return
        }
        urlPrompt.close()
        artResult = qsTr("Downloading the Image…")
        artStatusLabel.text = artResult
    }

    // Provider combo entries: the first one names the global preference
    // it falls back to, so "Use Global Preference" is never a mystery.
    function providerOptions(globalSource) {
        var globalLabel = globalSource === "igdb" ? qsTr("IGDB")
            : (globalSource === "sgdb" ? qsTr("SteamGridDB")
            : (globalSource === "vndb" ? qsTr("VNDB") : qsTr("Steam")))
        return [
            { "text": qsTr("Use Global Preference (%1)").arg(globalLabel), "data": "" },
            { "text": qsTr("Steam (Official)"), "data": "steam" },
            { "text": qsTr("SteamGridDB (Community)"), "data": "sgdb" },
            { "text": qsTr("IGDB (Community)"), "data": "igdb" },
            { "text": qsTr("VNDB (Visual Novels)"), "data": "vndb" }
        ]
    }

    // Where the four images come from right now (previews, origin tokens,
    // status and provider) in one model pass: the dialog asks after every
    // field edit, and each slot used to reload the config on its own.
    function refreshArtStatus() {
        artIconPath = editAppid === "" ? "" : gameModel.artworkPath(editAppid, "icon")
        artCoverPath = editAppid === "" ? "" : gameModel.artworkPath(editAppid, "cover")
        artBannerPath = editAppid === "" ? "" : gameModel.artworkPath(editAppid, "banner")
        artBackgroundPath = editAppid === "" ? "" : gameModel.artworkPath(editAppid, "background")
        var panel = editAppid === "" ? ({}) : gameModel.artworkPanel(editAppid, artSourceField.text)
        artPreviewIcon = panel.iconPreview || ""
        artPreviewCover = panel.coverPreview || ""
        artPreviewBanner = panel.bannerPreview || ""
        artPreviewBackground = panel.backgroundPreview || ""
        artOriginIcon = panel.iconOrigin || ""
        artOriginCover = panel.coverOrigin || ""
        artOriginBanner = panel.bannerOrigin || ""
        artOriginBackground = panel.backgroundOrigin || ""
        var messages = {
            "own": qsTr("Using This Game's Own Artwork."),
            "partial": qsTr("Some Images Are Missing."),
            "none": editAppid === ""
                ? qsTr("Save the Game First to Fetch Artwork.")
                : qsTr("No Artwork Downloaded Yet. Use Fetch Artwork."),
            "cleared": qsTr("Artwork Cleared. Fetch Restores It.")
        }
        if (artResult !== "") {
            artStatusLabel.text = artResult
            return
        }
        var token = editAppid === "" ? "none" : (panel.status || "none")
        var provider = editAppid === "" ? "" : (panel.provider || "")
        artStatusLabel.text = (messages[token] || "") + providerSuffix(provider)
    }

    function providerSuffix(provider) {
        var providers = {
            "steam": qsTr(" (Official Steam Artwork)"),
            "sgdb": qsTr(" (SteamGridDB Artwork)"),
            "igdb": qsTr(" (IGDB Artwork)"),
            "vndb": qsTr(" (VNDB Artwork)")
        }
        return providers[provider] || ""
    }

    // Clear… confirms first: with an Artwork Source AppID the cache
    // belongs to that AppID, so every game pointing there loses it.
    function requestClearFetched() {
        var source = artSourceField.text.trim()
        var text = source !== ""
            ? qsTr("Remove the Downloaded Artwork of AppID %1? Any Other Game Using That AppID Falls Back to Steam's Own Art.").arg(source)
            : qsTr("Remove the Downloaded Artwork of This Game? Fetch Artwork Restores It.")
        setupConfirm("clearArtwork", qsTr("Remove Downloaded Artwork"), text, qsTr("Remove"))
        confirmDialog.open(artDialogParent())
    }

    function clearFetchedArtwork() {
        var err = gameModel.clearFetchedArtwork(editAppid, artSourceField.text)
        var messages = {
            "done": qsTr("Downloaded Artwork Removed."),
            "no-game": qsTr("Save the Game First."),
            "no-appid": qsTr("There Is No Downloaded Artwork to Remove.")
        }
        artResult = messages[err] || qsTr("There Is No Downloaded Artwork to Remove.")
        refreshArtStatus()
    }

    function fetchArtwork() {
        var err = gameModel.fetchArtwork(
            editAppid,
            String(artProviderCombo.currentValue || ""),
            artSourceField.text,
            igdbIdField.text.trim(),
            vndbIdField.text.trim(),
            "")
        var messages = {
            "": qsTr("Fetching Artwork…"),
            "no-game": qsTr("Save the Game First."),
            "no-appid": qsTr("Enter a Steam AppID or Save the Game With a Name First.")
        }
        artResult = messages[err] || err
        artStatusLabel.text = artResult
    }

    // Outcome of the worker thread behind Fetch Artwork.
    function showFetchResult(status, provider) {
        var messages = {
            "ok": qsTr("Artwork Downloaded."),
            "choose": qsTr("Pick the Matching Game Below."),
            "no-key": qsTr("Set the SteamGridDB Key in Preferences → Artwork → API Keys."),
            "no-igdb-key": qsTr("Set the IGDB Client ID and Secret in Preferences → Artwork → API Keys."),
            "no-id": qsTr("IGDB Could Not Resolve This Game: Check the Game Name or Set the IGDB ID."),
            "no-vndb-id": qsTr("VNDB Could Not Resolve This Game: Search Its Title or Set the VNDB ID."),
            "no-match": qsTr("No Exact Name Match. Pick One From the List."),
            "not-a-steam-app": qsTr("That Number Is Not a Steam AppID (a SteamGridDB Page ID Looks Similar)."),
            "not-found": qsTr("No Entry Found for That Game."),
            "blocked": qsTr("SteamGridDB Refused the Request (403). Try Again Later."),
            "network": qsTr("Could Not Reach the Artwork Servers."),
            "no-art": qsTr("No Artwork Found for That Game.")
        }
        var text = messages[status] || qsTr("No Artwork Found for That Game.")
        if (status === "ok") {
            text += providerSuffix(provider)
        }
        artResult = text
        refreshArtStatus()
    }

    // Fetch Artwork collected the candidates: open the chooser with fresh
    // JS arrays (a QVariantList lays out at zero width on Qt 6.11).
    function openArtworkGallery(data) {
        var map = data.groups || ({})
        var order = ["icon", "cover", "banner", "background"]
        var groups = []
        for (var i = 0; i < order.length; i++) {
            var kind = order[i]
            var source = map[kind] || []
            if (source.length === 0) {
                continue
            }
            var items = []
            for (var j = 0; j < source.length; j++) {
                var row = source[j]
                items.push({
                    "url": String(row.url || ""),
                    "thumb": String(row.thumb || row.url || ""),
                    "auto": row.auto === true,
                    "label": String(row.label || ""),
                    "note": String(row.note || "")
                })
            }
            groups.push({"kind": kind, "label": artKindLabel(kind), "items": items})
        }
        artGalleryProvider = String(data.provider || "")
        artGalleryIgdb = String(data.igdb_id || "")
        artGalleryVndb = String(data.vndb_id || "")
        artGalleryGame = String(data.game_id || "")
        if (groups.length === 0) {
            return
        }
        artResult = qsTr("Choose the Images to Download.")
        artStatusLabel.text = artResult
        artChooser.openWith(artDialogParent(), artGalleryProvider, groups)
    }

    function artKindLabel(kind) {
        return kind === "icon" ? qsTr("Icon")
            : (kind === "cover" ? qsTr("Cover")
            : (kind === "banner" ? qsTr("Banner") : qsTr("Background")))
    }

    // The chooser confirmed: download the picks, then let the model fill
    // the kinds this source cannot serve.
    function applyArtworkPicks(picks) {
        artResult = qsTr("Downloading the Chosen Artwork…")
        var err = gameModel.downloadArtworkChoices(
            editAppid,
            artGalleryProvider,
            artSourceField.text,
            artGalleryIgdb,
            artGalleryVndb,
            artGalleryGame,
            picks)
        var messages = {
            "": qsTr("Downloading the Chosen Artwork…"),
            "no-game": qsTr("Save the Game First."),
            "no-appid": qsTr("Enter a Steam AppID or Save the Game With a Name First."),
            "no-art": qsTr("No Artwork Was Chosen.")
        }
        artStatusLabel.text = messages[err] || err
    }

    function askChoice(purpose, items, arg) {
        pendingPrompt = purpose
        pendingArg = arg || ""
        choiceError.text = ""
        // Every row carries its label and value, so the ComboBox can show
        // the label (textRole) and acceptChoice can read the value. A bare
        // list of strings used to be fine; a list of objects without a
        // text role rendered as blank rows.
        var rows = []
        for (var i = 0; i < items.length; i++) {
            var item = items[i]
            if (item !== null && typeof item === "object") {
                rows.push({
                    "text": String(item.text),
                    "data": item.data,
                    "provider": String(item.provider || "")
                })
            } else {
                rows.push({"text": String(item), "data": item, "provider": ""})
            }
        }
        choiceBox.model = rows
        choiceBox.currentIndex = 0
        choicePrompt.openFor(artDialogParent())
    }

    function acceptChoice() {
        if (pendingPrompt === "gsPreset") {
            var names = gameModel.gamescopePresets()
            var args = gameModel.gamescopePreset(names[choiceBox.currentIndex] || "")
            if (args !== "") {
                gsArgs.text = args
            }
            choicePrompt.close()
        } else if (pendingPrompt === "mhTemplate") {            // Positional twin of the labels passed at the ask site.
            var values = ["default", "minimal", "fps-cap", "full", "empty"]
            var path = gameModel.createMangohudConfig(pendingArg, values[choiceBox.currentIndex] || "default")
            if (path === "") {
                choiceError.text = qsTr("Could Not Create the Config File.")
                return
            }
            choicePrompt.close()
            refreshMangohudConfigs(path.split("/").pop())
            if (!gameModel.openPath(path) && page !== null) {
                page.notify(qsTr("Could Not Open the Config File."))
            }
        } else if (pendingPrompt === "artGame") {
            var pick = choiceBox.model[choiceBox.currentIndex]
            choicePrompt.close()
            if (pick !== undefined && pick.data !== "") {
                artResult = ""
                var provider = String(pick.provider || pendingArg || "sgdb")
                // The pick only resolves the game; the chooser still comes
                // before any artwork is downloaded.
                var err = gameModel.fetchArtwork(
                    editAppid,
                    provider,
                    artSourceField.text,
                    igdbIdField.text.trim(),
                    vndbIdField.text.trim(),
                    String(pick.data))
                var messages = {
                    "": qsTr("Fetching Artwork…"),
                    "no-game": qsTr("Save the Game First."),
                    "no-appid": qsTr("Enter a Steam AppID or Save the Game With a Name First.")
                }
                artResult = messages[err] || err
                artStatusLabel.text = artResult
            }
        }
    }

    // The two bottom blocks toggle from their centered title checkboxes;
    // both choices persist in the preferences (the widgets kept the
    // preview flag in the Preferences dialog, the status box is ours).
    function setPreviewVisible(on) {
        if (previewVisible === on) {
            return
        }
        previewVisible = on
        gameModel.savePrefs({"showPreview": on})
    }

    function setDepStatusVisible(on) {
        if (depStatusVisible === on) {
            return
        }
        depStatusVisible = on
        gameModel.savePrefs({"showDependencyStatus": on})
    }

    function refreshProtonDB() {
        var info = editAppid !== ""
            ? gameModel.protonDBInfo(editAppid, steamAppIdField.text) : ({})
        protonDBTier = info.tier || ""
        protonDBBg = info.bg || ""
        protonDBFg = info.fg || ""
    }

    function isLocked(key) {
        return lockedFields.indexOf(key) >= 0
    }

    // Identity edit locks (Game ID and Game Name): unlocked only when the
    // user opens the padlock.
    function editLocked(key) {
        return unlockedFields.indexOf(key) < 0
    }

    function toggleEditLock(key) {
        var next = unlockedFields.slice()
        var at = next.indexOf(key)
        if (at >= 0) {
            next.splice(at, 1)
        } else {
            next.push(key)
        }
        unlockedFields = next
    }

    // The lock is part of the config: Save writes it, Cancel drops it.
    function toggleLock(key) {
        var next = lockedFields.slice()
        var at = next.indexOf(key)
        if (at >= 0) {
            next.splice(at, 1)
        } else {
            next.push(key)
        }
        lockedFields = next
    }

    // The lock beside the Game title: every field at once. Each row keeps
    // toggling on its own afterwards, so a partial set is one more click.
    function toggleAllLocks() {
        lockedFields = allLocked ? [] : lockableFields.slice()
    }

    // Where Search Data starts: the stored identity wins, then Steam when
    // the game links an AppID, then VNDB, which is what a local game did
    // before the window existed.
    function defaultMetadataProvider() {
        if (vndbIdField.text !== "") {
            return "vndb"
        }
        if (igdbIdField.text !== "") {
            return "igdb"
        }
        if ((fields.is_steam || false) || steamAppIdField.text !== "") {
            return "steam"
        }
        return "vndb"
    }

    // The identities the window edits, shown on Details so the target of
    // a download is visible without opening it.
    function matchedIdentity() {
        var parts = []
        if (fields.is_steam || false) {
            parts.push(qsTr("Steam %1").arg(String(fields.appid || "").replace(/^steam-/, "")))
        } else if (steamAppIdField.text.trim() !== "") {
            parts.push(qsTr("Steam %1").arg(steamAppIdField.text.trim()))
        }
        if (vndbIdField.text.trim() !== "") {
            var vndb = vndbIdField.text.trim()
            parts.push(qsTr("VNDB %1").arg(
                releaseDraft !== "" ? vndb + "/" + releaseDraft : vndb))
        }
        if (igdbIdField.text.trim() !== "") {
            parts.push(qsTr("IGDB %1").arg(igdbIdField.text.trim()))
        }
        return parts.length > 0 ? qsTr("Matches: %1").arg(parts.join(" · ")) : ""
    }

    function openSearchData() {
        if (editAppid === "") {
            return
        }
        searchBusy = false
        searchStatus = ""
        searchCandidates = []
        metadataRows = []
        searchQueryForced = false
        releaseRows = []
        releaseFor = ""
        releaseLoading = false
        languageFilter = ""
        searchSource = defaultMetadataProvider()
        searchSourceBox.currentIndex = Math.max(0,
            ["steam", "igdb", "vndb"].indexOf(searchSource))
        searchQueryField.text = nameField.text.trim()
        searchData.open(gameSettings)
        searchTabs.currentIndex = 0
        refreshProtonDB()
        // A known Steam AppID is looked up as the window opens: a Steam
        // game always has one, a local game only when it links a store
        // page. Without one the query row finds it by title.
        steamAutoName = false
        if (searchSource === "steam" && steamIdentity) {
            steamAutoName = true
            fetchIdentity()
        } else if (searchSource === "vndb" && vndbIdField.text.trim() !== "") {
            loadReleases()
        }
    }

    function openSearchDataArtwork() {
        if (editAppid === "") {
            return
        }
        if (searchSource === "") {
            searchSource = defaultMetadataProvider()
            searchSourceBox.currentIndex = Math.max(0,
                ["steam", "igdb", "vndb"].indexOf(searchSource))
        }
        refreshArtStatus()
        searchData.open(gameSettings)
        searchTabs.currentIndex = 1
    }

    // A local game's store link, with or without one already: the window
    // opens on the Steam source with the name ready, so the rating has a
    // target or can be pointed at another match.
    function openSearchDataFind() {
        if (editAppid === "") {
            return
        }
        openSearchData()
        searchQueryForced = true
        searchSource = "steam"
        searchSourceBox.currentIndex = 0
        searchQueryField.forceActiveFocus()
    }

    // The identity of the current source, from the draft fields.
    function storedIdentity() {
        if (searchSource === "vndb") {
            return vndbIdField.text.trim()
        }
        if (searchSource === "igdb") {
            return igdbIdField.text.trim()
        }
        if (searchSource === "steam") {
            return steamAppIdField.text.trim()
        }
        return ""
    }

    function setIdentity(source, value) {
        if (source === "vndb") {
            var next = String(value).toLowerCase()
            if (next !== vndbIdField.text.trim().toLowerCase()) {
                // Another visual novel: its releases replace this one's pick.
                releaseDraft = ""
                releaseRows = []
                releaseFor = ""
                languageFilter = ""
            }
            vndbIdField.text = next
            loadReleases()
        } else if (source === "igdb") {
            igdbIdField.text = String(value)
        } else if (source === "steam" && !(fields.is_steam || false)) {
            // A Steam game derives its AppID: the field is a local game's
            // store link.
            steamAppIdField.text = String(value)
            refreshProtonDB()
        }
    }

    // v2002 is a VNDB id, digits are an IGDB id or a Steam AppID.
    function looksLikeId(source, text) {
        var value = String(text).trim()
        if (value === "") {
            return false
        }
        return source === "vndb" ? /^v\d+$/i.test(value) : /^\d+$/.test(value)
    }

    function fetchIdentity() {
        if (searchSource === "igdb" && !gameModel.igdbConfigured()) {
            searchStatus = qsTr("Set the IGDB Client ID and Secret in Preferences → Artwork → API Keys.")
            return
        }
        if (searchSource === "steam" && !steamIdentity) {
            // No AppID: the query row finds one by title.
            return
        }
        searchBusy = true
        searchStatus = qsTr("Looking Up…")
        metadataRows = []
        gameModel.fetchMetadata(editAppid, searchSource, storedIdentity(),
            searchSource === "vndb" ? releaseDraft : "")
    }

    // Find: an ID goes straight to the provider, a name lists candidates.
    function searchDataAgain() {
        if (searchBusy) {
            return
        }
        if (editAppid === "") {
            searchStatus = qsTr("Save the Game First.")
            return
        }
        steamAutoName = false
        if (searchSource === "igdb" && !gameModel.igdbConfigured()) {
            searchStatus = qsTr("Set the IGDB Client ID and Secret in Preferences → Artwork → API Keys.")
            return
        }
        if (searchSource === "steam" && steamIdentity && !searchQueryForced) {
            // The AppID answers for itself: the query row is hidden here.
            searchCandidates = []
            metadataRows = []
            fetchIdentity()
            return
        }
        var query = searchQueryField.text.trim()
        if (query === "") {
            searchStatus = qsTr("Type a Name or an ID.")
            return
        }
        searchCandidates = []
        metadataRows = []
        if (looksLikeId(searchSource, query)) {
            setIdentity(searchSource, query)
            fetchIdentity()
            return
        }
        searchBusy = true
        searchStatus = qsTr("Searching…")
        gameModel.searchMetadata(editAppid, searchSource, query)
    }

    function changeSearchSource() {
        searchBusy = false
        searchStatus = ""
        searchCandidates = []
        metadataRows = []
        steamAutoName = false
        searchQueryForced = false
        searchSource = String(searchSourceBox.currentValue || "steam")
        if (searchSource === "steam" && steamIdentity) {
            steamAutoName = true
            fetchIdentity()
        } else if (searchSource === "vndb") {
            loadReleases()
        }
    }

    // The pick is part of the form: Save writes the identity, Cancel drops it.
    function pickCandidate(id) {
        searchCandidates = []
        setIdentity(searchSource, id)
        fetchIdentity()
    }

    // The release pick follows the same rule: it refetches with the draft,
    // Save writes it and Cancel drops it.
    function pickRelease(id) {
        releaseDraft = String(id || "")
        if (vndbIdField.text.trim() !== "") {
            fetchIdentity()
        }
    }

    // One list per visual-novel id and window open; a manual id edit re-keys
    // it. The rows stay in memory while the window is open.
    function loadReleases() {
        var id = vndbIdField.text.trim()
        if (id === "" || editAppid === "") {
            releaseRows = []
            releaseLoading = false
            return
        }
        if (releaseFor === id) {
            return
        }
        if (releaseFor !== "") {
            // Another visual novel: the old pick cannot apply to it.
            releaseDraft = ""
            languageFilter = ""
        }
        releaseFor = id
        releaseRows = []
        releaseLoading = true
        gameModel.fetchReleases(editAppid, "vndb", id)
    }

    // The empty entry means no release, so the visual-novel date stays. The
    // current pick remains visible when the language filter or a deleted
    // entry would hide it.
    function releaseChoices() {
        var out = [{
            "id": "",
            "name": qsTr("Earliest Release (Visual Novel)"),
            "detail": qsTr("No Release Pick: the Visual Novel Date and No Publisher"),
            "langs": []
        }]
        var picked = null
        var shown = false
        for (var i = 0; i < releaseRows.length; i++) {
            var row = releaseRows[i]
            var langs = row.langs || []
            var matches = languageFilter === "" || langs.indexOf(languageFilter) >= 0
            if (matches) {
                out.push(row)
            }
            if (releaseDraft !== "" && row.id === releaseDraft) {
                picked = row
                shown = matches
            }
        }
        if (releaseDraft !== "" && !shown) {
            var item = picked !== null ? {
                "id": picked.id,
                "name": qsTr("%1 (outside filter)").arg(picked.name),
                "detail": picked.detail || "",
                "langs": picked.langs || []
            } : {
                "id": releaseDraft,
                "name": qsTr("%1 (not in VNDB)").arg(releaseDraft),
                "detail": "",
                "langs": []
            }
            out.splice(1, 0, item)
        }
        return out
    }

    function releaseDetail(id) {
        var rows = releaseChoices()
        for (var i = 0; i < rows.length; i++) {
            if (rows[i].id === id) {
                return String(rows[i].detail || "")
            }
        }
        return ""
    }

    // The index follows the rows, the pick and the filter, so a rebuilt
    // model never leaves the combo on a stale row.
    function releaseIndex() {
        var rows = releaseChoices()
        for (var i = 0; i < rows.length; i++) {
            if (rows[i].id === releaseDraft) {
                return i
            }
        }
        return 0
    }

    // Language codes present in the fetched rows, with release counts.
    function languageChoices() {
        var counts = ({})
        var codes = []
        for (var i = 0; i < releaseRows.length; i++) {
            var langs = releaseRows[i].langs || []
            for (var j = 0; j < langs.length; j++) {
                var code = String(langs[j])
                if (counts[code] === undefined) {
                    counts[code] = 0
                    codes.push(code)
                }
                counts[code] += 1
            }
        }
        codes.sort()
        var out = [{ "text": qsTr("Any Language"), "data": "" }]
        for (var k = 0; k < codes.length; k++) {
            out.push({ "text": codes[k] + " (" + counts[codes[k]] + ")", "data": codes[k] })
        }
        return out
    }

    function languageIndex() {
        var rows = languageChoices()
        for (var i = 0; i < rows.length; i++) {
            if (rows[i].data === languageFilter) {
                return i
            }
        }
        return 0
    }

    // Reset: discard the fetched answer (nothing was written yet) and
    // leave the window as it was before the search.
    function resetMetadataSearch() {
        metadataRows = []
        searchStatus = ""
        searchCandidates = []
        previewAllCurrent.checked = false
        previewAllNew.checked = false
    }

    // The provider named in the preview's New column.
    function metadataSourceName() {
        if (searchSource === "vndb") {
            return qsTr("VNDB")
        }
        if (searchSource === "igdb") {
            return qsTr("IGDB")
        }
        return qsTr("Steam")
    }

    // The provider answered: the window shows the rows instead of writing,
    // so the current values stay visible next to the store answer. Only the
    // fields it answered become rows; the two columns carry one checkbox
    // per value (lists) or one exclusive pair (scalars).
    function showProviderAnswer(data) {
        searchBusy = false
        previewAllCurrent.checked = false
        previewAllNew.checked = false
        var rows = []
        function addScalar(key, field, current, next) {
            if (next === "") {
                return
            }
            // A repeated value is marked like a repeated list name: the
            // New side stays unchecked and the Current side keeps it.
            var same = current.trim() !== "" && current.trim() === next.trim()
            rows.push({
                "key": key,
                "field": field,
                "list": false,
                "locked": gameSettings.isLocked(key),
                "current": current,
                "next": next,
                "existing": same,
                // Typed values stay the default (fill-empty); an empty
                // current side preselects the provider value.
                "choice": current === "" ? "new" : "current"
            })
        }
        function addList(key, field, currentNames, newNames) {
            var incoming = previewItems(newNames)
            if (incoming.length === 0) {
                return
            }
            var current = previewItems(currentNames)
            var known = {}
            for (var i = 0; i < current.length; i++) {
                known[current[i].name.toLowerCase()] = true
            }
            for (var j = 0; j < incoming.length; j++) {
                if (known[incoming[j].name.toLowerCase()]) {
                    // Already in the game: struck through, visibly dimmer
                    // and unchecked, so the Current side keeps it.
                    incoming[j].existing = true
                    incoming[j].checked = false
                }
            }
            if (key === "age_ratings") {
                dropRivalBoard(current, incoming, ratingBoards())
            }
            rows.push({
                "key": key,
                "field": field,
                "list": true,
                "locked": gameSettings.isLocked(key),
                "currentItems": current,
                "newItems": incoming
            })
        }
        addScalar("description", qsTr("Description"), descriptionArea.text,
            String(data.description || ""))
        addList("developer", qsTr("Developer"), splitListItems(developerField.text),
            splitListItems(data.developer))
        addList("publisher", qsTr("Publisher"), splitListItems(publisherField.text),
            splitListItems(data.publisher))
        addList("genre", qsTr("Genre"), splitListItems(genreField.text),
            splitListItems(data.genre))
        addScalar("series", qsTr("Series"), seriesField.text, String(data.series || ""))
        addList("age_ratings", qsTr("Age Ratings"), ageRatings, data.age_ratings || [])
        addScalar("date", qsTr("Release Date"), dateField.text, String(data.date || ""))
        addList("tags", qsTr("Tags"), onlineTagList, data.tags || [])
        if (rows.length === 0) {
            // The opening lookup of a local game's linked AppID found
            // nothing: its title gets one chance before the message.
            if (steamAutoName && !(fields.is_steam || false)) {
                steamAutoName = false
                var query = searchQueryField.text.trim()
                if (query !== "") {
                    searchBusy = true
                    searchStatus = qsTr("Searching…")
                    gameModel.searchMetadata(editAppid, "steam", query)
                    return
                }
            }
            steamAutoName = false
            searchStatus = qsTr("No Metadata Found.")
            return
        }
        steamAutoName = false
        searchStatus = ""
        pendingLinks = data.links || []
        metadataRows = rows
    }

    // Apply writes the chosen value of each row: the checked lists and the
    // picked side of every scalar. A locked row or a row writing nothing is
    // kept, and Save still writes the config.
    function applyMetadataRows() {
        var targets = {
            "description": descriptionArea,
            "developer": developerField,
            "publisher": publisherField,
            "genre": genreField,
            "series": seriesField,
            "date": dateField
        }
        var applied = 0
        var kept = 0
        for (var i = 0; i < metadataRows.length; i++) {
            var row = metadataRows[i]
            if (row.locked) {
                kept++
                continue
            }
            if (!row.list) {
                if (row.choice !== "new" || row.next === "") {
                    kept++
                    continue
                }
                targets[row.key].text = row.next
                applied++
                continue
            }
            var result = previewListResult(row)
            if (result.length === 0) {
                kept++
                continue
            }
            if (row.key === "tags") {
                onlineTagList = result
                onlineTags = result.join(", ")
            } else if (row.key === "age_ratings") {
                ageRatings = result
            } else {
                targets[row.key].text = result.join("; ")
            }
            applied++
        }
        // Provider page links ride along on Apply: append the urls the
        // rows do not carry yet, filling the seeded blank row first;
        // manual rows are never rewritten here.
        var knownUrls = {}
        var blankRow = -1
        for (var r = 0; r < linksModel.count; r++) {
            var rowUrl = String(linksModel.get(r).url).trim()
            knownUrls[rowUrl] = true
            if (rowUrl === "" && blankRow < 0) {
                blankRow = r
            }
        }
        for (var p = 0; p < pendingLinks.length; p++) {
            var candidate = pendingLinks[p]
            var url = String((candidate && candidate.url) || "").trim()
            if (url === "" || knownUrls[url]) {
                continue
            }
            knownUrls[url] = true
            if (blankRow >= 0) {
                linksModel.setProperty(blankRow, "name", String(candidate.name || ""))
                linksModel.setProperty(blankRow, "url", url)
                blankRow = -1
            } else {
                linksModel.append({"name": String(candidate.name || ""), "url": url})
            }
            applied++
        }
        pendingLinks = []
        if (applied === 0) {
            searchStatus = qsTr("Nothing to Fill.")
        } else if (kept > 0) {
            searchStatus = qsTr("Loaded; Typed Fields Kept.")
        } else {
            searchStatus = qsTr("Metadata Loaded.")
        }
    }

    function refreshPreview() {
        var res = gameModel.previewCommand(editAppid, collect())
        var lines = [res.command]
        var warns = res.warnings || []
        for (var i = 0; i < warns.length; i++) {
            lines.push("# warning: " + warns[i])
        }
        previewText.text = lines.join("\n")
        // Widgets parity: "Will launch with: A · B". An empty model string
        // means no wrapper, translated here.
        var w = res.wrappers || ""
        previewWrappers.text = (w === "" || w === "No wrappers enabled")
            ? qsTr("No Wrappers Enabled")
            : qsTr("Will Launch with: %1").arg(w)
        refreshDependencyStatus(false)
        previewSnapshot = snapshot()
    }

    // Widgets _wire_preview: every field edit refreshed the preview (and
    // the statuses behind it). Instead of wiring each of the dozens of
    // controls, the poll below compares the draft — `snapshot()` is the
    // same JSON the dirty check uses — and refreshes when it moved.
    function refreshPreviewIfStale() {
        if (snapshot() !== previewSnapshot) {
            refreshPreview()
        }
    }

    // Widgets Dependency Status: the draft's tools/paths as two columns of
    // ✓/⚠/● lines. `checkSteam` forces a fresh Steam launch-options probe
    // (the dialog asks on open; tab switches reuse the last one).
    function refreshDependencyStatus(checkSteam) {
        var rows = gameModel.dependencyStatus(editAppid, collect(), checkSteam === true)
        var out = []
        for (var i = 0; i < rows.length; i++) {
            out.push({
                "kind": rows[i].kind,
                "msg": rows[i].msg,
                "args": rows[i].args || [],
                "link": rows[i].link || ""
            })
        }
        statusBox.statusRows = out
    }

    // The model names the message ("msg") and passes its "%1..%n" values:
    // the wording lives here so lupdate sees every literal (the widgets
    // built these strings in Python, where they stayed untranslatable).
    function statusText(row) {
        var args = row.args || []
        switch (row.msg) {
        case "binary-ok":
            return qsTr("%1 — %2").arg(args[0]).arg(args[1])
        case "binary-off":
            return qsTr("%1 — %2 (Off)").arg(args[0]).arg(args[1])
        case "binary-missing":
            return qsTr("%1 Not Found in PATH — Skipped at Launch").arg(args[0])
        case "binary-missing-fatal":
            return qsTr("%1 Not Found in PATH — Launch Will Fail").arg(args[0])
        case "binary-absent":
            return qsTr("%1 Not Installed (Feature Off)").arg(args[0])
        case "prefix-none":
            return qsTr("No Custom Prefix — Game Launches Directly")
        case "hook-ok":
            return qsTr("%1: %2").arg(args[0]).arg(args[1])
        case "hook-missing":
            return qsTr("%1 Not Found: %2").arg(args[0]).arg(args[1])
        case "ludusavi-flatpak":
            return qsTr("Ludusavi via Flatpak (%1) — May Not See Wine/Proton Prefixes").arg(args[0])
        case "steam-ok":
            return qsTr("Steam Launch Options: %1").arg(args[0])
        case "steam-stale":
            return qsTr("Steam Runs %1 (%2) — This GUI Is %3").arg(args[0]).arg(args[1]).arg(args[2])
        case "steam-no-binary":
            return qsTr("Steam Launch Options Use tkarcade, Which Is Not in PATH")
        case "steam-missing":
            return qsTr("Steam Launch Options Lack tkarcade (Add: tkarcade %command%)")
        case "steam-unknown":
            return qsTr("Steam Userdata Not Found")
        }
        return ""
    }

    // The widgets picked its status colors from the theme's darkness
    // (game_dialog._is_dark_theme): same pairs, same marks.
    function statusColor(kind) {
        var colors = statusDark
            ? {"ok": "#7ee787", "warn": "#f47067", "note": "#e3b341"}
            : {"ok": "#1a7f37", "warn": "#d1242f", "note": "#9a6700"}
        return colors[kind] || colors["note"]
    }

    function escapeStatusText(text) {
        return String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    }

    function statusLine(row) {
        var mark = row.kind === "warn" ? "⚠" : (row.kind === "note" ? "●" : "✓")
        var body = escapeStatusText(statusText(row))
        if (row.link !== undefined && row.link !== "") {
            body += " (<a href=\"" + row.link + "\">" + qsTr("Open Folder") + "</a>)"
        }
        return "<span style=\"color:" + statusColor(row.kind) + "; font-weight:bold;\">"
            + mark + "</span> " + body
    }

    function save() {
        pendingGate = "save"
        if (saveFields()) {
            finish("saved")
        }
    }

    // Write the form; false means a validation error (or the downgrade
    // gate, which needs pendingGate set by the caller) is on screen and
    // the window must stay open.
    function saveFields() {
        if (newerVersion) {
            askNewerOverwrite()
            return false
        }
        // Saving a game with an executable but no name uses the derived
        // name, so a hand-typed path works as well as the Browse button.
        if (!defaultsMode && nameField.text.trim() === ""
                && exeField.text.trim() !== "") {
            nameField.text = gameModel.suggestGameName(exeField.text.trim())
        }
        // Steam games must name the type explicitly: no auto-detection and
        // no silent guess (the launcher refuses with exit 18). The defaults
        // template may stay unset, which keeps new games unset too.
        if (!defaultsMode && (fields.is_steam || false) && runtimeTypeBox.currentIndex < 0) {
            settingsError.text = qsTr("Choose the Runtime: Proton or Native (Steam Runtime).")
            return false
        }
        if (!gameModel.metadataDateValid(dateField.text)) {
            settingsError.text = qsTr("Release Date Must Be YYYY-MM-DD, YYYY-MM or YYYY.")
            return false
        }
        if (profileMode) {
            if (!gameModel.saveProfileEditor(profileName, collect())) {
                settingsError.text = qsTr("Could Not Save the Profile.")
                return false
            }
            markClean()
            newerVersion = false
            return true
        }
        if (defaultsMode) {
            if (!gameModel.saveDefaults(collect())) {
                settingsError.text = qsTr("Could Not Save the Defaults.")
                return false
            }
            markClean()
            newerVersion = false
            return true
        }
        // An unlocked Game ID is applied before the form writes its fields
        // under the new ID. A locked ID ignores the typed text.
        if (editAppid !== "" && !gameSettings.editLocked("id")) {
            var typedId = appidField.text.trim()
            if (typedId !== editAppid) {
                var result = gameModel.renameGameId(editAppid, typedId)
                if (String(result.error || "") !== "") {
                    settingsError.text = result.error
                    return false
                }
                editAppid = String(result.id || typedId)
                appidField.text = editAppid
            }
        }
        var created = gameModel.saveGame(editAppid, collect())
        if (created === "") {
            settingsError.text = editAppid === ""
                ? qsTr("Name and a Valid Executable Are Required.")
                : qsTr("Could Not Save the Game.")
            return false
        }
        markClean()
        newerVersion = false
        var renamed = editAppid !== "" && created !== editAppid
        if (page !== null) {
            page.select(created)
            if (renamed) {
                page.notify(qsTr("Game ID Changed to %1.").arg(created))
            }
        }
        editAppid = created
        return true
    }

    // "Save & Launch" (editor only): persist, then hand the launch back.
    function saveAndLaunch() {
        pendingGate = "saveLaunch"
        if (saveFields()) {
            finish("launch")
        }
    }

    // "Launch" (editor only): widgets parity -- run with the *saved*
    // config, unsaved edits discarded.
    function launchWithoutSave() {
        finish("launch")
    }

    function askProfileName(purpose) {
        pendingPrompt = purpose
        pendingName = ""
        promptField.text = ""
        promptError.text = ""
        namePrompt.open(gameSettings)
    }

    function askGlobalProfileName(purpose) {
        pendingPrompt = purpose
        pendingName = ""
        promptField.text = purpose === "renameGlobal" ? profileName : ""
        promptError.text = ""
        namePrompt.open(gameSettings)
    }

    function switchGlobalProfile(index) {
        var name = index >= 0 ? gameSettings.profileChoices[index] : "Default"
        if (name === profileName) {
            return
        }
        if (isDirty()) {
            pendingProfile = name
            setupConfirm("discardGlobal", qsTr("Unsaved Changes"),
                qsTr("Discard the Unsaved Changes to Profile '%1'?").arg(profileName),
                qsTr("Discard"))
            confirmDialog.softIcon = true
            confirmDialog.open(gameSettings)
            profilesBox.currentIndex = Math.max(0, gameSettings.profileChoices.indexOf(profileName))
            return
        }
        openProfiles(name)
    }

    function acceptProfileName() {
        var name = promptField.text.trim()
        if (name === "") {
            promptError.text = qsTr("Give the Profile a Name.")
            return
        }
        if (pendingPrompt === "newGlobal" || pendingPrompt === "renameGlobal") {
            if (name === "Default") {
                promptError.text = qsTr("Default Is Reserved.")
                return
            }
            if (pendingPrompt === "newGlobal") {
                if (gameModel.globalProfileExists(name)) {
                    promptError.text = qsTr("A Profile with This Name Already Exists.")
                    return
                }
                if (!gameModel.saveProfileEditor(name, collect())) {
                    promptError.text = qsTr("Could Not Save the Profile.")
                    return
                }
            } else {
                if (isDirty() && !gameModel.saveProfileEditor(profileName, collect())) {
                    promptError.text = qsTr("Could Not Save the Profile.")
                    return
                }
                if (!gameModel.renameGlobalProfile(profileName, name)) {
                    promptError.text = qsTr("Could Not Rename the Profile.")
                    return
                }
            }
            namePrompt.close()
            openProfiles(name)
            return
        }
        if (pendingPrompt === "mhName") {
            namePrompt.close()
            gameSettings.askChoice("mhTemplate", [
                qsTr("Copy of MangoHud.conf"),
                qsTr("Minimal Overlay"),
                qsTr("FPS Limiter Overlay"),
                qsTr("Full Metrics Overlay"),
                qsTr("Empty File")
            ], name)
            return
        }
    }

    Connections {
        target: gameModel
        function onConfigRestored(appid) {
            if (appid === editAppid) {
                reloadApplied()
            }
        }
    }

    Connections {
        target: gameModel
        // A background fetch landed: the cache behind the rows changed
        // under the open dialog.
        function onRefreshed() {
            if (editAppid !== "") {
                refreshArtStatus()
            }
        }
        function onArtworkFetched(appid, status, provider) {
            if (appid === editAppid) {
                showFetchResult(status, provider)
            }
        }
        // Fetch Artwork resolved the IGDB game: keep the draft identity in
        // step so a later Save cannot overwrite the stored one with empty.
        function onIgdbResolved(appid, id) {
            if (appid === editAppid) {
                igdbIdField.text = String(id)
            }
        }
        // Fetch Artwork resolved the visual novel: keep the draft identity
        // and its release list in step with the stored one.
        function onVndbResolved(appid, id) {
            if (appid === editAppid) {
                vndbIdField.text = String(id)
                loadReleases()
            }
        }
        function onMetadataFetched(appid, data) {
            if (appid === editAppid) {
                showProviderAnswer(data || {})
            }
        }
        // The title matched provider entries: list them in the window and
        // let the pick decide which game it is.
        function onMetadataChoices(appid, rows) {
            if (appid !== editAppid) {
                return
            }
            searchBusy = false
            searchStatus = ""
            searchCandidates = rows
            if (rows.length === 0) {
                searchStatus = qsTr("No Metadata Found.")
            }
        }
        // The release list arrived for the visual novel the window shows.
        function onMetadataReleases(appid, target, rows) {
            if (appid !== editAppid) {
                return
            }
            if (target !== vndbIdField.text.trim()) {
                return
            }
            releaseLoading = false
            releaseRows = rows || []
        }
        // Fetch Artwork collected the candidates: the chooser shows them
        // and nothing is written until it is confirmed.
        function onArtworkGallery(appid, data) {
            if (appid === editAppid && gameSettings.visible) {
                openArtworkGallery(data || ({}))
            }
        }
        // The name matched several provider entries: ask which one.
        function onArtworkChoices(appid, rows) {
            // A late answer must not reopen the prompt for another game.
            if (appid !== editAppid || !gameSettings.visible) {
                return
            }
            var items = []
            for (var i = 0; i < rows.length; i++) {
                items.push({
                    "text": rows[i].name,
                    "data": rows[i].id,
                    "provider": String(rows[i].provider || "sgdb")
                })
            }
            if (items.length > 0) {
                gameSettings.askChoice("artGame", items, String(items[0].provider || "sgdb"))
            }
        }
        // The prefix delete finished in a worker: show a failure, else
        // re-read the prefix hint.
        function onPrefixCleared(appid, message) {
            if (appid !== editAppid) {
                return
            }
            if (message !== "" && message.indexOf("Cleared") !== 0) {
                settingsError.text = message
            } else {
                refreshPrefixHint()
            }
        }
        // The Steam launch-options probe finished in the background: the
        // dialog re-renders the row from the cache.
        function onSteamStatusReady(appid) {
            if (appid === editAppid) {
                refreshDependencyStatus(false)
            }
        }
        // Managed runtime versions changed (download or extraction): the
        // graphics pickers list what is actually installed.
        function onArchivesChanged() {
            if (editAppid !== "") {
                refreshGfx(false)
            }
        }
    }

    Connections {
        target: gameModel
        function onDisplayModesFinished(modes) {
            var keep = dmodeCurrentText()
            var items = [{"text": "", "data": ""}]
            dmodeCurrent = ""
            for (var i = 0; i < modes.length; i++) {
                items.push({"text": modes[i][0], "data": modes[i][1]})
                if (modes[i][2]) {
                    dmodeCurrent = modes[i][1]
                }
            }
            dmodeModel = items
            var idx = -1
            for (var j = 0; j < items.length; j++) {
                if (items[j].data !== "" && items[j].data === keep) {
                    idx = j
                }
            }
            if (idx >= 0) {
                dmodeBox.currentIndex = idx
            } else {
                dmodeBox.editText = keep
            }
            updateDip()
        }
    }

    Connections {
        target: gameModel
        // The verb list arrives from a worker on the first open (the
        // parser pays `winetricks list-all`); later opens are cached.
        function onVerbCatalogReady(rows) {
            var out = []
            for (var i = 0; i < rows.length; i++) {
                out.push({
                    "verb": rows[i].verb || "",
                    "description": rows[i].description || "",
                    "category": rows[i].category || ""
                })
            }
            gameSettings.verbCatalog = out
            gameSettings.verbsLoading = false
            gameSettings.filterVerbs(verbFilterField.text)
        }
        // The interactive tool exited: it may have written to the log, and
        // a non-zero exit leaves its output in the per-game log.
        function onVerbToolClosed(status, detail) {
            gameSettings.refreshInstalledVerbs()
            if (status === "failed") {
                settingsError.text = qsTr("The Tool Exited Unexpectedly — See %1").arg(detail)
            }
        }
    }

    Connections {
        target: gameModel
        function onCoverageFinished(status, detail) {
            var messages = {
                "covered": qsTr("Ludusavi Covers This Game.\n%1").arg(detail),
                "no-local-saves": qsTr("Manifest Entry Exists, but No Saves Found.\n%1").arg(detail),
                "no-entry": qsTr("No Manifest Entry for This Game.\nAdd a Custom Game Entry in Ludusavi to Enable Backups."),
                "unavailable": qsTr("Could Not Check Coverage:\n%1").arg(detail)
            }
            settingsError.text = messages[status] || detail
        }
    }

    // Live preview/status while the dialog is open (widgets _wire_preview
    // reacted to every widget). Cheap: `refreshPreviewIfStale` bails out
    // unless the draft changed.
    Timer {
        objectName: "previewPoller"
        interval: 200
        repeat: true
        running: gameSettings.visible
        onTriggered: {
            gameSettings.refreshChangedFields()
            gameSettings.refreshPreviewIfStale()
        }
    }

    Shortcut {
        objectName: "settingsSaveShortcut"
        sequence: "Ctrl+S"
        context: Qt.WindowShortcut
        enabled: gameSettings.visible
        onActivated: gameSettings.save()
    }

    ColumnLayout {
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
        // Enter hits the default button like the widgets QDialog (each
        // prompt window handles its own Enter); a focused TextArea keeps
        // Return.
        Keys.onReturnPressed: (event) => {
            event.accepted = true
            gameModel.pressDefault(gameSettings, ["settingsSaveLaunch", "settingsSave"])
        }
        // Profile is a preset of the whole config, not of one tab: the
        // selector sits above the TabBar and stays reachable everywhere.
        RowLayout {
            objectName: "settingsProfilesBar"
            Layout.fillWidth: true
            visible: defaultsMode
            Controls.Label {
                text: qsTr("Profile")
            }
            AppComboBox {
                id: profilesBox
                objectName: "settingsProfilesChoice"
                Layout.fillWidth: true
                model: gameSettings.profileChoices
                onActivated: (index) => gameSettings.switchGlobalProfile(index)
            }
            Controls.Button {
                objectName: "settingsGlobalNew"
                text: qsTr("New…")
                onClicked: gameSettings.askGlobalProfileName("newGlobal")
            }
            Controls.Button {
                objectName: "settingsGlobalRename"
                text: qsTr("Rename…")
                enabled: gameSettings.profileMode
                onClicked: gameSettings.askGlobalProfileName("renameGlobal")
            }
            Controls.Button {
                objectName: "settingsGlobalDelete"
                text: qsTr("Delete")
                enabled: gameSettings.profileMode
                onClicked: {
                    gameSettings.setupConfirm("deleteGlobal", qsTr("Delete Profile"),
                        qsTr("Delete Profile '%1'? This Cannot Be Undone.").arg(gameSettings.profileName),
                        qsTr("Delete"))
                    confirmDialog.open(gameSettings)
                }
            }
        }
        Controls.TabBar {
            id: tabBar
            objectName: "settingsTabs"
            Layout.fillWidth: true
            onCurrentIndexChanged: {
                gameSettings.refreshPreview()
                if (currentItem === sysTab && !gameSettings.audioSinksLoaded) {
                    gameSettings.audioSinksLoaded = true
                    gameSettings.refreshAudioSinks(gameSettings.audioSinkData())
                }
            }
            Controls.TabButton {
                text: qsTr("Details")
            }
            Controls.TabButton {
                objectName: "settingsTabRuntime"
                text: qsTr("Execution")
            }
            Controls.TabButton {
                text: qsTr("Commands")
            }
            Controls.TabButton {
                text: qsTr("Performance")
            }
            Controls.TabButton {
                text: qsTr("Display")
            }
            Controls.TabButton {
                id: sysTab
                text: qsTr("System")
            }
        }
        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            objectName: "settingsStack"
            currentIndex: tabBar.currentIndex
            Controls.ScrollView {
                id: generalScroll
                clip: true
                objectName: "settingsGeneralScroll"
                Layout.fillWidth: true
                Layout.fillHeight: true
                // The page must not size the tab from its content: the
                // viewport height below would then feed back into the
                // layout that allocates it.
                implicitHeight: 0
                // ScrollView takes its scrollable size from the content's
                // implicitHeight; a plain Item has none, so sizing the
                // wrapper with `height:` leaves contentHeight at -1 and the
                // content is squeezed into the viewport (nothing scrolls).
                Item {
                    width: parent.width
                    // At least the viewport, so the Description field can
                    // stretch and shrink with the window instead of leaving
                    // an empty band below the sections.
                    implicitHeight: Math.max(generalColumn.implicitHeight, generalScroll.height)
                    ColumnLayout {
                        id: generalColumn
                        // One label column for the tab, so the fields of every
                        // section start at the same x.
                        property real labelWidth: Math.max(generalForm.naturalLabelWidth,
                                                           infoForm.naturalLabelWidth,
                                                           Math.ceil(descriptionLabel.implicitWidth))
                        width: parent.width
                        height: parent.height
                        spacing: Kirigami.Units.smallSpacing
                        // The template has no game: this tab only says so.
                        Controls.Label {
                            id: defaultsDetailsNote
                            objectName: "settingsDefaultsDetailsNote"
                            Layout.fillWidth: true
                            Layout.leftMargin: Kirigami.Units.largeSpacing * 2
                            Layout.rightMargin: Kirigami.Units.largeSpacing * 2
                            Layout.topMargin: Kirigami.Units.largeSpacing
                            visible: defaultsMode && !profileMode
                            wrapMode: Text.WordWrap
                            horizontalAlignment: Text.AlignHCenter
                            text: qsTr("Game Identity, Metadata and Notes Are Per Game; Set Them in the Game's Settings.")
                        }
                        Controls.Label {
                            objectName: "settingsProfileDetailsNote"
                            Layout.fillWidth: true
                            Layout.leftMargin: Kirigami.Units.largeSpacing * 2
                            Layout.rightMargin: Kirigami.Units.largeSpacing * 2
                            Layout.topMargin: Kirigami.Units.largeSpacing
                            visible: profileMode
                            wrapMode: Text.WordWrap
                            horizontalAlignment: Text.AlignHCenter
                            text: qsTr("Only Categories, Age Ratings and Region Are Shared from Details; Other Information, Artwork and Notes Stay per Game.")
                        }
                        SectionBox {
                            objectName: "settingsGameBox"
                            title: profileMode ? qsTr("Categories") : qsTr("Game")
                            Layout.fillWidth: true
                            // Identity is per game: the template has no game.
                            // A named profile still carries Categories.
                            visible: !defaultsMode || profileMode
                            actions: RowLayout {
                                spacing: Kirigami.Units.smallSpacing
                                Item {
                                    objectName: "settingsFavoriteBox"
                                    visible: !defaultsMode
                                    Layout.preferredWidth: Kirigami.Units.gridUnit * 1.8
                                    Layout.preferredHeight: Kirigami.Units.gridUnit * 1.8
                                    Controls.Button {
                                        id: favoriteCheck
                                        objectName: "settingsFavorite"
                                        anchors.fill: parent
                                        display: Controls.AbstractButton.IconOnly
                                        checkable: true
                                        Accessible.name: checked
                                            ? qsTr("Remove from Favorites")
                                            : qsTr("Add to Favorites")
                                        icon.name: checked ? "starred" : "non-starred"
                                        Controls.ToolTip.text:
                                            (gameSettings.fieldChanged("favorite") ? "● " : "")
                                            + (checked
                                                ? qsTr("Remove from Favorites")
                                                : qsTr("Add to Favorites"))
                                            + "\n" + qsTr("Show a Star for This Game in the Library")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Label {
                                        objectName: "settingsFavoriteChanged"
                                        visible: !defaultsMode
                                            && gameSettings.fieldChanged("favorite")
                                        anchors.right: parent.right
                                        anchors.top: parent.top
                                        text: "●"
                                        font.pixelSize: 10
                                    }
                                }
                                Item {
                                    objectName: "settingsHiddenBox"
                                    visible: !defaultsMode
                                    Layout.preferredWidth: Kirigami.Units.gridUnit * 1.8
                                    Layout.preferredHeight: Kirigami.Units.gridUnit * 1.8
                                    Controls.Button {
                                        id: hiddenCheck
                                        objectName: "settingsHidden"
                                        anchors.fill: parent
                                        display: Controls.AbstractButton.IconOnly
                                        checkable: true
                                        Accessible.name: checked
                                            ? qsTr("Unhide Game")
                                            : qsTr("Hide Game")
                                        icon.name: checked
                                            ? gameModel.iconName([
                                                "view-hidden", "hide-symbolic", "password-show-off"])
                                            : gameModel.iconName([
                                                "view-visible", "visibility", "show-symbolic",
                                                "hide-symbolic"])
                                        Controls.ToolTip.text:
                                            (gameSettings.fieldChanged("hidden") ? "● " : "")
                                            + (checked ? qsTr("Unhide Game") : qsTr("Hide Game"))
                                            + "\n" + qsTr("Keeps the Game Installed and Launchable; Only the Library Hides It")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Label {
                                        objectName: "settingsHiddenChanged"
                                        visible: !defaultsMode
                                            && gameSettings.fieldChanged("hidden")
                                        anchors.right: parent.right
                                        anchors.top: parent.top
                                        text: "●"
                                        font.pixelSize: 10
                                    }
                                }
                                Controls.Button {
                                    objectName: "settingsLockAll"
                                    visible: !profileMode
                                    // The global counterpart of the per-row
                                    // locks: same list, one click for all. A
                                    // Button with a fixed square: the style's
                                    // ToolButton stays frameless.
                                    Layout.preferredWidth: Kirigami.Units.gridUnit * 1.8
                                    Layout.preferredHeight: Kirigami.Units.gridUnit * 1.8
                                    display: Controls.AbstractButton.IconOnly
                                    Accessible.name: gameSettings.allLocked
                                        ? qsTr("Unlock Every Metadata Field")
                                        : qsTr("Lock Every Metadata Field")
                                    icon.name: gameModel.iconName(gameSettings.allLocked
                                        ? ["object-locked", "changes-prevent-symbolic", "lock"]
                                        : ["object-unlocked", "changes-allow-symbolic", "lock"])
                                    onClicked: gameSettings.toggleAllLocks()
                                    Controls.ToolTip.text: gameSettings.allLocked
                                        ? qsTr("Unlock Every Metadata Field")
                                        : qsTr("Lock Every Metadata Field")
                                    Controls.ToolTip.visible: hovered
                                }
                            }
                            WidgetsFormLayout {
                                labelWidth: generalColumn.labelWidth
                                id: generalForm
                                objectName: "settingsGeneralForm"
                                // Fill the panel like the widgets form layout:
                                // labels in their own right-aligned column,
                                // fields stretched to the frame edge.
                                Layout.fillWidth: true
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: editAppid !== ""
                                    KirigamiLayouts.FormData.label: qsTr("Game ID:")
                                    Controls.TextField {
                                        id: appidField
                                        objectName: "settingsAppid"
                                        readOnly: (fields.is_steam || false)
                                            || gameSettings.editLocked("id")
                                        Layout.fillWidth: true
                                    }
                                    EditLockButton {
                                        visible: !(fields.is_steam || false)
                                        key: "id"
                                        locked: gameSettings.editLocked("id")
                                        onClicked: gameSettings.toggleEditLock("id")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "name", qsTr("Game Name:"))
                                    Controls.TextField {
                                        id: nameField
                                        objectName: "settingsName"
                                        // Always shown per-game (widgets parity);
                                        // readonly for Steam and while the identity
                                        // lock is closed (a new game starts open so
                                        // its name can be typed).
                                        readOnly: (fields.is_steam || false)
                                            || (editAppid !== ""
                                                && gameSettings.editLocked("name"))
                                        placeholderText: qsTr("Game Name")
                                        Layout.fillWidth: true
                                        onEditingFinished: gameSettings.refreshPrefixHint()
                                    }
                                    EditLockButton {
                                        visible: !(fields.is_steam || false) && editAppid !== ""
                                        key: "name"
                                        locked: gameSettings.editLocked("name")
                                        onClicked: gameSettings.toggleEditLock("name")
                                    }
                                }
                                // Optional identity extras, rendered as
                                // name suffixes in the library; the saved
                                // name never carries them.
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "version", qsTr("Version:"))
                                    Controls.TextField {
                                        id: versionField
                                        objectName: "settingsVersion"
                                        placeholderText: qsTr("Shown as Name [Version]")
                                        Layout.fillWidth: true
                                    }
                                    LockButton {
                                        key: "version"
                                        locked: gameSettings.isLocked("version")
                                        onClicked: gameSettings.toggleLock("version")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "date", qsTr("Release Date:"))
                                    Controls.TextField {
                                        id: dateField
                                        objectName: "settingsDate"
                                        placeholderText: qsTr("YYYY-MM-DD, YYYY-MM or YYYY")
                                        Layout.fillWidth: true
                                    }
                                    LockButton {
                                        key: "date"
                                        locked: gameSettings.isLocked("date")
                                        onClicked: gameSettings.toggleLock("date")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "status", qsTr("Status:"))
                                    AppComboBox {
                                        id: gameStatusBox
                                        objectName: "settingsStatus"
                                        Layout.fillWidth: true
                                        textRole: "text"
                                        valueRole: "data"
                                        model: [
                                            {"text": qsTr("Not Set"), "data": ""},
                                            {"text": qsTr("Abandoned"), "data": "abandoned"},
                                            {"text": qsTr("Beaten"), "data": "beaten"},
                                            {"text": qsTr("Completed"), "data": "completed"},
                                            {"text": qsTr("Not Played"), "data": "not_played"},
                                            {"text": qsTr("On Hold"), "data": "on_hold"},
                                            {"text": qsTr("Plan to Play"), "data": "plan_to_play"},
                                            {"text": qsTr("Played"), "data": "played"},
                                            {"text": qsTr("Playing"), "data": "playing"}
                                        ]
                                    }
                                    LockButton {
                                        key: "status"
                                        locked: gameSettings.isLocked("status")
                                        onClicked: gameSettings.toggleLock("status")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "tag", qsTr("State Tag:"))
                                    Controls.TextField {
                                        id: tagField
                                        objectName: "settingsTag"
                                        placeholderText: qsTr("Shown as Name (TAG)")
                                        Layout.fillWidth: true
                                    }
                                    LockButton {
                                        key: "tag"
                                        locked: gameSettings.isLocked("tag")
                                        onClicked: gameSettings.toggleLock("tag")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "categories", qsTr("Categories:"))
                                    Controls.TextField {
                                        id: catsField
                                        objectName: "settingsCats"
                                        placeholderText: qsTr("Action, Retro (Comma-Separated)")
                                        Layout.fillWidth: true
                                    }
                                    Controls.Button {
                                        objectName: "settingsCatsAdd"
                                        icon.name: gameModel.iconName(["list-add-symbolic", "list-add"])
                                        Controls.ToolTip.text: qsTr("Add Categories")
                                        Controls.ToolTip.visible: hovered
                                        onClicked: gameSettings.openCatsPicker()
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !defaultsMode
                                    Item {
                                        Layout.fillWidth: true
                                    }
                                    Controls.Button {
                                        objectName: "settingsHistory"
                                        text: qsTr("Version History…")
                                        onClicked: configHistoryDialog.openFor(editAppid, gameSettings)
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !gameSettings.defaultsMode
                                    KirigamiLayouts.FormData.label: qsTr("ProtonDB:")
                                    Controls.Button {
                                        objectName: "settingsProtonDB"
                                        enabled: (fields.is_steam || false) || steamAppIdField.text !== ""
                                        Layout.preferredHeight: Kirigami.Units.gridUnit * 1.8
                                        Layout.minimumWidth: Kirigami.Units.gridUnit * 7
                                        Layout.maximumWidth: Kirigami.Units.gridUnit * 10
                                        text: gameSettings.protonDBTier !== ""
                                            ? gameSettings.protonDBTier : qsTr("Not Rated")
                                        font.bold: gameSettings.protonDBTier !== ""
                                        background: Rectangle {
                                            radius: 4
                                            color: gameSettings.protonDBBg !== ""
                                                ? gameSettings.protonDBBg : "transparent"
                                            border.width: gameSettings.protonDBBg !== "" ? 0 : 1
                                            border.color: Kirigami.Theme.disabledTextColor
                                        }
                                        contentItem: Controls.Label {
                                            horizontalAlignment: Text.AlignHCenter
                                            verticalAlignment: Text.AlignVCenter
                                            elide: Text.ElideRight
                                            text: gameSettings.protonDBTier !== ""
                                                ? gameSettings.protonDBTier : qsTr("Not Rated")
                                            color: gameSettings.protonDBFg !== ""
                                                ? gameSettings.protonDBFg : Kirigami.Theme.textColor
                                        }
                                        onDoubleClicked: {
                                            if (!gameModel.openProtonDB(editAppid, steamAppIdField.text)) {
                                                settingsError.text = qsTr("Could Not Open the ProtonDB Page.")
                                            }
                                        }
                                        Controls.ToolTip.text: qsTr("Double-Click to Open the ProtonDB Page")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    // A local game without a store link would
                                    // dead-end on "Not Rated": one click
                                    // opens the Steam title search.
                                    Controls.Button {
                                        objectName: "settingsProtonDBFind"
                                        visible: !(fields.is_steam || false)
                                        enabled: editAppid !== ""
                                        // Fixed square: the style's ToolButton
                                        // stays frameless, and a bare icon
                                        // would not read as an action.
                                        Layout.preferredWidth: Kirigami.Units.gridUnit * 1.8
                                        Layout.preferredHeight: Kirigami.Units.gridUnit * 1.8
                                        display: Controls.AbstractButton.IconOnly
                                        Accessible.name: qsTr("Find Steam AppID")
                                        icon.name: gameModel.iconName(["edit-find-symbolic", "edit-find"])
                                        onClicked: gameSettings.openSearchDataFind()
                                        Controls.ToolTip.text: qsTr("Find This Game on the Steam Store by Name")
                                        Controls.ToolTip.visible: hovered
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !gameSettings.defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markFields(
                                        ["art_icon", "art_cover", "art_banner", "art_background",
                                            "art_source", "art_provider", "steam_appid"],
                                        qsTr("Artwork:"))
                                    // One banner, drawn whole: at this height
                                    // an icon or a cover crops or stretches,
                                    // and the wide shape is what the Artwork
                                    // tab previews. The tile opens that tab.
                                    Item {
                                        objectName: "settingsArtPreview"
                                        Layout.preferredWidth: Math.round(
                                            Kirigami.Units.gridUnit * 4 * 460 / 215)
                                        Layout.preferredHeight: Kirigami.Units.gridUnit * 4
                                        Image {
                                            anchors.fill: parent
                                            source: gameSettings.artPreviewBanner
                                            fillMode: Image.PreserveAspectFit
                                            asynchronous: true
                                            visible: gameSettings.artPreviewBanner !== ""
                                        }
                                        Rectangle {
                                            anchors.fill: parent
                                            visible: gameSettings.artPreviewBanner === ""
                                            color: "transparent"
                                            radius: 4
                                            border.width: 1
                                            border.color: Kirigami.Theme.disabledTextColor
                                            Controls.Label {
                                                anchors.centerIn: parent
                                                opacity: 0.6
                                                text: qsTr("Banner")
                                            }
                                        }
                                        HoverHandler {
                                            id: bannerHover
                                            cursorShape: Qt.PointingHandCursor
                                        }
                                        TapHandler {
                                            onTapped: gameSettings.openSearchDataArtwork()
                                        }
                                        Controls.ToolTip.text: qsTr("Click to Open the Artwork Tab")
                                        Controls.ToolTip.visible: bannerHover.hovered
                                    }
                                    Item {
                                        Layout.fillWidth: true
                                    }
                                }
                            }
                        }
                        SectionBox {
                            objectName: "settingsInformation"
                            title: qsTr("Information")
                            Layout.fillWidth: true
                            // The Description field takes the space the other
                            // sections leave, so it stretches with the window.
                            Layout.fillHeight: !profileMode
                            fillHeight: !profileMode
                            visible: !defaultsMode || profileMode
                            actions: Controls.Button {
                                objectName: "settingsMetadataFetch"
                                visible: !gameSettings.profileMode
                                // Icon only, right beside the section title:
                                // the accessible name and the tooltip carry
                                // the action. A Button with a fixed square:
                                // this style's ToolButton stays frameless.
                                Layout.preferredWidth: Kirigami.Units.gridUnit * 1.8
                                Layout.preferredHeight: Kirigami.Units.gridUnit * 1.8
                                display: Controls.AbstractButton.IconOnly
                                Accessible.name: qsTr("Search Data")
                                icon.name: gameModel.iconName(["edit-find-symbolic", "edit-find"])
                                enabled: editAppid !== ""
                                onClicked: gameSettings.openSearchData()
                                Controls.ToolTip.text: enabled
                                    ? qsTr("Search a Provider for This Game's Data")
                                    : qsTr("Save the Game First")
                                Controls.ToolTip.visible: hovered
                            }
                            WidgetsFormLayout {
                                id: infoForm
                                labelWidth: generalColumn.labelWidth
                                Layout.fillWidth: true
                                Controls.Label {
                                    objectName: "settingsMatches"
                                    Layout.fillWidth: true
                                    visible: text !== ""
                                    opacity: 0.7
                                    elide: Text.ElideRight
                                    text: gameSettings.matchedIdentity()
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !gameSettings.defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "developer", qsTr("Developer:"))
                                    Controls.TextField {
                                        id: developerField
                                        objectName: "settingsDeveloper"
                                        placeholderText: qsTr("Studio or Team")
                                        Layout.fillWidth: true
                                    }
                                    LockButton {
                                        key: "developer"
                                        locked: gameSettings.isLocked("developer")
                                        onClicked: gameSettings.toggleLock("developer")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !gameSettings.defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "publisher", qsTr("Publisher:"))
                                    Controls.TextField {
                                        id: publisherField
                                        objectName: "settingsPublisher"
                                        placeholderText: qsTr("Publisher")
                                        Layout.fillWidth: true
                                    }
                                    LockButton {
                                        key: "publisher"
                                        locked: gameSettings.isLocked("publisher")
                                        onClicked: gameSettings.toggleLock("publisher")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !gameSettings.defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "genre", qsTr("Genre:"))
                                    Controls.TextField {
                                        id: genreField
                                        objectName: "settingsGenre"
                                        placeholderText: qsTr("Action, Adventure (Comma-Separated)")
                                        Layout.fillWidth: true
                                    }
                                    LockButton {
                                        key: "genre"
                                        locked: gameSettings.isLocked("genre")
                                        onClicked: gameSettings.toggleLock("genre")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !gameSettings.defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "series", qsTr("Series:"))
                                    Controls.TextField {
                                        id: seriesField
                                        objectName: "settingsSeries"
                                        placeholderText: qsTr("Series")
                                        Layout.fillWidth: true
                                    }
                                    LockButton {
                                        key: "series"
                                        locked: gameSettings.isLocked("series")
                                        onClicked: gameSettings.toggleLock("series")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !gameSettings.defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "tags", qsTr("Tags:"))
                                    Controls.Button {
                                        id: tagsButton
                                        objectName: "settingsTags"
                                        Layout.fillWidth: true
                                        icon.name: gameModel.iconName(
                                            ["arrow-down-symbolic", "arrow-down", "pan-down-symbolic"])
                                        // Only the tags that fit: a half tag
                                        // is worse than a "+N" count, and
                                        // the picker shows the full list.
                                        text: gameSettings.tagSummary(tagsButton)
                                        Controls.ToolTip.text: qsTr("Edit Tags")
                                        Controls.ToolTip.visible: hovered
                                        onClicked: gameSettings.openTagsPicker()
                                    }
                                    LockButton {
                                        key: "tags"
                                        locked: gameSettings.isLocked("tags")
                                        onClicked: gameSettings.toggleLock("tags")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "age_ratings", qsTr("Age Ratings:"))
                                    Controls.Button {
                                        objectName: "settingsAgeRating"
                                        Layout.fillWidth: true
                                        icon.name: gameModel.iconName(
                                            ["arrow-down-symbolic", "arrow-down", "pan-down-symbolic"])
                                        text: gameSettings.ageRatings.length > 0
                                            ? gameSettings.ageRatings.join(", ") : qsTr("Not Set")
                                        Controls.ToolTip.text: qsTr("Choose Age Ratings")
                                        Controls.ToolTip.visible: hovered
                                        onClicked: gameSettings.openAgeRatings()
                                    }
                                    LockButton {
                                        key: "age_ratings"
                                        visible: !gameSettings.defaultsMode
                                        locked: gameSettings.isLocked("age_ratings")
                                        onClicked: gameSettings.toggleLock("age_ratings")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "region", qsTr("Region:"))
                                    AppComboBox {
                                        id: regionBox
                                        objectName: "settingsRegion"
                                        Layout.fillWidth: true
                                        textRole: "text"
                                        valueRole: "data"
                                        model: [
                                            {"text": qsTr("Not Set"), "data": ""},
                                            {"text": qsTr("Europe"), "data": "eu"},
                                            {"text": qsTr("Japan"), "data": "jp"},
                                            {"text": qsTr("USA"), "data": "us"},
                                            {"text": qsTr("World"), "data": "world"}
                                        ]
                                    }
                                    LockButton {
                                        key: "region"
                                        visible: !gameSettings.defaultsMode
                                        locked: gameSettings.isLocked("region")
                                        onClicked: gameSettings.toggleLock("region")
                                    }
                                }
                            }
                            // Same label column and gap as the form rows; the
                            // FormLayout cannot stretch one of its rows, so the
                            // description lives beside the form instead.
                            RowLayout {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                visible: !gameSettings.defaultsMode
                                spacing: Kirigami.Units.largeSpacing
                                Kirigami.Heading {
                                    id: descriptionLabel
                                    Layout.preferredWidth: generalColumn.labelWidth
                                    Layout.alignment: Qt.AlignTop
                                    horizontalAlignment: Text.AlignRight
                                    type: Kirigami.Heading.Type.Normal
                                    level: 5
                                    text: qsTr("Description:")
                                }
                                Controls.ScrollView {
                                    id: descriptionScroll
                                    objectName: "settingsDescriptionScroll"
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    // Five lines is the floor: the box takes the
                                    // rest of the tab and shrinks back to it.
                                    Layout.preferredHeight: Kirigami.Units.gridUnit * 5
                                    Layout.minimumHeight: Kirigami.Units.gridUnit * 5
                                    // The wrapped text is never the box's
                                    // implicit height: that would feed the
                                    // tab's own content height back in.
                                    implicitHeight: 0
                                    clip: true
                                    Controls.TextArea {
                                        id: descriptionArea
                                        objectName: "settingsDescription"
                                        placeholderText: qsTr("Synopsis or Description…")
                                        wrapMode: Text.WordWrap
                                    }
                                }
                                LockButton {
                                    key: "description"
                                    locked: gameSettings.isLocked("description")
                                    onClicked: gameSettings.toggleLock("description")
                                    Layout.alignment: Qt.AlignTop
                                }
                            }
                        }

                        SectionBox {
                            objectName: "settingsLinks"
                            title: gameSettings.markFields(["links"], qsTr("Links"))
                            Layout.fillWidth: true
                            // Personal rows, like the notes: the template
                            // never carries them.
                            visible: !defaultsMode
                            ColumnLayout {
                                objectName: "linksForm"
                                Layout.fillWidth: true
                                spacing: Kirigami.Units.smallSpacing
                                ListModel {
                                    id: linksModel
                                }
                                Repeater {
                                    model: linksModel
                                    delegate: RowLayout {
                                        objectName: "linkRow"
                                        Layout.fillWidth: true
                                        spacing: Kirigami.Units.smallSpacing
                                        Controls.TextField {
                                            objectName: "linkName"
                                            Layout.preferredWidth: Kirigami.Units.gridUnit * 9
                                            placeholderText: qsTr("Name")
                                            text: name
                                            onTextChanged: linksModel.setProperty(index, "name", text)
                                        }
                                        Controls.TextField {
                                            objectName: "linkUrl"
                                            Layout.fillWidth: true
                                            placeholderText: qsTr("https://…")
                                            text: url
                                            onTextChanged: linksModel.setProperty(index, "url", text)
                                        }
                                        Controls.ToolButton {
                                            icon.name: gameModel.iconName(["external-link-symbolic", "external-link", "window-new"])
                                            display: Controls.AbstractButton.IconOnly
                                            Accessible.name: qsTr("Open Link")
                                            enabled: /^https?:\/\//.test(url)
                                            onClicked: gameModel.openLink(url)
                                        }
                                        Controls.ToolButton {
                                            objectName: "linkMoveUp"
                                            icon.name: gameModel.iconName(["go-up-symbolic", "go-up"])
                                            display: Controls.AbstractButton.IconOnly
                                            Accessible.name: qsTr("Move Link Up")
                                            enabled: index > 0
                                            onClicked: linksModel.move(index, index - 1, 1)
                                        }
                                        Controls.ToolButton {
                                            objectName: "linkMoveDown"
                                            icon.name: gameModel.iconName(["go-down-symbolic", "go-down"])
                                            display: Controls.AbstractButton.IconOnly
                                            Accessible.name: qsTr("Move Link Down")
                                            enabled: index < linksModel.count - 1
                                            onClicked: linksModel.move(index, index + 1, 1)
                                        }
                                        Controls.ToolButton {
                                            icon.name: "list-remove"
                                            display: Controls.AbstractButton.IconOnly
                                            Accessible.name: qsTr("Remove Link")
                                            onClicked: linksModel.remove(index)
                                        }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Item {
                                        Layout.fillWidth: true
                                    }
                                    Controls.Button {
                                        objectName: "settingsLinkAdd"
                                        text: qsTr("Add Link")
                                        onClicked: linksModel.append({"name": "", "url": ""})
                                    }
                                }
                            }
                        }

                        SectionBox {
                            title: gameSettings.markFields(["notes"], qsTr("Notes"))
                            Layout.fillWidth: true
                            // Notes are personal, not launch behaviour: the
                            // template never carries them.
                            visible: !defaultsMode
                            WidgetsFormLayout {
                                id: notesForm
                                labelWidth: generalColumn.labelWidth
                                Layout.fillWidth: true
                                Controls.TextArea {
                                    id: notesArea
                                    objectName: "settingsNotes"
                                    placeholderText: qsTr("Notes for This Game…")
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                    // Five lines of the default font: a note
                                    // box, not a document editor. The implicit
                                    // height is what sizes the section frame.
                                    implicitHeight: Kirigami.Units.gridUnit * 6
                                }
                            }
                        }
                    }
                }
            }
            Controls.ScrollView {
                clip: true
                objectName: "settingsWineScroll"
                Layout.fillWidth: true
                Layout.fillHeight: true
                // ScrollView takes its scrollable size from the content's
                // implicitHeight; a plain Item has none, so sizing the
                // wrapper with `height:` leaves contentHeight at -1 and the
                // content is squeezed into the viewport (nothing scrolls).
                Item {
                    width: parent.width
                    implicitHeight: executionColumn.implicitHeight
                    ColumnLayout {
                        id: executionColumn
                        width: parent.width
                        spacing: Kirigami.Units.smallSpacing
                        // One label column for the tab, so the fields of
                        // every section start at the same x.
                        property real labelWidth: Math.max(launchForm.naturalLabelWidth,
                                                           runtimeForm.naturalLabelWidth,
                                                           prefixForm.naturalLabelWidth,
                                                           graphicsForm.naturalLabelWidth,
                                                           debugForm.naturalLabelWidth)
                        // The Launch fields are the only template fields on
                        // this tab: the runtime, prefix, layers and verbs
                        // below stay per game, and the note says so.
                        SectionBox {
                            title: qsTr("Launch")
                            Layout.fillWidth: true
                            WidgetsFormLayout {
                                id: launchForm
                                labelWidth: executionColumn.labelWidth
                                Layout.fillWidth: true
                                RowLayout {
                                    Layout.fillWidth: true
                                    // Local games keep their only executable
                                    // here; Steam games use it to launch an
                                    // alternate one.
                                    visible: !defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "custom_executable", (fields.is_steam || false)
                                            ? qsTr("Custom Executable (Override):")
                                            : qsTr("Game Executable:"))
                                    Controls.TextField {
                                        id: exeField
                                        objectName: "settingsExe"
                                        placeholderText: qsTr("Game Executable")
                                        Layout.fillWidth: true
                                    }
                                    Controls.Button {
                                        objectName: "settingsBrowse"
                                        text: qsTr("Browse…")
                                        onClicked: gameModel.browseExecutableAt(fields.store_path || "")
                                    }
                                    Connections {
                                        target: gameModel
                                        function onBrowseFinished(picked) {
                                            if (!gameSettings.visible || picked === "") {
                                                gameSettings.pendingBrowse = ""
                                                return
                                            }
                                            if (gameSettings.pendingBrowse === "launchCwd") {
                                                cwdField.text = picked
                                            } else if (gameSettings.pendingBrowse === "runtimePrefix") {
                                                rtPrefixField.text = picked
                                                gameSettings.refreshPrefixHint()
                                            } else if (gameSettings.pendingBrowse === "localWine") {
                                                localWineField.text = picked
                                            } else if (gameSettings.pendingBrowse.indexOf("art:") === 0) {
                                                var kind = gameSettings.pendingBrowse.slice(4)
                                                var msg = gameModel.storeArtwork(
                                                    editAppid, kind, picked)
                                                if (msg !== "") {
                                                    settingsError.text = msg
                                                } else {
                                                    artResult = qsTr("Saving the Artwork…")
                                                }
                                                // Picking stores a manual slot:
                                                // thumbnail and status follow.
                                                gameSettings.refreshArtStatus()
                                            } else {
                                                exeField.text = picked
                                                if (nameField.visible && nameField.text === "") {
                                                    nameField.text = gameModel.suggestGameName(picked)
                                                }
                                            }
                                            gameSettings.pendingBrowse = ""
                                        }
                                    }
                                }
                                // A Windows executable saved as Linux
                                // (native) fails at launch: hint at it
                                // without blocking the save, and offer the
                                // type switch that makes the launch work.
                                RowLayout {
                                    objectName: "settingsExeHint"
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: ""
                                    visible: !defaultsMode && runtimeTypeBox.currentIndex >= 0
                                        && runtimeValues()[runtimeTypeBox.currentIndex] === "native"
                                        && /\.(exe|bat|msi)$/i.test(exeField.text.trim())
                                    Controls.Label {
                                        Layout.fillWidth: true
                                        // A wrapped sentence reports its whole
                                        // line as implicit width, and this row
                                        // counts toward the form's natural width
                                        // even while hidden: the Launch tab used
                                        // to be the one that overflowed. The
                                        // label takes whatever fillWidth gives.
                                        Layout.preferredWidth: 0
                                        Layout.minimumWidth: 0
                                        wrapMode: Text.WordWrap
                                        text: qsTr("This Looks Like a Windows Executable, but the Runtime Is a Linux Build.")
                                    }
                                    Controls.Button {
                                        objectName: "settingsSwitchType"
                                        text: (fields.is_steam || false)
                                            ? qsTr("Switch to Proton")
                                            : qsTr("Switch to Wine")
                                        onClicked: {
                                            var types = runtimeValues()
                                            var index = types.indexOf(
                                                (fields.is_steam || false) ? "proton" : "wine")
                                            if (index >= 0) {
                                                runtimeTypeBox.currentIndex = index
                                                runtimeField.text = gameSettings.runtimeText()
                                                gfxStatus = gameSettings.gfxStatusText()
                                            }
                                        }
                                    }
                                }
                                Controls.TextField {
                                    id: prefixField
                                    objectName: "settingsPrefix"
                                    placeholderText: qsTr("e.g. zink-run")
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "custom_prefix", qsTr("Custom Command Prefix:"))
                                }
                                Controls.TextField {
                                    id: argsField
                                    objectName: "settingsArgs"
                                    placeholderText: qsTr("e.g. --fullscreen -v")
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "launch_args", qsTr("Extra Launch Args:"))
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !defaultsMode
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "launch_cwd", qsTr("Working Directory:"))
                                    Controls.TextField {
                                        id: cwdField
                                        objectName: "settingsCwd"
                                        placeholderText: qsTr("Empty = Game Folder")
                                        Layout.fillWidth: true
                                    }
                                    Controls.Button {
                                        objectName: "settingsCwdBrowse"
                                        text: qsTr("Browse…")
                                        onClicked: {
                                            gameSettings.pendingBrowse = "launchCwd"
                                            gameModel.pickDir(qsTr("Working Directory"), qsTr("Select"))
                                        }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: editAppid !== "" && !defaultsMode
                                    KirigamiLayouts.FormData.label: qsTr("Install Size:")
                                    Controls.Label {
                                        objectName: "settingsInstallSize"
                                        Layout.fillWidth: true
                                        opacity: 0.7
                                        text: gameSettings.installSizeText === ""
                                            ? qsTr("Calculating…")
                                            : (gameSettings.installSizeText === "-"
                                                ? qsTr("Unavailable")
                                                : gameSettings.installSizeText)
                                    }
                                    Controls.Button {
                                        objectName: "settingsInstallSizeRefresh"
                                        text: qsTr("Refresh")
                                        enabled: gameSettings.installSizeText !== ""
                                        onClicked: gameSettings.installSizeText =
                                            gameModel.installSize(gameSettings.editAppid, true)
                                    }
                                }
                                Controls.CheckBox {
                                    id: menuCheck
                                    objectName: "settingsMenu"
                                    text: gameSettings.markField("show_menu", qsTr("Show Menu Before Launch"))
                                }
                                Controls.SpinBox {
                                    id: timeoutSpin
                                    objectName: "settingsTimeout"
                                    from: 0
                                    to: 600
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "menu_timeout", qsTr("Menu Timeout (Seconds):"))
                                }
                                RowLayout {
                                    visible: editAppid !== ""
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: qsTr("Log File:")
                                    Controls.TextField {
                                        id: logField
                                        objectName: "settingsLog"
                                        readOnly: true
                                        Layout.fillWidth: true
                                    }
                                    Controls.Button {
                                        objectName: "settingsLogOpen"
                                        text: qsTr("Open")
                                        onClicked: {
                                            if (!gameModel.openPath(logField.text)) {
                                                settingsError.text = qsTr("Could Not Open the Log File.")
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        Controls.Label {
                            id: defaultsRuntimeNote
                            objectName: "settingsDefaultsRuntimeNote"
                            Layout.fillWidth: true
                            Layout.leftMargin: Kirigami.Units.largeSpacing * 2
                            Layout.rightMargin: Kirigami.Units.largeSpacing * 2
                            Layout.topMargin: Kirigami.Units.largeSpacing
                            visible: defaultsMode
                            wrapMode: Text.WordWrap
                            horizontalAlignment: Text.AlignHCenter
                            text: profileMode
                                ? qsTr("Only the Runtime Choice Is Shared; Prefix and Verbs Stay per Game.")
                                : qsTr("Runtime, Prefix and Graphics Switches Are Per Game; Set Them in the Game's Settings.")
                        }
                        SectionBox {
                            title: qsTr("Runtime")
                            visible: !defaultsMode || profileMode
                            Layout.fillWidth: true
                            WidgetsFormLayout {
                                id: runtimeForm
                                labelWidth: executionColumn.labelWidth
                                Layout.fillWidth: true
                                AppComboBox {
                                    id: runtimeTypeBox
                                    objectName: "settingsRuntimeType"
                                    Layout.fillWidth: true
                                    // The origin decides the choices: Steam
                                    // games use the Steam Proton runtime, local
                                    // games their own Wine or umu-run Proton.
                                    model: (defaultsMode && !profileMode)
                                        || (fields.is_steam || false)
                                        ? [qsTr("Proton"), qsTr("Native (Steam Runtime)")]
                                        : [
                                            qsTr("Native"),
                                            qsTr("UMU"),
                                            qsTr("Wine")
                                        ]
                                    displayText: currentIndex >= 0 ? currentText : qsTr("Choose...")
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "runtime_type", qsTr("Runtime:"))
                                    // currentIndex, not activated: a profile
                                    // or a restored value changes the kind
                                    // without a click.
                                    onCurrentIndexChanged: {
                                        // Switching to umu picks the newest
                                        // Proton, so Save cannot record an
                                        // empty PROTONPATH.
                                        if (gameSettings.runtimeKind() === "umu"
                                                && protonBox.currentIndex < 0
                                                && protonChoices.length > 0) {
                                            protonBox.currentIndex = 0
                                        }
                                        runtimeField.text = gameSettings.runtimeText()
                                        gfxStatus = gameSettings.gfxStatusText()
                                    }
                                }
                                Controls.TextField {
                                    id: runtimeField
                                    objectName: "settingsRuntime"
                                    visible: !defaultsMode && editAppid !== ""
                                        && runtimeTypeBox.currentIndex >= 0
                                        && gameSettings.runtimeKind() !== "wine"
                                    readOnly: true
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: qsTr("Detected Runtime:")
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !gameSettings.wineAvailable
                                        && gameSettings.runtimeKind() === "wine"
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "runtime_tool", qsTr("Wine Version:"))
                                    AppComboBox {
                                        id: wineVersionBox
                                        objectName: "settingsLocalWineVersion"
                                        Layout.fillWidth: true
                                        model: gameSettings.wineVersionLabels
                                        onActivated: runtimeField.text = gameSettings.runtimeText()
                                        Controls.ToolTip.text: qsTr("Default Uses the Build Marked in Preferences; Custom Path Takes Any Other Executable.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !gameSettings.wineAvailable
                                        && gameSettings.runtimeKind() === "wine"
                                        && wineVersionBox.currentIndex === wineVersionBox.count - 1
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "runtime_tool", qsTr("Custom Path:"))
                                    Controls.TextField {
                                        id: localWineField
                                        objectName: "settingsLocalWine"
                                        Layout.fillWidth: true
                                        onTextChanged: runtimeField.text = gameSettings.runtimeText()
                                    }
                                    Controls.Button {
                                        objectName: "settingsLocalWineBrowse"
                                        Layout.preferredWidth: gameSettings.runtimeButtonWidth
                                        Layout.minimumWidth: gameSettings.runtimeButtonWidth
                                        text: qsTr("Browse…")
                                        onClicked: {
                                            gameSettings.pendingBrowse = "localWine"
                                            gameModel.pickPath(qsTr("Wine Binary"), qsTr("Select"))
                                        }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !gameSettings.wineAvailable
                                        && gameSettings.runtimeKind() === "umu"
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "runtime_tool", qsTr("Proton:"))
                                    AppComboBox {
                                        id: protonBox
                                        objectName: "settingsLocalProton"
                                        Layout.fillWidth: true
                                        displayText: count > 0 ? currentText : qsTr("No Proton Install Found")
                                        onCurrentIndexChanged: runtimeField.text = gameSettings.runtimeText()
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: gameSettings.wineAvailable
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "runtime_tool", qsTr("Compat Tool:"))
                                    AppComboBox {
                                        id: wineToolBox
                                        objectName: "wineTool"
                                        textRole: "text"
                                        Layout.fillWidth: true
                                    }
                                    Controls.Button {
                                        objectName: "wineToolApply"
                                        Layout.preferredWidth: gameSettings.runtimeButtonWidth
                                        Layout.minimumWidth: gameSettings.runtimeButtonWidth
                                        text: qsTr("Apply")
                                        onClicked: {
                                            var msg = gameModel.applyWineVersion(editAppid, gameSettings.wineToolData())
                                            if (msg !== "") {
                                                settingsError.text = msg
                                            } else {
                                                gameSettings.refreshWineTools(gameSettings.wineToolData())
                                            }
                                        }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    // A local Linux build can run inside a
                                    // Steam Linux Runtime; a Steam game gets
                                    // its runtime from Steam instead.
                                    visible: (!defaultsMode || profileMode)
                                        && !(fields.is_steam || false)
                                        && gameSettings.runtimeKind() === "native"
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "runtime_steam_runtime", qsTr("Steam Runtime:"))
                                    AppComboBox {
                                        id: srBox
                                        objectName: "settingsSteamRuntime"
                                        Layout.fillWidth: true
                                        model: [
                                            qsTr("Disabled"),
                                            qsTr("Steam Linux Runtime 1.0 (scout)"),
                                            qsTr("Steam Linux Runtime 2.0 (soldier)"),
                                            qsTr("Steam Linux Runtime 3.0 (sniper)"),
                                            qsTr("Steam Linux Runtime 4.0 (steamrt4)")
                                        ]
                                        // currentIndex, not activated: the
                                        // row and the hint follow a restored
                                        // value too, not only a click.
                                        onCurrentIndexChanged: {
                                            runtimeField.text = gameSettings.runtimeText()
                                            steamRuntimeHint.text = gameSettings.steamRuntimeHintText()
                                        }
                                    }
                                }
                                // A wrapped hint belongs in a row that can
                                // shrink: as a bare form item it takes the
                                // whole form width and the tab clips it at
                                // the minimum window width.
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: (!defaultsMode || profileMode)
                                        && !(fields.is_steam || false)
                                        && gameSettings.runtimeKind() === "native"
                                        && steamRuntimeHint.text !== ""
                                    Controls.Label {
                                        objectName: "steamRuntimeHint"
                                        id: steamRuntimeHint
                                        // Only when umu does not have the
                                        // runtime yet: it downloads it on
                                        // first launch.
                                        visible: text !== ""
                                        Layout.fillWidth: true
                                        Layout.preferredWidth: 0
                                        Layout.minimumWidth: 0
                                        wrapMode: Text.WordWrap
                                        color: Kirigami.Theme.disabledTextColor
                                    }
                                }
                                // Same shrinkable row as the hint above.
                                RowLayout {
                                    Layout.fillWidth: true
                                    // Native needs no tool: the sentence
                                    // only makes sense for Wine/umu.
                                    visible: !gameSettings.wineAvailable
                                        && (gameSettings.runtimeKind() === "umu"
                                            || gameSettings.runtimeKind() === "wine")
                                    Controls.Label {
                                        objectName: "localRuntimeHint"
                                        Layout.fillWidth: true
                                        Layout.preferredWidth: 0
                                        Layout.minimumWidth: 0
                                        wrapMode: Text.WordWrap
                                        text: qsTr("Local Windows Games Run Through Wine or Proton (umu-run). Nothing Is Downloaded: Pick an Installed Tool.")
                                    }
                                }
                            }
                        }
                        SectionBox {
                            title: qsTr("Prefix")
                            Layout.fillWidth: true
                            // Steam always has a compatdata dir; local games
                            // only once a Wine/umu runtime is chosen.
                            visible: !defaultsMode && (gameSettings.wineAvailable
                                || gameSettings.runtimeKind() !== "native")
                            WidgetsFormLayout {
                                id: prefixForm
                                labelWidth: executionColumn.labelWidth
                                Layout.fillWidth: true
                                RowLayout {
                                    Layout.fillWidth: true
                                    // One row for the whole prefix: Steam's
                                    // compatdata dir (STEAM_COMPAT_DATA_PATH)
                                    // or, for a local game, the base and the
                                    // folder inside it. It reads as the
                                    // <base>/<folder> path the launch uses.
                                    visible: gameSettings.wineAvailable
                                        || gameSettings.runtimeKind() !== "native"
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "runtime_prefix", gameSettings.wineAvailable
                                            ? qsTr("Custom Prefix Dir:")
                                            : qsTr("Wine Prefix:"))
                                    Kirigami.ActionTextField {
                                        id: rtPrefixField
                                        objectName: "winePrefix"
                                        Layout.fillWidth: true
                                        Layout.preferredWidth: 0
                                        Layout.minimumWidth: Kirigami.Units.gridUnit * 4
                                        placeholderText: exactPrefixCheck.checked
                                            ? qsTr("Exact WINEPREFIX")
                                            : gameSettings.wineAvailable
                                                ? qsTr("Empty = Steam Default")
                                                : qsTr("Empty = the Prefix Base in Preferences")
                                        onEditingFinished: gameSettings.refreshPrefixHint()
                                        // The pickers sit inside the fields
                                        // they fill: two text buttons plus
                                        // Clear/Open do not fit one row at
                                        // the minimum window width.
                                        rightActions: [
                                            Kirigami.Action {
                                                objectName: "winePrefixBaseBrowse"
                                                // A Steam compatdata dir is picked
                                                // by the text button below.
                                                visible: !gameSettings.wineAvailable
                                                    && !exactPrefixCheck.checked
                                                text: qsTr("Choose the Prefix Base…")
                                                icon.name: "document-open-folder"
                                                onTriggered: {
                                                    gameSettings.pendingBrowse = "runtimePrefix"
                                                    gameModel.pickDir(qsTr("Prefix Base"), qsTr("Select"))
                                                }
                                            }
                                        ]
                                        // The field scrolls a value longer than
                                        // itself from the left, with no
                                        // ellipsis (QQC2), so the tooltip
                                        // carries the whole text.
                                        Controls.ToolTip.text: (exactPrefixCheck.checked
                                            ? qsTr("Exact WINEPREFIX Owned by Another Launcher; TKArcade Never Moves or Deletes It.")
                                            : gameSettings.wineAvailable
                                                ? qsTr("Steam's Compatdata Directory (STEAM_COMPAT_DATA_PATH).")
                                                : qsTr("Base Directory: the Prefix Itself Is a Subfolder Named After the Game."))
                                            + (text !== "" ? "\n" + text : "")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Label {
                                        objectName: "prefixBaseSuffix"
                                        visible: !gameSettings.wineAvailable
                                            && !exactPrefixCheck.checked
                                        Layout.alignment: Qt.AlignVCenter
                                        text: qsTr("(Base)")
                                        opacity: 0.7
                                    }
                                    Controls.Label {
                                        visible: !gameSettings.wineAvailable
                                            && !exactPrefixCheck.checked
                                        Layout.alignment: Qt.AlignVCenter
                                        text: "/"
                                        opacity: 0.5
                                    }
                                    Kirigami.ActionTextField {
                                        id: localPrefixNameField
                                        objectName: "settingsLocalPrefixName"
                                        visible: !gameSettings.wineAvailable
                                            && !exactPrefixCheck.checked
                                        Layout.fillWidth: true
                                        Layout.preferredWidth: 0
                                        Layout.minimumWidth: Kirigami.Units.gridUnit * 3
                                        placeholderText: qsTr("Empty = the Game Name (Normalized)")
                                        onTextChanged: gameSettings.refreshPrefixHint()
                                        rightActions: [
                                            Kirigami.Action {
                                                objectName: "winePrefixFolderChoose"
                                                text: qsTr("Choose an Existing Prefix…")
                                                icon.name: "view-list-details"
                                                onTriggered: gameSettings.openPrefixChoices()
                                            }
                                        ]
                                        Controls.ToolTip.text: qsTr("Folder Name Under the Base, Normalized from the Game Name When Empty.")
                                            + (text !== "" ? "\n" + text : "")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Label {
                                        objectName: "prefixFolderSuffix"
                                        visible: !gameSettings.wineAvailable
                                            && !exactPrefixCheck.checked
                                        Layout.alignment: Qt.AlignVCenter
                                        text: qsTr("(Folder)")
                                        opacity: 0.7
                                    }
                                    // Steam keeps its text buttons; for a
                                    // local game the two pickers are the
                                    // inline actions above.
                                    Controls.Button {
                                        objectName: "winePrefixBrowse"
                                        Layout.preferredWidth: gameSettings.runtimeButtonWidth
                                        Layout.minimumWidth: gameSettings.runtimeButtonWidth
                                        visible: gameSettings.wineAvailable
                                        text: qsTr("Browse…")
                                        onClicked: {
                                            gameSettings.pendingBrowse = "runtimePrefix"
                                            gameModel.pickDir(qsTr("Prefix Dir"), qsTr("Select"))
                                        }
                                    }
                                    Controls.Button {
                                        objectName: "winePrefixCreate"
                                        Layout.preferredWidth: gameSettings.runtimeButtonWidth
                                        Layout.minimumWidth: gameSettings.runtimeButtonWidth
                                        visible: gameSettings.wineAvailable
                                            || (gameSettings.localWindowsRuntime
                                                && !gameSettings.prefixExists)
                                        text: qsTr("Create")
                                        onClicked: {
                                            setupConfirm("createPrefix",
                                                qsTr("Create Prefix"),
                                                qsTr("Create the Prefix Now?"),
                                                qsTr("Create"))
                                            confirmDialog.detail = gameSettings.prefixTarget
                                            confirmDialog.open(gameSettings)
                                        }
                                    }
                                }
                                // The resolved prefix and the actions on it.
                                // The wrapped hint reports its whole line as
                                // implicit width; inside a bare form item it
                                // widens the grid past the frame (and the
                                // buttons past the window), so it sits in a
                                // row that can shrink.
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: gameSettings.wineAvailable
                                        || gameSettings.runtimeKind() !== "native"
                                    Controls.Label {
                                        objectName: "settingsLocalPrefixHint"
                                        // Kept in the layout even when empty
                                        // (Steam has no hint): the fillWidth
                                        // is what keeps the buttons right.
                                        Layout.fillWidth: true
                                        Layout.preferredWidth: 0
                                        Layout.minimumWidth: 0
                                        wrapMode: Text.WordWrap
                                        opacity: 0.7
                                        // Empty for a Steam game that uses
                                        // its default compatdata dir.
                                        text: gameSettings.prefixHint
                                    }
                                    Controls.Label {
                                        objectName: "settingsPrefixSize"
                                        visible: gameSettings.prefixSizeText !== ""
                                        text: qsTr("Prefix Size: %1").arg(gameSettings.prefixSizeText)
                                        opacity: 0.7
                                    }
                                    Controls.Button {
                                        objectName: "settingsPrefixRefresh"
                                        visible: !gameSettings.defaultsMode
                                            && gameSettings.editAppid !== ""
                                            && (gameSettings.wineAvailable
                                                || gameSettings.runtimeKind() !== "native")
                                        text: qsTr("Refresh")
                                        onClicked: gameSettings.prefixSizeText =
                                            gameModel.prefixSize(gameSettings.editAppid, true)
                                    }
                                    Controls.Button {
                                        objectName: "winePrefixClear"
                                        Layout.preferredWidth: gameSettings.runtimeButtonWidth
                                        Layout.minimumWidth: gameSettings.runtimeButtonWidth
                                        // A local game with a prefix on disk
                                        // has a WINEPREFIX to delete, even
                                        // when it lives under the default
                                        // base (empty field).
                                        visible: (gameSettings.wineAvailable
                                            || gameSettings.prefixExists)
                                            && !exactPrefixCheck.checked
                                        text: qsTr("Clear…")
                                        onClicked: {
                                            var target = gameModel.prefixDir(editAppid)
                                            if (target === "") {
                                                return
                                            }
                                            setupConfirm("clearPrefix", qsTr("Clear Prefix"),
                                                qsTr("Delete the Prefix Now?"),
                                                qsTr("Delete"))
                                            confirmDialog.detail = target
                                            confirmDialog.warning = qsTr("Saves Inside Are Lost.")
                                            confirmDialog.open(gameSettings)
                                        }
                                    }
                                    Controls.Button {
                                        objectName: "winePrefixOpen"
                                        Layout.preferredWidth: gameSettings.runtimeButtonWidth
                                        Layout.minimumWidth: gameSettings.runtimeButtonWidth
                                        visible: gameSettings.wineAvailable
                                            || gameSettings.prefixExists
                                        text: qsTr("Open")
                                        onClicked: {
                                            if (!gameModel.openPath(gameModel.prefixDir(editAppid))) {
                                                settingsError.text = qsTr("Could Not Open the Prefix Folder.")
                                            }
                                        }
                                    }
                                }
                                Controls.CheckBox {
                                    id: exactPrefixCheck
                                    objectName: "winePrefixExact"
                                    visible: gameSettings.localWindowsRuntime && !defaultsMode
                                    text: gameSettings.markField("runtime_prefix_exact",
                                        qsTr("Use This as the Exact WINEPREFIX (Imported)"))
                                    Controls.ToolTip.text: qsTr("Another Launcher Owns This Prefix: TKArcade Never Moves or Deletes It.")
                                    Controls.ToolTip.visible: hovered
                                    onToggled: {
                                        if (checked && rtPrefixField.text.trim() === "") {
                                            checked = false
                                            return
                                        }
                                        gameSettings.refreshPrefixHint()
                                    }
                                }
                                Controls.CheckBox {
                                    id: ptFresh
                                    objectName: "ptFresh"
                                    visible: gameSettings.wineAvailable
                                    text: gameSettings.markField("fresh_prefix",
                                        qsTr("Delete Prefix Before Launch (Fresh Start)"))
                                    Controls.ToolTip.text: qsTr("Deletes the Compatdata Prefix So Steam Recreates It. WIPES Saves Inside the Prefix — Rely on Cloud or Ludusavi Backups!")
                                    Controls.ToolTip.visible: hovered
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "winetricks_verbs", qsTr("Winetricks Verbs:"))
                                    Controls.TextField {
                                        id: rtVerbs
                                        objectName: "ptVerbs"
                                        placeholderText: qsTr("dotnet48 vcrun2022 (Space-Separated)")
                                        Layout.fillWidth: true
                                        onEditingFinished: gameSettings.refreshInstalledVerbs()
                                        Controls.ToolTip.text: gameSettings.usesProtontricks()
                                            ? qsTr("Winetricks Verbs Installed via protontricks Before Launch.")
                                            : qsTr("Installed with winetricks into This Prefix Before Launch; the Prefix Must Already Exist.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Button {
                                        objectName: "ptVerbsAdd"
                                        Layout.preferredWidth: gameSettings.runtimeButtonWidth
                                        Layout.minimumWidth: gameSettings.runtimeButtonWidth
                                        text: qsTr("Add…")
                                        onClicked: gameSettings.openVerbPicker()
                                        Controls.ToolTip.text: qsTr("Search the Verb List and Append One to the Field.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    // The prefix's own winetricks.log: the
                                    // field only acts at the next launch, so
                                    // the two lists are shown apart.
                                    visible: editAppid !== ""
                                    KirigamiLayouts.FormData.label: qsTr("In the Prefix:")
                                    Controls.Label {
                                        objectName: "ptVerbsInstalled"
                                        Layout.fillWidth: true
                                        Layout.preferredWidth: 0
                                        Layout.minimumWidth: 0
                                        wrapMode: Text.WordWrap
                                        text: gameSettings.verbStatusText()
                                    }
                                    Controls.Button {
                                        objectName: "ptVerbsGui"
                                        Layout.preferredWidth: gameSettings.runtimeButtonWidth
                                        Layout.minimumWidth: gameSettings.runtimeButtonWidth
                                        // protontricks targets the game's
                                        // own compatdata dir; a custom prefix
                                        // takes winetricks against its pfx.
                                        text: gameSettings.usesProtontricks()
                                            ? qsTr("Protontricks…")
                                            : qsTr("Winetricks…")
                                        onClicked: gameSettings.openVerbTool()
                                        Controls.ToolTip.text: gameSettings.usesProtontricks()
                                            ? qsTr("Open protontricks for This Game in Its Own Window.")
                                            : qsTr("Open winetricks Against This Prefix in Its Own Window.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                }
                            }
                        }
                        SectionBox {
                            title: qsTr("Graphics")
                            Layout.fillWidth: true
                            // Only a plain Wine prefix takes the layers: umu
                            // and Proton ship their own DXVK/vkd3d.
                            visible: profileMode || (!defaultsMode
                                && !gameSettings.wineAvailable
                                && gameSettings.runtimeKind() === "wine")
                            Controls.Label {
                                objectName: "settingsGraphicsProfileNote"
                                visible: profileMode
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: qsTr("Applied Only to Wine/umu Games; Proton and Native Ignore These Layers.")
                            }
                            WidgetsFormLayout {
                                id: graphicsForm
                                labelWidth: executionColumn.labelWidth
                                Layout.fillWidth: true
                                RowLayout {
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "graphics_dxvk", qsTr("DXVK:"))
                                    Controls.CheckBox {
                                        id: gfxDxvk
                                        objectName: "settingsGraphicsDxvk"
                                        text: gameSettings.markField("graphics_dxvk",
                                            qsTr("D3D9/10/11 Through DXVK"))
                                        onCheckedChanged: gfxStatus = gameSettings.gfxStatusText()
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: gfxDxvk.checked
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "graphics_dxvk_version", qsTr("DXVK Version:"))
                                    AppComboBox {
                                        id: gfxDxvkVersion
                                        objectName: "settingsDxvkVersion"
                                        Layout.fillWidth: true
                                        textRole: "text"
                                        valueRole: "version"
                                        Controls.ToolTip.text: qsTr("Default Uses the Version Marked in Preferences, Else the Newest Installed.")
                                        Controls.ToolTip.visible: hovered
                                        onCurrentIndexChanged: {
                                            gfxDxvkChoice = currentValue || ""
                                            gfxStatus = gameSettings.gfxStatusText()
                                        }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "graphics_vkd3d", qsTr("D3D12 Layer:"))
                                    Controls.CheckBox {
                                        id: gfxVkd3dProton
                                        objectName: "settingsGraphicsVkd3dProton"
                                        text: gameSettings.markField("graphics_vkd3d", qsTr("vkd3d-proton"))
                                        onCheckedChanged: {
                                            if (checked) {
                                                gfxVkd3dWine.checked = false
                                            }
                                            gfxStatus = gameSettings.gfxStatusText()
                                        }
                                    }
                                    Controls.CheckBox {
                                        id: gfxVkd3dWine
                                        objectName: "settingsGraphicsVkd3dWine"
                                        text: gameSettings.markField("graphics_vkd3d", qsTr("vkd3d"))
                                        Controls.ToolTip.text: qsTr("Wine's Builtin vkd3d Has Lower D3D12 Compatibility Than vkd3d-proton.")
                                        Controls.ToolTip.visible: hovered
                                        onCheckedChanged: {
                                            if (checked) {
                                                gfxVkd3dProton.checked = false
                                            }
                                            gfxStatus = gameSettings.gfxStatusText()
                                        }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: gfxVkd3dProton.checked
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "graphics_vkd3d_version", qsTr("vkd3d-proton Version:"))
                                    AppComboBox {
                                        id: gfxVkd3dVersion
                                        objectName: "settingsVkd3dVersion"
                                        Layout.fillWidth: true
                                        textRole: "text"
                                        valueRole: "version"
                                        Controls.ToolTip.text: qsTr("Default Follows the Version Marked in Preferences.")
                                        Controls.ToolTip.visible: hovered
                                        onCurrentIndexChanged: {
                                            gfxVkd3dChoice = currentValue || ""
                                            gfxStatus = gameSettings.gfxStatusText()
                                        }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: !profileMode
                                    Controls.Label {
                                        objectName: "settingsGfxStatus"
                                        Layout.fillWidth: true
                                        // A wrapped sentence reports its
                                        // whole line as implicit width; left
                                        // alone it pushes the Remove button
                                        // past the frame edge.
                                        Layout.preferredWidth: 0
                                        Layout.minimumWidth: 0
                                        wrapMode: Text.WordWrap
                                        text: gameSettings.gfxStatus
                                    }
                                    Controls.Button {
                                        objectName: "settingsGfxRemove"
                                        text: qsTr("Remove from Prefix")
                                        enabled: Object.keys(gameSettings.gfxInfo.installed || {}).length > 0
                                        onClicked: {
                                            var msg = gameModel.removeGraphics(editAppid)
                                            if (msg !== "") {
                                                settingsError.text = msg
                                            }
                                            gameSettings.refreshGfx(false)
                                        }
                                    }
                                }
                            }
                        }
                        SectionBox {
                            title: qsTr("Debug")
                            Layout.fillWidth: true
                            visible: profileMode || (!defaultsMode && gameSettings.wineAvailable)
                            WidgetsFormLayout {
                                id: debugForm
                                labelWidth: executionColumn.labelWidth
                                Layout.fillWidth: true
                                RowLayout {
                                    visible: editAppid !== "" || profileMode
                                    Layout.fillWidth: true
                                    Controls.CheckBox {
                                        id: ptLog
                                        objectName: "ptLog"
                                        text: gameSettings.markField("proton_log",
                                            qsTr("Capture Proton Log (Disk-Heavy)"))
                                        Controls.ToolTip.text: qsTr("Sets PROTON_LOG=1 with a per-game Log Dir (Proton Only).")
                                        Controls.ToolTip.visible: hovered
                                        Layout.fillWidth: true
                                    }
                                    Controls.Button {
                                        objectName: "ptLogOpen"
                                        visible: editAppid !== ""
                                        Layout.preferredWidth: gameSettings.runtimeButtonWidth
                                        Layout.minimumWidth: gameSettings.runtimeButtonWidth
                                        text: qsTr("Open")
                                        onClicked: {
                                            if (!gameModel.openPath(ptLogDir)) {
                                                settingsError.text = qsTr("Could Not Open the Proton Log Folder.")
                                            }
                                        }
                                    }
                                }
                                AppComboBox {
                                    id: ptDebug
                                    objectName: "ptDebug"
                                    Layout.fillWidth: true
                                    readonly property var knownDebugValues: ["", "-all", "+err", "+warn,+err"]
                                    readonly property var knownDebugLabels: [
                                        qsTr("Off"),
                                        qsTr("Quiet (-all)"),
                                        qsTr("Errors (+err)"),
                                        qsTr("Warnings (+warn,+err)")
                                    ]
                                    property var debugValues: knownDebugValues
                                    model: knownDebugLabels
                                    Controls.ToolTip.text: qsTr("Sets WINEDEBUG for Wine/Proton Output.")
                                    Controls.ToolTip.visible: hovered
                                    KirigamiLayouts.FormData.label: gameSettings.markField(
                                        "winedebug", qsTr("Wine Debug:"))
                                }
                            }
                        }
                    }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                SectionBox {
                    title: gameSettings.markFields(["env_vars"], qsTr("Environment Variables"))
                    fillHeight: true
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    RowLayout {
                        // Widgets QTableWidget header; it lines up with the rows
                        // below, whose third column holds the per-row remove
                        // button (Kirigami only, hence the matching gap).
                        Layout.fillWidth: true
                        spacing: Kirigami.Units.smallSpacing
                        Controls.Label {
                            objectName: "envHeaderVariable"
                            Layout.fillWidth: true
                            // QtQuick.Layouts splits the extra space proportionally
                            // to the preferred widths, so both header cells ask for
                            // the same hint to land on the row columns below.
                            Layout.preferredWidth: Kirigami.Units.gridUnit
                            horizontalAlignment: Text.AlignHCenter
                            font.bold: true
                            text: qsTr("Variable")
                        }
                        Controls.Label {
                            objectName: "envHeaderValue"
                            Layout.fillWidth: true
                            Layout.preferredWidth: Kirigami.Units.gridUnit
                            horizontalAlignment: Text.AlignHCenter
                            font.bold: true
                            text: qsTr("Value")
                        }
                        Item {
                            Layout.preferredWidth: envRemoveProto.implicitWidth
                        }
                    }
                    Controls.ScrollView {
                        clip: true
                        objectName: "settingsEnvRowsScroll"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Item {
                            width: parent.width
                            implicitHeight: envForm.implicitHeight
                            ColumnLayout {
                                id: envForm
                                objectName: "envForm"
                                width: parent.width
                                spacing: Kirigami.Units.smallSpacing
                                property int currentRow: -1
                                ListModel {
                                    id: envModel
                                }
                                Controls.ToolButton {
                                    id: envRemoveProto
                                    visible: false
                                    icon.name: "list-remove"
                                    display: Controls.AbstractButton.IconOnly
                                }
                                Repeater {
                                    model: envModel
                                    delegate: RowLayout {
                                        objectName: "envRow"
                                        width: envForm.width
                                        spacing: Kirigami.Units.smallSpacing
                                        Controls.TextField {
                                            Layout.fillWidth: true
                                            placeholderText: qsTr("Variable")
                                            text: key
                                            onTextChanged: envModel.setProperty(index, "key", text)
                                            onActiveFocusChanged: {
                                                if (activeFocus) {
                                                    envForm.currentRow = index
                                                }
                                            }
                                        }
                                        Controls.TextField {
                                            Layout.fillWidth: true
                                            placeholderText: qsTr("Value")
                                            text: value
                                            onTextChanged: envModel.setProperty(index, "value", text)
                                            onActiveFocusChanged: {
                                                if (activeFocus) {
                                                    envForm.currentRow = index
                                                }
                                            }
                                        }
                                        Controls.ToolButton {
                                            icon.name: "list-remove"
                                            display: Controls.AbstractButton.IconOnly
                                            Accessible.name: qsTr("Remove Environment Variable")
                                            onClicked: {
                                                envModel.remove(index)
                                                envForm.currentRow = -1
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                RowLayout {
                    // Centered, in the widgets order: Add, Bulk Edit...,
                    // Add Preset..., then the destructive Remove last.
                    Layout.fillWidth: true
                    Item {
                        Layout.fillWidth: true
                    }
                    Controls.Button {
                        objectName: "envAdd"
                        text: qsTr("Add")
                        onClicked: {
                            envModel.append({"key": "", "value": ""})
                            envForm.currentRow = envModel.count - 1
                        }
                    }
                    Controls.Button {
                        objectName: "envBulk"
                        text: qsTr("Bulk Edit...")
                        onClicked: gameSettings.openBulk()
                    }
                    Controls.Button {
                        objectName: "envPreset"
                        text: qsTr("Add Preset...")
                        onClicked: gameSettings.openPreset()
                    }
                    Controls.Button {
                        objectName: "envRemove"
                        text: qsTr("Remove")
                        // Widgets: removes the table's selected row. Here the
                        // last row whose field took focus plays that role.
                        enabled: envForm.currentRow >= 0 && envForm.currentRow < envModel.count
                        onClicked: {
                            envModel.remove(envForm.currentRow)
                            envForm.currentRow = -1
                        }
                    }
                    Item {
                        Layout.fillWidth: true
                    }
                }
                SectionBox {
                    title: qsTr("Pre/Post Commands")
                    Layout.fillWidth: true
                    WidgetsFormLayout {
                        id: ppForm
                        Layout.fillWidth: true
                        Controls.TextField {
                            id: ppPre
                            objectName: "ppPre"
                            Layout.fillWidth: true
                            KirigamiLayouts.FormData.label: gameSettings.markField(
                                "pre_command", qsTr("Pre-Launch Command:"))
                        }
                        Controls.TextField {
                            id: ppPreArgs
                            objectName: "ppPreArgs"
                            Layout.fillWidth: true
                            KirigamiLayouts.FormData.label: gameSettings.markField(
                                "pre_args", qsTr("Pre-Launch Arguments:"))
                        }
                        Controls.TextField {
                            id: ppPost
                            objectName: "ppPost"
                            Layout.fillWidth: true
                            KirigamiLayouts.FormData.label: gameSettings.markField(
                                "post_command", qsTr("Post-Exit Command:"))
                        }
                        Controls.TextField {
                            id: ppPostArgs
                            objectName: "ppPostArgs"
                            Layout.fillWidth: true
                            KirigamiLayouts.FormData.label: gameSettings.markField(
                                "post_args", qsTr("Post-Exit Arguments:"))
                        }
                        Controls.SpinBox {
                            id: ppTimeout
                            objectName: "ppTimeout"
                            from: 1
                            to: 3600
                            KirigamiLayouts.FormData.label: gameSettings.markField(
                                "pp_timeout", qsTr("Timeout (Seconds):"))
                        }
                        Controls.CheckBox {
                            id: ppShell
                            objectName: "ppShell"
                            text: gameSettings.markField("run_in_shell", qsTr("Run in Shell (bash -c)"))
                        }
                    }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Controls.ScrollView {
                    clip: true
                    objectName: "settingsPerfScroll"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Item {
                        width: parent.width
                        implicitHeight: perfForm.implicitHeight
                        ColumnLayout {
                            id: perfForm
                            // One label column for the tab, so the fields of every
                            // section start at the same x.
                            property real labelWidth: Math.max(gameModeForm.naturalLabelWidth,
                                                               mangoForm.naturalLabelWidth,
                                                               upscalerForm.naturalLabelWidth)
                            width: parent.width
                            spacing: Kirigami.Units.smallSpacing
                            SectionBox {
                                title: qsTr("Game Mode")
                                Layout.fillWidth: true
                                WidgetsFormLayout {
                                    id: gameModeForm
                                    labelWidth: perfForm.labelWidth
                                    Layout.fillWidth: true
                                    Controls.CheckBox {
                                        id: perfFeral
                                        objectName: "perfFeral"
                                        text: gameSettings.markField("gamemode_feral",
                                            qsTr("Enable Feral GameMode (gamemoderun)"))
                                        Controls.ToolTip.text: qsTr("Optimizes CPU and GPU Governors While the Game Runs. Mutually Exclusive with CachyOS game-performance.")
                                        Controls.ToolTip.visible: hovered
                                        onCheckedChanged: {
                                            if (checked) {
                                                perfCachy.checked = false
                                            }
                                        }
                                    }
                                    Controls.CheckBox {
                                        id: perfCachy
                                        objectName: "perfCachy"
                                        text: gameSettings.markField("gamemode_cachy",
                                            qsTr("Enable CachyOS game-performance"))
                                        Controls.ToolTip.text: qsTr("Applies the CachyOS Gaming Performance Profile. Mutually Exclusive with Feral GameMode.")
                                        Controls.ToolTip.visible: hovered
                                        onCheckedChanged: {
                                            if (checked) {
                                                perfFeral.checked = false
                                            }
                                        }
                                    }
                                }
                            }
                            SectionBox {
                                title: qsTr("MangoHud")
                                Layout.fillWidth: true
                                WidgetsFormLayout {
                                    id: mangoForm
                                    labelWidth: perfForm.labelWidth
                                    Controls.CheckBox {
                                        id: mhEnable
                                        objectName: "mhEnable"
                                        text: gameSettings.markField("mangohud_enable", qsTr("Enable MangoHud"))
                                    }
                                    Controls.TextField {
                                        id: mhArgs
                                        objectName: "mhArgs"
                                        Layout.fillWidth: true
                                        KirigamiLayouts.FormData.label: gameSettings.markField(
                                            "mangohud_args", qsTr("MangoHud Options:"))
                                    }
                                    // Kirigami keeps the FPS cap the widgets
                                    // r240 dropped from its dialog.
                                    Controls.SpinBox {
                                        id: mhFps
                                        objectName: "mhFps"
                                        from: 0
                                        to: 999
                                        KirigamiLayouts.FormData.label: gameSettings.markField(
                                            "mangohud_fps", qsTr("FPS Limit (0 = Off):"))
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        KirigamiLayouts.FormData.label: gameSettings.markField(
                                            "mangohud_config", qsTr("MangoHud Configuration:"))
                                        AppComboBox {
                                            id: mhConf
                                            objectName: "mhConf"
                                            textRole: "text"
                                            Layout.fillWidth: true
                                        }
                                        Controls.Button {
                                            objectName: "mhNew"
                                            text: qsTr("New Configuration…")
                                            onClicked: gameSettings.askProfileName("mhName")
                                        }
                                    }
                                }
                            }
                            SectionBox {
                                title: qsTr("RT Upscaler")
                                Layout.fillWidth: true
                                WidgetsFormLayout {
                                    id: upscalerForm
                                    labelWidth: perfForm.labelWidth
                                    Controls.CheckBox {
                                        id: rtEnable
                                        objectName: "rtEnable"
                                        text: gameSettings.markField("rt_enable",
                                            qsTr("Enable RT Upscaler (linux-rt-upscaler)"))
                                        Controls.ToolTip.text: qsTr("SRCNN Upscaling for X11/XWayland Windows; Forces PROTON_ENABLE_WAYLAND=0.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.TextField {
                                        id: rtArgs
                                        objectName: "rtArgs"
                                        Layout.fillWidth: true
                                        KirigamiLayouts.FormData.label: gameSettings.markField(
                                            "rt_args", qsTr("Upscaler Options:"))
                                        placeholderText: qsTr("-m 4x24 (See upscale --help-all)")
                                    }
                                }
                            }
                        }
                    }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Controls.ScrollView {
                    clip: true
                    objectName: "settingsDisplayScroll"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Item {
                        width: parent.width
                        implicitHeight: dispForm.implicitHeight
                        ColumnLayout {
                            id: dispForm
                            // One label column for the tab, so the fields of every
                            // section start at the same x.
                            property real labelWidth: Math.max(displayModeForm.naturalLabelWidth,
                                                               gamescopeForm.naturalLabelWidth)
                            width: parent.width
                            spacing: Kirigami.Units.smallSpacing
                            SectionBox {
                                title: qsTr("Display Mode")
                                Layout.fillWidth: true
                                WidgetsFormLayout {
                                    id: displayModeForm
                                    labelWidth: dispForm.labelWidth
                                    Controls.TextField {
                                        id: dispOut
                                        objectName: "dispOut"
                                        placeholderText: qsTr("Auto = Current Output")
                                        Layout.fillWidth: true
                                        KirigamiLayouts.FormData.label: gameSettings.markField(
                                            "display_output", qsTr("Output:"))
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        KirigamiLayouts.FormData.label: gameSettings.markField(
                                            "display_mode", qsTr("Mode:"))
                                        AppComboBox {
                                            id: dmodeBox
                                            objectName: "dmodeBox"
                                            editable: true
                                            model: dmodeModel
                                            textRole: "text"
                                            Layout.fillWidth: true
                                            onEditTextChanged: gameSettings.updateDip()
                                        }
                                        Controls.Button {
                                            objectName: "dispRefresh"
                                            text: qsTr("Refresh")
                                            onClicked: gameModel.refreshDisplayModes(gameSettings.dispProviderValue(), dispOut.text.trim())
                                        }
                                    }
                                    // Widgets: the provider combo keeps its
                                    // content width instead of stretching.
                                    RowLayout {
                                        Layout.fillWidth: true
                                        KirigamiLayouts.FormData.label: gameSettings.markField(
                                            "display_provider", qsTr("Provider:"))
                                        AppComboBox {
                                            id: dispProv
                                            objectName: "dispProv"
                                            model: [qsTr("Automatic"), qsTr("Plasma"), qsTr("GNOME"), qsTr("wlroots"), qsTr("X11"), qsTr("Disabled")]
                                        }
                                    }
                                    Controls.Label {
                                        id: dipNote
                                        objectName: "dipNote"
                                        visible: false
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                        text: qsTr("Same Mode as Current: Dips Down and Back First (VRAM Workaround).")
                                    }
                                    RowLayout {
                                        id: dipRow
                                        objectName: "dipRow"
                                        visible: false
                                        Layout.fillWidth: true
                                        KirigamiLayouts.FormData.label: gameSettings.markField(
                                            "dip_seconds", qsTr("Dip Delay:"))
                                        Controls.Slider {
                                            id: dipSlider
                                            objectName: "dipSlider"
                                            Layout.fillWidth: true
                                            from: 3
                                            to: 15
                                            stepSize: 1
                                        }
                                        Controls.Label {
                                            text: qsTr("%1 s").arg(dipSlider.value)
                                        }
                                    }
                                }
                            }
                            SectionBox {
                                title: qsTr("Gamescope")
                                Layout.fillWidth: true
                                WidgetsFormLayout {
                                    id: gamescopeForm
                                    labelWidth: dispForm.labelWidth
                                    Controls.CheckBox {
                                        id: gsEnable
                                        objectName: "gsEnable"
                                        text: gameSettings.markField("gamescope_enable", qsTr("Enable Gamescope"))
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        KirigamiLayouts.FormData.label: gameSettings.markField(
                                            "gamescope_args", qsTr("Gamescope Options:"))
                                        Controls.TextField {
                                            id: gsArgs
                                            objectName: "gsArgs"
                                            placeholderText: qsTr("-f -H 1080 -r 144")
                                            Layout.fillWidth: true
                                        }
                                        Controls.Button {
                                            objectName: "gsPreset"
                                            text: qsTr("Preset…")
                                            onClicked: gameSettings.askChoice("gsPreset", gameModel.gamescopePresets(), "")
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Controls.ScrollView {
                    clip: true
                    objectName: "settingsSystemScroll"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Item {
                        width: parent.width
                        implicitHeight: sysForm.implicitHeight
                        ColumnLayout {
                            id: sysForm
                            // One label column for the tab, so the fields of every
                            // section start at the same x.
                            property real labelWidth: Math.max(notifyForm.naturalLabelWidth,
                                                               suspendForm.naturalLabelWidth,
                                                               nightLightForm.naturalLabelWidth,
                                                               networkForm.naturalLabelWidth,
                                                               audioForm.naturalLabelWidth,
                                                               luForm.naturalLabelWidth)
                            width: parent.width
                            spacing: Kirigami.Units.smallSpacing
                            SectionBox {
                                title: qsTr("Notifications")
                                Layout.fillWidth: true
                                WidgetsFormLayout {
                                    id: notifyForm
                                    labelWidth: sysForm.labelWidth
                                    Layout.fillWidth: true
                                    Controls.CheckBox {
                                        id: ntLaunch
                                        objectName: "ntLaunch"
                                        text: gameSettings.markField("notify_on_launch", qsTr("Notify on Launch"))
                                        Controls.ToolTip.text: qsTr("Show a Transient Summary Notification When the Game Starts.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                }
                            }
                            SectionBox {
                                title: qsTr("Idle Suspend")
                                Layout.fillWidth: true
                                WidgetsFormLayout {
                                    id: suspendForm
                                    labelWidth: sysForm.labelWidth
                                    Layout.fillWidth: true
                                    Controls.CheckBox {
                                        id: seInhibit
                                        objectName: "seInhibit"
                                        text: gameSettings.markField("inhibit_idle",
                                            qsTr("Inhibit Idle Suspend While Playing"))
                                        Controls.ToolTip.text: qsTr("Holds a logind Idle Lock During the Session. Sleep Lock Is Not Included (Needs Privileges).")
                                        Controls.ToolTip.visible: hovered
                                    }
                                }
                            }
                            SectionBox {
                                title: qsTr("Night Light")
                                Layout.fillWidth: true
                                WidgetsFormLayout {
                                    id: nightLightForm
                                    labelWidth: sysForm.labelWidth
                                    Layout.fillWidth: true
                                    Controls.CheckBox {
                                        id: nlDisable
                                        objectName: "nlDisable"
                                        text: gameSettings.markField("nl_disable",
                                            qsTr("Disable Night Light While the Game Is Running (Restored on Exit)"))
                                    }
                                    AppComboBox {
                                        id: nlProv
                                        objectName: "nlProv"
                                        Layout.fillWidth: true
                                        model: [qsTr("Automatic"), qsTr("Plasma"), qsTr("GNOME"), qsTr("Disabled")]
                                        KirigamiLayouts.FormData.label: gameSettings.markField(
                                            "nl_provider", qsTr("Provider:"))
                                    }
                                }
                            }
                            SectionBox {
                                title: qsTr("Network")
                                Layout.fillWidth: true
                                WidgetsFormLayout {
                                    id: networkForm
                                    labelWidth: sysForm.labelWidth
                                    Layout.fillWidth: true
                                    Controls.CheckBox {
                                        id: blockInternet
                                        objectName: "blockInternet"
                                        text: gameSettings.markField("block_internet",
                                            qsTr("Block Internet While the Game Runs"))
                                        Controls.ToolTip.text: qsTr("Runs the Game in an Unprivileged Network Namespace (unshare -Urn). Multiplayer, Achievements and Online Services Will Not Work.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Label {
                                        objectName: "blockInternetHint"
                                        visible: blockInternet.checked
                                            && !gameModel.networkIsolationAvailable()
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                        color: Kirigami.Theme.negativeTextColor
                                        text: qsTr("Unprivileged Network Namespaces Are Unavailable Here; the Launcher Will Refuse to Start This Game.")
                                    }
                                }
                            }
                            SectionBox {
                                title: qsTr("Audio")
                                Layout.fillWidth: true
                                // The sink is per game; no empty frame in the
                                // defaults editor.
                                visible: !defaultsMode || profileMode
                                WidgetsFormLayout {
                                    id: audioForm
                                    labelWidth: sysForm.labelWidth
                                    Layout.fillWidth: true
                                    RowLayout {
                                        Layout.fillWidth: true
                                        KirigamiLayouts.FormData.label: gameSettings.markField(
                                            "audio_sink", qsTr("Output Sink:"))
                                        AppComboBox {
                                            id: auSinkBox
                                            objectName: "auSink"
                                            textRole: "text"
                                            Layout.fillWidth: true
                                        }
                                        Controls.Button {
                                            objectName: "auRefresh"
                                            text: qsTr("Refresh")
                                            onClicked: gameSettings.refreshAudioSinks(gameSettings.audioSinkData())
                                        }
                                    }
                                }
                            }
                            SectionBox {
                                title: qsTr("Saves (Ludusavi)")
                                Layout.fillWidth: true
                                WidgetsFormLayout {
                                    labelWidth: sysForm.labelWidth
                                    id: luForm
                                    objectName: "luForm"
                                    Layout.fillWidth: true
                                    Controls.CheckBox {
                                        id: luEnable
                                        objectName: "luEnable"
                                        text: defaultsMode
                                            ? gameSettings.markField("ludusavi_enable",
                                                qsTr("Enable Ludusavi for New Games"))
                                            : gameSettings.markField("ludusavi_enable",
                                                qsTr("Enable Ludusavi for This Game"))
                                    }
                                    Controls.CheckBox {
                                        id: luRestore
                                        objectName: "luRestore"
                                        text: gameSettings.markField("ludusavi_restore",
                                            qsTr("Restore Backup Before Launch"))
                                        Controls.ToolTip.text: qsTr("Unchecked = --no-restore")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.CheckBox {
                                        id: luBackup
                                        objectName: "luBackup"
                                        text: gameSettings.markField("ludusavi_backup",
                                            qsTr("Back up After Exit"))
                                        Controls.ToolTip.text: qsTr("Unchecked = --no-backup")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.TextField {
                                        id: luName
                                        objectName: "luName"
                                        // Per game: the template has no name
                                        // to override, and inheriting one would
                                        // rename every new game's saves.
                                        visible: !defaultsMode
                                        // A local game has no Steam id for --infer:
                                        // empty resolves saves by the game name.
                                        placeholderText: !fields.is_steam && (fields.name || "") !== ""
                                            ? qsTr("Empty = %1").arg(fields.name)
                                            : qsTr("Leave Empty to Detect the Game from Steam")
                                        Layout.fillWidth: true
                                        KirigamiLayouts.FormData.label: gameSettings.markField(
                                            "ludusavi_name", qsTr("Game Name Override:"))
                                    }
                                    Controls.CheckBox {
                                        id: luGui
                                        objectName: "luGui"
                                        text: gameSettings.markField("ludusavi_gui",
                                            qsTr("Show Prompts (--gui)"))
                                        Controls.ToolTip.text: qsTr("With Prompts Enabled, Restore and Backup Can Be Declined per Session.")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.Label {
                                        // The widgets adds this note as a spanning row
                                        // (addRow with a single widget), not as a field.
                                        objectName: "luNote"
                                        KirigamiLayouts.FormData.isSection: true
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                        text: qsTr("With Prompts Enabled, Restore and Backup Can Be Declined per Session.")
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Controls.Button {
                                            objectName: "luCoverage"
                                            visible: editAppid !== ""
                                            text: qsTr("Check Coverage...")
                                            onClicked: gameModel.checkCoverage(editAppid, luName.text, fields.name || "")
                                        }
                                        Controls.Button {
                                            objectName: "luOpen"
                                            text: qsTr("Open Ludusavi...")
                                            onClicked: gameSettings.openLudusaviTool()
                                        }
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Controls.Button {
                                            objectName: "luBackupNow"
                                            visible: editAppid !== ""
                                            enabled: !gameSettings.savesBusy
                                            text: qsTr("Back up Now…")
                                            onClicked: {
                                                gameSettings.savesBusy = true
                                                gameSettings.savesMessage = ""
                                                gameModel.backupSaves(
                                                    editAppid, luName.text, fields.name || "")
                                            }
                                        }
                                        Controls.Button {
                                            objectName: "luRestoreNow"
                                            visible: editAppid !== ""
                                            enabled: !gameSettings.savesBusy
                                            text: qsTr("Restore…")
                                            onClicked: {
                                                gameSettings.savesBusy = true
                                                gameSettings.savesMessage = ""
                                                gameModel.previewRestoreSaves(
                                                    editAppid, luName.text, fields.name || "")
                                            }
                                        }
                                    }
                                    Controls.Label {
                                        objectName: "luStatus"
                                        visible: text !== ""
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                        text: gameSettings.savesMessage
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        SectionBox {
            id: statusBox
            objectName: "depStatusBox"
            Layout.fillWidth: true
            // A wider gap than the column spacing: the tab body and its
            // scrolling viewport end here, the status block is the
            // dialog's own footer (all tabs share this shell).
            Layout.topMargin: Kirigami.Units.largeSpacing
            title: qsTr("Dependency Status")
            checkable: true
            checked: gameSettings.depStatusVisible
            onCheckedChanged: gameSettings.setDepStatusVisible(checked)
            property var statusRows: []
            GridLayout {
                id: depGrid
                objectName: "depStatusGrid"
                Layout.fillWidth: true
                columns: 2
                columnSpacing: Kirigami.Units.largeSpacing * 2
                rowSpacing: Kirigami.Units.smallSpacing
                Repeater {
                    model: statusBox.statusRows
                    delegate: Controls.Label {
                        required property var modelData
                        objectName: "depStatusLine"
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop
                        textFormat: Text.RichText
                        wrapMode: Text.WordWrap
                        text: gameSettings.statusLine(modelData)
                        onLinkActivated: (link) => {
                            if (!gameModel.openPath(link) && gameSettings.page !== null) {
                                gameSettings.page.notify(qsTr("Could Not Open the Link."))
                            }
                        }
                    }
                }
            }
            RowLayout {
                objectName: "settingsSteamLaunchActions"
                Layout.fillWidth: true
                visible: !gameSettings.defaultsMode
                    && gameSettings.editAppid.indexOf("steam-") === 0
                Controls.Button {
                    objectName: "settingsSteamInstall"
                    text: qsTr("Install in Steam")
                    onClicked: {
                        var current = gameModel.steamLaunchOptions(gameSettings.editAppid)
                        steamOptionsConfirm.action = "install"
                        steamOptionsConfirm.title = qsTr("Install in Steam")
                        steamOptionsConfirm.question = qsTr("Set the Steam Launch Options to tkarcade %command%?")
                        steamOptionsConfirm.detail = qsTr("Current: %1").arg(
                            current !== "" ? current : qsTr("(none)"))
                            + "\n" + qsTr("Quit Steam First; a Backup of localconfig.vdf Is Kept.")
                        steamOptionsConfirm.acceptText = qsTr("Install")
                        steamOptionsConfirm.open(gameSettings)
                    }
                }
                Controls.Button {
                    objectName: "settingsSteamRemove"
                    text: qsTr("Remove from Steam")
                    onClicked: {
                        var current = gameModel.steamLaunchOptions(gameSettings.editAppid)
                        steamOptionsConfirm.action = "remove"
                        steamOptionsConfirm.title = qsTr("Remove from Steam")
                        steamOptionsConfirm.question = qsTr("Remove tkarcade from the Steam Launch Options?")
                        steamOptionsConfirm.detail = qsTr("Current: %1").arg(
                            current !== "" ? current : qsTr("(none)"))
                            + "\n" + qsTr("Only Exactly tkarcade %command% Is Removed.")
                        steamOptionsConfirm.acceptText = qsTr("Remove")
                        steamOptionsConfirm.open(gameSettings)
                    }
                }
                Item {
                    Layout.fillWidth: true
                }
            }
        }
        SectionBox {
            id: previewBox
            objectName: "previewBox"
            Layout.fillWidth: true
            title: qsTr("Launch Command Preview")
            checkable: true
            checked: gameSettings.previewVisible
            onCheckedChanged: gameSettings.setPreviewVisible(checked)
            Controls.TextArea {
                id: previewText
                objectName: "previewText"
                readOnly: true
                font.family: "monospace"
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
                Layout.preferredHeight: Kirigami.Units.gridUnit * 4
            }
            RowLayout {
                Layout.fillWidth: true
                Item {
                    Layout.fillWidth: true
                }
                Controls.Button {
                    objectName: "previewRefresh"
                    text: qsTr("Refresh")
                    onClicked: gameSettings.refreshPreview()
                }
            }
        }
        Controls.Label {
            id: settingsError
            objectName: "settingsError"
            visible: text !== ""
            color: Kirigami.Theme.negativeTextColor
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
        Controls.Label {
            id: previewWrappers
            objectName: "previewWrappers"
            Layout.fillWidth: true
            font: Kirigami.Theme.smallFont
            elide: Text.ElideRight
        }
        RowLayout {
            id: footerRow
            // Widgets QDialogButtonBox (GNOME/Breeze layout): the reset and
            // diff actions lead, the accept/cancel pair closes the row.
            Layout.fillWidth: true
            Controls.Button {
                objectName: "settingsApplyProfile"
                visible: editAppid !== ""
                text: qsTr("Apply Profile…")
                onClicked: gameSettings.applyProfileRequested(editAppid)
            }
            Controls.Button {
                objectName: "diffButton"
                // Widgets offered Diff vs Defaults for a game only: the
                // defaults editor edits the template itself.
                visible: !gameSettings.defaultsMode
                text: qsTr("Diff vs Defaults")
                onClicked: {
                    var diff = gameModel.diffDefaults(editAppid, gameSettings.collect())
                    diffText.text = diff !== "" ? diff : qsTr("(No Differences)")
                    diffDialog.open(gameSettings)
                }
            }
            Controls.Button {
                objectName: "settingsReset"
                visible: gameSettings.defaultsMode || gameSettings.editAppid !== ""
                text: gameSettings.defaultsMode
                    ? qsTr("Reset to Factory Defaults")
                    : qsTr("Reset to Global Defaults")
                onClicked: gameSettings.defaultsMode
                    ? gameSettings.resetFactoryFields()
                    : gameSettings.resetDefaults()
            }
            Item {
                Layout.fillWidth: true
            }
            Controls.Button {
                objectName: "settingsLaunch"
                visible: gameSettings.launchMode && gameSettings.canLaunch
                text: qsTr("Launch")
                icon.name: gameModel.iconName(["media-playback-start", "player-play"])
                onClicked: gameSettings.launchWithoutSave()
            }
            Controls.Button {
                objectName: "settingsSave"
                text: qsTr("Save")
                icon.name: gameModel.iconName(["document-save", "document-save-as"])
                // The widgets made Save the default button.
                highlighted: true
                onClicked: gameSettings.save()
            }
            Controls.Button {
                objectName: "settingsSaveLaunch"
                visible: gameSettings.launchMode && gameSettings.canLaunch
                text: qsTr("Save & Launch")
                icon.name: gameModel.iconName(["media-playback-start", "player-play"])
                onClicked: gameSettings.saveAndLaunch()
            }
            Controls.Button {
                objectName: "settingsCancel"
                text: qsTr("Cancel")
                icon.name: gameModel.iconName(["window-close", "dialog-cancel"])
                onClicked: gameSettings.requestClose()
            }
        }
    }

    ConfigHistoryDialog {
        id: configHistoryDialog
    }

    // The prompts are separate modal windows on the settings one
    // (DialogWindow.qml): a Kirigami.Dialog popup would be parented to
    // applicationWindow().overlay, which only exists inside a
    // Kirigami.ApplicationWindow, so as a plain Window child it became a
    // stray native window behind the modal settings window.
    DialogWindow {
        id: namePrompt
        objectName: "settingsNamePrompt"
        title: pendingPrompt === "mhName" ? qsTr("New MangoHud Configuration")
            : (pendingPrompt === "renameGlobal" ? qsTr("Rename Profile")
                : (pendingPrompt === "newGlobal" ? qsTr("New Profile")
                    : qsTr("Save Profile")))
        onAccepted: gameSettings.acceptProfileName()
        Controls.TextField {
            id: promptField
            objectName: "settingsPromptField"
            placeholderText: qsTr("Profile Name")
            Layout.fillWidth: true
            onAccepted: gameSettings.acceptProfileName()
        }
        Controls.Label {
            id: promptError
            visible: text !== ""
            color: Kirigami.Theme.negativeTextColor
        }
    }

    DialogWindow {
        id: urlPrompt
        objectName: "settingsUrlPrompt"
        title: qsTr("Image From URL")
        onAccepted: gameSettings.acceptArtworkUrl()
        Controls.TextField {
            id: urlField
            objectName: "settingsUrlField"
            placeholderText: qsTr("https://…/image.png")
            Layout.fillWidth: true
            onAccepted: gameSettings.acceptArtworkUrl()
        }
        Controls.Label {
            id: urlError
            visible: text !== ""
            color: Kirigami.Theme.negativeTextColor
        }
    }

    // Outcome of the worker behind the URL download.
    Connections {
        target: gameModel
        function onArtworkStored(appid, kind, error) {
            if (!gameSettings.visible || appid !== editAppid) {
                return
            }
            var messages = {
                "network": qsTr("Could Not Download the Image."),
                "not-image": qsTr("That Is Not a Supported Image."),
                "no-icon": qsTr("That Executable Has No Icon."),
                "too-large": qsTr("The Image Is Too Large (20 MB Max)."),
                "huge": qsTr("The Image Is Too Large (8192 Pixels per Side, 33 Megapixels Max)."),
                "large": qsTr("Artwork Stored. The Image Is Very Large (Over 4K) and May Slow the Interface."),
                "file": qsTr("Could Not Read That File."),
                "save": qsTr("Could Not Save the Image.")
            }
            artResult = error === ""
                ? qsTr("Artwork Stored.")
                : (messages[error] || qsTr("Could Not Save the Image."))
            refreshArtStatus()
        }
    }

    // A modal overlay in the window in front (Search Data or the game
    // dialog), not a tiny separate window: the combo popup is clamped to
    // its parent window on the platform, so the large window gives it
    // room for the whole list.
    Controls.Popup {
        id: choicePrompt
        objectName: "settingsChoicePrompt"
        parent: gameSettings.contentItem
        modal: true
        dim: true
        focus: true
        padding: Kirigami.Units.gridUnit
        closePolicy: Controls.Popup.CloseOnEscape
        x: parent ? Math.max(0, (parent.width - width) / 2) : 0
        y: parent ? Math.max(0, (parent.height - height) / 2) : 0

        function openFor(window) {
            parent = window.contentItem
            open()
        }

        ColumnLayout {
            spacing: Kirigami.Units.smallSpacing
            Controls.Label {
                font.bold: true
                text: pendingPrompt === "gsPreset"
                    ? qsTr("Gamescope Preset")
                    : (pendingPrompt === "mhTemplate"
                        ? qsTr("Start From:")
                        : qsTr("Take Artwork From…"))
            }
            AppComboBox {
                id: choiceBox
                objectName: "settingsChoiceBox"
                Layout.preferredWidth: Kirigami.Units.gridUnit * 22
                textRole: "text"
            }
            Controls.Label {
                id: choiceError
                visible: text !== ""
                color: Kirigami.Theme.negativeTextColor
            }
            RowLayout {
                Layout.fillWidth: true
                Item {
                    Layout.fillWidth: true
                }
                Controls.Button {
                    objectName: "settingsChoiceOk"
                    text: qsTr("OK")
                    highlighted: true
                    onClicked: gameSettings.acceptChoice()
                }
                Controls.Button {
                    text: qsTr("Cancel")
                    onClicked: choicePrompt.close()
                }
            }
        }
    }

    // Provider candidates behind Fetch Artwork: the automatic pick is
    // preselected and marked; the confirm downloads only the selections.
    ArtworkChooser {
        id: artChooser
        onApplyRequested: function(picks) {
            gameSettings.applyArtworkPicks(picks)
        }
        onCancelled: {
            artResult = ""
            refreshArtStatus()
        }
    }

    DialogWindow {
        id: bulkDialog
        objectName: "envBulkDialog"
        title: qsTr("Bulk Edit Environment")
        width: Kirigami.Units.gridUnit * 32
        bodyFillHeight: true
        onAccepted: gameSettings.acceptBulk()
        Controls.TextArea {
            id: bulkArea
            objectName: "envBulkArea"
            placeholderText: qsTr("KEY=value Lines (# Comments and Blanks Skipped)")
            // WrapAnywhere, not WordWrap: a WINEDLLOVERRIDES-style value
            // has no spaces to break at and would clip at the right edge.
            wrapMode: TextEdit.WrapAnywhere
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: Kirigami.Units.gridUnit * 12
        }
    }

    // The preset picker is an overlay in the settings window, not a
    // separate tiny window: the combo popup is clamped to its parent
    // window, so the large window gives it room.
    Controls.Popup {
        id: presetDialog
        objectName: "envPresetDialog"
        parent: gameSettings.contentItem
        modal: true
        dim: true
        focus: true
        padding: Kirigami.Units.gridUnit
        closePolicy: Controls.Popup.CloseOnEscape
        x: parent ? Math.max(0, (parent.width - width) / 2) : 0
        y: parent ? Math.max(0, (parent.height - height) / 2) : 0

        ColumnLayout {
            spacing: Kirigami.Units.smallSpacing
            Controls.Label {
                font.bold: true
                text: qsTr("Add Env Preset")
            }
            AppComboBox {
                id: presetBox
                objectName: "envPresetBox"
                Layout.preferredWidth: Kirigami.Units.gridUnit * 22
            }
            RowLayout {
                Layout.fillWidth: true
                Item {
                    Layout.fillWidth: true
                }
                Controls.Button {
                    objectName: "envPresetOk"
                    text: qsTr("OK")
                    highlighted: true
                    onClicked: gameSettings.acceptEnvPreset()
                }
                Controls.Button {
                    text: qsTr("Cancel")
                    onClicked: presetDialog.close()
                }
            }
        }
    }

    DialogWindow {
        id: mismatchDialog
        objectName: "envMismatchDialog"
        title: qsTr("Add Env Preset")
        acceptText: qsTr("Apply Anyway")
        onAccepted: gameSettings.applyEnvPresetByName(gameSettings.pendingPreset)
        Controls.Label {
            id: mismatchLabel
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
        }
    }

    DialogWindow {
        id: prefixDialog
        objectName: "settingsPrefixPicker"
        title: qsTr("Existing Prefixes")
        width: Kirigami.Units.gridUnit * 26
        bodyFillHeight: true
        acceptVisible: false
        rejectText: qsTr("Close")
        Controls.Label {
            objectName: "settingsPrefixPickerEmpty"
            visible: prefixChoiceRows.count === 0
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: qsTr("No Wine Prefix Found Under the Prefix Base.")
        }
        ListView {
            id: prefixChoiceRows
            objectName: "settingsPrefixPickerRows"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: Math.min(contentHeight, Kirigami.Units.gridUnit * 14)
            clip: true
            model: gameSettings.prefixChoices
            Controls.ScrollBar.vertical: Controls.ScrollBar {
                id: prefixChoiceBar
                objectName: "settingsPrefixPickerScroll"
                policy: Controls.ScrollBar.AsNeeded
            }
            delegate: Controls.ItemDelegate {
                required property var modelData
                width: ListView.view
                    ? ListView.view.width - (prefixChoiceRows.visibleArea.heightRatio < 1
                        ? prefixChoiceBar.width : 0)
                    : 100
                text: (modelData.games || []).length > 0
                    ? qsTr("%1 — %2").arg(modelData.name).arg(modelData.games.join(", "))
                    : modelData.name
                onClicked: {
                    localPrefixNameField.text = modelData.name
                    gameSettings.refreshPrefixHint()
                    prefixDialog.close()
                }
            }
        }
    }

    // Winetricks verb picker: searchable `list-all`; a click appends to
    // the verbs field and the dialog stays open for the next one.
    DialogWindow {
        id: verbDialog
        objectName: "settingsVerbPicker"
        title: qsTr("Add Winetricks Verb")
        width: Kirigami.Units.gridUnit * 26
        bodyFillHeight: true
        acceptVisible: false
        rejectText: qsTr("Close")
        Controls.TextField {
            id: verbFilterField
            objectName: "settingsVerbFilter"
            Layout.fillWidth: true
            placeholderText: qsTr("Filter Verbs (Name or Description)")
            onTextChanged: gameSettings.filterVerbs(text)
        }
        Controls.Label {
            objectName: "settingsVerbPickerStatus"
            visible: gameSettings.verbFiltered.length === 0
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: gameSettings.verbsLoading
                ? qsTr("Loading Verbs…")
                : (gameSettings.verbCatalog.length === 0
                    ? qsTr("No Verb List: Winetricks Was Not Found in PATH.")
                    : qsTr("No Matching Verb."))
        }
        ListView {
            id: verbRows
            objectName: "settingsVerbRows"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: Math.min(contentHeight, Kirigami.Units.gridUnit * 14)
            clip: true
            model: gameSettings.verbFiltered
            Controls.ScrollBar.vertical: Controls.ScrollBar {
                id: verbRowsBar
                objectName: "settingsVerbScroll"
                policy: Controls.ScrollBar.AsNeeded
            }
            delegate: Controls.ItemDelegate {
                required property var modelData
                width: ListView.view
                    ? ListView.view.width - (verbRows.visibleArea.heightRatio < 1
                        ? verbRowsBar.width : 0)
                    : 100
                text: (modelData.description || "") === ""
                    ? modelData.verb
                    : qsTr("%1 — %2").arg(modelData.verb).arg(modelData.description)
                onClicked: gameSettings.addVerb(modelData.verb)
            }
        }
    }

    // The prefix-size walk runs off-thread without a signal (a model
    // could be destroyed before it emits): poll its session cache while
    // the dialog shows a local/Steam prefix without a size yet.
    Timer {
        interval: 300
        repeat: true
        running: gameSettings.visible && gameSettings.editAppid !== ""
            && !gameSettings.defaultsMode && gameSettings.prefixSizeText === ""
            && (gameSettings.wineAvailable || gameSettings.runtimeKind() !== "native")
        onTriggered: {
            var size = gameModel.prefixSize(gameSettings.editAppid, false)
            if (size !== "") {
                gameSettings.prefixSizeText = size
            }
        }
    }

    // Install-folder size walks run on the same polled-cache scheme as
    // the prefix size: no model signal, safe across teardown.
    Timer {
        objectName: "installSizePoller"
        interval: 300
        repeat: true
        running: gameSettings.visible && gameSettings.editAppid !== ""
            && !gameSettings.defaultsMode && gameSettings.installSizeText === ""
        onTriggered: {
            var size = gameModel.installSize(gameSettings.editAppid, false)
            if (size !== "") {
                gameSettings.installSizeText = size
            }
        }
    }

    // One confirmation at a time: the purpose selects the action in
    // acceptConfirm/acceptConfirmSave, everything else is presentation.
    // Activating the window buttons runs the accept functions, which close
    // the dialog themselves (a failed action keeps the settings window up).
    function setupConfirm(purpose, title, question, acceptText) {
        confirmDialog.title = title
        confirmDialog.question = question
        confirmDialog.detail = ""
        confirmDialog.warning = ""
        confirmDialog.softIcon = false
        confirmDialog.acceptText = acceptText
        confirmDialog.saveVisible = false
        confirmPurpose = purpose
    }

    // A separate modal window on the settings one, the widgets QMessageBox
    // shape: a long detail gets its own wrapping block instead of dictating
    // the box width.
    ConfirmDialog {
        id: confirmDialog
        objectName: "settingsConfirm"
        onAccepted: gameSettings.acceptConfirm()
        onSaved: gameSettings.acceptConfirmSave()
    }

    ConfirmDialog {
        id: steamOptionsConfirm
        objectName: "settingsSteamOptionsConfirm"
        property string action: "install"
        onAccepted: {
            var msg = steamOptionsConfirm.action === "install"
                ? gameModel.installSteamLaunchOptions(gameSettings.editAppid)
                : gameModel.removeSteamLaunchOptions(gameSettings.editAppid)
            if (msg !== "" && gameSettings.page !== null) {
                gameSettings.page.notify(msg)
            }
            steamOptionsConfirm.close()
        }
    }

    ConfirmDialog {
        id: savesRestoreDialog
        objectName: "savesRestoreDialog"
        title: qsTr("Restore Ludusavi Backup")
        property int fileCount: 0
        property int byteCount: 0
        question: qsTr("Restore %1 File(s) (%2 Bytes)? Local Save Files Are Replaced.")
            .arg(fileCount).arg(byteCount)
        acceptText: qsTr("Restore")
        onAccepted: {
            savesRestoreDialog.close()
            gameSettings.savesBusy = true
            gameSettings.savesMessage = qsTr("Restoring Save Files…")
            gameModel.restoreSaves(gameSettings.editAppid, luName.text, fields.name || "")
        }
    }

    Connections {
        target: gameModel
        function onSavesRestorePreview(count, bytes, error) {
            gameSettings.savesBusy = false
            if (error !== "") {
                gameSettings.savesMessage = error
                return
            }
            if (count <= 0) {
                gameSettings.savesMessage = qsTr("No Backup Files Were Reported for This Game.")
                return
            }
            savesRestoreDialog.fileCount = count
            savesRestoreDialog.byteCount = bytes
            savesRestoreDialog.open(gameSettings)
        }
        function onSavesActionFinished(action, message) {
            gameSettings.savesBusy = false
            if (message !== "") {
                gameSettings.savesMessage = message
            } else if (action === "backup") {
                gameSettings.savesMessage = qsTr("Backup Complete.")
            } else {
                gameSettings.savesMessage = qsTr("Restore Complete.")
            }
        }
    }

    // Same checkable list as the library's Set Categories: OK writes the
    // picked names back into the field, which still carries them on save.
    CategoryPicker {
        id: catsPicker
        objectName: "settingsCatsPicker"
        title: qsTr("Add Categories")
        onPicked: function(rows) {
            catsField.text = gameSettings.sortedCategories(gameSettings.checkedNames(rows)).join(", ")
        }
    }

    FontMetrics {
        id: tagMetrics
        font: Kirigami.Theme.defaultFont
    }

    CategoryPicker {
        id: tagsPicker
        objectName: "settingsTagsPicker"
        title: qsTr("Tags")
        showColors: true
        // Two columns when the longest tag allows it; the window width
        // follows the content up to the cap and falls back to one column
        // instead of wrapping a tag onto a second line.
        fitContent: true
        minimumWidth: Kirigami.Units.gridUnit * 26
        height: Kirigami.Units.gridUnit * 26
        columns: 2
        listHeight: Kirigami.Units.gridUnit * 20
        newPlaceholder: qsTr("New Tags (Comma Separated)")
        rowPrefix: "tagPick_"
        addObjectName: "tagAdd"
        searchable: true
        filterPlaceholder: qsTr("Filter Tags")
        filterObjectName: "tagFilterField"
        manageText: qsTr("Manage Tags…")
        manageObjectName: "tagManage"
        onManageRequested: tagsManager.open(gameSettings)
        onPicked: function(rows) {
            var names = gameSettings.checkedNames(rows)
            gameSettings.onlineTagList = names
            gameSettings.onlineTags = names.join(", ")
        }
    }

    TagManagerDialog {
        id: tagsManager
        onRenamed: function(from, to) {
            if (tagsPicker.visible) {
                gameSettings.renameTagInPicker(from, to)
            }
        }
        onDeleted: function(name) {
            if (tagsPicker.visible) {
                gameSettings.deleteTagFromPicker(name)
            }
        }
        onChanged: if (tagsPicker.visible) gameSettings.reloadTagsPicker()
    }

    AgeRatingPicker {
        id: agePicker
        objectName: "settingsAgeRatingPicker"
        onPicked: function(ratings) {
            gameSettings.ageRatings = ratings
        }
    }

    // Search Data: one window per game. The source and the query sit at the
    // top, the provider answer arrives as preview rows, and Apply writes the
    // draft while Save still writes the config. The identities live here, not
    // on the Details tab.
    DialogWindow {
        id: searchData
        objectName: "searchData"
        title: qsTr("Search Data")
        // Half the work area wide and the whole height: the preview's two
        // value columns share the width, and long lists need the room.
        width: Screen.availableWidth > 0 ? Screen.availableWidth / 2
            : (Screen.width > 0 ? Screen.width / 2 : Kirigami.Units.gridUnit * 40)
        minimumWidth: Math.min(Kirigami.Units.gridUnit * 36, width)
        height: Screen.availableHeight > 0 ? Screen.availableHeight
            : (Screen.height > 0 ? Screen.height : Kirigami.Units.gridUnit * 30)
        bodyFillHeight: true
        acceptText: qsTr("Apply")
        rejectText: qsTr("Close")
        // The tab's action lives in the dialog footer, the widgets button
        // box order: actions lead, Apply/Close close the row.
        leadingActions: RowLayout {
            spacing: Kirigami.Units.smallSpacing
            Controls.Button {
                objectName: "settingsMetadataSearch"
                text: qsTr("Search")
                visible: searchTabs.currentIndex === 0
                enabled: !gameSettings.searchBusy
                onClicked: gameSettings.searchDataAgain()
            }
            Controls.Button {
                objectName: "settingsMetadataReset"
                text: qsTr("Reset")
                visible: searchTabs.currentIndex === 0
                    && gameSettings.metadataRows.length > 0
                enabled: !gameSettings.searchBusy
                onClicked: gameSettings.resetMetadataSearch()
                Controls.ToolTip.text: qsTr("Discard the Fetched Data and Go Back to Before the Search")
                Controls.ToolTip.visible: hovered
            }
        }
        onAccepted: gameSettings.applyMetadataRows()
        Controls.TabBar {
            id: searchTabs
            objectName: "searchDataTabs"
            Layout.fillWidth: true
            // The release list belongs to the Metadata tab, wherever the
            // window opened; the load is idempotent per identity.
            onCurrentIndexChanged: {
                if (currentIndex === 0) {
                    gameSettings.loadReleases()
                }
            }
            Controls.TabButton {
                text: qsTr("Metadata")
            }
            Controls.TabButton {
                text: qsTr("Artwork")
            }
        }
        Controls.ScrollView {
            objectName: "searchMetadataScroll"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: searchTabs.currentIndex === 0
            contentWidth: availableWidth
            Item {
                width: parent.width
                implicitHeight: metadataPanel.implicitHeight
                ColumnLayout {
                    id: metadataPanel
                    width: parent.width
                    spacing: Kirigami.Units.smallSpacing
                    RowLayout {
                        Layout.fillWidth: true
                        Controls.Label {
                            Layout.preferredWidth: Kirigami.Units.gridUnit * 6
                            text: qsTr("Source:")
                        }
                        AppComboBox {
                            id: searchSourceBox
                            objectName: "settingsSearchSource"
                            Layout.fillWidth: true
                            model: [
                                { "text": qsTr("Steam"), "data": "steam" },
                                { "text": qsTr("IGDB"), "data": "igdb" },
                                { "text": qsTr("VNDB"), "data": "vndb" }
                            ]
                            textRole: "text"
                            valueRole: "data"
                            onActivated: gameSettings.changeSearchSource()
                            Controls.ToolTip.text: qsTr("Which Provider Reads the Data. VNDB and IGDB Search by Title When Their ID Is Empty.")
                            Controls.ToolTip.visible: hovered
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: gameSettings.searchQueryVisible
                        Controls.Label {
                            Layout.preferredWidth: Kirigami.Units.gridUnit * 6
                            text: qsTr("Find:")
                        }
                        Controls.TextField {
                            id: searchQueryField
                            objectName: "settingsSearchQuery"
                            Layout.fillWidth: true
                            placeholderText: qsTr("Name, VNDB ID (v2002) or IGDB/Steam AppID")
                            onAccepted: gameSettings.searchDataAgain()
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: !(fields.is_steam || false)
                        Controls.Label {
                            Layout.preferredWidth: Kirigami.Units.gridUnit * 6
                            text: qsTr("Steam AppID:")
                        }
                        Controls.TextField {
                            id: steamAppIdField
                            objectName: "settingsSteamAppId"
                            Layout.fillWidth: true
                            placeholderText: qsTr("Steam AppID (Optional)")
                            // The field is the change path for a local game's
                            // store link: a new AppID refetches at once, so the
                            // window needs no Search button while it is set.
                            onEditingFinished: {
                                gameSettings.refreshProtonDB()
                                if (gameSettings.searchSource === "steam" && gameSettings.steamIdentity) {
                                    gameSettings.steamAutoName = false
                                    gameSettings.fetchIdentity()
                                }
                            }
                            Controls.ToolTip.text: qsTr("Steam AppID of This Game on the Steam Store. Used by the ProtonDB Rating and the Steam Source; Artwork Keeps Its Own Source AppID.")
                            Controls.ToolTip.visible: hovered
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Controls.Label {
                            Layout.preferredWidth: Kirigami.Units.gridUnit * 6
                            text: qsTr("VNDB ID:")
                        }
                        Controls.TextField {
                            id: vndbIdField
                            objectName: "settingsVndbId"
                            Layout.fillWidth: true
                            placeholderText: qsTr("e.g. v2002")
                            // A hand-typed id re-keys the release list at once.
                            onEditingFinished: gameSettings.loadReleases()
                            Controls.ToolTip.text: qsTr("VNDB Visual Novel of This Game. The VNDB Source Reads It Directly.")
                            Controls.ToolTip.visible: hovered
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: gameSettings.searchSource === "vndb"
                            && vndbIdField.text.trim() !== ""
                        Controls.Label {
                            Layout.preferredWidth: Kirigami.Units.gridUnit * 6
                            text: qsTr("Language:")
                        }
                        AppComboBox {
                            id: releaseLanguageBox
                            objectName: "settingsReleaseLanguage"
                            Layout.fillWidth: true
                            model: gameSettings.languageChoices()
                            textRole: "text"
                            valueRole: "data"
                            currentIndex: gameSettings.languageIndex()
                            onActivated: gameSettings.languageFilter = String(currentValue || "")
                            Controls.ToolTip.text: qsTr("Narrow the Release List by Language. The Current Pick Still Applies When the Filter Hides It.")
                            Controls.ToolTip.visible: hovered
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: gameSettings.searchSource === "vndb"
                            && vndbIdField.text.trim() !== ""
                        Controls.Label {
                            Layout.preferredWidth: Kirigami.Units.gridUnit * 6
                            text: qsTr("Release:")
                        }
                        AppComboBox {
                            id: releaseBox
                            objectName: "settingsVndbRelease"
                            Layout.fillWidth: true
                            enabled: !gameSettings.releaseLoading
                            model: gameSettings.releaseChoices()
                            textRole: "name"
                            valueRole: "id"
                            currentIndex: gameSettings.releaseIndex()
                            onActivated: gameSettings.pickRelease(String(currentValue || ""))
                            Controls.ToolTip.text: gameSettings.releaseDetail(gameSettings.releaseDraft)
                            Controls.ToolTip.visible: hovered
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Controls.Label {
                            Layout.preferredWidth: Kirigami.Units.gridUnit * 6
                            text: qsTr("IGDB ID:")
                        }
                        Controls.TextField {
                            id: igdbIdField
                            objectName: "settingsIgdbId"
                            Layout.fillWidth: true
                            placeholderText: qsTr("e.g. 1145360")
                            Controls.ToolTip.text: qsTr("IGDB Game of This Game. The IGDB Source Reads It Directly.")
                            Controls.ToolTip.visible: hovered
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: gameSettings.searchCandidates.length > 0
                        Repeater {
                            objectName: "settingsSearchCandidates"
                            model: gameSettings.searchCandidates
                            delegate: Controls.Button {
                                required property var modelData
                                objectName: "settingsSearchCandidate"
                                Layout.fillWidth: true
                                text: modelData.name
                                onClicked: gameSettings.pickCandidate(String(modelData.id))
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: gameSettings.metadataRows.length > 0
                        // No field gutter: each row names its own field, so
                        // the column boxes line up with the row halves.
                        Controls.CheckBox {
                            id: previewAllCurrent
                            objectName: "metadataPreviewAllCurrent"
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            Layout.preferredWidth: 1
                            font.bold: true
                            text: qsTr("Current")
                            checked: false
                            onClicked: gameSettings.setAllPreviewItems("current", checked)
                            Controls.ToolTip.text: qsTr("Check or Clear Every Current List Value")
                            Controls.ToolTip.visible: hovered
                        }
                        Controls.CheckBox {
                            id: previewAllNew
                            objectName: "metadataPreviewAllNew"
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            Layout.preferredWidth: 1
                            font.bold: true
                            text: qsTr("New (%1)").arg(gameSettings.metadataSourceName())
                            checked: false
                            onClicked: gameSettings.setAllPreviewItems("new", checked)
                            Controls.ToolTip.text: qsTr("Check or Clear Every Provider List Value")
                            Controls.ToolTip.visible: hovered
                        }
                    }
                    Repeater {
                        objectName: "metadataPreviewRows"
                        model: gameSettings.metadataRows
                        delegate: ColumnLayout {
                            id: previewRow
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: Kirigami.Units.smallSpacing
                            Controls.Label {
                                Layout.fillWidth: true
                                font.bold: true
                                elide: Text.ElideRight
                                opacity: modelData.locked ? 0.7 : 1
                                text: modelData.locked
                                    ? qsTr("%1 (Locked)").arg(modelData.field)
                                    : modelData.field
                                Controls.ToolTip.text: modelData.locked
                                    ? qsTr("Locked; Search Data Will Not Replace It")
                                    : ""
                                Controls.ToolTip.visible: hovered && modelData.locked
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: Kirigami.Units.smallSpacing
                                // Scalar field: one exclusive pair, the
                                // current value on the left.
                                RowLayout {
                                    visible: previewRow.modelData ? !modelData.list : false
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    Layout.alignment: Qt.AlignTop
                                    Layout.preferredWidth: (metadataPanel.width - Kirigami.Units.smallSpacing) / 2
                                    Controls.CheckBox {
                                        id: currentScalarBox
                                        visible: modelData && modelData.key !== "description"
                                            && modelData.current !== ""
                                        objectName: "metadataPreviewCurrent_"
                                            + (previewRow.modelData ? previewRow.modelData.key : "")
                                        Layout.fillWidth: true
                                        enabled: !modelData.locked
                                        checked: modelData.choice === "current"
                                        opacity: modelData && modelData.current !== "" ? 0.7 : 0.4
                                        text: modelData && !modelData.list
                                            && modelData.current !== "" ? modelData.current : "—"
                                        onClicked: {
                                            gameSettings.choosePreviewScalar(
                                                modelData.key, "current", checked)
                                            if (checked) {
                                                newScalarBox.checked = false
                                            }
                                        }
                                        Controls.ToolTip.text: qsTr("Apply the Typed Value")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.CheckBox {
                                        id: currentDescriptionBox
                                        visible: modelData && modelData.key === "description"
                                        objectName: "metadataPreviewCurrentDescription"
                                        enabled: !modelData.locked
                                        checked: modelData.choice === "current"
                                        onClicked: {
                                            gameSettings.choosePreviewScalar(
                                                modelData.key, "current", checked)
                                            if (checked) {
                                                newDescriptionBox.checked = false
                                            }
                                        }
                                        Controls.ToolTip.text: qsTr("Apply the Typed Description")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    // The description reads like the
                                    // Information tab: six lines and a scroll.
                                    Controls.ScrollView {
                                        objectName: "metadataPreviewCurrentDescriptionBox"
                                        visible: modelData && modelData.key === "description"
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        Layout.preferredHeight: Kirigami.Units.gridUnit * 6
                                        Layout.minimumHeight: Kirigami.Units.gridUnit * 6
                                        implicitHeight: 0
                                        clip: true
                                        Controls.TextArea {
                                            readOnly: true
                                            selectByMouse: false
                                            wrapMode: Text.WordWrap
                                            background: null
                                            padding: 0
                                            placeholderText: "—"
                                            text: modelData && !modelData.list
                                                ? modelData.current : ""
                                            opacity: modelData && !modelData.list
                                                ? (modelData.current !== "" ? 0.7 : 0.4) : 0
                                        }
                                    }
                                    Controls.Label {
                                        visible: modelData && !modelData.list
                                            && modelData.key !== "description"
                                            && modelData.current === ""
                                        opacity: 0.4
                                        text: "—"
                                    }
                                }
                                RowLayout {
                                    visible: previewRow.modelData ? !modelData.list : false
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    Layout.alignment: Qt.AlignTop
                                    Layout.preferredWidth: (metadataPanel.width - Kirigami.Units.smallSpacing) / 2
                                    Controls.CheckBox {
                                        id: newScalarBox
                                        visible: modelData && modelData.key !== "description"
                                        objectName: "metadataPreviewNew_"
                                            + (previewRow.modelData ? previewRow.modelData.key : "")
                                        Layout.fillWidth: true
                                        enabled: !modelData.locked
                                        checked: modelData.choice === "new"
                                        text: modelData && !modelData.list ? modelData.next : ""
                                        opacity: modelData && modelData.existing ? 0.6 : 1
                                        font.strikeout: modelData && modelData.existing === true
                                        onClicked: {
                                            gameSettings.choosePreviewScalar(
                                                modelData.key, "new", checked)
                                            if (checked) {
                                                currentScalarBox.checked = false
                                            }
                                        }
                                        Controls.ToolTip.text: qsTr("Apply the Provider Value")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.CheckBox {
                                        id: newDescriptionBox
                                        visible: modelData && modelData.key === "description"
                                        objectName: "metadataPreviewNewDescription"
                                        enabled: !modelData.locked
                                        checked: modelData.choice === "new"
                                        onClicked: {
                                            gameSettings.choosePreviewScalar(
                                                modelData.key, "new", checked)
                                            if (checked) {
                                                currentDescriptionBox.checked = false
                                            }
                                        }
                                        Controls.ToolTip.text: qsTr("Apply the Provider Description")
                                        Controls.ToolTip.visible: hovered
                                    }
                                    Controls.ScrollView {
                                        objectName: "metadataPreviewNewDescriptionBox"
                                        visible: modelData && modelData.key === "description"
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        Layout.preferredHeight: Kirigami.Units.gridUnit * 6
                                        Layout.minimumHeight: Kirigami.Units.gridUnit * 6
                                        implicitHeight: 0
                                        clip: true
                                        Controls.TextArea {
                                            readOnly: true
                                            selectByMouse: false
                                            wrapMode: Text.WordWrap
                                            background: null
                                            padding: 0
                                            text: modelData && !modelData.list
                                                ? modelData.next : ""
                                            opacity: modelData && modelData.existing ? 0.6 : 1
                                            font.strikeout: modelData
                                                && modelData.existing === true
                                        }
                                    }
                                }
                                // List field: every value inline; the window's
                                // one scroll shows the whole preview.
                                ColumnLayout {
                                    visible: previewRow.modelData ? modelData.list : false
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    Layout.alignment: Qt.AlignTop
                                    Layout.preferredWidth: (metadataPanel.width - Kirigami.Units.smallSpacing) / 2
                                    spacing: 0
                                    Repeater {
                                        model: previewRow.modelData
                                            && previewRow.modelData.currentItems
                                            ? previewRow.modelData.currentItems : []
                                        delegate: Controls.CheckBox {
                                            required property var modelData
                                            required property int index
                                            objectName: "metadataPreviewCurrent_"
                                                + (previewRow.modelData
                                                    ? previewRow.modelData.key : "") + "_" + index
                                            Layout.fillWidth: true
                                            enabled: !previewRow.modelData.locked
                                            checked: modelData.checked
                                            text: modelData.name
                                            onClicked: gameSettings.togglePreviewItem(
                                                previewRow.modelData.key,
                                                "current", index, checked)
                                        }
                                    }
                                    Controls.Label {
                                        visible: previewRow.modelData
                                            && previewRow.modelData.list
                                            && previewRow.modelData.currentItems.length === 0
                                        opacity: 0.4
                                        text: "—"
                                    }
                                }
                                ColumnLayout {
                                    visible: previewRow.modelData ? modelData.list : false
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    Layout.alignment: Qt.AlignTop
                                    Layout.preferredWidth: (metadataPanel.width - Kirigami.Units.smallSpacing) / 2
                                    spacing: 0
                                    Repeater {
                                        model: previewRow.modelData
                                            && previewRow.modelData.newItems
                                            ? previewRow.modelData.newItems : []
                                        delegate: Controls.CheckBox {
                                            required property var modelData
                                            required property int index
                                            objectName: "metadataPreviewNew_"
                                                + (previewRow.modelData
                                                    ? previewRow.modelData.key : "") + "_" + index
                                            Layout.fillWidth: true
                                            enabled: !previewRow.modelData.locked
                                            checked: modelData.checked
                                            text: modelData.name
                                            font.strikeout: modelData.existing === true
                                            opacity: modelData.existing === true ? 0.6 : 1
                                            onClicked: gameSettings.togglePreviewItem(
                                                previewRow.modelData.key,
                                                "new", index, checked)
                                        }
                                    }
                                    Controls.Label {
                                        visible: previewRow.modelData
                                            && previewRow.modelData.list
                                            && previewRow.modelData.newItems.length === 0
                                        opacity: 0.4
                                        text: "—"
                                    }
                                }
                            }
                        }
                    }
                    Controls.Label {
                        objectName: "settingsMetadataStatus"
                        Layout.fillWidth: true
                        opacity: 0.7
                        wrapMode: Text.WordWrap
                        text: gameSettings.searchStatus
                    }
                }
            }
        }
        Controls.ScrollView {
            objectName: "searchArtworkScroll"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: searchTabs.currentIndex === 1
            contentWidth: availableWidth
            Item {
                width: parent.width
                implicitHeight: artPanel.implicitHeight
                ColumnLayout {
                    id: artPanel
                    width: parent.width
                    spacing: Kirigami.Units.smallSpacing
                    SectionBox {
                        title: qsTr("Artwork")
                        Layout.fillWidth: true
                        // The preview strip spans the section, outside
                        // the form's label column: four boxes need the
                        // whole width. The tile is also the picker; the
                        // group is centered between two spacers.
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: Kirigami.Units.smallSpacing
                            Controls.Label {
                                text: qsTr("Previews:")
                            }
                            RowLayout {
                                objectName: "artPreviewStrip"
                                Layout.fillWidth: true
                                spacing: Kirigami.Units.largeSpacing
                                Item {
                                    Layout.fillWidth: true
                                }
                                ArtworkPreview {
                                    objectName: "artPreviewIcon"
                                    artLabel: qsTr("Icon")
                                    artUrl: gameSettings.artPreviewIcon
                                    artOrigin: gameSettings.artOriginIcon
                                    artRatio: 1
                                    maxWidth: Kirigami.Units.gridUnit * 2.5
                                    Layout.alignment: Qt.AlignBottom
                                    onPicked: gameSettings.pickArtwork("icon")
                                    onUrlRequested: gameSettings.openArtworkUrl("icon")
                                    onClearRequested: gameSettings.clearArtwork("icon")
                                }
                                ArtworkPreview {
                                    objectName: "artPreviewBanner"
                                    artLabel: qsTr("Banner")
                                    artUrl: gameSettings.artPreviewBanner
                                    artOrigin: gameSettings.artOriginBanner
                                    artRatio: 460 / 215
                                    maxWidth: Kirigami.Units.gridUnit * 12
                                    Layout.alignment: Qt.AlignBottom
                                    onPicked: gameSettings.pickArtwork("banner")
                                    onUrlRequested: gameSettings.openArtworkUrl("banner")
                                    onClearRequested: gameSettings.clearArtwork("banner")
                                }
                                ArtworkPreview {
                                    objectName: "artPreviewBackground"
                                    artLabel: qsTr("Background")
                                    artUrl: gameSettings.artPreviewBackground
                                    artOrigin: gameSettings.artOriginBackground
                                    // The backdrop starts as a copy of
                                    // the banner: same preview box.
                                    artRatio: 460 / 215
                                    maxWidth: Kirigami.Units.gridUnit * 12
                                    Layout.alignment: Qt.AlignBottom
                                    onPicked: gameSettings.pickArtwork("background")
                                    onUrlRequested: gameSettings.openArtworkUrl("background")
                                    onClearRequested: gameSettings.clearArtwork("background")
                                }
                                ArtworkPreview {
                                    objectName: "artPreviewCover"
                                    artLabel: qsTr("Cover")
                                    artUrl: gameSettings.artPreviewCover
                                    artOrigin: gameSettings.artOriginCover
                                    artRatio: 2 / 3
                                    maxWidth: Kirigami.Units.gridUnit * 5
                                    Layout.alignment: Qt.AlignBottom
                                    onPicked: gameSettings.pickArtwork("cover")
                                    onUrlRequested: gameSettings.openArtworkUrl("cover")
                                    onClearRequested: gameSettings.clearArtwork("cover")
                                }
                                Item {
                                    Layout.fillWidth: true
                                }
                            }
                        }
                        WidgetsFormLayout {
                            labelWidth: artForm.naturalLabelWidth
                            id: artForm
                            Layout.fillWidth: true
                            RowLayout {
                                Layout.fillWidth: true
                                KirigamiLayouts.FormData.label: gameSettings.markField(
                                    "art_source", qsTr("Artwork Source AppID:"))
                                Controls.TextField {
                                    id: artSourceField
                                    objectName: "artSource"
                                    placeholderText: qsTr("Steam AppID (Optional)")
                                    Layout.fillWidth: true
                                    // Another app's art changes the
                                    // thumbnails as soon as the field is
                                    // done, like the fetch would.
                                    onEditingFinished: gameSettings.refreshArtStatus()
                                    Controls.ToolTip.text: qsTr("Steam AppID (Installed or Not) Whose Artwork This Game Uses Instead of Its Own.")
                                    Controls.ToolTip.visible: hovered
                                }
                                Controls.Button {
                                    objectName: "artFetch"
                                    text: qsTr("Fetch Artwork")
                                    Layout.preferredWidth: gameSettings.artButtonWidth
                                    Layout.minimumWidth: gameSettings.artButtonWidth
                                    enabled: editAppid !== ""
                                    onClicked: gameSettings.fetchArtwork()
                                }
                                Controls.Button {
                                    objectName: "artClear"
                                    text: qsTr("Clear…")
                                    Layout.preferredWidth: gameSettings.artButtonWidth
                                    Layout.minimumWidth: gameSettings.artButtonWidth
                                    enabled: editAppid !== ""
                                    onClicked: gameSettings.requestClearFetched()
                                    Controls.ToolTip.text: qsTr("Remove the Artwork Downloaded for This Game or Its Artwork Source AppID")
                                    Controls.ToolTip.visible: hovered
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                KirigamiLayouts.FormData.label: gameSettings.markField(
                                    "art_provider", qsTr("Download From:"))
                                AppComboBox {
                                    id: artProviderCombo
                                    objectName: "artProvider"
                                    Layout.fillWidth: true
                                    textRole: "text"
                                    valueRole: "data"
                                    Controls.ToolTip.text: qsTr("Which Provider Fetch Artwork Tries First. Steam Assets Are Official; SteamGridDB and IGDB Are Community Artwork and Need a Key Under Preferences → Artwork → API Keys. VNDB Covers Visual Novels and Needs None. The Other Providers Fill the Missing Kinds.")
                                    Controls.ToolTip.visible: hovered
                                }
                                Item {
                                    Layout.preferredWidth: gameSettings.artButtonWidth
                                    Layout.minimumWidth: gameSettings.artButtonWidth
                                }
                                Item {
                                    Layout.preferredWidth: gameSettings.artButtonWidth
                                    Layout.minimumWidth: gameSettings.artButtonWidth
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                KirigamiLayouts.FormData.label: qsTr("Status:")
                                Controls.Label {
                                    id: artStatusLabel
                                    objectName: "artStatus"
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 0
                                    Layout.minimumWidth: 0
                                    wrapMode: Text.WordWrap
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    DialogWindow {
        id: diffDialog
        objectName: "diffDialog"
        title: qsTr("Differences from Global Defaults")
        width: Kirigami.Units.gridUnit * 34
        bodyFillHeight: true
        acceptVisible: false
        rejectText: qsTr("Close")
        Controls.TextArea {
            id: diffText
            objectName: "diffText"
            readOnly: true
            font.family: "monospace"
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: Kirigami.Units.gridUnit * 14
        }
    }
}
