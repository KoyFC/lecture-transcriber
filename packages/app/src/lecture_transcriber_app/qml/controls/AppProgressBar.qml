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
            width: bar.indeterminate ? parent.width / 3 : bar.visualPosition * parent.width
            height: parent.height
            radius: 3
            color: Theme.accent

            SequentialAnimation on x {
                running: bar.indeterminate && bar.visible
                loops: Animation.Infinite
                NumberAnimation {
                    from: -fill.width
                    to: fill.parent.width
                    duration: 1200
                    easing.type: Easing.InOutQuad
                }
            }
        }
    }
}
