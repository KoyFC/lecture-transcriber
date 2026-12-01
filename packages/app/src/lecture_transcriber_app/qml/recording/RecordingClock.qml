import QtQuick
import "../controls"

// The time since the recording started, read from the recorder so it stays right when a page is rebuilt.
AppText {
    id: clock
    property int elapsed: 0  // seconds

    function format(seconds) {
        const two = n => (n < 10 ? "0" : "") + n
        return two(Math.floor(seconds / 3600)) + ":" + two(Math.floor(seconds / 60) % 60) + ":" + two(seconds % 60)
    }
    function update() {
        elapsed = recorder.recording ? Math.max(0, Math.floor((Date.now() - recorder.startedAt) / 1000)) : 0
    }

    text: format(elapsed)
    Component.onCompleted: update()

    Timer {
        interval: 1000
        repeat: true
        running: recorder.recording && !recorder.stopping
        triggeredOnStart: true
        onTriggered: clock.update()
    }
}
