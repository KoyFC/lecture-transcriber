import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"
import "../controls"

// The models on this computer: what is downloaded, what each one takes, and downloading or
// deleting them. Which one is used is chosen in Settings.
Page {
    id: page
    signal settingsRequested()
    title: "Models"
    Component.onCompleted: settings.load()

    component Section: ColumnLayout {
        id: section
        property string heading
        default property alias rows: rows.data

        Layout.fillWidth: true
        spacing: Theme.spaceSm

        AppText {
            role: "heading"
            text: section.heading
        }
        Card {
            Layout.fillWidth: true

            ColumnLayout {
                id: rows
                anchors.fill: parent
                spacing: 0
            }
        }
    }

    ConfirmDialog {
        id: confirmDelete
        property string modelName: ""
        title: "Delete " + modelName + "?"
        message: "It can be downloaded again later."
        destructive: true
        onConfirmed: settings.removeModel(modelName)
    }

    Flickable {
        id: scroll
        objectName: "modelsScroll"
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
                        role: "title"
                        text: "Models"
                    }
                    AppText {
                        objectName: "summary"
                        role: "caption"
                        color: Theme.textSecondary
                        text: settings.installedSummary
                    }
                    AppText {
                        Layout.fillWidth: true
                        role: "caption"
                        color: Theme.textSecondary
                        wrapMode: Text.Wrap
                        text: "The model writes the final transcript; the live model the text shown while recording. Choose them in Settings."
                    }
                }
                AppButton {
                    kind: "ghost"
                    text: "Open Settings"
                    onClicked: page.settingsRequested()
                }
            }

            Section {
                heading: "Transcription models"

                AppText {
                    Layout.fillWidth: true
                    Layout.margins: Theme.spaceLg
                    visible: settings.installedSummary === "No models installed"
                    color: Theme.textSecondary
                    wrapMode: Text.Wrap
                    text: "No models installed. Download one to transcribe."
                }
                Repeater {
                    model: settings.catalog

                    SettingRow {
                        id: modelRow
                        required property var modelData
                        readonly property bool downloading: settings.installingFor === "manager"
                            && settings.installing === modelData.name
                        objectName: "modelRow"
                        label: modelData.name
                        description: modelData.sizeLabel + (modelData.kind === "streaming" ? " · live text only" : "")

                        RowLayout {
                            spacing: Theme.spaceMd

                            AppText {
                                visible: modelRow.modelData.inUse !== ""
                                role: "captionStrong"
                                color: Theme.accent
                                text: "In use as " + modelRow.modelData.inUse.toLowerCase()
                            }
                            AppButton {
                                objectName: "useModel"
                                visible: modelRow.modelData.installed && modelRow.modelData.kind !== "streaming"
                                    && !modelRow.modelData.isModel
                                text: "Use as model"
                                tip: "Write the final transcripts with this model"
                                onClicked: settings.chooseModel(modelRow.modelData.name)
                            }
                            AppButton {
                                objectName: "useLiveModel"
                                visible: modelRow.modelData.installed && !modelRow.modelData.isLiveModel
                                text: "Use as live model"
                                tip: "Show the text while recording with this model"
                                onClicked: settings.chooseLiveModel(modelRow.modelData.name)
                            }
                            AppButton {
                                objectName: "download"
                                visible: !modelRow.modelData.installed && !modelRow.downloading
                                enabled: settings.installing === ""
                                text: "Download"
                                icon.source: Theme.icon("download")
                                onClicked: settings.installModel(modelRow.modelData.name)
                            }
                            DownloadProgress {
                                visible: modelRow.downloading
                            }
                            AppButton {
                                objectName: "delete"
                                visible: modelRow.modelData.installed && modelRow.modelData.inUse === ""
                                kind: "danger"
                                text: "Delete"
                                tip: "Delete the downloaded files"
                                icon.source: Theme.icon("trash")
                                onClicked: {
                                    confirmDelete.modelName = modelRow.modelData.name
                                    confirmDelete.open()
                                }
                            }
                        }
                    }
                }
            }

            Section {
                heading: "Extra engines"
                visible: settings.engines.length > 0

                Repeater {
                    model: settings.engines

                    SettingRow {
                        required property var modelData
                        label: modelData.label

                        RowLayout {
                            readonly property bool downloading: settings.installingFor === "engine"
                                && settings.installing === modelData.variant

                            AppButton {
                                visible: !parent.downloading
                                enabled: settings.installing === ""
                                kind: modelData.installed ? "danger" : "secondary"
                                text: modelData.installed ? "Remove" : "Download"
                                onClicked: modelData.installed
                                    ? settings.removeEngine(modelData.variant)
                                    : settings.installEngine(modelData.variant)
                            }
                            DownloadProgress {
                                visible: parent.downloading
                            }
                        }
                    }
                }
            }

            AppText {
                Layout.fillWidth: true
                visible: text !== ""
                role: "caption"
                color: Theme.danger
                wrapMode: Text.Wrap
                text: settings.message
            }
        }
    }
}
