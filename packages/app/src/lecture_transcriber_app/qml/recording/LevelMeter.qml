import QtQuick
import "../theme"

// The recent input level as bars, newest on the right. Only this file decides how it looks.
Item {
    id: meter
    property real level: 0  // 0 (silence) to 1 (full scale)
    property bool active: true
    property var history: []
    readonly property int barWidth: 4
    readonly property int bars: Math.max(1, Math.floor((width + Theme.spaceXs) / (barWidth + Theme.spaceXs)))

    implicitWidth: 160
    implicitHeight: 32

    Timer {
        interval: 50
        repeat: true
        running: meter.active && meter.visible
        onTriggered: {
            const recent = meter.history.slice(-(meter.bars - 1))
            recent.push(meter.level)
            meter.history = recent
        }
    }
    onActiveChanged: if (!active) history = []

    Row {
        spacing: Theme.spaceXs
        height: meter.height

        Repeater {
            model: meter.bars

            Rectangle {
                required property int index
                readonly property int offset: index - (meter.bars - meter.history.length)
                readonly property real value: offset >= 0 ? meter.history[offset] : 0

                width: meter.barWidth
                height: Math.max(4, value * meter.height)
                y: (meter.height - height) / 2
                radius: width / 2
                color: Theme.record
                opacity: 0.8
                Behavior on height { NumberAnimation { duration: 80 } }
            }
        }
    }
}
