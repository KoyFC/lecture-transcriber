import QtQuick
import QtQuick.Controls.Basic
import "../theme"

// Text in one of the type styles of the design: title, heading, body, bodyStrong, caption,
// captionStrong.
Label {
    property string role: "body"

    font.pixelSize: role === "title" ? Theme.fontTitle
        : role === "heading" ? Theme.fontHeading
        : role.startsWith("caption") ? Theme.fontCaption
        : Theme.fontBody
    font.weight: role === "title" || role === "heading" ? Font.DemiBold
        : role.endsWith("Strong") ? Font.Medium
        : Font.Normal
    color: Theme.textPrimary
}
