import QtQuick
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

// The checkable name list with a free-form field for new ones, shared by
// the library's Set Categories action, the GameSettings category picker
// and the game's tag picker.
// Rows are {name, state}: 2 checked, 1 partially (some selected games
// carry it), 0 unchecked. On OK the rows go to `picked` with their final
// state; the caller decides what each state means (the bulk pickers add
// the checked names, drop the unchecked ones and leave the partial rows
// alone).
// Typing in the new-name field offers the matching unchecked rows (the
// tag autocomplete); a comma keeps the manual multi-name path.
DialogWindow {
    id: picker
    title: qsTr("Categories")
    acceptText: qsTr("OK")
    bodyFillHeight: true

    property var catRows: []
    signal rowsReset()
    property alias newCategories: newField.text
    property string hint: ""
    property string newPlaceholder: qsTr("New Categories (Comma Separated)")
    // Namespaced object names keep the two pickers apart in tests.
    property string rowPrefix: "categoryPick_"
    property string addObjectName: "categoryAdd"
    // A long tag list reads better in two columns; a category list stays
    // one column, and the capped height keeps the footer reachable.
    property int columns: 1
    property real listHeight: Kirigami.Units.gridUnit * 12
    // Opt-in for the tag picker: fit the window to the longest row, and
    // drop to one column rather than squeeze a tag onto a second line.
    property bool fitContent: false
    // Opt-in for the tag picker: a color dot before each name.
    property bool showColors: false
    // Opt-in filter field for a store that outgrew one screen. It hides
    // rows only: `catRows` keeps every state, so OK still returns the
    // names checked before the filter was typed.
    property bool searchable: false
    property string filterPlaceholder: qsTr("Filter Names")
    property string filterObjectName: "categoryFilter"
    property alias filterText: filterField.text
    // The optional maintenance action on the footer's left edge (the tag
    // picker opens the manager; the category pickers leave it empty).
    property string manageText: ""
    property string manageObjectName: "categoryManage"
    signal manageRequested()
    property real maximumContentWidth: Math.min(
        Kirigami.Units.gridUnit * 60,
        Screen.availableWidth > 0 ? Screen.availableWidth * 0.8 : Kirigami.Units.gridUnit * 60)
    // Set by addTyped(); the list scrolls once the layout pass has given
    // the column its final height.
    property bool revealPending: false
    signal picked(var names)
    // Autocomplete for the new-name field: the rows the typed text
    // matches, capped so the list never needs a scroll bar. Checked rows
    // are left out (the list already shows them); a comma closes the
    // list, because multi-name typing stays manual.
    property var suggestions: []
    property int suggestionIndex: 0
    readonly property bool suggestionsOpen: suggestionPopup.opened

    function updateSuggestions() {
        var query = String(newField.text || "").trim().toLowerCase()
        if (query === "" || query.indexOf(",") >= 0) {
            picker.suggestions = []
            picker.suggestionIndex = 0
            suggestionPopup.close()
            return
        }
        var out = []
        for (var i = 0; i < picker.catRows.length && out.length < 6; i++) {
            var row = picker.catRows[i]
            if (row.state === 2) {
                continue
            }
            if (String(row.name || "").toLowerCase().indexOf(query) >= 0) {
                out.push(String(row.name))
            }
        }
        picker.suggestions = out
        picker.suggestionIndex = 0
        if (out.length > 0 && picker.visible) {
            suggestionPopup.open()
        } else {
            suggestionPopup.close()
        }
    }

    function acceptSuggestion() {
        if (picker.suggestions.length === 0) {
            return
        }
        var index = Math.max(0, Math.min(picker.suggestionIndex,
            picker.suggestions.length - 1))
        var name = String(picker.suggestions[index]).toLowerCase()
        var rows = picker.catRows.slice()
        for (var i = 0; i < rows.length; i++) {
            if (String(rows[i].name).toLowerCase() === name) {
                rows[i] = {
                    "name": rows[i].name,
                    "state": 2,
                    "color": rows[i].color || ""
                }
                break
            }
        }
        newField.text = ""
        picker.catRows = rows
        newField.forceActiveFocus()
        picker.revealPending = true
        suggestionPopup.close()
    }

    onCatRowsChanged: {
        picker.updateSuggestions()
        picker.rowsReset()
    }

    FontMetrics {
        id: nameMetrics
        font: Kirigami.Theme.defaultFont
    }

    readonly property real widestName: {
        var widest = 0
        for (var i = 0; i < picker.catRows.length; i++) {
            widest = Math.max(widest,
                nameMetrics.advanceWidth(String(picker.catRows[i].name || "")))
        }
        return widest
    }
    // Checkbox indicator, spacing and the row's own padding; the color
    // slot widens the row only for the tag picker.
    readonly property real rowWidth: widestName + Kirigami.Units.gridUnit * 2
        + (picker.showColors
            ? Kirigami.Units.gridUnit * 0.6 + Kirigami.Units.smallSpacing : 0)
    // Body margins and the scroll bar.
    readonly property real bodyWidth: Kirigami.Units.gridUnit + Kirigami.Units.smallSpacing * 6
    readonly property int fittedColumns: {
        if (!picker.fitContent) {
            return picker.columns
        }
        var two = picker.rowWidth * 2 + Kirigami.Units.smallSpacing + picker.bodyWidth
        return two <= picker.maximumContentWidth ? 2 : 1
    }
    readonly property real fittedWidth: {
        if (!picker.fitContent) {
            return Kirigami.Units.gridUnit * 24
        }
        var needed = picker.rowWidth * picker.fittedColumns
            + Kirigami.Units.smallSpacing * (picker.fittedColumns - 1)
            + picker.bodyWidth
        return Math.min(picker.maximumContentWidth,
            Math.max(picker.minimumWidth, needed))
    }

    width: picker.fittedWidth

    leadingActions: Controls.Button {
        objectName: picker.manageObjectName
        visible: picker.manageText !== ""
        text: picker.manageText
        onClicked: picker.manageRequested()
    }

    onVisibleChanged: {
        if (visible) {
            filterText = ""
            picker.suggestions = []
            suggestionPopup.close()
        } else {
            revealPending = false
        }
    }

    function nameMatches(name) {
        var query = String(filterText).trim().toLowerCase()
        return query === "" || String(name || "").toLowerCase().indexOf(query) >= 0
    }

    readonly property int matchedRows: {
        var count = 0
        for (var i = 0; i < picker.catRows.length; i++) {
            if (picker.nameMatches(picker.catRows[i].name)) {
                count++
            }
        }
        return count
    }

    onAccepted: {
        // The typed names become checked rows first, so a name that matches
        // an existing row keeps its spelling instead of duplicating it.
        if (newField.text.trim() !== "") {
            picker.addTyped()
        }
        picker.picked(picker.catRows.slice())
        picker.close()
    }

    function addTyped() {
        var typed = String(newField.text || "").split(",")
        // Fresh array: the Repeater only updates when the model is
        // reassigned (docs/QML-NOTES.md).
        var rows = picker.catRows.slice()
        for (var i = 0; i < typed.length; i++) {
            var name = typed[i].trim()
            if (name === "") {
                continue
            }
            var found = -1
            for (var j = 0; j < rows.length; j++) {
                if (String(rows[j].name).toLowerCase() === name.toLowerCase()) {
                    found = j
                    break
                }
            }
            // A match keeps the casing and the color the store already uses.
            if (found >= 0) {
                rows[found] = {
                    "name": rows[found].name,
                    "state": 2,
                    "color": rows[found].color || ""
                }
            } else {
                rows.push({"name": name, "state": 2, "color": ""})
            }
        }
        picker.catRows = rows
        newField.text = ""
        newField.forceActiveFocus()
        picker.revealPending = true
    }

    Controls.Label {
        Layout.fillWidth: true
        visible: picker.hint !== ""
        wrapMode: Text.WordWrap
        text: picker.hint
    }
    Controls.TextField {
        id: filterField
        objectName: picker.filterObjectName
        visible: picker.searchable
        Layout.fillWidth: true
        placeholderText: picker.filterPlaceholder
    }
    Controls.Label {
        Layout.fillWidth: true
        visible: picker.searchable && picker.filterText.trim() !== ""
            && picker.matchedRows === 0
        opacity: 0.7
        text: qsTr("No Matching Name.")
    }
    Controls.ScrollView {
        id: catScroll
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        visible: picker.catRows.length > 0
        Layout.preferredHeight: Math.min(catColumn.implicitHeight, picker.listHeight)
        clip: true
        Item {
            width: parent.width
            implicitHeight: catColumn.implicitHeight
            GridLayout {
                id: catColumn
                width: parent.width
                columns: picker.fittedColumns
                columnSpacing: Kirigami.Units.smallSpacing
                rowSpacing: Kirigami.Units.smallSpacing
                Repeater {
                    model: picker.catRows
                    delegate: RowLayout {
                        id: rowDelegate
                        required property var modelData
                        required property int index
                        // The row hides as a whole; the checkbox carries
                        // the same binding so tests can read it.
                        visible: !picker.searchable || picker.nameMatches(rowDelegate.modelData.name)
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: Kirigami.Units.smallSpacing
                        Item {
                            visible: picker.showColors
                            Layout.preferredWidth: visible
                                ? Kirigami.Units.gridUnit * 0.6 : 0
                            Layout.preferredHeight: Kirigami.Units.gridUnit * 0.6
                            Rectangle {
                                anchors.centerIn: parent
                                width: Kirigami.Units.gridUnit * 0.45
                                height: width
                                radius: width / 2
                                visible: String(rowDelegate.modelData.color || "") !== ""
                                color: rowDelegate.modelData.color || "transparent"
                            }
                        }
                        Controls.CheckBox {
                            id: categoryCheck
                            objectName: picker.rowPrefix + rowDelegate.modelData.name
                            visible: !picker.searchable
                                || picker.nameMatches(rowDelegate.modelData.name)
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            text: rowDelegate.modelData.name
                            checkState: rowDelegate.modelData.state === 2 ? Qt.Checked
                                : (rowDelegate.modelData.state === 1
                                    ? Qt.PartiallyChecked : Qt.Unchecked)
                            // A user toggle breaks the checkState binding; the
                            // picker re-assigns catRows per game and this
                            // restores every row for the new game.
                            Connections {
                                target: picker
                                function onRowsReset() {
                                    categoryCheck.checkState =
                                        rowDelegate.modelData.state === 2 ? Qt.Checked
                                        : (rowDelegate.modelData.state === 1
                                            ? Qt.PartiallyChecked : Qt.Unchecked)
                                }
                            }
                            // modelData is a copy of the row: writing it left the
                            // array untouched and unchecking never removed the
                            // category. Write through the owner array instead.
                            onToggled: picker.catRows[rowDelegate.index].state =
                                checked ? 2 : 0
                        }
                    }
                }
            }
        }
    }
    Connections {
        target: catScroll.contentItem
        function onContentHeightChanged() {
            if (!picker.revealPending) {
                return
            }
            picker.revealPending = false
            var flick = catScroll.contentItem
            flick.contentY = Math.max(0, flick.contentHeight - flick.height)
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Controls.TextField {
            id: newField
            placeholderText: picker.newPlaceholder
            Layout.fillWidth: true
            Layout.preferredWidth: Kirigami.Units.gridUnit * 20
            // Enter accepts the highlighted suggestion while the list is
            // open; otherwise it stays the dialog's OK.
            onAccepted: {
                if (suggestionPopup.opened && picker.suggestions.length > 0) {
                    picker.acceptSuggestion()
                } else {
                    picker.accepted()
                }
            }
            onTextChanged: picker.updateSuggestions()
            // The window's Escape filter leaves an open popup alone, and
            // the list never takes focus, so the field owns these keys.
            Keys.onUpPressed: (event) => {
                if (suggestionPopup.opened) {
                    picker.suggestionIndex = Math.max(0, picker.suggestionIndex - 1)
                    event.accepted = true
                }
            }
            Keys.onDownPressed: (event) => {
                if (suggestionPopup.opened) {
                    picker.suggestionIndex = Math.min(picker.suggestions.length - 1,
                        picker.suggestionIndex + 1)
                    event.accepted = true
                }
            }
            Keys.onEscapePressed: (event) => {
                if (suggestionPopup.opened) {
                    suggestionPopup.close()
                    event.accepted = true
                }
            }
        }
        Controls.Button {
            objectName: picker.addObjectName
            text: qsTr("Add")
            enabled: newField.text.trim() !== ""
            onClicked: picker.addTyped()
        }
    }

    FontMetrics {
        id: suggestionMetrics
        font: Kirigami.Theme.defaultFont
    }

    // The completer list: a plain popup whose parent is the field itself,
    // so x/y stay field-local. A mapToItem() in a binding reads (0,0)
    // before the layout pass and never re-evaluates (docs/QML-NOTES.md).
    // It opens above the field so the footer and the buttons stay
    // reachable, and never takes focus, so typing keeps going into it.
    Controls.Popup {
        id: suggestionPopup
        objectName: picker.rowPrefix + "completer"
        parent: newField
        focus: false
        closePolicy: Controls.Popup.CloseOnPressOutside
        padding: Kirigami.Units.smallSpacing
        x: 0
        y: -height - Kirigami.Units.smallSpacing
        readonly property real widestRow: {
            var widest = 0
            for (var i = 0; i < picker.suggestions.length; i++) {
                widest = Math.max(widest,
                    suggestionMetrics.advanceWidth(picker.suggestions[i]))
            }
            return widest
        }
        width: Math.min(picker.width - Kirigami.Units.smallSpacing * 6,
            Math.max(newField.width, widestRow + Kirigami.Units.gridUnit))

        Column {
            id: suggestionColumn
            width: suggestionPopup.availableWidth
            Repeater {
                model: picker.suggestions
                delegate: Controls.ItemDelegate {
                    required property var modelData
                    required property int index
                    width: suggestionColumn.width
                    text: modelData
                    highlighted: index === picker.suggestionIndex
                    onClicked: {
                        picker.suggestionIndex = index
                        picker.acceptSuggestion()
                    }
                }
            }
        }
    }
}
