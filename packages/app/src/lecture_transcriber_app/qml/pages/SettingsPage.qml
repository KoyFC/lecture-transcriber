import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"
import "../controls"

Page {
    id: page
    readonly property var appearances: ["system", "light", "dark"]

    // Each select is as wide as the option chosen, up to a limit. Longer options, like the names
    // of some microphones, are cut there and shown whole in the list.
    component Select: AppComboBox {
        width: Math.min(implicitWidth, 200)
        textAlignment: Text.AlignRight
    }

    title: "Settings"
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

    Flickable {
        id: scroll
        objectName: "settingsScroll"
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

            AppText {
                role: "title"
                text: "Settings"
            }

            Section {
                heading: "Audio"

                SettingRow {
                    label: "Microphone"
                    Select {
                        model: settings.microphones
                        currentIndex: Math.max(0, model.indexOf(settings.values.microphone))
                        onActivated: index => settings.choose("microphone", index === 0 ? null : model[index])
                    }
                }
            }

            Section {
                heading: "Transcription"

                SettingRow {
                    label: "Language"
                    description: "Language of your lectures. Choose es+en when they mix Spanish and English"
                    Select {
                        model: settings.languages
                        currentIndex: Math.max(0, model.indexOf(settings.values.language))
                        onActivated: index => settings.choose("language", model[index])
                    }
                }
                SettingRow {
                    label: "Vocabulary"
                    description: "Words the transcript should keep as written, such as technical terms in another language, separated by commas. Each subject can add its own"
                    AppTextField {
                        objectName: "vocabulary"
                        width: 320
                        maximumLength: 300
                        placeholderText: "overfitting, dataset"
                        text: settings.values.vocabulary || ""
                        onEditingFinished: if (text !== (settings.values.vocabulary || "")) settings.choose("vocabulary", text)
                    }
                }
                SettingRow {
                    label: "Model"
                    description: "Larger models are more accurate but slower"
                    RowLayout {
                        Select {
                            visible: settings.installingFor !== "model"
                            enabled: settings.installing === ""
                            model: settings.models
                            textRole: "label"
                            valueRole: "name"
                            currentIndex: indexOfValue(settings.values.model)
                            onActivated: index => settings.chooseModel(model[index].name)
                        }
                        DownloadProgress {
                            objectName: "modelDownload"
                            visible: settings.installingFor === "model"
                        }
                    }
                }
                SettingRow {
                    label: "Live model"
                    description: "A smaller model for the text shown while recording, so it appears sooner. The streaming model shows words as they are spoken, in any language and in mixed lectures (about 680 MB to download), but its text is less exact. The final transcript always uses the model above"
                    RowLayout {
                        Select {
                            visible: settings.installingFor !== "live_model"
                            enabled: settings.installing === ""
                            model: settings.liveModels
                            textRole: "label"
                            valueRole: "name"
                            currentIndex: indexOfValue(settings.values.live_model || "")
                            onActivated: index => settings.chooseLiveModel(model[index].name)
                        }
                        DownloadProgress {
                            visible: settings.installingFor === "live_model"
                        }
                    }
                }
                SettingRow {
                    label: "Transcription order"
                    description: "Oldest first: the one that joined the queue first goes first. Newest first: the latest one goes first. The waiting ones can still be dragged in the Queue page"
                    Select {
                        model: settings.queueOrders
                        textRole: "label"
                        valueRole: "name"
                        currentIndex: Math.max(0, indexOfValue(settings.values.queue_order))
                        onActivated: index => settings.choose("queue_order", model[index].name)
                    }
                }
                SettingRow {
                    label: "Detected devices"
                    description: settings.searchingDevices || settings.detectedDevices.length > 0
                        ? ""
                        : "No GPU found. GPUs are only detected once a model is installed; the CPU is always available"

                    ColumnLayout {
                        spacing: Theme.spaceXs

                        AppText {
                            objectName: "searchingDevices"
                            Layout.alignment: Qt.AlignRight
                            visible: settings.searchingDevices
                            color: Theme.textTertiary
                            text: "Searching…"
                        }
                        Repeater {
                            model: settings.detectedDevices

                            AppText {
                                required property var modelData
                                Layout.alignment: Qt.AlignRight
                                text: modelData.name + " (" + modelData.kind + ")"
                            }
                        }
                    }
                }
                SettingRow {
                    label: "Device"
                    description: "auto: a discrete GPU, else the CPU. gpu: discrete GPU. igpu: integrated GPU (experimental, may freeze some computers)"
                    Select {
                        model: settings.devices
                        currentIndex: Math.max(0, model.indexOf(settings.values.device))
                        onActivated: index => settings.choose("device", model[index])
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

            Section {
                heading: "Appearance"

                SettingRow {
                    label: "Theme"
                    Select {
                        model: ["System", "Light", "Dark"]
                        currentIndex: Math.max(0, page.appearances.indexOf(settings.values.appearance || "system"))
                        onActivated: index => settings.choose("appearance", page.appearances[index])
                    }
                }
                SettingRow {
                    label: "Show subject colors"
                    description: "Color bars and dots in the recordings list"
                    AppSwitch {
                        checked: settings.values.subject_colors !== false
                        onToggled: settings.choose("subject_colors", checked)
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
