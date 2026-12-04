import QtQuick
import QtQuick.Controls as Controls

// Edit guard for the identity fields (Game ID and Game Name). Closed by
// default: the field is read-only until the user opens the lock. Unlike
// the metadata LockButton, this one has nothing to do with downloads.
Controls.ToolButton {
    id: root

    //: Edit field this toggle guards: "id" or "name".
    property string key: ""
    property bool locked: true

    objectName: "settingsEditLock" + key.charAt(0).toUpperCase() + key.slice(1)
    display: Controls.AbstractButton.IconOnly
    icon.name: gameModel.iconName(locked
        ? ["object-locked", "changes-prevent-symbolic", "lock"]
        : ["object-unlocked", "changes-allow-symbolic", "lock"])
    Controls.ToolTip.text: locked
        ? qsTr("Locked; Click to Edit")
        : qsTr("Unlocked; Click to Lock")
    Controls.ToolTip.visible: hovered
    Accessible.name: locked
        ? qsTr("Locked; Click to Edit")
        : qsTr("Unlocked; Click to Lock")
}
