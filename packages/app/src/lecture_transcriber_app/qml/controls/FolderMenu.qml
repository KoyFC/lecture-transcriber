import QtQuick

// The menu of a right click on empty space: what is not about one recording.
AppMenu {
    objectName: "folderMenu"

    AppMenuItem {
        text: "Open recordings folder"
        glyph: "folder"
        onTriggered: actions.openRecordingsFolder()
    }
}
