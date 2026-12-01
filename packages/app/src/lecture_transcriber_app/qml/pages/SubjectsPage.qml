import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"
import "../controls"

Page {
    title: "Subjects"
    Component.onCompleted: subjects.refresh()

    Dialog {
        id: confirmDelete
        property string subjectId: ""
        property string subjectName: ""
        title: "Delete " + subjectName + "?"
        anchors.centerIn: Overlay.overlay
        modal: true
        standardButtons: Dialog.Yes | Dialog.No
        onAccepted: subjects.remove(subjectId)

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
            text: confirmDelete.title
        }
        footer: DialogButtonBox {
            padding: Theme.spaceXl
            spacing: Theme.spaceSm
            background: null
            delegate: AppButton {
                kind: DialogButtonBox.buttonRole === DialogButtonBox.YesRole ? "danger" : "secondary"
            }
        }
        AppText {
            padding: Theme.spaceXl
            color: Theme.textSecondary
            text: "Its recordings are kept, without a subject."
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.topMargin: Theme.spaceXl
        anchors.bottomMargin: Theme.spaceXl
        anchors.leftMargin: Theme.space2xl
        anchors.rightMargin: Theme.space2xl
        spacing: Theme.spaceXl

        AppText {
            role: "title"
            text: "Subjects"
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.spaceSm

            AppTextField {
                id: newName
                Layout.fillWidth: true
                placeholderText: "New subject"
                onAccepted: add.clicked()
            }
            AppButton {
                id: add
                kind: "primary"
                text: "Add"
                enabled: newName.text.trim() !== ""
                onClicked: {
                    subjects.create(newName.text)
                    newName.clear()
                }
            }
        }

        AppText {
            Layout.fillWidth: true
            visible: text !== ""
            role: "caption"
            color: Theme.danger
            wrapMode: Text.Wrap
            text: subjects.message
        }

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true

            ListView {
                id: list
                anchors.fill: parent
                model: subjects.items
                clip: true
                spacing: Theme.spaceSm

                delegate: Rectangle {
                    id: row
                    required property var modelData
                    width: ListView.view.width
                    height: content.implicitHeight + 2 * Theme.spaceMd
                    radius: Theme.radiusMd
                    color: Theme.bgApp
                    border.color: Theme.borderDefault

                    Popup {
                        id: colorPopup
                        parent: colorButton
                        y: colorButton.height + Theme.spaceXs
                        padding: Theme.spaceMd

                        background: Rectangle {
                            radius: Theme.radiusMd
                            color: Theme.bgApp
                            border.color: Theme.borderDefault
                        }
                        contentItem: ColumnLayout {
                            spacing: Theme.spaceSm

                            Row {
                                spacing: Theme.spaceSm

                                Repeater {
                                    model: Theme.subjectColors

                                    AbstractButton {
                                        id: swatch
                                        required property string modelData
                                        implicitWidth: 28
                                        implicitHeight: 28
                                        onClicked: {
                                            subjects.setColor(row.modelData.id, modelData)
                                            colorPopup.close()
                                        }
                                        background: Rectangle {
                                            radius: width / 2
                                            color: "transparent"
                                            border.width: 2
                                            border.color: swatch.modelData.toLowerCase() === row.modelData.color.toLowerCase()
                                                ? Theme.accent : "transparent"
                                        }
                                        contentItem: SubjectDot {
                                            subjectColor: swatch.modelData
                                            size: 16
                                        }
                                    }
                                }
                            }
                            AppButton {
                                Layout.fillWidth: true
                                kind: "ghost"
                                text: "No color"
                                onClicked: {
                                    subjects.setColor(row.modelData.id, "")
                                    colorPopup.close()
                                }
                            }
                        }
                    }

                    RowLayout {
                        id: content
                        anchors.fill: parent
                        anchors.leftMargin: Theme.spaceLg
                        anchors.rightMargin: Theme.spaceLg
                        spacing: Theme.spaceSm

                        AbstractButton {
                            id: colorButton
                            padding: Theme.spaceXs
                            onClicked: colorPopup.open()
                            contentItem: SubjectDot {
                                subjectColor: row.modelData.color
                                size: 12
                            }
                        }
                        AppTextField {
                            id: nameField
                            Layout.fillWidth: true
                            text: row.modelData.name
                            onEditingFinished: if (text !== row.modelData.name) subjects.rename(row.modelData.id, text)
                            background: Rectangle {
                                radius: Theme.radiusMd
                                color: "transparent"
                                border.width: 1
                                border.color: nameField.activeFocus ? Theme.accent
                                    : nameField.hovered ? Theme.borderStrong : "transparent"
                            }
                        }
                        AppButton {
                            kind: "ghost"
                            text: "Delete"
                            icon.source: Theme.icon("trash")
                            onClicked: {
                                confirmDelete.subjectId = row.modelData.id
                                confirmDelete.subjectName = row.modelData.name
                                confirmDelete.open()
                            }
                        }
                    }
                }
            }
            AppText {
                anchors.centerIn: parent
                visible: list.count === 0
                color: Theme.textSecondary
                text: "No subjects yet"
            }
        }
    }
}
