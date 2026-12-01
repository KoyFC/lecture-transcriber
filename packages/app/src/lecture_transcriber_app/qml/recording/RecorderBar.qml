import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../controls"
import "../theme"

// Always at the bottom of the window: choose the microphone (also while recording) and the subject,
// start and stop, with the time, the input level and the last words heard.
Rectangle {
    id: bar
    property string subjectId: ""  // the subject the next recording gets

    implicitHeight: row.implicitHeight + 2 * Theme.spaceMd
    color: Theme.bgSidebar

    Rectangle {
        width: parent.width
        height: 1
        color: Theme.borderDefault
    }

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: Theme.space2xl
        anchors.rightMargin: Theme.space2xl
        spacing: Theme.spaceLg

        RowLayout {
            visible: recorder.recording
            spacing: Theme.spaceSm

            Rectangle {
                Layout.preferredWidth: 10
                Layout.preferredHeight: 10
                radius: 5
                color: Theme.record
                SequentialAnimation on opacity {
                    loops: Animation.Infinite
                    running: recorder.recording && !recorder.stopping
                    NumberAnimation { to: 0.3; duration: 600 }
                    NumberAnimation { to: 1; duration: 600 }
                }
            }
            AppText {
                role: "bodyStrong"
                text: recorder.stopping ? "Saving…" : "Recording"
            }
            RecordingClock {
                color: Theme.textSecondary
            }
        }
        LevelMeter {
            visible: recorder.recording
            Layout.preferredWidth: 160
            Layout.preferredHeight: 24
            level: recorder.level
            active: recorder.recording
        }
        AbstractButton {
            id: heard
            objectName: "liveText"
            visible: recorder.recording
            Layout.fillWidth: true
            implicitHeight: Theme.controlHeight
            onClicked: livePopup.opened ? livePopup.close() : livePopup.open()

            contentItem: AppText {
                elide: Text.ElideLeft
                verticalAlignment: Text.AlignVCenter
                color: recorder.liveText === "" ? Theme.textTertiary : Theme.textPrimary
                text: recorder.liveText === "" ? "Listening…" : recorder.liveText.replace(/\s+/g, " ")
            }
        }
        Item {
            visible: !recorder.recording
            Layout.fillWidth: true
        }

        AppComboBox {
            objectName: "microphone"
            Layout.preferredWidth: 200
            model: settings.microphones
            currentIndex: Math.max(0, model.indexOf(settings.values.microphone))
            onActivated: index => settings.choose("microphone", index === 0 ? null : model[index])
        }
        SubjectBox {
            visible: !recorder.recording
            subjectId: bar.subjectId
            onPicked: id => bar.subjectId = id
        }
        AppButton {
            objectName: "record"
            visible: !recorder.recording
            enabled: !recorder.stopping && !recorder.starting
            kind: "record"
            text: recorder.starting ? "Starting…" : "Record"
            icon.source: Theme.icon("mic")
            onClicked: recorder.start("Recording", bar.subjectId)
        }
        AppButton {
            objectName: "stop"
            visible: recorder.recording
            enabled: !recorder.stopping
            kind: "danger"
            text: recorder.stopping ? "Stopping…" : "Stop"
            onClicked: recorder.stop()
        }
    }

    // The whole live text, above the bar.
    Popup {
        id: livePopup
        objectName: "livePopup"
        parent: bar
        x: bar.width - width - Theme.space2xl
        y: -height - Theme.spaceSm
        width: Math.min(bar.width - 2 * Theme.space2xl, 700)
        height: 230
        padding: Theme.spaceXl
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

        background: Rectangle {
            radius: Theme.radiusLg
            color: Theme.bgSurface
            border.color: Theme.borderDefault
        }
        contentItem: LiveTranscript {
            text: recorder.liveText
        }
    }
}
