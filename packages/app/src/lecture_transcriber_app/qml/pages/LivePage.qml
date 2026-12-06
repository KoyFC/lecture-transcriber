import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"
import "../controls"
import "../recording"

// The recording in progress, large: its input level and the text heard so far. The recorder bar
// leaves those two out on this page, and keeps the rest (microphone, subject, Record and Stop).
Page {
    title: "Live"

    ColumnLayout {
        anchors.fill: parent
        anchors.topMargin: Theme.spaceXl
        anchors.bottomMargin: Theme.spaceXl
        anchors.leftMargin: Theme.space2xl
        anchors.rightMargin: Theme.space2xl
        spacing: Theme.spaceLg

        RowLayout {
            Layout.fillWidth: true

            AppText {
                Layout.fillWidth: true
                role: "title"
                text: "Live"
            }
            RecordingStatus {
                visible: recorder.recording
            }
        }

        LevelMeter {
            objectName: "liveLevel"
            visible: recorder.recording
            Layout.fillWidth: true
            Layout.preferredHeight: 56
            level: recorder.level
            active: recorder.recording
        }
        Card {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: recorder.recording

            // A column of centered text in the middle of the card.
            LiveTranscript {
                objectName: "liveTranscript"
                width: Math.min(parent.width - 2 * Theme.space2xl, 720)
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.topMargin: Theme.spaceXl
                anchors.bottomMargin: Theme.spaceXl
                fontSize: Theme.fontTitle
                alignment: Text.AlignHCenter
                text: recorder.liveText
            }
        }
        AppText {
            Layout.fillWidth: true
            visible: recorder.recording && recorder.engineState !== ""
            role: "caption"
            color: Theme.textTertiary
            text: recorder.engineState
        }

        ColumnLayout {
            objectName: "notRecording"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: !recorder.recording
            spacing: Theme.spaceXs

            Item { Layout.fillHeight: true }
            AppText {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                role: "heading"
                text: "Not recording"
            }
            AppText {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                role: "caption"
                color: Theme.textSecondary
                text: "Press Record below to see the live text here."
            }
            Item { Layout.fillHeight: true }
        }
    }
}
