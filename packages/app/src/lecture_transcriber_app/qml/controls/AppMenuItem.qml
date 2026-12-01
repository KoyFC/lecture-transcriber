import QtQuick
import QtQuick.Controls.Basic
import "../theme"

MenuItem {
    id: item

    implicitHeight: Theme.controlHeight
    leftPadding: Theme.spaceMd
    rightPadding: Theme.spaceMd
    background: Rectangle {
        radius: Theme.radiusSm
        color: item.highlighted ? Theme.bgSurfaceHover : "transparent"
    }
    contentItem: AppText {
        text: item.text
        color: item.enabled ? Theme.textPrimary : Theme.textTertiary
        verticalAlignment: Text.AlignVCenter
    }
}
