import QtQuick
import QtQuick.Controls.impl
import "../theme"

// An SVG from qml/icons, tinted with `color`.
IconImage {
    property string glyph
    property int size: 18

    width: size
    height: size
    source: glyph ? Theme.icon(glyph) : ""
    sourceSize: Qt.size(size, size)
    color: Theme.textSecondary
}
