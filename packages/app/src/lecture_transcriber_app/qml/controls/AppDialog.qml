import QtQuick
import QtQuick.Controls.Basic
import "../theme"

// A modal dialog in the style of the window. Its Yes and Ok buttons are the main one (red when
// `destructive`).
Dialog {
    id: dialog
    property bool destructive: false

    anchors.centerIn: Overlay.overlay
    modal: true
    width: 420

    Overlay.modal: Rectangle { color: Theme.scrim }
    background: Rectangle {
        color: Theme.bgApp
        radius: Theme.radiusLg
        border.color: Theme.borderDefault
    }
    header: AppText {
        padding: Theme.spaceXl
        bottomPadding: 0
        role: "heading"
        text: dialog.title
        elide: Text.ElideRight
    }
    footer: DialogButtonBox {
        padding: Theme.spaceXl
        spacing: Theme.spaceSm
        background: null
        delegate: AppButton {
            kind: DialogButtonBox.buttonRole === DialogButtonBox.YesRole
                || DialogButtonBox.buttonRole === DialogButtonBox.AcceptRole
                ? (dialog.destructive ? "danger" : "primary") : "secondary"
        }
    }
}
