import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"
import "../controls"

// The welcome screen, with what matters now: the latest recording and the queue. Recording
// is done from the bar at the bottom of the window.
Page {
    id: page
    signal opened(string recordingId, real start)
    signal queueRequested()
    signal recordingsRequested()
    title: "Home"

    readonly property string greeting: {
        const hour = new Date().getHours()
        return hour < 6 ? "Good night" : hour < 13 ? "Good morning" : hour < 20 ? "Good afternoon" : "Good evening"
    }

    TapHandler {
        acceptedButtons: Qt.RightButton
        onTapped: folderMenu.popup()
    }

    FolderMenu {
        id: folderMenu
    }

    Flickable {
        id: scroll
        objectName: "homeScroll"
        anchors.fill: parent
        topMargin: Theme.spaceXl
        bottomMargin: Theme.spaceXl
        contentWidth: width
        contentHeight: column.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

        WheelScroll { view: scroll }

        ColumnLayout {
            id: column
            x: Theme.space2xl
            width: scroll.width - 2 * Theme.space2xl
            spacing: Theme.spaceXl

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.spaceSm

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: Theme.spaceXs

                    AppText {
                        objectName: "greeting"
                        role: "title"
                        text: page.greeting
                    }
                    AppText {
                        role: "caption"
                        color: Theme.textSecondary
                        text: recorder.recording ? "Recording in progress"
                            : !latest.loaded ? "Loading your recordings…"
                            : latest.latest.id === "" ? "Record your first lecture and it will show up here."
                            : "Ready when your next lecture starts."
                    }
                }
                AppButton {
                    objectName: "openFolder"
                    text: "Open folder"
                    tip: "Show the folder with all the recordings"
                    icon.source: Theme.icon("folder")
                    onClicked: actions.openRecordingsFolder()
                }
            }

            ColumnLayout {
                objectName: "homeLoading"
                Layout.fillWidth: true
                visible: !latest.loaded
                spacing: Theme.spaceSm

                AppText {
                    color: Theme.textSecondary
                    text: "Loading recordings…"
                }
                AppProgressBar {
                    Layout.fillWidth: true
                    indeterminate: true
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                visible: latest.latest.id !== ""
                spacing: Theme.spaceSm

                AppText {
                    role: "heading"
                    text: latest.latest.status === "transcribing" ? "Transcribing now" : "Latest recording"
                }
                ItemDelegate {
                    id: latestRow
                    objectName: "latestRecording"
                    Layout.fillWidth: true
                    leftPadding: Theme.spaceLg
                    rightPadding: Theme.spaceLg
                    topPadding: Theme.spaceMd
                    bottomPadding: Theme.spaceMd
                    onClicked: page.opened(latest.latest.id, -1)
                    HoverHandler { cursorShape: Qt.PointingHandCursor }

                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        gesturePolicy: TapHandler.WithinBounds
                        onTapped: recordingMenu.show(latest.latest.id, latest.latest.title,
                            latest.latest.status, latest.latest.subjectId)
                    }

                    background: Rectangle {
                        radius: Theme.radiusMd
                        color: latestRow.hovered ? Theme.bgSurfaceHover : Theme.bgApp
                        border.color: Theme.borderDefault
                    }
                    contentItem: RowLayout {
                        spacing: Theme.spaceLg

                        Rectangle {
                            Layout.preferredWidth: 4
                            Layout.preferredHeight: 36
                            radius: 2
                            color: latest.latest.subjectColor !== "" ? latest.latest.subjectColor : Theme.borderStrong
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: Theme.spaceXs

                            AppText {
                                Layout.fillWidth: true
                                role: "bodyStrong"
                                text: latest.latest.title
                                elide: Text.ElideRight
                            }
                            RecordingDetails {
                                recording: latest.latest
                            }
                        }
                        StatusBadge {
                            status: latest.latest.status
                        }
                    }
                }
            }

            AbstractButton {
                id: queueSummary
                objectName: "queueSummary"
                Layout.fillWidth: true
                visible: queue.active
                padding: Theme.spaceLg
                onClicked: page.queueRequested()
                HoverHandler { cursorShape: Qt.PointingHandCursor }

                contentItem: ColumnLayout {
                    spacing: Theme.spaceSm

                    AppText {
                        role: "captionStrong"
                        color: Theme.textSecondary
                        text: queue.label
                    }
                    AppProgressBar {
                        Layout.fillWidth: true
                        indeterminate: queue.progress < 0
                        value: queue.progress
                    }
                }
                background: Rectangle {
                    radius: Theme.radiusMd
                    color: queueSummary.hovered ? Theme.bgSurfaceHover : "transparent"
                    border.color: Theme.borderDefault
                }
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
                        text: "Recent transcriptions"
                    }
                    AppButton {
                        kind: "ghost"
                        text: "All recordings"
                        onClicked: page.recordingsRequested()
                    }
                }
                Repeater {
                    model: history

                    delegate: HistoryRow {
                        required property var model
                        required property int index
                        recording: model
                        visible: index < 5
                        Layout.preferredHeight: visible ? implicitHeight : 0
                        onOpened: recordingId => page.opened(recordingId, -1)
                        onMenuRequested: (recordingId, title, status, subjectId) =>
                            recordingMenu.show(recordingId, title, status, subjectId)
                    }
                }
            }
        }
    }

    RecordingMenu {
        id: recordingMenu
    }
}
