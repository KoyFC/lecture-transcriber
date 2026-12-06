import QtQuick
import QtQuick.Controls.Basic
import "../theme"

// A sidebar entry: an icon and a label, highlighted when it is the current section.
AbstractButton {
    id: item
    property string glyph
    property bool current: false
    property bool alert: false  // a red dot after the label, for something going on

    implicitWidth: implicitContentWidth + leftPadding + rightPadding
    implicitHeight: Theme.controlHeight
    leftPadding: Theme.spaceMd
    rightPadding: Theme.spaceMd
    HoverHandler { cursorShape: Qt.PointingHandCursor }

    contentItem: Row {
        spacing: Theme.spaceMd
        Icon {
            anchors.verticalCenter: parent.verticalCenter
            glyph: item.glyph
            color: item.current ? Theme.accent : Theme.textSecondary
        }
        AppText {
            anchors.verticalCenter: parent.verticalCenter
            role: "bodyStrong"
            text: item.text
            color: item.current ? Theme.accent : Theme.textSecondary
        }
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            visible: item.alert
            width: 8
            height: 8
            radius: 4
            color: Theme.record
        }
    }

    background: Rectangle {
        radius: Theme.radiusMd
        color: item.current ? Theme.bgSelected : item.hovered ? Theme.bgSurfaceHover : "transparent"
    }
}
