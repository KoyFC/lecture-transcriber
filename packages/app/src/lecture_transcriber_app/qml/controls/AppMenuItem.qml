import QtQuick
import QtQuick.Controls.Basic
import "../theme"

MenuItem {
    id: item

    property string glyph
    property bool destructive: false
    readonly property color contentColor: !item.enabled ? Theme.textTertiary
        : item.destructive ? Theme.danger : Theme.textPrimary

    implicitHeight: Theme.controlHeight
    leftPadding: Theme.spaceMd
    rightPadding: Theme.spaceMd
    background: Rectangle {
        radius: Theme.radiusSm
        color: item.highlighted ? Theme.bgSurfaceHover : "transparent"
    }
    contentItem: Row {
        spacing: Theme.spaceSm

        Icon {
            visible: item.glyph !== ""
            anchors.verticalCenter: parent.verticalCenter
            glyph: item.glyph
            color: item.contentColor
        }
        AppText {
            text: item.text
            color: item.contentColor
            height: parent.height
            verticalAlignment: Text.AlignVCenter
        }
    }
}
