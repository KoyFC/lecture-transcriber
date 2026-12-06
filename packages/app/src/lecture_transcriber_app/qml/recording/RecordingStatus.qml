import QtQuick
import QtQuick.Layouts
import "../controls"
import "../theme"

// A pulsing red dot, "Recording" (or "Saving…" once stopped) and the time since it started.
RowLayout {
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
