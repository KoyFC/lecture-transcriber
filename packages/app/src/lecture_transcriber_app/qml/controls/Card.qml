import QtQuick
import QtQuick.Controls.Basic
import "../theme"

// A bordered, rounded container that sizes itself to its single child.
Pane {
    id: card
    property color fill: Theme.bgApp

    padding: 0
    background: Rectangle {
        color: card.fill
        radius: Theme.radiusLg
        border.color: Theme.borderDefault
    }
}
