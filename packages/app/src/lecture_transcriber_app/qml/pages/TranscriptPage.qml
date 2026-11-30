import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import "../controls"

Page {
    signal back()
    title: transcript.title

    FileDialog {
        id: exportDialog
        title: "Export transcript"
        fileMode: FileDialog.SaveFile
        defaultSuffix: "txt"
        nameFilters: ["Text (*.txt)", "Markdown (*.md)", "Subtitles (*.srt)"]
        onAccepted: actions.exportTranscript(transcript.recordingId, selectedFile)
    }

    footer: ToolBar {
        RowLayout {
            Button {
                text: "Back"
                onClicked: back()
            }
            Button {
                text: "Export"
                onClicked: exportDialog.open()
            }
            SubjectBox {
                subjectId: transcript.subject
                onPicked: id => transcript.setSubject(id)
            }
        }
    }

    ListView {
        id: segments
        anchors.fill: parent
        anchors.margins: 12
        model: transcript
        clip: true
        spacing: 8

        Connections {
            target: transcript
            function onFocusRowChanged() {
                if (transcript.focusRow >= 0)
                    Qt.callLater(() => segments.positionViewAtIndex(transcript.focusRow, ListView.Center))
            }
        }

        delegate: RowLayout {
            width: ListView.view.width
            spacing: 12
            Label {
                Layout.alignment: Qt.AlignTop
                text: model.time
                opacity: 0.6
            }
            TextEdit {
                Layout.fillWidth: true
                text: model.text
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                color: palette.windowText
            }
        }
    }
}
