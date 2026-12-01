import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import "../theme"
import "../controls"

Page {
    signal back()
    title: transcript.title

    FileDialog {
        id: exportDialog
        title: "Export transcript"
        fileMode: FileDialog.SaveFile
        defaultSuffix: "txt"
        nameFilters: ["Text (*.txt)", "Markdown (*.md)", "Subtitles (*.srt)"]
        onAccepted: actions.exportTranscript(transcript.recordingId, selectedFile)
    }

    Menu {
        id: exportMenu
        padding: Theme.spaceXs

        background: Rectangle {
            implicitWidth: 200
            radius: Theme.radiusMd
            color: Theme.bgApp
            border.color: Theme.borderDefault
        }

        component FormatItem: MenuItem {
            id: item
            required property string suffix
            required property int filter

            implicitHeight: Theme.controlHeight
            leftPadding: Theme.spaceMd
            rightPadding: Theme.spaceMd
            background: Rectangle {
                radius: Theme.radiusSm
                color: item.highlighted ? Theme.bgSurfaceHover : "transparent"
            }
            contentItem: AppText {
                text: item.text
                verticalAlignment: Text.AlignVCenter
            }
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
                icon.source: Theme.icon("chevron-left")
                onClicked: back()
            }
            AppText {
                Layout.fillWidth: true
                role: "title"
                text: transcript.title
                elide: Text.ElideRight
            }
            AppButton {
                id: exportButton
                text: "Export"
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

        ListView {
            id: segments
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: transcript
            clip: true
            spacing: Theme.spaceSm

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
    }
}
