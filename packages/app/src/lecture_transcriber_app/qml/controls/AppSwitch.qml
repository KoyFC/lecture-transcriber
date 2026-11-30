import QtQuick
import QtQuick.Controls.Basic
import "../theme"

Switch {
    id: control

    padding: 0
    implicitWidth: 40
    implicitHeight: 22

    indicator: Rectangle {
        width: 40
        height: 22
        radius: 11
        color: control.checked ? Theme.accent : Theme.borderStrong

        Rectangle {
            x: control.checked ? 20 : 2
            y: 2
            width: 18
            height: 18
            radius: 9
            color: "white"
            Behavior on x { NumberAnimation { duration: 120 } }
        }
    }
    contentItem: Item {}
}
