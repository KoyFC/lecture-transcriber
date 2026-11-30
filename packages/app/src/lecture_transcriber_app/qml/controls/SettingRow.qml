import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"

// A label with an optional description at the left and the control that is put inside at the right.
Pane {
    id: row
    property string label
    property string description
    default property alias control: slot.data

    background: null
    leftPadding: Theme.spaceLg
    rightPadding: Theme.spaceLg
    topPadding: Theme.spaceMd
    bottomPadding: Theme.spaceMd

    contentItem: RowLayout {
        spacing: Theme.spaceLg

        ColumnLayout {
            Layout.fillWidth: true
            spacing: Theme.spaceXs

            AppText {
                Layout.fillWidth: true
                role: "bodyStrong"
                text: row.label
            }
            AppText {
                Layout.fillWidth: true
                visible: text !== ""
                role: "caption"
                color: Theme.textTertiary
                wrapMode: Text.Wrap
                text: row.description
            }
        }
        Item {
            id: slot
            implicitWidth: childrenRect.width
            implicitHeight: childrenRect.height
        }
    }
}
