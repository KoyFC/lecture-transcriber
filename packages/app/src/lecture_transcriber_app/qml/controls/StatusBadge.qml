import QtQuick
import "../theme"

// The status of a recording as a colored pill: recording, transcribing, done, failed or pending (left out of the queue).
Rectangle {
    id: badge
    property string status

    // [text color, background, label]
    readonly property var look: ({
        recording: [Theme.record, Theme.dangerSubtle, "Recording"],
        transcribing: [Theme.accent, Theme.accentSubtle, "Transcribing"],
        done: [Theme.success, Theme.successSubtle, "Done"],
        pending: [Theme.textSecondary, Theme.bgSurfaceHover, "To transcribe"],
        failed: [Theme.danger, Theme.dangerSubtle, "Failed"]
    })[status] || [Theme.textSecondary, Theme.bgSurfaceHover, status]

    implicitWidth: row.implicitWidth + 2 * Theme.spaceSm
    implicitHeight: row.implicitHeight + 2 * Theme.spaceXs
    radius: height / 2
    color: look[1]

    Row {
        id: row
        anchors.centerIn: parent
        spacing: Theme.spaceXs

        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: 6
            height: 6
            radius: 3
            color: badge.look[0]
        }
        AppText {
            role: "captionStrong"
            text: badge.look[2]
            color: badge.look[0]
        }
    }
}
