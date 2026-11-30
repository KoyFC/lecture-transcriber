import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import "../controls"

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

    Connections {
        target: subjects
        function onChanged() {
            // The subject being filtered on was deleted.
            if (page.filterId !== "" && !subjects.items.some(s => s.id === page.filterId)) {
                page.filterId = ""
                recordings.setFilter("")
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent

        SubjectBox {
            Layout.margins: 8
            emptyName: "All subjects"
            subjectId: page.filterId
            onPicked: id => {
                page.filterId = id
                recordings.setFilter(id)
                page.runSearch()
            }
        }

        TextField {
            id: searchField
            Layout.fillWidth: true
            Layout.margins: 8
            placeholderText: "Search transcripts"
            onTextChanged: page.runSearch()
        }

        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: page.searching
            model: search
            clip: true

            Label {
                anchors.centerIn: parent
                visible: parent.count === 0
                text: "Nothing found"
            }

            delegate: ItemDelegate {
                width: ListView.view.width
                onClicked: page.opened(model.id, model.start)
                contentItem: ColumnLayout {
                    RowLayout {
                        Rectangle {
                            visible: model.color !== ""
                            width: 10; height: 10; radius: 5
                            color: model.color
                        }
                        Label {
                            Layout.fillWidth: true
                            text: model.title
                            font.bold: true
                            elide: Text.ElideRight
                        }
                        Label { text: model.time; opacity: 0.6 }
                    }
                    Label {
                        Layout.fillWidth: true
                        text: model.text
                        textFormat: Text.StyledText
                        wrapMode: Text.Wrap
                    }
                }
            }
        }

        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: !page.searching
            model: recordings
            clip: true

            Label {
                anchors.centerIn: parent
                visible: parent.count === 0
                text: "No recordings yet"
            }

            delegate: ItemDelegate {
                width: ListView.view.width
                onClicked: page.opened(model.id, -1)
                contentItem: RowLayout {
                    Rectangle {
                        visible: model.subjectColor !== ""
                        width: 10; height: 10; radius: 5
                        color: model.subjectColor
                    }
                    Label {
                        Layout.fillWidth: true
                        text: model.title
                        elide: Text.ElideRight
                    }
                    Label { text: model.subjectName; opacity: 0.6 }
                    Label { text: model.created; opacity: 0.6 }
                    Label { text: model.duration; opacity: 0.6 }
                    Label { text: model.status; opacity: 0.6 }
                }
            }
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.preferredHeight: 80
            visible: recorder.recording
            Label {
                width: parent.width
                padding: 8
                wrapMode: Text.Wrap
                text: recorder.liveText
            }
        }

        ProgressBar {
            Layout.fillWidth: true
            visible: recorder.progress >= 0
            value: recorder.progress
        }

        RowLayout {
            Layout.margins: 8
            Button {
                text: recorder.recording ? "Stop" : "Record"
                onClicked: recorder.recording ? recorder.stop() : recorder.start("Recording", page.subjectId)
            }
            SubjectBox {
                subjectId: page.subjectId
                onPicked: id => page.subjectId = id
            }
            Button {
                text: "Import"
                enabled: !recorder.recording
                onClicked: importDialog.open()
            }
            ProgressBar {
                Layout.preferredWidth: 160
                visible: recorder.recording
                value: recorder.level
            }
            Label { text: recorder.engineState; opacity: 0.6 }
            Label {
                Layout.fillWidth: true
                text: recorder.message
                color: "firebrick"
                elide: Text.ElideRight
            }
        }
    }

    FileDialog {
        id: importDialog
        title: "Import audio or video"
        onAccepted: actions.importFile(selectedFile, page.subjectId)
    }
}
