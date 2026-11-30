import QtQuick
import QtQuick.Controls.Basic
import "../theme"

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

        Rectangle {
            width: bar.visualPosition * parent.width
            height: parent.height
            radius: 3
            color: Theme.accent
        }
    }
}
