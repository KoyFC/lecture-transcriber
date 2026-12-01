import QtQuick
import QtQuick.Controls.Basic
import "../theme"

// A determinate bar, or, with `indeterminate`, a segment that keeps sliding for work of unknown length.
ProgressBar {
    id: bar

    implicitHeight: 6

    background: Rectangle {
        implicitHeight: 6
        radius: 3
        color: Theme.borderDefault
    }
    contentItem: Item {
        implicitHeight: 6
        clip: true

        Rectangle {
            id: fill
            objectName: "fill"
            width: bar.indeterminate ? parent.width / 3 : bar.visualPosition * parent.width
            height: parent.height
            radius: 3
            color: Theme.accent

            // Not `on x`: that leaves x where the slide stopped, and the bar would then fill from there.
            SequentialAnimation {
                running: bar.indeterminate && bar.visible
                loops: Animation.Infinite
                onRunningChanged: if (!running) fill.x = 0
                NumberAnimation {
                    target: fill
                    property: "x"
                    from: -fill.width
                    to: fill.parent.width
                    duration: 1200
                    easing.type: Easing.InOutQuad
                }
            }
        }
    }
}
