import QtQuick
import QtQuick.Layouts
import "../controls"
import "../theme"

// What is shown while recording: elapsed time, input level and the text heard so far.
Card {
    id: panel
    visible: recorder.recording
    fill: Theme.bgSurface
    padding: Theme.spaceXl

    ColumnLayout {
        anchors.fill: parent
        spacing: Theme.spaceLg

        RowLayout {
            spacing: Theme.spaceMd

            Rectangle {
                Layout.preferredWidth: 10
                Layout.preferredHeight: 10
                radius: 5
                color: Theme.record
                SequentialAnimation on opacity {
                    loops: Animation.Infinite
                    running: panel.visible && !recorder.stopping
                    NumberAnimation { to: 0.3; duration: 600 }
                    NumberAnimation { to: 1; duration: 600 }
                }
            }
            AppText {
                role: "heading"
                text: recorder.stopping ? "Saving the recording…" : "Recording"
            }
            RecordingClock {
                color: Theme.textSecondary
            }
        }
        LevelMeter {
            Layout.fillWidth: true
            level: recorder.level
            active: recorder.recording
        }
        LiveTranscript {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 120
            text: recorder.liveText
        }
    }
}
