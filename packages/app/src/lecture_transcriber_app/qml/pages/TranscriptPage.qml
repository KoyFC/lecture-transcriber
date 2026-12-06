import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import "../theme"
import "../controls"

Page {
    id: page
    signal back()
    title: transcript.title

    readonly property string provider: settings.values.summary_provider || "none"
    readonly property bool hasSummary: transcript.summary !== "" || transcript.summarizing
        || transcript.summaryError !== ""
    property int view: 0  // 0: the transcript, 1: the summary
    property string shownId: ""

    function requestSummary() {
        if ((settings.values.summary_consent || []).indexOf(provider) < 0)
            consentDialog.open()
        else
            transcript.summarize()
    }

    Connections {
        target: transcript
        function onRecordingIdChanged() {
            if (transcript.recordingId === page.shownId)
                return
            page.shownId = transcript.recordingId
            page.view = 0
        }
        function onSummaryChanged() {
            if (transcript.summarizing)
                page.view = 1
        }
    }

    ConfirmDialog {
        id: consentDialog
        objectName: "consentDialog"
        title: "Send this transcript to " + settings.providerName(page.provider) + "?"
        message: settings.consentText(page.provider)
        onConfirmed: {
            settings.choose("summary_consent", (settings.values.summary_consent || []).concat([page.provider]))
            transcript.summarize()
        }
    }

    FileDialog {
        id: exportDialog
        title: "Export transcript"
        fileMode: FileDialog.SaveFile
        defaultSuffix: "txt"
        nameFilters: ["Text (*.txt)", "Markdown (*.md)", "Subtitles (*.srt)"]
        onAccepted: actions.exportTranscript(transcript.recordingId, selectedFile)
    }

    AppMenu {
        id: exportMenu

        component FormatItem: AppMenuItem {
            required property string suffix
            required property int filter

            onTriggered: {
                exportDialog.defaultSuffix = suffix
                exportDialog.selectedNameFilter.index = filter
                exportDialog.open()
            }
        }

        FormatItem { text: "Plain text (.txt)"; suffix: "txt"; filter: 0 }
        FormatItem { text: "Markdown (.md)"; suffix: "md"; filter: 1 }
        FormatItem { text: "Subtitles (.srt)"; suffix: "srt"; filter: 2 }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.topMargin: Theme.spaceXl
        anchors.bottomMargin: Theme.spaceXl
        anchors.leftMargin: Theme.space2xl
        anchors.rightMargin: Theme.space2xl
        spacing: Theme.spaceLg

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.spaceSm

            AppButton {
                kind: "ghost"
                text: "Back"
                tip: "Back to the list"
                icon.source: Theme.icon("chevron-left")
                onClicked: back()
            }
            AppText {
                id: titleText
                Layout.fillWidth: true
                role: "title"
                text: transcript.title
                elide: Text.ElideRight

                HoverHandler {
                    id: titleHover
                }
                ToolTip.visible: titleHover.hovered && titleText.truncated
                ToolTip.text: transcript.title
                ToolTip.delay: 500
            }
            AppButton {
                objectName: "showInFolder"
                text: "Show in folder"
                tip: "Show this recording's audio and transcript"
                icon.source: Theme.icon("folder")
                onClicked: actions.openRecordingFolder(transcript.recordingId)
            }
            AppButton {
                id: summarizeButton
                objectName: "summarizeButton"
                text: transcript.summary !== "" ? "Summarize again" : "Summarize"
                enabled: transcript.status === "done" && !transcript.summarizing && page.provider !== "none"
                onClicked: page.requestSummary()
            }
            AppButton {
                id: exportButton
                text: "Export"
                tip: "Save the transcript as a file"
                icon.source: Theme.icon("download")
                onClicked: exportMenu.popup(exportButton, exportButton.width - exportMenu.implicitWidth, exportButton.height + Theme.spaceXs)
            }
        }

        RowLayout {
            Layout.fillWidth: true

            SubjectBox {
                subjectId: transcript.subject
                onPicked: id => transcript.setSubject(id)
            }
        }

        AppText {
            objectName: "summaryHint"
            Layout.fillWidth: true
            visible: page.provider === "none" && transcript.status === "done"
            role: "caption"
            color: Theme.textTertiary
            wrapMode: Text.Wrap
            text: "To summarize this recording with AI, choose a provider in Settings > AI summaries."
        }

        RowLayout {
            objectName: "summaryTabs"
            visible: page.hasSummary
            spacing: Theme.spaceSm

            AppButton {
                kind: page.view === 0 ? "secondary" : "ghost"
                text: "Transcript"
                onClicked: page.view = 0
            }
            AppButton {
                objectName: "summaryTab"
                kind: page.view === 1 ? "secondary" : "ghost"
                text: "Summary"
                onClicked: page.view = 1
            }
        }

        Rectangle {
            id: provisional
            objectName: "provisionalBanner"
            Layout.fillWidth: true
            visible: transcript.status !== "" && transcript.status !== "done"
            implicitHeight: note.implicitHeight + 2 * Theme.spaceMd
            radius: Theme.radiusMd
            color: Theme.warningSubtle

            AppText {
                id: note
                anchors.fill: parent
                anchors.margins: Theme.spaceMd
                wrapMode: Text.Wrap
                verticalAlignment: Text.AlignVCenter
                color: Theme.warning
                text: transcript.status === "failed"
                    ? "Provisional transcript: the final transcription failed, so this is only the text shown while recording."
                    : "Provisional transcript: this is the text shown while recording. The final transcription is not done yet and will replace it."
            }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: page.hasSummary ? page.view : 0

            ListView {
                id: segments
                Layout.fillWidth: true
                Layout.fillHeight: true
                model: transcript
                clip: true
                spacing: Theme.spaceSm

                WheelScroll { view: segments }

                Connections {
                    target: transcript
                    function onFocusRowChanged() {
                        if (transcript.focusRow >= 0)
                            Qt.callLater(() => segments.positionViewAtIndex(transcript.focusRow, ListView.Center))
                    }
                }

                delegate: RowLayout {
                    width: ListView.view.width
                    spacing: Theme.spaceLg

                    AppText {
                        Layout.alignment: Qt.AlignTop
                        Layout.preferredWidth: 56
                        role: "captionStrong"
                        color: Theme.accent
                        text: model.time
                    }
                    TextEdit {
                        Layout.fillWidth: true
                        text: model.text
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.Wrap
                        color: Theme.textPrimary
                        selectionColor: Theme.accentSubtle
                        selectedTextColor: Theme.textPrimary
                        font.pixelSize: Theme.fontBody
                    }
                }
            }

            Flickable {
                id: summaryScroll
                objectName: "summaryScroll"
                contentWidth: width
                contentHeight: summaryColumn.implicitHeight
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}

                WheelScroll { view: summaryScroll }

                ColumnLayout {
                    id: summaryColumn
                    width: summaryScroll.width
                    spacing: Theme.spaceMd

                    AppText {
                        objectName: "summarizing"
                        visible: transcript.summarizing
                        color: Theme.textTertiary
                        text: "Summarizing…"
                    }
                    AppText {
                        objectName: "summaryError"
                        Layout.fillWidth: true
                        visible: transcript.summaryError !== ""
                        color: Theme.danger
                        wrapMode: Text.Wrap
                        text: transcript.summaryError
                    }
                    TextEdit {
                        objectName: "summaryText"
                        Layout.fillWidth: true
                        text: transcript.summary
                        textFormat: TextEdit.MarkdownText
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.Wrap
                        color: Theme.textPrimary
                        selectionColor: Theme.accentSubtle
                        selectedTextColor: Theme.textPrimary
                        font.pixelSize: Theme.fontBody
                    }
                }
            }
        }
    }
}
