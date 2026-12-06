import QtQuick
import QtQuick.Controls.Basic
import "../controls"
import "../theme"

// The text heard so far, scrolled to its end while it grows.
Flickable {
    id: view
    property alias text: label.text
    property int fontSize: Theme.fontHeading

    clip: true
    contentWidth: width
    contentHeight: label.implicitHeight
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ScrollBar {}

    WheelScroll { view: view }
    onContentHeightChanged: contentY = Math.max(0, contentHeight - height)

    AppText {
        id: label
        width: view.width
        wrapMode: Text.Wrap
        font.pixelSize: view.fontSize
    }
    AppText {
        visible: label.text === ""
        text: "Listening…"
        color: Theme.textTertiary
    }
}
