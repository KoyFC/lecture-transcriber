import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"

// A folder to open: a subject, shown like a folder of a file browser, in the subject's color.
AbstractButton {
    id: tile
    property string folderColor: ""

    implicitWidth: 200
    implicitHeight: Theme.controlHeight + Theme.spaceSm
    leftPadding: Theme.spaceMd
    rightPadding: Theme.spaceMd
    HoverHandler { cursorShape: Qt.PointingHandCursor }

    contentItem: RowLayout {
        spacing: Theme.spaceMd

        Icon {
            glyph: "folder"
            color: tile.folderColor !== "" ? tile.folderColor : Theme.textSecondary
        }
        AppText {
            Layout.fillWidth: true
            role: "bodyStrong"
            text: tile.text
            elide: Text.ElideRight
        }
    }
    background: Rectangle {
        radius: Theme.radiusMd
        color: tile.hovered ? Theme.bgSurfaceHover : Theme.bgSurface
        border.color: Theme.borderDefault
    }
}
