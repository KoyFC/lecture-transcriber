import QtQuick
import QtQuick.Controls.Basic
import "../theme"

Menu {
    padding: Theme.spaceXs

    background: Rectangle {
        implicitWidth: 200
        radius: Theme.radiusMd
        color: Theme.bgApp
        border.color: Theme.borderDefault
    }
}
