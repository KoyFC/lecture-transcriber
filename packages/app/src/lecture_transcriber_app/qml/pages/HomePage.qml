import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"
import "../controls"
import "../recording"

// The welcome screen, with what matters now. Idle, it offers to record and shows the latest
// recording and the queue; while recording, the live panel takes the page.
Page {
    id: page
    signal opened(string recordingId, real start)
    signal queueRequested()
    property string subjectId: ""  // the subject the next recording gets
    title: "Home"

    readonly property string greeting: {
        const hour = new Date().getHours()
        return hour < 6 ? "Good night" : hour < 13 ? "Good morning" : hour < 20 ? "Good afternoon" : "Good evening"
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.topMargin: Theme.spaceXl
        anchors.bottomMargin: Theme.spaceXl
        anchors.leftMargin: Theme.space2xl
        anchors.rightMargin: Theme.space2xl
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
                        : latest.latest.id === "" ? "Record your first lecture and it will show up here."
                        : "Ready when your next lecture starts."
                }
            }
            AppButton {
                visible: recorder.recording
                enabled: !recorder.stopping
                kind: "danger"
                text: recorder.stopping ? "Stopping…" : "Stop"
                onClicked: recorder.stop()
            }
        }

        RecordingPanel {
            Layout.fillWidth: true
            Layout.fillHeight: recorder.recording
            Layout.minimumHeight: 260
        }

        Rectangle {
            id: recordCard
            objectName: "recordCard"
            Layout.fillWidth: true
            visible: !recorder.recording
            implicitHeight: recordColumn.implicitHeight + 2 * Theme.spaceXl
            radius: Theme.radiusLg
            color: Theme.bgSurface
            border.color: Theme.borderDefault

            ColumnLayout {
                id: recordColumn
                anchors.fill: parent
                anchors.margins: Theme.spaceXl
                spacing: Theme.spaceLg

                AppText {
                    role: "heading"
                    text: "Record a lecture"
                }
                AppText {
                    Layout.fillWidth: true
                    role: "caption"
                    color: Theme.textSecondary
                    wrapMode: Text.Wrap
                    text: "The text appears while you speak; the final transcript is made when you stop."
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Theme.spaceMd

                    SubjectBox {
                        subjectId: page.subjectId
                        onPicked: id => page.subjectId = id
                    }
                    Item { Layout.fillWidth: true }
                    AppButton {
                        objectName: "record"
                        enabled: !recorder.stopping && !recorder.starting
                        kind: "record"
                        text: recorder.starting ? "Starting…" : "Record"
                        icon.source: Theme.icon("mic")
                        onClicked: recorder.start("Recording", page.subjectId)
                    }
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: !recorder.recording && latest.latest.id !== ""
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
            visible: !recorder.recording && queue.active
            padding: Theme.spaceLg
            onClicked: page.queueRequested()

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

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: !recorder.recording
        }
    }
}
