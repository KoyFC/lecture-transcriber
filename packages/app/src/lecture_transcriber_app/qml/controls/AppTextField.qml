import QtQuick
import QtQuick.Controls.Basic
import "../theme"

// A text field; `glyph` adds an icon at its left.
TextField {
    id: field
    property string glyph

    implicitHeight: Theme.controlHeight
    leftPadding: glyph ? 36 : Theme.spaceMd
    rightPadding: Theme.spaceMd
    verticalAlignment: TextInput.AlignVCenter
    font.pixelSize: Theme.fontBody
    color: Theme.textPrimary
    placeholderTextColor: Theme.textTertiary
    selectionColor: Theme.accentSubtle
    selectedTextColor: Theme.textPrimary
    selectByMouse: true

    background: Rectangle {
        radius: Theme.radiusMd
        color: Theme.bgInput
        border.width: 1
        border.color: field.activeFocus ? Theme.accent : Theme.borderStrong

        Icon {
            visible: field.glyph !== ""
            anchors.verticalCenter: parent.verticalCenter
            x: Theme.spaceMd
            glyph: field.glyph
            size: 16
            color: Theme.textTertiary
        }
    }
}
