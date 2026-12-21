// Help: what TKArcade is and every keyboard/mouse shortcut, in one
// scrollable window (F1 or the hamburger menu). A separate modal
// window like AboutDialog; sections are cards like the info panel.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import QtQuick.Window
import org.kde.kirigami as Kirigami

Window {
    id: helpDialog
    objectName: "helpDialog"
    title: qsTr("Help")
    modality: Qt.WindowModal
    minimumWidth: Kirigami.Units.gridUnit * 24
    minimumHeight: Kirigami.Units.gridUnit * 16
    width: Kirigami.Units.gridUnit * 34
    height: Kirigami.Units.gridUnit * 32
    visible: false
    color: Kirigami.Theme.backgroundColor

    // Shortcut rows per section: [key, action]. The key column is
    // fixed-width so the actions line up and scan fast.
    readonly property var libraryShortcuts: [
        ["Ctrl+F", qsTr("Focus the filter. Esc clears the filter text first, then drops focus back to the list")],
        ["↑ / ↓ / Home / End / Page Up / Page Down", qsTr("Move through the games")],
        ["Enter", qsTr("Play the selected game (asks first)")],
        ["Ctrl+Enter or Ctrl+E", qsTr("Open the game settings")],
        ["Shift+Enter or Space", qsTr("Open the info panel")],
        ["Delete", qsTr("Remove the selected games (asks first)")],
        ["F2", qsTr("Change the game ID (local games)")],
        ["Ctrl+A", qsTr("Select all displayed games")],
        ["Ctrl+1 / Ctrl+2", qsTr("Switch between list and cards")],
        ["F5 or Ctrl+R", qsTr("Reload the library")],
        ["Ctrl+,", qsTr("Preferences")],
        ["Ctrl+S", qsTr("Save the open game settings or Preferences")],
        ["Ctrl+K", qsTr("Open the command palette (games and actions)")],
        ["Ctrl+Q", qsTr("Quit")],
        ["F1", qsTr("This help")]
    ]
    readonly property var panelShortcuts: [
        ["Up / Down", qsTr("Walk through the games; the panel follows")],
        ["Tab / Shift+Tab", qsTr("Move between clickable rows; Enter or Space activates")],
        ["Left / Right", qsTr("Previous/next artwork in the viewer")],
        ["Esc", qsTr("Close the artwork viewer first, then the panel; focus returns to the list")]
    ]

    function open() {
        transientParent = Controls.ApplicationWindow.window
        gameModel.watchDialogKeys(helpDialog)
        visible = true
    }

    ColumnLayout {
        id: body
        anchors.fill: parent
        anchors.margins: Kirigami.Units.largeSpacing
        spacing: Kirigami.Units.largeSpacing
        // Focus-chain quit (see MainPage): fires even where the
        // Shortcut map stays silent.
        Keys.onPressed: (event) => {
            if (event.key === Qt.Key_Q && (event.modifiers & Qt.ControlModifier)) {
                event.accepted = true
                Qt.quit()
            }
        }
        focus: true
        Keys.onReturnPressed: (event) => {
            event.accepted = true
            gameModel.pressDefault(helpDialog, ["helpClose"])
        }

        Controls.ScrollView {
            id: helpScroll
            objectName: "helpScroll"
            Layout.fillWidth: true
            Layout.fillHeight: true
            padding: Kirigami.Units.largeSpacing
            Controls.ScrollBar.horizontal.policy: Controls.ScrollBar.AlwaysOff
            Controls.ScrollBar.vertical.policy: Controls.ScrollBar.AsNeeded

            ColumnLayout {
                width: helpScroll.availableWidth
                spacing: Kirigami.Units.largeSpacing

                Kirigami.Card {
                    Layout.fillWidth: true
                    contentItem: ColumnLayout {
                        spacing: Kirigami.Units.largeSpacing

                        Kirigami.Heading {
                            level: 3
                            type: Kirigami.Heading.Type.Normal
                            text: qsTr("Overview")
                        }
                        Controls.Label {
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            text: qsTr("TKArcade keeps Steam, itch.io and local games in one library. Each game carries its own launch setup — runtime, prefix, wrappers, artwork and metadata — and non-Steam titles reach your Steam library through shortcuts. Steam still installs, updates and tracks its own games; TKArcade prepares and runs the launch command.")
                        }
                    }
                }

                Kirigami.Card {
                    Layout.fillWidth: true
                    contentItem: ColumnLayout {
                        spacing: Kirigami.Units.largeSpacing

                        Kirigami.Heading {
                            level: 3
                            type: Kirigami.Heading.Type.Normal
                            text: qsTr("Mouse")
                        }
                        Controls.Label {
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            text: qsTr("Click selects. Double-click plays. Middle-click opens the game settings; right-click opens the game menu. Clicking a game's name (or its card) opens the info panel when it is enabled in the toolbar; paths, tags and links there are clickable too.")
                        }
                    }
                }

                Kirigami.Card {
                    Layout.fillWidth: true
                    contentItem: ColumnLayout {
                        spacing: Kirigami.Units.largeSpacing

                        Kirigami.Heading {
                            level: 3
                            type: Kirigami.Heading.Type.Normal
                            text: qsTr("Keyboard — Library")
                        }
                        Repeater {
                            model: helpDialog.libraryShortcuts
                            RowLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: Kirigami.Units.largeSpacing

                                Controls.Label {
                                    Layout.preferredWidth: Kirigami.Units.gridUnit * 13
                                    text: modelData[0]
                                    font.bold: true
                                    wrapMode: Text.Wrap
                                }
                                Controls.Label {
                                    Layout.fillWidth: true
                                    wrapMode: Text.Wrap
                                    text: modelData[1]
                                }
                            }
                        }
                    }
                }

                Kirigami.Card {
                    Layout.fillWidth: true
                    contentItem: ColumnLayout {
                        spacing: Kirigami.Units.largeSpacing

                        Kirigami.Heading {
                            level: 3
                            type: Kirigami.Heading.Type.Normal
                            text: qsTr("Keyboard — Info Panel")
                        }
                        Repeater {
                            model: helpDialog.panelShortcuts
                            RowLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: Kirigami.Units.largeSpacing

                                Controls.Label {
                                    Layout.preferredWidth: Kirigami.Units.gridUnit * 13
                                    text: modelData[0]
                                    font.bold: true
                                    wrapMode: Text.Wrap
                                }
                                Controls.Label {
                                    Layout.fillWidth: true
                                    wrapMode: Text.Wrap
                                    text: modelData[1]
                                }
                            }
                        }
                    }
                }

                Kirigami.Card {
                    Layout.fillWidth: true
                    contentItem: ColumnLayout {
                        spacing: Kirigami.Units.largeSpacing

                        Kirigami.Heading {
                            level: 3
                            type: Kirigami.Heading.Type.Normal
                            text: qsTr("Keyboard — Dialogs")
                        }
                        Controls.Label {
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            text: qsTr("Enter activates the default button; Esc cancels or closes without applying.")
                        }
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Controls.Button {
                objectName: "helpDocs"
                text: qsTr("Documentation")
                icon.name: gameModel.iconName(["help-contents", "document-properties"])
                onClicked: gameModel.openLink("https://github.com/rodrigo21/TKArcade/blob/main/docs/GUIDE.md")
            }
            Item {
                Layout.fillWidth: true
            }
            Controls.Button {
                objectName: "helpClose"
                text: qsTr("Close")
                highlighted: true
                onClicked: helpDialog.close()
            }
        }
    }
}
