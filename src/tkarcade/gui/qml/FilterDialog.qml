import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

// Advanced library filter: criteria that do not fit inline in the header.
// Inline search, tags and issues stay where they are; this dialog edits the
// remaining filter axes and leaves tags untouched through the caller.
DialogWindow {
    id: filterDialog
    objectName: "filterDialog"
    title: qsTr("Advanced Filters")
    width: Kirigami.Units.gridUnit * 30
    acceptText: qsTr("Apply")

    property var categories: [{"text": qsTr("Any Category"), "data": ""}]
    property var collections: [{"text": qsTr("Any Collection"), "data": ""}]

    signal applied(var criteria)

    function openFor(parentWindow) {
        var list = [{"text": qsTr("Any Category"), "data": ""}]
        var cats = gameModel.allCategories()
        for (var i = 0; i < cats.length; i++) {
            list.push({"text": String(cats[i]), "data": String(cats[i])})
        }
        categories = list
        var collList = [{"text": qsTr("Any Collection"), "data": ""}]
        var imported = gameModel.importedCollections()
        for (var j = 0; j < imported.length; j++) {
            collList.push({
                "text": String(imported[j].name),
                "data": String(imported[j].key)
            })
        }
        collections = collList
        filterOrigin.currentIndex = Math.max(
            0, filterOrigin.indexOfValue(String(gameFilter.sourceKey || "all")))
        filterCategory.currentIndex = Math.max(
            0, filterCategory.indexOfValue(String(gameFilter.categoryKey || "")))
        filterCollection.currentIndex = Math.max(
            0, filterCollection.indexOfValue(String(gameFilter.collectionKey || "")))
        filterStatus.currentIndex = Math.max(
            0, filterStatus.indexOfValue(String(gameFilter.statusKey || "")))
        filterRuntime.currentIndex = Math.max(
            0, filterRuntime.indexOfValue(String(gameFilter.runtimeKey || "")))
        filterIssues.checked = gameFilter.issuesOnly === true
        filterHistory.checked = gameFilter.historyOnly === true
        filterFavorites.checked = gameFilter.favoritesOnly === true
        open(parentWindow)
    }

    function collect() {
        return {
            "origin": String(filterOrigin.currentValue || "all"),
            "category": String(filterCategory.currentValue || ""),
            "collection": String(filterCollection.currentValue || ""),
            "status": String(filterStatus.currentValue || ""),
            "runtime": String(filterRuntime.currentValue || ""),
            "issues": filterIssues.checked,
            "history": filterHistory.checked,
            "favorites": filterFavorites.checked
        }
    }

    onAccepted: {
        var criteria = collect()
        applied(criteria)
        close()
    }

    Controls.Label {
        text: qsTr("Origin:")
    }
    AppComboBox {
        id: filterOrigin
        objectName: "filterOrigin"
        Layout.fillWidth: true
        textRole: "text"
        valueRole: "data"
        model: [
            {"text": qsTr("Any Origin"), "data": "all"},
            {"text": qsTr("Steam"), "data": "steam"},
            {"text": qsTr("itch.io"), "data": "itch"},
            {"text": qsTr("Local"), "data": "local"}
        ]
    }
    Controls.Label {
        text: qsTr("Category:")
    }
    AppComboBox {
        id: filterCategory
        objectName: "filterCategory"
        Layout.fillWidth: true
        textRole: "text"
        valueRole: "data"
        model: filterDialog.categories
    }
    Controls.Label {
        text: qsTr("Collection:")
    }
    AppComboBox {
        id: filterCollection
        objectName: "filterCollection"
        Layout.fillWidth: true
        textRole: "text"
        valueRole: "data"
        model: filterDialog.collections
    }
    Controls.Label {
        text: qsTr("Status:")
    }
    AppComboBox {
        id: filterStatus
        objectName: "filterStatus"
        Layout.fillWidth: true
        textRole: "text"
        valueRole: "data"
        model: [
            {"text": qsTr("Any Status"), "data": ""},
            {"text": qsTr("Playing"), "data": "playing"},
            {"text": qsTr("Played"), "data": "played"},
            {"text": qsTr("Completed"), "data": "completed"},
            {"text": qsTr("Beaten"), "data": "beaten"},
            {"text": qsTr("Abandoned"), "data": "abandoned"},
            {"text": qsTr("On Hold"), "data": "on_hold"},
            {"text": qsTr("Plan to Play"), "data": "plan_to_play"},
            {"text": qsTr("Not Played"), "data": "not_played"}
        ]
    }
    Controls.Label {
        text: qsTr("Runtime:")
    }
    AppComboBox {
        id: filterRuntime
        objectName: "filterRuntime"
        Layout.fillWidth: true
        textRole: "text"
        valueRole: "data"
        model: [
            {"text": qsTr("Any Runtime"), "data": ""},
            {"text": qsTr("Native"), "data": "native"},
            {"text": qsTr("Wine"), "data": "wine"},
            {"text": qsTr("UMU"), "data": "umu"},
            {"text": qsTr("Steam Proton"), "data": "proton"},
            {"text": qsTr("Not Set"), "data": "unset"}
        ]
    }
    Controls.CheckBox {
        id: filterIssues
        objectName: "filterIssues"
        text: qsTr("With Issues Only")
    }
    Controls.CheckBox {
        id: filterHistory
        objectName: "filterHistory"
        text: qsTr("With History Only")
    }
    Controls.CheckBox {
        id: filterFavorites
        objectName: "filterFavorites"
        text: qsTr("Favorites Only")
    }
}
