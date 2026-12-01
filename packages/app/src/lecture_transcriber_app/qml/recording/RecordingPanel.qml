import QtQuick
import QtQuick.Layouts
import "../controls"
import "../theme"

// What is shown while recording: elapsed time, input level and the text heard so far.
Card {
    id: panel
    property double startedAt: 0
    property int elapsed: 0  // seconds

    function clock(seconds) {
        const two = n => (n < 10 ? "0" : "") + n
        return two(Math.floor(seconds / 3600)) + ":" + two(Math.floor(seconds / 60) % 60) + ":" + two(seconds % 60)
    }

    visible: recorder.recording
    fill: Theme.bgSurface
    padding: Theme.spaceXl

    Timer {
        interval: 1000
        repeat: true
        running: recorder.recording
        onRunningChanged: if (running) {
            panel.startedAt = Date.now()
            panel.elapsed = 0
        }
        onTriggered: panel.elapsed = Math.floor((Date.now() - panel.startedAt) / 1000)
    }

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
            AppText {
                color: Theme.textSecondary
                text: panel.clock(panel.elapsed)
            }
        }
        LevelMeter {
            Layout.fillWidth: true
            level: recorder.level
            active: recorder.recording
        }
        LiveTranscript {
            Layout.fillWidth: true
            Layout.preferredHeight: 120
            text: recorder.liveText
        }
    }
}
