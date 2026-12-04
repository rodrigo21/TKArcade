import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

// Where a local game's launcher entry goes. The Desktop box is disabled
// when no XDG desktop folder exists; Create writes only what is checked.
DialogWindow {
    id: shortcutDialog
    objectName: "shortcutDialog"
    title: shortcutDialog.localCount === 1
        ? qsTr("Shortcut: %1").arg(shortcutDialog.gameName)
        : qsTr("Shortcuts: %1 Games").arg(shortcutDialog.localCount)
    acceptText: qsTr("Create")
    acceptEnabled: menuCheck.checked || desktopCheck.checked

    property var appids: []
    property string gameName: ""
    property bool desktopAvailable: false
    property int localCount: 0
    property int menuCount: 0
    property int desktopCount: 0
    property int skippedCount: 0
    property var page: null

    function openFor(ids, name, pageRef, skipped) {
        appids = ids
        gameName = name || ""
        page = pageRef
        skippedCount = skipped || 0
        desktopAvailable = gameModel.desktopDir() !== ""
        var state = gameModel.shortcutStateMany(ids)
        localCount = state.local
        menuCount = state.menu
        desktopCount = state.desktop
        if (menuCount > 0 || desktopCount > 0) {
            menuCheck.checked = menuCount > 0
            desktopCheck.checked = desktopCount > 0
        } else {
            menuCheck.checked = true
            desktopCheck.checked = desktopAvailable
        }
        open(Controls.ApplicationWindow.window)
    }

    leadingActions: Controls.Button {
        objectName: "shortcutRemove"
        text: qsTr("Remove")
        enabled: (menuCheck.checked && shortcutDialog.menuCount > 0)
            || (desktopCheck.checked && shortcutDialog.desktopCount > 0)
        onClicked: {
            var message = gameModel.removeShortcuts(
                shortcutDialog.appids, menuCheck.checked, desktopCheck.checked)
            if (shortcutDialog.page !== null) {
                shortcutDialog.page.notify(message)
            }
            close()
        }
    }

    function installedText(count) {
        if (shortcutDialog.localCount === 1) {
            return count > 0 ? qsTr("Installed") : qsTr("Not Installed")
        }
        return qsTr("%1 of %2 Installed").arg(count).arg(shortcutDialog.localCount)
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Kirigami.Units.smallSpacing
        Controls.CheckBox {
            id: menuCheck
            objectName: "shortcutMenu"
            Layout.fillWidth: true
            text: qsTr("Application Menu")
        }
        Controls.Label {
            objectName: "shortcutMenuState"
            opacity: 0.75
            text: shortcutDialog.installedText(shortcutDialog.menuCount)
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: Kirigami.Units.smallSpacing
        Controls.CheckBox {
            id: desktopCheck
            objectName: "shortcutDesktop"
            Layout.fillWidth: true
            text: qsTr("Desktop")
            enabled: shortcutDialog.desktopAvailable
        }
        Controls.Label {
            objectName: "shortcutDesktopState"
            opacity: 0.75
            text: shortcutDialog.installedText(shortcutDialog.desktopCount)
        }
    }
    Controls.Label {
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        visible: shortcutDialog.skippedCount > 0
        opacity: 0.75
        text: qsTr("Steam Games Keep Their Own Shortcuts; Only Local Games Are Included.")
    }
    Controls.Label {
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        visible: !shortcutDialog.desktopAvailable
        opacity: 0.75
        text: qsTr("No Desktop Folder Found; the Application Menu Entry Still Works.")
    }
    onAccepted: {
        var message = gameModel.createShortcuts(
            shortcutDialog.appids, menuCheck.checked, desktopCheck.checked)
        if (shortcutDialog.page !== null) {
            shortcutDialog.page.notify(message)
        }
        close()
    }
}
