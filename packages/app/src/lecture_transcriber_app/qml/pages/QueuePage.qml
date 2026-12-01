import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"
import "../controls"

// The recordings being transcribed: the running one, then the waiting ones, newest first. The
// waiting ones are dragged (or moved with the arrows) to change their order and can be taken out
// of the queue, to "To transcribe", where they stay until they are added again.
Page {
    title: "Queue"

    Flickable {
        id: scroll
        anchors.fill: parent
        anchors.topMargin: Theme.spaceXl
        anchors.bottomMargin: Theme.spaceXl
        anchors.leftMargin: Theme.space2xl
        anchors.rightMargin: Theme.space2xl
        contentHeight: column.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

        ColumnLayout {
            id: column
            width: scroll.width
            spacing: Theme.spaceXl

            AppText {
                Layout.fillWidth: true
                role: "title"
                text: "Queue"
            }

            ListView {
                id: list
                objectName: "queueList"
                Layout.fillWidth: true
                Layout.preferredHeight: contentHeight
                interactive: false
                model: queue.items
                spacing: Theme.spaceSm

                delegate: Item {
                    id: slot
                    readonly property bool running: modelData.state === "running"
                    width: ListView.view.width
                    height: card.implicitHeight
                    z: drag.active ? 1 : 0

                    // Dropped, the card goes back to its slot; the new order moves the slots.
                    function drop() {
                        const target = list.indexAt(list.width / 2, slot.y + card.y + card.height / 2)
                        card.y = 0
                        if (target >= 1 && target !== index) {
                            queue.move(modelData.id, target - 1)
                        }
                    }

                    Rectangle {
                        id: card
                        objectName: "card"
                        width: parent.width
                        implicitHeight: content.implicitHeight + 2 * Theme.spaceLg
                        height: implicitHeight
                        radius: Theme.radiusMd
                        color: drag.active ? Theme.bgSurface : Theme.bgApp
                        border.color: drag.active ? Theme.accent : Theme.borderDefault

                        // Not from the buttons: they keep their own clicks.
                        DragHandler {
                            id: drag
                            enabled: !slot.running
                            xAxis.enabled: false
                            grabPermissions: PointerHandler.CanTakeOverFromHandlersOfDifferentType
                                | PointerHandler.ApprovesTakeOverByAnything
                            cursorShape: Qt.OpenHandCursor
                            onActiveChanged: if (!active) slot.drop()
                        }

                        ColumnLayout {
                            id: content
                            anchors.fill: parent
                            anchors.margins: Theme.spaceLg
                            spacing: Theme.spaceMd

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: Theme.spaceSm

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: Theme.spaceXs

                                    AppText {
                                        Layout.fillWidth: true
                                        role: "bodyStrong"
                                        text: modelData.title
                                        elide: Text.ElideRight
                                    }
                                    RecordingDetails {
                                        recording: modelData
                                    }
                                }
                                StatusBadge {
                                    visible: slot.running
                                    status: "transcribing"
                                }
                                AppText {
                                    visible: !slot.running
                                    role: "caption"
                                    color: Theme.textSecondary
                                    text: index === 1 ? "Next" : "Waiting"
                                }
                                AppButton {
                                    objectName: "up"
                                    visible: !slot.running
                                    kind: "ghost"
                                    text: "↑"
                                    enabled: index > 1
                                    onClicked: queue.move(modelData.id, index - 2)
                                }
                                AppButton {
                                    objectName: "down"
                                    visible: !slot.running
                                    kind: "ghost"
                                    text: "↓"
                                    enabled: index < list.count - 1
                                    onClicked: queue.move(modelData.id, index)
                                }
                                AppButton {
                                    objectName: "remove"
                                    visible: !slot.running
                                    kind: "ghost"
                                    text: "Remove"
                                    onClicked: queue.remove(modelData.id)
                                }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                visible: slot.running
                                spacing: Theme.spaceSm

                                AppText {
                                    role: "caption"
                                    color: Theme.textSecondary
                                    text: modelData.progress < 0
                                        ? "Starting the transcription…"
                                        : "Transcribing… " + Math.round(modelData.progress * 100) + "%"
                                }
                                AppProgressBar {
                                    Layout.fillWidth: true
                                    indeterminate: modelData.progress < 0
                                    value: modelData.progress
                                }
                            }
                        }
                    }
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                visible: queue.pending.length > 0
                spacing: Theme.spaceSm

                AppText {
                    role: "heading"
                    text: "To transcribe"
                }
                AppText {
                    Layout.fillWidth: true
                    role: "caption"
                    color: Theme.textSecondary
                    wrapMode: Text.Wrap
                    text: "These stay here until you add them to the queue."
                }
                Repeater {
                    model: queue.pending

                    delegate: Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: pendingRow.implicitHeight + 2 * Theme.spaceLg
                        radius: Theme.radiusMd
                        color: Theme.bgApp
                        border.color: Theme.borderDefault

                        RowLayout {
                            id: pendingRow
                            anchors.fill: parent
                            anchors.margins: Theme.spaceLg
                            spacing: Theme.spaceMd

                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: Theme.spaceXs

                                AppText {
                                    Layout.fillWidth: true
                                    role: "bodyStrong"
                                    text: modelData.title
                                    elide: Text.ElideRight
                                }
                                RecordingDetails {
                                    recording: modelData
                                }
                            }
                            AppButton {
                                objectName: "add"
                                text: "Add to queue"
                                onClicked: queue.add(modelData.id)
                            }
                        }
                    }
                }
            }
        }
    }

    ColumnLayout {
        anchors.centerIn: parent
        visible: list.count === 0 && queue.pending.length === 0
        spacing: Theme.spaceMd

        AppText {
            Layout.alignment: Qt.AlignHCenter
            role: "heading"
            text: "Nothing to transcribe"
        }
        AppText {
            Layout.alignment: Qt.AlignHCenter
            color: Theme.textSecondary
            text: "Recordings wait here for their transcription, the newest first."
        }
    }
}
