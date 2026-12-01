import QtQuick
import QtQuick.Controls.Basic
import "../theme"

// Asks Yes or No; `confirmed` is emitted on Yes.
AppDialog {
    property string message: ""
    signal confirmed

    standardButtons: Dialog.Yes | Dialog.No
    onAccepted: confirmed()

    AppText {
        width: parent.width
        padding: Theme.spaceXl
        color: Theme.textSecondary
        wrapMode: Text.Wrap
        text: message
    }
}
