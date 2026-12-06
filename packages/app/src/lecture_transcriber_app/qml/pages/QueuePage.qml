import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"
import "../controls"

// The recordings being transcribed: the running one, then the waiting ones in the order they run.
// The waiting ones are dragged (or moved with the arrows) to change their order and can be taken
// out of the queue, to "To transcribe", where they stay until they are added again. While one is
// dragged, a copy of it follows the pointer and its place in the list is an empty gap that moves
// to where it would land; nothing starts to transcribe until it is dropped. Below, the history:
// the latest transcriptions that finished.
Page {
    id: page
    signal opened(string recordingId, real start)
    signal recordingsRequested()
    title: "Queue"

    TapHandler {
        acceptedButtons: Qt.RightButton
        onTapped: folderMenu.popup()
    }

    FolderMenu {
        id: folderMenu
    }

    // The card that follows the pointer while a waiting one is dragged.
    Rectangle {
        id: ghost
        objectName: "ghost"
        property var recording: ({ title: "", subjectColor: "", subjectName: "", created: "", duration: "" })
        z: 10
        visible: false
        radius: Theme.radiusMd
        color: Theme.bgSurface
        border.color: Theme.accent
        implicitHeight: ghostRow.implicitHeight + 2 * Theme.spaceLg

        ColumnLayout {
            id: ghostRow
            anchors.fill: parent
            anchors.margins: Theme.spaceLg
            spacing: Theme.spaceXs

            AppText {
                Layout.fillWidth: true
                role: "bodyStrong"
                text: ghost.recording.title
                elide: Text.ElideRight
            }
            RecordingDetails {
                recording: ghost.recording
            }
        }
    }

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

        WheelScroll { view: scroll }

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
                    readonly property bool running: model.state === "running"
                    // Where it is among the waiting ones (0 runs next); the running one has none.
                    readonly property int waitingIndex: index - queue.items.runningCount
                    property real grabOffset: 0

                    width: ListView.view.width
                    height: card.implicitHeight

                    // The ghost follows the pointer; the gap moves to the row under it.
                    function follow(scene) {
                        const inGhostParent = ghost.parent.mapFromItem(null, scene.x, scene.y)
                        ghost.y = inGhostParent.y - grabOffset
                        const inList = list.mapFromItem(null, scene.x, scene.y)
                        const target = list.indexAt(list.width / 2, inList.y)
                        const first = queue.items.runningCount
                        if (target >= first && target !== index) {
                            queue.previewMove(model.id, target - first)
                        }
                    }

                    function pickUp(press) {
                        const corner = ghost.parent.mapFromItem(card, 0, 0)
                        grabOffset = card.mapFromItem(null, press.x, press.y).y
                        ghost.recording = {
                            title: model.title,
                            subjectColor: model.subjectColor,
                            subjectName: model.subjectName,
                            created: model.created,
                            duration: model.duration
                        }
                        ghost.x = corner.x
                        ghost.y = corner.y
                        ghost.width = card.width
                        ghost.height = card.height
                        ghost.visible = true
                        queue.beginDrag()
                    }

                    function drop() {
                        ghost.visible = false
                        queue.endDrag(model.id)
                    }

                    Rectangle {
                        id: card
                        objectName: "card"
                        width: parent.width
                        implicitHeight: content.implicitHeight + 2 * Theme.spaceLg
                        height: implicitHeight
                        radius: Theme.radiusMd
                        color: drag.active ? Theme.accentSubtle : Theme.bgApp
                        border.color: drag.active ? Theme.accent : Theme.borderDefault

                        TapHandler {
                            acceptedButtons: Qt.RightButton
                            gesturePolicy: TapHandler.WithinBounds
                            onTapped: recordingMenu.show(model.id, model.title, "transcribing", model.subjectId)
                        }

                        // Not from the buttons: they keep their own clicks. The handler moves
                        // nothing itself: the card stays in its slot as the gap.
                        DragHandler {
                            id: drag
                            target: null
                            enabled: !slot.running
                            grabPermissions: PointerHandler.CanTakeOverFromHandlersOfDifferentType
                                | PointerHandler.ApprovesTakeOverByAnything
                            cursorShape: Qt.OpenHandCursor
                            onActiveChanged: {
                                if (active) slot.pickUp(centroid.scenePressPosition)
                                else slot.drop()
                            }
                            onCentroidChanged: if (active) slot.follow(centroid.scenePosition)
                        }

                        ColumnLayout {
                            id: content
                            anchors.fill: parent
                            anchors.margins: Theme.spaceLg
                            spacing: Theme.spaceMd
                            opacity: drag.active ? 0 : 1  // the card is the gap while it is dragged

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: Theme.spaceSm

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: Theme.spaceXs

                                    AppText {
                                        Layout.fillWidth: true
                                        role: "bodyStrong"
                                        text: model.title
                                        elide: Text.ElideRight
                                    }
                                    RecordingDetails {
                                        recording: model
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
                                    text: slot.waitingIndex === 0 ? "Next" : "Waiting"
                                }
                                AppButton {
                                    objectName: "up"
                                    visible: !slot.running
                                    kind: "ghost"
                                    text: "↑"
                                    enabled: slot.waitingIndex > 0
                                    onClicked: queue.move(model.id, slot.waitingIndex - 1)
                                }
                                AppButton {
                                    objectName: "down"
                                    visible: !slot.running
                                    kind: "ghost"
                                    text: "↓"
                                    enabled: slot.waitingIndex < list.count - queue.items.runningCount - 1
                                    onClicked: queue.move(model.id, slot.waitingIndex + 1)
                                }
                                AppButton {
                                    objectName: "remove"
                                    visible: !slot.running
                                    kind: "ghost"
                                    text: "Remove"
                                    onClicked: queue.remove(model.id)
                                }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                visible: slot.running
                                spacing: Theme.spaceSm

                                AppText {
                                    role: "caption"
                                    color: Theme.textSecondary
                                    text: model.progress < 0
                                        ? "Starting the transcription…"
                                        : "Transcribing… " + Math.round(model.progress * 100) + "%"
                                }
                                AppProgressBar {
                                    Layout.fillWidth: true
                                    indeterminate: model.progress < 0
                                    value: model.progress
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
                        objectName: "pendingRow"
                        Layout.fillWidth: true
                        implicitHeight: pendingRow.implicitHeight + 2 * Theme.spaceLg
                        radius: Theme.radiusMd
                        color: Theme.bgApp
                        border.color: Theme.borderDefault

                        TapHandler {
                            acceptedButtons: Qt.RightButton
                            gesturePolicy: TapHandler.WithinBounds
                            onTapped: recordingMenu.show(modelData.id, modelData.title, "pending", modelData.subjectId)
                        }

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

            AppText {
                Layout.fillWidth: true
                visible: list.count === 0 && queue.pending.length === 0
                color: Theme.textSecondary
                text: "Nothing to transcribe. Recordings wait here for their transcription."
            }

            ColumnLayout {
                Layout.fillWidth: true
                visible: history.latest.id !== ""
                spacing: Theme.spaceSm

                RowLayout {
                    Layout.fillWidth: true

                    AppText {
                        Layout.fillWidth: true
                        role: "heading"
                        text: "History"
                    }
                    AppButton {
                        kind: "ghost"
                        text: "All recordings"
                        onClicked: page.recordingsRequested()
                    }
                }
                AppText {
                    Layout.fillWidth: true
                    role: "caption"
                    color: Theme.textSecondary
                    text: "The latest transcriptions that finished."
                }
                Repeater {
                    id: past
                    objectName: "history"
                    model: history

                    delegate: ItemDelegate {
                        id: pastRow
                        objectName: "historyRow"
                        required property var model
                        Layout.fillWidth: true
                        leftPadding: Theme.spaceLg
                        rightPadding: Theme.spaceLg
                        topPadding: Theme.spaceMd
                        bottomPadding: Theme.spaceMd
                        onClicked: page.opened(model.id, -1)

                        TapHandler {
                            acceptedButtons: Qt.RightButton
                            gesturePolicy: TapHandler.WithinBounds
                            onTapped: recordingMenu.show(pastRow.model.id, pastRow.model.title,
                                pastRow.model.status, pastRow.model.subjectId)
                        }

                        background: Rectangle {
                            radius: Theme.radiusMd
                            color: pastRow.hovered ? Theme.bgSurfaceHover : Theme.bgApp
                            border.color: Theme.borderDefault
                        }
                        contentItem: RowLayout {
                            spacing: Theme.spaceLg

                            Rectangle {
                                Layout.preferredWidth: 4
                                Layout.preferredHeight: 36
                                radius: 2
                                color: pastRow.model.subjectColor !== "" ? pastRow.model.subjectColor : Theme.borderStrong
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: Theme.spaceXs

                                AppText {
                                    Layout.fillWidth: true
                                    role: "bodyStrong"
                                    text: pastRow.model.title
                                    elide: Text.ElideRight
                                }
                                RecordingDetails {
                                    recording: pastRow.model
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    RecordingMenu {
        id: recordingMenu
    }
}
