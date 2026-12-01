import QtQuick
import QtQuick.Controls.Basic
import "../theme"

// The menu of a recording (rename, change subject, transcribe, show in folder, delete) and the
// dialogs it opens. Call show() with the recording to act on, from where a right click lands.
Item {
    id: root
    property var chosen: ({ id: "", title: "", status: "", subjectId: "" })

    function show(id, title, status, subjectId) {
        chosen = { id: id, title: title, status: status, subjectId: subjectId }
        menu.popup()
    }

    AppMenu {
        id: menu
        objectName: "recordingMenu"

        AppMenuItem {
            text: "Rename…"
            onTriggered: {
                renameField.text = root.chosen.title
                renameDialog.open()
            }
        }
        AppMenuItem {
            text: "Change subject…"
            onTriggered: {
                subjectPicker.subjectId = root.chosen.subjectId
                subjectDialog.open()
            }
        }
        AppMenuItem {
            text: "Transcribe"
            visible: root.chosen.status === "pending" || root.chosen.status === "failed"
            height: visible ? implicitHeight : 0
            onTriggered: queue.add(root.chosen.id)
        }
        AppMenuItem {
            text: "Show in folder"
            glyph: "folder"
            onTriggered: actions.openRecordingFolder(root.chosen.id)
        }
        AppMenuItem {
            text: "Delete…"
            glyph: "trash"
            destructive: true
            enabled: root.chosen.status !== "recording" && root.chosen.status !== "transcribing"
            onTriggered: confirmRemove.open()
        }
    }

    AppDialog {
        id: renameDialog
        title: "Rename recording"
        standardButtons: Dialog.Ok | Dialog.Cancel
        onOpened: {
            renameField.forceActiveFocus()
            renameField.selectAll()
        }
        onAccepted: if (renameField.text.trim() !== "") actions.renameRecording(root.chosen.id, renameField.text)

        AppTextField {
            id: renameField
            width: parent.width
            onAccepted: renameDialog.accept()
        }
    }

    AppDialog {
        id: subjectDialog
        title: "Change subject"
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: actions.setRecordingSubject(root.chosen.id, subjectPicker.subjectId)

        SubjectBox {
            id: subjectPicker
            width: parent.width
            onPicked: id => subjectPicker.subjectId = id
        }
    }

    ConfirmDialog {
        id: confirmRemove
        title: "Delete " + root.chosen.title + "?"
        message: "The recording and its transcript are deleted for good."
        destructive: true
        onConfirmed: actions.deleteRecording(root.chosen.id)
    }

}
