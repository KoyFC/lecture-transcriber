import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    width: 720
    height: 520
    visible: true
    title: "Lecture Transcriber"

    header: ToolBar {
        RowLayout {
            anchors.fill: parent
            ToolButton {
                text: "Back"
                visible: stack.depth > 1
                onClicked: stack.pop()
            }
            Label {
                Layout.fillWidth: true
                text: stack.currentItem ? stack.currentItem.title : ""
                font.bold: true
            }
            ToolButton {
                text: "Subjects"
                visible: stack.depth === 1
                onClicked: stack.push("SubjectsPage.qml")
            }
            ToolButton {
                text: "Settings"
                visible: stack.depth === 1
                onClicked: stack.push("SettingsPage.qml")
            }
        }
    }

    footer: Label {
        padding: 6
        text: actions.message || core.status
        color: actions.message ? "firebrick" : palette.windowText
        opacity: actions.message ? 1 : 0.6
    }

    StackView {
        id: stack
        anchors.fill: parent
        initialItem: RecordingsPage {
            onOpened: (recordingId, start) => {
                transcript.open(recordingId, start)
                stack.push("RecordingPage.qml")
            }
        }
    }

    SetupWizard {}
}
