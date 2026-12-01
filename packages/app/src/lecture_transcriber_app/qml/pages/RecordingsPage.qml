import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import "../theme"
import "../controls"
import "../recording"

Page {
    id: page
    signal opened(string recordingId, real start)
    property string subjectId: ""  // the subject new recordings get
    property string filterId: ""  // the subject the list and the search are limited to
    readonly property bool searching: searchField.text.trim() !== ""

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

            AppText {
                Layout.fillWidth: true
                role: "title"
                text: "Recordings"
            }
            SubjectBox {
                subjectId: page.subjectId
                onPicked: id => page.subjectId = id
            }
            AppButton {
                text: "Import"
                icon.source: Theme.icon("upload")
                enabled: !recorder.recording
                onClicked: importDialog.open()
            }
            AppButton {
                enabled: !recorder.stopping && !recorder.starting
                kind: recorder.recording ? "danger" : "record"
                text: recorder.stopping ? "Stopping…" : recorder.starting ? "Starting…" : recorder.recording ? "Stop" : "Record"
                icon.source: recorder.recording ? "" : Theme.icon("mic")
                onClicked: recorder.recording ? recorder.stop() : recorder.start("Recording", page.subjectId)
            }
        }

        RecordingPanel {
            Layout.fillWidth: true
            Layout.fillHeight: recorder.recording
            Layout.minimumHeight: 260
        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: recorder.transcribing
            spacing: Theme.spaceSm

            AppText {
                role: "caption"
                color: Theme.textSecondary
                text: recorder.waiting ? "Waiting for its turn…"
                    : recorder.progress < 0 ? "Starting the transcription…" : "Transcribing…"
            }
            AppProgressBar {
                Layout.fillWidth: true
                indeterminate: recorder.progress < 0
                value: recorder.progress
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.spaceSm

            AppTextField {
                id: searchField
                Layout.fillWidth: true
                glyph: "search"
                placeholderText: "Search transcripts"
                onTextChanged: page.runSearch()
            }
            SubjectBox {
                emptyName: "All"
                withUnassigned: true
                subjectId: page.filterId
                onPicked: id => {
                    page.filterId = id
                    recordings.setFilter(id)
                    page.runSearch()
                }
            }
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
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 120
            visible: !page.searching

            ListView {
                id: list
                anchors.fill: parent
                model: recordings
                clip: true
                spacing: Theme.spaceSm

                delegate: ItemDelegate {
                    id: row
                    width: ListView.view.width
                    leftPadding: Theme.spaceLg
                    rightPadding: Theme.spaceLg
                    topPadding: Theme.spaceMd
                    bottomPadding: Theme.spaceMd
                    onClicked: {
                        if (model.status === "pending") {
                            page.chosen = { id: model.id, title: model.title, status: model.status, subjectId: model.subjectId }
                            confirmQueue.open()
                        } else {
                            page.opened(model.id, -1)
                        }
                    }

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
                visible: recordings.loaded && list.count === 0
                spacing: Theme.spaceMd

                Icon {
                    Layout.alignment: Qt.AlignHCenter
                    glyph: "mic"
                    size: 40
                    color: Theme.textTertiary
                }
                AppText {
                    Layout.alignment: Qt.AlignHCenter
                    role: "heading"
                    text: "No recordings yet"
                }
                AppText {
                    Layout.alignment: Qt.AlignHCenter
                    color: Theme.textSecondary
                    text: "Press Record or import an audio or video file."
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
        onAccepted: actions.importFile(selectedFile, page.subjectId)
    }
}
