import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"
import "../controls"

// The recordings being transcribed: the running one, then the waiting ones, newest first.
Page {
    title: "Queue"

    ColumnLayout {
        anchors.fill: parent
        anchors.topMargin: Theme.spaceXl
        anchors.bottomMargin: Theme.spaceXl
        anchors.leftMargin: Theme.space2xl
        anchors.rightMargin: Theme.space2xl
        spacing: Theme.spaceXl

        AppText {
            Layout.fillWidth: true
            role: "title"
            text: "Queue"
        }

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true

            ListView {
                id: list
                anchors.fill: parent
                model: queue.items
                clip: true
                spacing: Theme.spaceSm

                delegate: Rectangle {
                    id: row
                    readonly property bool running: modelData.state === "running"
                    width: ListView.view.width
                    implicitHeight: content.implicitHeight + 2 * Theme.spaceLg
                    radius: Theme.radiusMd
                    color: Theme.bgApp
                    border.color: Theme.borderDefault

                    ColumnLayout {
                        id: content
                        anchors.fill: parent
                        anchors.margins: Theme.spaceLg
                        spacing: Theme.spaceMd

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Theme.spaceMd

                            AppText {
                                Layout.fillWidth: true
                                role: "bodyStrong"
                                text: modelData.title
                                elide: Text.ElideRight
                            }
                            StatusBadge {
                                visible: row.running
                                status: "transcribing"
                            }
                            AppButton {
                                visible: !row.running
                                kind: "ghost"
                                text: "↑"
                                enabled: index > 1
                                onClicked: queue.move(modelData.id, index - 2)
                            }
                            AppButton {
                                visible: !row.running
                                kind: "ghost"
                                text: "↓"
                                enabled: index < list.count - 1
                                onClicked: queue.move(modelData.id, index)
                            }
                            AppText {
                                visible: !row.running
                                role: "caption"
                                color: Theme.textSecondary
                                text: index === 1 ? "Next" : "Waiting"
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            visible: row.running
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
            ColumnLayout {
                anchors.centerIn: parent
                visible: list.count === 0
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
    }
}
