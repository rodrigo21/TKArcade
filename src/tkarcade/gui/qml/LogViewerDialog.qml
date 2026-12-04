import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

// Live log viewer: the wrapper log, the debug Proton log and the global
// launcher log. Polling survives the wrapper log's rotation.
DialogWindow {
    id: viewer
    objectName: "logViewer"
    title: qsTr("Logs: %1").arg(viewer.gameName)
    width: Kirigami.Units.gridUnit * 46
    minimumWidth: Kirigami.Units.gridUnit * 36
    minimumHeight: Kirigami.Units.gridUnit * 26
    bodyFillHeight: true
    acceptVisible: false
    rejectText: qsTr("Close")

    property string appid: ""
    property string gameName: ""
    property string path: ""
    property string logText: ""
    property bool follow: true
    property var sources: []
    property int sourceIndex: 0
    // The page owns notify(); the dialog does not.
    property var page: null

    function openFor(gid, name, pageRef) {
        appid = gid
        gameName = name || gid
        page = pageRef
        follow = true
        sources = [{ "key": "game", "label": qsTr("Game Log") }]
        if (gameModel.logPath(gid, "proton") !== "") {
            sources.push({ "key": "proton", "label": qsTr("Proton Log") })
        }
        sources.push({ "key": "launcher", "label": qsTr("Launcher Log") })
        sourceIndex = 0
        sourceCombo.currentIndex = 0
        refresh()
        open(Controls.ApplicationWindow.window)
    }

    function refresh() {
        if (sources.length === 0 || sourceIndex < 0 || sourceIndex >= sources.length) {
            return
        }
        var kind = sources[sourceIndex].key
        path = gameModel.logPath(appid, kind)
        logText = gameModel.logTail(appid, kind)
    }

    function folder() {
        if (path === "") {
            return gameModel.logsDir()
        }
        var slash = path.lastIndexOf("/")
        return slash > 0 ? path.substring(0, slash) : gameModel.logsDir()
    }

    leadingActions: RowLayout {
        spacing: Kirigami.Units.smallSpacing
        Controls.Button {
            objectName: "logCopy"
            text: qsTr("Copy")
            enabled: viewer.logText !== ""
            onClicked: {
                gameModel.copyText(viewer.logText)
                if (viewer.page !== null) {
                    viewer.page.notify(qsTr("Log Copied."))
                }
            }
        }
        Controls.Button {
            objectName: "logDiagnostics"
            text: qsTr("Copy Diagnostics")
            onClicked: {
                gameModel.copyText(gameModel.diagnostics(viewer.appid))
                if (viewer.page !== null) {
                    viewer.page.notify(qsTr("Diagnostics Copied."))
                }
            }
        }
        Controls.Button {
            objectName: "logOpenFolder"
            text: qsTr("Open Folder")
            onClicked: {
                if (!gameModel.openPath(viewer.folder())) {
                    if (viewer.page !== null) {
                        viewer.page.notify(qsTr("Could Not Open the Logs Folder."))
                    }
                }
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Kirigami.Units.smallSpacing
        Controls.ComboBox {
            id: sourceCombo
            objectName: "logSource"
            Layout.fillWidth: true
            model: viewer.sources.map(function(source) { return source.label })
            onActivated: (index) => {
                viewer.sourceIndex = index
                viewer.refresh()
            }
        }
        Controls.CheckBox {
            objectName: "logFollow"
            text: qsTr("Follow")
            checked: viewer.follow
            onToggled: viewer.follow = checked
            Controls.ToolTip.text: qsTr("Keep the Newest Lines Visible While the Log Grows.")
            Controls.ToolTip.visible: hovered
        }
    }
    Controls.Label {
        objectName: "logPath"
        Layout.fillWidth: true
        elide: Text.ElideMiddle
        opacity: 0.75
        text: viewer.path
    }
    Controls.ScrollView {
        id: logScroll
        Layout.fillWidth: true
        Layout.preferredHeight: Kirigami.Units.gridUnit * 22
        Layout.minimumHeight: 0
        clip: true
        Controls.TextArea {
            id: logArea
            objectName: "logText"
            width: Math.max(implicitWidth, logScroll.availableWidth)
            readOnly: true
            wrapMode: Controls.TextArea.NoWrap
            font.family: "monospace"
            text: viewer.logText
            placeholderText: qsTr("No log yet.")
        }
    }

    Connections {
        target: logArea
        function onTextChanged() {
            if (!viewer.follow || !viewer.visible) {
                return
            }
            Qt.callLater(function() {
                var flick = logScroll.contentItem
                if (flick) {
                    flick.contentY = Math.max(0, flick.contentHeight - flick.height)
                }
            })
        }
    }

    Timer {
        interval: 500
        repeat: true
        running: viewer.visible && viewer.follow
        onTriggered: viewer.refresh()
    }
}
