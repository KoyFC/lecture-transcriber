import QtQuick
import "../theme"

// The color of a subject; an empty ring when it has none.
Rectangle {
    property string subjectColor
    property int size: 8

    implicitWidth: size
    implicitHeight: size
    width: size
    height: size
    radius: size / 2
    color: subjectColor || "transparent"
    border.width: subjectColor ? 1 : 1.5
    border.color: subjectColor ? Theme.borderStrong : Theme.textTertiary
}
