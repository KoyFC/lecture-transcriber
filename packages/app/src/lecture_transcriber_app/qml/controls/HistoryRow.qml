import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"

// A transcription that finished, as a row of a list: opens on a click, and a right click asks for
// its menu. Used in a Repeater over the history: ``recording: model``.
ItemDelegate {
    id: row
    objectName: "historyRow"
    property var recording: ({ id: "", title: "", status: "", subjectId: "", subjectColor: "", subjectName: "", created: "", duration: "" })
    signal opened(string recordingId)
    signal menuRequested(string recordingId, string title, string status, string subjectId)

    Layout.fillWidth: true
    leftPadding: Theme.spaceLg
    rightPadding: Theme.spaceLg
    topPadding: Theme.spaceMd
    bottomPadding: Theme.spaceMd
    ToolTip.visible: hovered && titleText.truncated
    ToolTip.text: recording.title
    ToolTip.delay: 500
    onClicked: opened(recording.id)
    HoverHandler { cursorShape: Qt.PointingHandCursor }

    TapHandler {
        acceptedButtons: Qt.RightButton
        gesturePolicy: TapHandler.WithinBounds
        onTapped: row.menuRequested(row.recording.id, row.recording.title, row.recording.status, row.recording.subjectId)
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
            color: row.recording.subjectColor !== "" ? row.recording.subjectColor : Theme.borderStrong
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: Theme.spaceXs

            AppText {
                id: titleText
                Layout.fillWidth: true
                role: "bodyStrong"
                text: row.recording.title
                elide: Text.ElideRight
            }
            RecordingDetails {
                recording: row.recording
            }
        }
    }
}
