import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Controls.impl
import "../theme"

// kind: primary, secondary, danger, ghost or record.
Button {
    id: control
    property string kind: "secondary"
    property string tip: ""  // what the button does, shown after the pointer rests on it
    readonly property color foreground: kind === "primary" ? Theme.textOnAccent
        : kind === "danger" ? Theme.danger
        : kind === "ghost" ? Theme.textSecondary
        : kind === "record" ? "white"
        : Theme.textPrimary

    implicitWidth: implicitContentWidth + leftPadding + rightPadding
    implicitHeight: Theme.controlHeight
    leftPadding: text === "" ? Theme.spaceMd : Theme.spaceLg
    rightPadding: leftPadding
    topPadding: Theme.spaceSm
    bottomPadding: Theme.spaceSm
    spacing: Theme.spaceSm
    font.pixelSize: Theme.fontBody
    font.weight: Font.Medium
    icon.width: 16
    icon.height: 16
    icon.color: foreground
    opacity: enabled ? 1 : 0.5
    ToolTip.visible: tip !== "" && hovered
    ToolTip.text: tip
    ToolTip.delay: 500

    contentItem: IconLabel {
        spacing: control.spacing
        mirrored: control.mirrored
        display: control.display
        icon: control.icon
        text: control.text
        font: control.font
        color: control.foreground
    }

    background: Rectangle {
        radius: control.kind === "record" ? height / 2 : Theme.radiusMd
        border.width: control.kind === "secondary" ? 1 : 0
        border.color: Theme.borderStrong
        color: {
            switch (control.kind) {
            case "primary": return control.hovered ? Theme.accentHover : Theme.accent
            case "secondary": return control.hovered ? Theme.bgSurfaceHover : Theme.bgInput
            case "danger": return Theme.dangerSubtle
            case "record": return Theme.record
            default: return control.hovered ? Theme.bgSurfaceHover : "transparent"
            }
        }
    }
}
