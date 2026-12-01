import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import "../theme"
import "../controls"

Page {
    id: page
    signal opened(string recordingId, real start)
    property string filterId: ""  // the folder (subject) open; empty for all the recordings
    property string viewMode: "list"  // list or grid
    readonly property bool searching: searchField.text.trim() !== ""
    readonly property bool showFolders: filterId === "" && subjects.items.length > 0
    readonly property string folderName: filterId === "__none__" ? "No subject"
        : (subjects.items.find(s => s.id === filterId) || { name: "" }).name

    function openFolder(id) {
        filterId = id
        recordings.setFilter(id)
        runSearch()
    }

    // A click on a recording of either view.
    function activate(recording) {
        if (recording.status === "pending") {
            chosen = { id: recording.id, title: recording.title, status: recording.status, subjectId: recording.subjectId }
            confirmQueue.open()
        } else {
            opened(recording.id, -1)
        }
    }

    function runSearch() {
        search.search(searchField.text, filterId)
    }
    title: "Recordings"

    property var chosen: ({ id: "", title: "", status: "", subjectId: "" })  // the recording the menu opened on

    function showMenu(id, title, status, subjectId) {
        chosen = { id: id, title: title, status: status, subjectId: subjectId }
        menu.popup()
    }

    Connections {
        target: actions
        function onRecordingsChanged() {
            page.runSearch()
        }
    }

    Connections {
        target: subjects
        function onChanged() {
            // The subject being filtered on was deleted.
            if (page.filterId !== "" && page.filterId !== "__none__" && !subjects.items.some(s => s.id === page.filterId)) {
                page.filterId = ""
                recordings.setFilter("")
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.topMargin: Theme.spaceXl
        anchors.bottomMargin: Theme.spaceXl
        anchors.leftMargin: Theme.space2xl
        anchors.rightMargin: Theme.space2xl
        spacing: Theme.spaceXl

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.spaceSm

            // Recordings, or Recordings > the folder that is open.
            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.spaceXs

                AppButton {
                    objectName: "allRecordings"
                    visible: page.filterId !== ""
                    kind: "ghost"
                    text: "Recordings"
                    onClicked: page.openFolder("")
                }
                AppText {
                    visible: page.filterId !== ""
                    role: "title"
                    color: Theme.textTertiary
                    text: "›"
                }
                AppText {
                    Layout.fillWidth: true
                    role: "title"
                    text: page.filterId === "" ? "Recordings" : page.folderName
                    elide: Text.ElideRight
                }
            }
            AppButton {
                objectName: "listView"
                kind: page.viewMode === "list" ? "secondary" : "ghost"
                icon.source: Theme.icon("list")
                onClicked: page.viewMode = "list"
            }
            AppButton {
                objectName: "gridView"
                kind: page.viewMode === "grid" ? "secondary" : "ghost"
                icon.source: Theme.icon("grid")
                onClicked: page.viewMode = "grid"
            }
            AppButton {
                text: "Import"
                icon.source: Theme.icon("upload")
                enabled: !recorder.recording
                onClicked: importDialog.open()
            }
        }

        AppTextField {
            id: searchField
            Layout.fillWidth: true
            glyph: "search"
            placeholderText: page.filterId === "" ? "Search transcripts" : "Search in " + page.folderName
            onTextChanged: page.runSearch()
        }

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 120
            visible: page.searching

            ListView {
                id: hits
                anchors.fill: parent
                model: search
                clip: true
                spacing: Theme.spaceSm

                WheelScroll { view: hits }

                delegate: ItemDelegate {
                    id: hit
                    width: ListView.view.width
                    leftPadding: Theme.spaceLg
                    rightPadding: Theme.spaceLg
                    topPadding: Theme.spaceMd
                    bottomPadding: Theme.spaceMd
                    onClicked: page.opened(model.id, model.start)

                    background: Rectangle {
                        radius: Theme.radiusMd
                        color: hit.hovered ? Theme.bgSurfaceHover : Theme.bgApp
                        border.color: Theme.borderDefault
                    }
                    contentItem: ColumnLayout {
                        spacing: Theme.spaceXs

                        RowLayout {
                            spacing: Theme.spaceSm

                            SubjectDot {
                                visible: model.color !== ""
                                subjectColor: model.color
                            }
                            AppText {
                                Layout.fillWidth: true
                                role: "bodyStrong"
                                text: model.title
                                elide: Text.ElideRight
                            }
                            AppText {
                                role: "captionStrong"
                                color: Theme.accent
                                text: model.time
                            }
                        }
                        AppText {
                            Layout.fillWidth: true
                            color: Theme.textSecondary
                            text: model.text
                            textFormat: Text.StyledText
                            wrapMode: Text.Wrap
                        }
                    }
                }
            }
            AppText {
                anchors.centerIn: parent
                visible: hits.count === 0
                color: Theme.textSecondary
                text: "Nothing found"
            }
        }

        Item {
            id: area
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 120
            visible: !page.searching

            // Above the recordings of every view when no folder is open, so that the folders and
            // the recordings scroll together.
            Component {
                id: folders

                Column {
                    width: area.width
                    spacing: Theme.spaceMd
                    bottomPadding: Theme.spaceLg

                    AppText {
                        role: "heading"
                        text: "Folders"
                    }
                    Flow {
                        width: parent.width
                        spacing: Theme.spaceSm

                        Repeater {
                            model: subjects.items.concat([{ id: "__none__", name: "No subject", color: "" }])

                            FolderTile {
                                required property var modelData
                                text: modelData.name
                                folderColor: modelData.color
                                onClicked: page.openFolder(modelData.id)
                            }
                        }
                    }
                    AppText {
                        role: "heading"
                        topPadding: Theme.spaceMd
                        text: "All recordings"
                    }
                }
            }

            ListView {
                id: list
                objectName: "recordingsList"
                anchors.fill: parent
                visible: page.viewMode === "list"
                model: recordings
                clip: true
                spacing: Theme.spaceSm
                header: page.showFolders ? folders : null

                WheelScroll { view: list }

                delegate: ItemDelegate {
                    id: row
                    width: ListView.view.width
                    leftPadding: Theme.spaceLg
                    rightPadding: Theme.spaceLg
                    topPadding: Theme.spaceMd
                    bottomPadding: Theme.spaceMd
                    onClicked: page.activate(model)

                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        onTapped: page.showMenu(model.id, model.title, model.status, model.subjectId)
                    }

                    background: Rectangle {
                        radius: Theme.radiusMd
                        color: row.hovered ? Theme.bgSurfaceHover : Theme.bgApp
                        border.color: Theme.borderDefault
                    }
                    contentItem: RowLayout {
                        spacing: Theme.spaceLg

                        Rectangle {
                            Layout.preferredWidth: 4
                            Layout.preferredHeight: 36
                            radius: 2
                            color: model.subjectColor !== "" ? model.subjectColor : Theme.borderStrong
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: Theme.spaceXs

                            AppText {
                                Layout.fillWidth: true
                                role: "bodyStrong"
                                text: model.title
                                elide: Text.ElideRight
                            }
                            RowLayout {
                                spacing: Theme.spaceSm

                                AppText {
                                    role: "caption"
                                    color: Theme.textSecondary
                                    text: model.subjectName || "No subject"
                                }
                                AppText {
                                    role: "caption"
                                    color: Theme.textTertiary
                                    text: "·"
                                }
                                AppText {
                                    role: "caption"
                                    color: Theme.textTertiary
                                    text: model.created
                                }
                            }
                        }
                        AppText {
                            role: "captionStrong"
                            color: Theme.textSecondary
                            text: model.duration
                        }
                        StatusBadge {
                            status: model.status
                        }
                    }
                }
            }

            GridView {
                id: grid
                objectName: "recordingsGrid"
                readonly property int columns: Math.max(1, Math.floor(width / 240))
                anchors.fill: parent
                visible: page.viewMode === "grid"
                model: recordings
                clip: true
                cellWidth: Math.floor(width / columns)
                cellHeight: 132
                header: page.showFolders ? folders : null

                WheelScroll { view: grid }

                delegate: Item {
                    width: grid.cellWidth
                    height: grid.cellHeight

                    ItemDelegate {
                        id: tile
                        anchors.fill: parent
                        anchors.margins: Theme.spaceXs
                        padding: Theme.spaceMd
                        onClicked: page.activate(model)

                        TapHandler {
                            acceptedButtons: Qt.RightButton
                            onTapped: page.showMenu(model.id, model.title, model.status, model.subjectId)
                        }

                        background: Rectangle {
                            radius: Theme.radiusMd
                            color: tile.hovered ? Theme.bgSurfaceHover : Theme.bgApp
                            border.color: Theme.borderDefault
                        }
                        contentItem: ColumnLayout {
                            spacing: Theme.spaceXs

                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 4
                                radius: 2
                                color: model.subjectColor !== "" ? model.subjectColor : Theme.borderStrong
                            }
                            AppText {
                                Layout.fillWidth: true
                                Layout.topMargin: Theme.spaceXs
                                role: "bodyStrong"
                                text: model.title
                                wrapMode: Text.Wrap
                                maximumLineCount: 2
                                elide: Text.ElideRight
                            }
                            RowLayout {
                                Layout.fillWidth: true

                                AppText {
                                    Layout.fillWidth: true
                                    role: "caption"
                                    color: Theme.textSecondary
                                    text: model.subjectName || "No subject"
                                    elide: Text.ElideRight
                                }
                                StatusBadge {
                                    status: model.status
                                }
                            }
                            Item { Layout.fillHeight: true }
                            AppText {
                                Layout.fillWidth: true
                                role: "caption"
                                color: Theme.textTertiary
                                text: model.created + "  ·  " + model.duration
                                elide: Text.ElideRight
                            }
                        }
                    }
                }
            }
            ColumnLayout {
                anchors.centerIn: parent
                visible: !recordings.loaded
                spacing: Theme.spaceMd

                AppText {
                    Layout.alignment: Qt.AlignHCenter
                    color: Theme.textSecondary
                    text: "Loading recordings…"
                }
                AppProgressBar {
                    Layout.preferredWidth: 200
                    indeterminate: true
                }
            }
            ColumnLayout {
                anchors.centerIn: parent
                visible: recordings.loaded && (page.viewMode === "list" ? list.count : grid.count) === 0
                spacing: Theme.spaceMd

                Icon {
                    Layout.alignment: Qt.AlignHCenter
                    glyph: page.filterId === "" ? "mic" : "folder"
                    size: 40
                    color: Theme.textTertiary
                }
                AppText {
                    Layout.alignment: Qt.AlignHCenter
                    role: "heading"
                    text: page.filterId === "" ? "No recordings yet" : "Nothing in this folder"
                }
                AppText {
                    Layout.alignment: Qt.AlignHCenter
                    color: Theme.textSecondary
                    text: page.filterId === ""
                        ? "Record from Home or import an audio or video file."
                        : "Recordings with this subject show here."
                }
            }
        }
    }

    AppMenu {
        id: menu

        AppMenuItem {
            text: "Rename…"
            onTriggered: {
                renameField.text = page.chosen.title
                renameDialog.open()
            }
        }
        AppMenuItem {
            text: "Change subject…"
            onTriggered: {
                subjectPicker.subjectId = page.chosen.subjectId
                subjectDialog.open()
            }
        }
        AppMenuItem {
            text: "Transcribe"
            visible: page.chosen.status === "pending" || page.chosen.status === "failed"
            height: visible ? implicitHeight : 0
            onTriggered: queue.add(page.chosen.id)
        }
        AppMenuItem {
            text: "Delete…"
            glyph: "trash"
            destructive: true
            enabled: page.chosen.status !== "recording" && page.chosen.status !== "transcribing"
            onTriggered: confirmRemove.open()
        }
    }

    AppDialog {
        id: renameDialog
        title: "Rename recording"
        standardButtons: Dialog.Ok | Dialog.Cancel
        onOpened: {
            renameField.forceActiveFocus()
            renameField.selectAll()
        }
        onAccepted: if (renameField.text.trim() !== "") actions.renameRecording(page.chosen.id, renameField.text)

        AppTextField {
            id: renameField
            width: parent.width
            onAccepted: renameDialog.accept()
        }
    }

    AppDialog {
        id: subjectDialog
        title: "Change subject"
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: actions.setRecordingSubject(page.chosen.id, subjectPicker.subjectId)

        SubjectBox {
            id: subjectPicker
            width: parent.width
            onPicked: id => subjectPicker.subjectId = id
        }
    }

    ConfirmDialog {
        id: confirmRemove
        title: "Delete " + page.chosen.title + "?"
        message: "The recording and its transcript are deleted for good."
        destructive: true
        onConfirmed: actions.deleteRecording(page.chosen.id)
    }

    ConfirmDialog {
        id: confirmQueue
        title: "Not transcribed yet"
        message: "This recording has not been transcribed. Add it to the queue?"
        onConfirmed: queue.add(page.chosen.id)
    }

    FileDialog {
        id: importDialog
        title: "Import audio or video"
        onAccepted: actions.importFile(selectedFile, page.filterId === "__none__" ? "" : page.filterId)
    }
}
