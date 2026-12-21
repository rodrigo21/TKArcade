import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

// Copy a global profile's settings into one game (per-field) or several
// games (whole groups). Unchanged fields start unchecked.
DialogWindow {
    id: profileApplyDialog
    objectName: "profileApplyDialog"
    title: qsTr("Apply Profile")
    width: Kirigami.Units.gridUnit * 36
    minimumWidth: Kirigami.Units.gridUnit * 28
    height: profileApplyDialog.single
        ? Kirigami.Units.gridUnit * 30
        : Kirigami.Units.gridUnit * 13
    bodyFillHeight: profileApplyDialog.single
    acceptText: qsTr("Apply")
    acceptEnabled: profileApplyDialog.hasChecked

    signal applied(var ids)

    property var page: null
    property var appids: []
    property var profileChoices: []
    property string profileName: "Default"
    property bool single: true
    property var rows: []
    property var checkedKeys: ({})
    property var multiGroups: []
    property bool showUnchanged: false
    property bool steamOnly: false
    readonly property bool hasChecked: single ? changedCount() > 0 : multiGroups.length > 0

    readonly property var fieldLabels: ({
        "general.show_menu": qsTr("Pre-Launch Menu"),
        "general.menu_timeout": qsTr("Menu Timeout"),
        "general.custom_prefix": qsTr("Command Prefix"),
        "general.launch_args": qsTr("Extra Launch Arguments"),
        "env.vars": qsTr("Environment Variables"),
        "pre_post.pre_command": qsTr("Pre-Launch Command"),
        "pre_post.pre_args": qsTr("Pre-Launch Arguments"),
        "pre_post.post_command": qsTr("Post-Game Command"),
        "pre_post.post_args": qsTr("Post-Game Arguments"),
        "pre_post.timeout": qsTr("Command Timeout"),
        "pre_post.run_in_shell": qsTr("Run Commands in a Shell"),
        "gamemode.feral_gamemode": qsTr("Feral GameMode"),
        "gamemode.cachyos_game_performance": qsTr("CachyOS Game Performance"),
        "gamescope.enable": qsTr("Gamescope"),
        "gamescope.args": qsTr("Gamescope Arguments"),
        "mangohud.enable": qsTr("MangoHud"),
        "mangohud.args": qsTr("MangoHud Arguments"),
        "mangohud.config_file": qsTr("MangoHud Config"),
        "mangohud.fps_limit": qsTr("FPS Limit"),
        "rtupscale.enable": qsTr("RT Upscaler"),
        "rtupscale.args": qsTr("RT Upscaler Arguments"),
        "debug.proton_log": qsTr("Proton Log"),
        "debug.winedebug": qsTr("Wine Debug"),
        "display.provider": qsTr("Display Provider"),
        "display.output": qsTr("Display Output"),
        "display.mode": qsTr("Display Mode"),
        "display.dip_seconds": qsTr("Mode Dip Seconds"),
        "notifications.notify_on_launch": qsTr("Notify on Launch"),
        "session.inhibit_idle": qsTr("Inhibit Idle"),
        "network.block_internet": qsTr("Block Internet"),
        "nightlight.disable_during_game": qsTr("Disable Night Light"),
        "nightlight.provider": qsTr("Night Light Provider"),
        "ludusavi.enable": qsTr("Ludusavi"),
        "ludusavi.restore": qsTr("Restore Saves"),
        "ludusavi.backup": qsTr("Back Up Saves"),
        "ludusavi.use_gui": qsTr("Ludusavi GUI"),
        "runtime.type": qsTr("Runtime"),
        "runtime.tool": qsTr("Runtime Tool"),
        "runtime.steam_runtime": qsTr("Steam Runtime"),
        "graphics.dxvk": qsTr("DXVK"),
        "graphics.dxvk_version": qsTr("DXVK Version"),
        "graphics.vkd3d": qsTr("D3D12 Layer"),
        "graphics.vkd3d_version": qsTr("vkd3d-proton Version"),
        "audio.sink": qsTr("Output Sink"),
        "metadata.age_ratings": qsTr("Age Ratings"),
        "metadata.region": qsTr("Region"),
        "general.categories": qsTr("Categories")
    })

    function openFor(ids, parentWindow) {
        appids = (ids || []).slice()
        single = appids.length === 1
        steamOnly = !single && gameModel.appidsAllSteam(appids)
        profileChoices = gameModel.globalProfiles()
        var marker = single ? (gameModel.gameProfile(appids[0]) || "") : ""
        profileName = profileChoices.indexOf(marker) >= 0 ? marker : "Default"
        multiGroups = ["commands", "performance", "system", "runtime", "graphics", "audio", "details"]
        showUnchanged = false
        load()
        open(parentWindow || Controls.ApplicationWindow.window)
    }

    function load() {
        profileBox.currentIndex = Math.max(0, profileChoices.indexOf(profileName))
        if (!single) {
            rows = []
            return
        }
        rows = gameModel.profileDiff(appids[0], profileName)
        var checked = {}
        for (var i = 0; i < rows.length; i++) {
            if (rows[i].changed)
                checked[rows[i].key] = true
        }
        checkedKeys = checked
        showUnchanged = false
    }

    function changedCount() {
        var count = 0
        for (var i = 0; i < rows.length; i++) {
            if (isChecked(rows[i].key))
                count++
        }
        return count
    }

    function isChecked(key) {
        return checkedKeys[key] === true
    }

    function setChecked(key, on) {
        var next = Object.assign({}, checkedKeys)
        if (on) {
            next[key] = true
        } else {
            delete next[key]
        }
        checkedKeys = next
    }

    function groupChecked(group) {
        return multiGroups.indexOf(group) >= 0
    }

    function toggleGroup(group, on) {
        var next = multiGroups.slice()
        var at = next.indexOf(group)
        if (on && at < 0)
            next.push(group)
        else if (!on && at >= 0)
            next.splice(at, 1)
        multiGroups = next
    }

    function groupLabel(group) {
        return group === "commands" ? qsTr("Commands")
            : group === "performance" ? qsTr("Performance")
                : group === "system" ? qsTr("System")
                    : group === "runtime" ? qsTr("Runtime")
                        : group === "graphics" ? qsTr("Graphics")
                            : group === "details" ? qsTr("Details")
                                : qsTr("Audio")
    }

    readonly property bool isDefaultProfile: profileName.trim().toLowerCase() === ""
        || profileName.trim().toLowerCase() === "default"

    function valueText(key, value) {
        if (key === "env.vars") {
            var count = Object.keys(value || {}).length
            return count + " " + qsTr("variable(s)")
        }
        if (typeof value === "boolean")
            return value ? qsTr("On") : qsTr("Off")
        if (Array.isArray(value))
            return value.join(", ")
        return String(value === undefined || value === null ? "" : value)
    }

    onAccepted: {
        var keys = single
            ? changedKeys()
            : gameModel.profileGroupFields(multiGroups)
        var report = gameModel.applyProfileToGames(appids, profileName, keys)
        if (page !== null)
            page.notify(report)
        applied(appids)
        close()
    }

    function changedKeys() {
        var keys = []
        for (var i = 0; i < rows.length; i++) {
            if (isChecked(rows[i].key))
                keys.push(rows[i].key)
        }
        return keys
    }

    RowLayout {
        Layout.fillWidth: true
        Controls.Label {
            text: qsTr("Profile:")
        }
        AppComboBox {
            id: profileBox
            objectName: "profileApplyChoice"
            Layout.fillWidth: true
            model: profileApplyDialog.profileChoices
            onActivated: {
                profileApplyDialog.profileName = textAt(currentIndex)
                profileApplyDialog.load()
            }
        }
        Controls.Label {
            visible: !profileApplyDialog.single
            opacity: 0.75
            text: qsTr("%1 Game(s)").arg(profileApplyDialog.appids.length)
        }
    }
    Flow {
        Layout.fillWidth: true
        visible: !profileApplyDialog.single
        spacing: Kirigami.Units.smallSpacing
        Repeater {
            model: ["commands", "performance", "system", "runtime", "graphics", "audio", "details"]
            Controls.CheckBox {
                required property string modelData
                objectName: "profileApplyGroup-" + modelData
                text: profileApplyDialog.groupLabel(modelData)
                visible: !(profileApplyDialog.steamOnly && modelData === "runtime")
                    && !(profileApplyDialog.isDefaultProfile && modelData === "details")
                checked: profileApplyDialog.groupChecked(modelData)
                onToggled: profileApplyDialog.toggleGroup(modelData, checked)
            }
        }
    }
    Controls.CheckBox {
        objectName: "profileApplyShowUnchanged"
        visible: profileApplyDialog.single
        text: qsTr("Show Unchanged Fields")
        checked: profileApplyDialog.showUnchanged
        onToggled: profileApplyDialog.showUnchanged = checked
    }
    Controls.Label {
        Layout.fillWidth: true
        visible: profileApplyDialog.single && profileApplyDialog.changedCount() === 0
        opacity: 0.75
        wrapMode: Text.WordWrap
        text: qsTr("No Field Differs from This Profile.")
    }
    RowLayout {
        Layout.fillWidth: true
        visible: profileApplyDialog.single
        Item {
            Layout.fillWidth: true
        }
        Controls.Label {
            Layout.preferredWidth: Kirigami.Units.gridUnit * 7
            horizontalAlignment: Text.AlignRight
            opacity: 0.7
            text: qsTr("Game")
        }
        Controls.Label {
            Layout.preferredWidth: Kirigami.Units.gridUnit * 7
            opacity: 0.7
            text: qsTr("Profile")
        }
    }
    Flickable {
        id: applyFlick
        objectName: "profileApplyFields"
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: profileApplyDialog.single
        clip: true
        contentWidth: width
        contentHeight: applyRows.implicitHeight
        Controls.ScrollBar.vertical: Controls.ScrollBar {
            id: applyVBar
            objectName: "profileApplyScroll"
            policy: Controls.ScrollBar.AsNeeded
        }
        ColumnLayout {
            id: applyRows
            width: applyFlick.width - (applyFlick.visibleArea.heightRatio < 1
                ? applyVBar.width : 0)
            spacing: 0
            Repeater {
                model: ["commands", "performance", "system", "runtime", "graphics", "audio", "details"]
                ColumnLayout {
                    required property string modelData
                    required property int index
                    readonly property var groupRows: profileApplyDialog.rows.filter(
                        function(row) {
                            return row.group === modelData
                                && (profileApplyDialog.showUnchanged || row.changed)
                        })
                    Layout.fillWidth: true
                    spacing: 0
                    visible: groupRows.length > 0
                    Controls.Label {
                        Layout.fillWidth: true
                        Layout.topMargin: index > 0 ? Kirigami.Units.smallSpacing : 0
                        font.bold: true
                        text: profileApplyDialog.groupLabel(modelData)
                    }
                    Repeater {
                        model: groupRows
                        RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            opacity: modelData.changed ? 1 : 0.55
                            Controls.CheckBox {
                                objectName: "profileApplyField-" + modelData.key
                                Layout.fillWidth: true
                                text: profileApplyDialog.fieldLabels[modelData.key]
                                    || modelData.key
                                checked: profileApplyDialog.isChecked(modelData.key)
                                onToggled: profileApplyDialog.setChecked(modelData.key, checked)
                            }
                            Controls.Label {
                                Layout.preferredWidth: Kirigami.Units.gridUnit * 7
                                elide: Text.ElideRight
                                opacity: 0.7
                                horizontalAlignment: Text.AlignRight
                                text: profileApplyDialog.valueText(modelData.key, modelData.current)
                            }
                            Controls.Label {
                                Layout.preferredWidth: Kirigami.Units.gridUnit * 7
                                elide: Text.ElideRight
                                text: profileApplyDialog.valueText(modelData.key, modelData.profile)
                            }
                        }
                    }
                }
            }
        }
    }
}
