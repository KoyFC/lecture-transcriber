import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Page {
    title: "Subjects"
    Component.onCompleted: subjects.refresh()

    // Provisional palette, until the color system is designed.
    readonly property var colors: ["#000000", "#d32f2f", "#f57c00", "#fbc02d",
                                     "#388e3c", "#0097a7", "#1976d2", "#7b1fa2"]

    Dialog {
        id: confirmDelete
        property string subjectId: ""
        property string subjectName: ""
        title: "Delete " + subjectName + "?"
        anchors.centerIn: Overlay.overlay
        modal: true
        standardButtons: Dialog.Yes | Dialog.No
        onAccepted: subjects.remove(subjectId)
        Label { text: "Its recordings are kept, without a subject." }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 8

        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: subjects.items
            clip: true
            spacing: 6

            Label {
                anchors.centerIn: parent
                visible: parent.count === 0
                text: "No subjects yet"
            }

            delegate: RowLayout {
                id: row
                required property var modelData
                width: ListView.view.width
                spacing: 6

                Rectangle {
                    width: 14; height: 14; radius: 7
                    color: row.modelData.color || "transparent"
                    border.color: palette.mid
                }
                TextField {
                    Layout.fillWidth: true
                    text: row.modelData.name
                    onEditingFinished: if (text !== row.modelData.name) subjects.rename(row.modelData.id, text)
                }
                Repeater {
                    model: colors
                    Rectangle {
                        required property string modelData
                        width: 16; height: 16
                        color: modelData
                        border.width: modelData === row.modelData.color ? 2 : 0
                        border.color: palette.highlight
                        MouseArea {
                            anchors.fill: parent
                            onClicked: subjects.setColor(row.modelData.id, parent.modelData)
                        }
                    }
                }
                Button {
                    text: "No color"
                    onClicked: subjects.setColor(row.modelData.id, "")
                }
                Button {
                    text: "Delete"
                    onClicked: {
                        confirmDelete.subjectId = row.modelData.id
                        confirmDelete.subjectName = row.modelData.name
                        confirmDelete.open()
                    }
                }
            }
        }

        RowLayout {
            TextField {
                id: newName
                Layout.fillWidth: true
                placeholderText: "New subject"
                onAccepted: add.clicked()
            }
            Button {
                id: add
                text: "Add"
                enabled: newName.text.trim() !== ""
                onClicked: {
                    subjects.create(newName.text)
                    newName.clear()
                }
            }
        }

        Label {
            Layout.fillWidth: true
            text: subjects.message
            color: "firebrick"
            wrapMode: Text.Wrap
        }
    }
}
