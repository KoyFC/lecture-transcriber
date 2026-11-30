import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"
import "../controls"

Popup {
    id: wizard
    modal: true
    closePolicy: Popup.NoAutoClose
    anchors.centerIn: Overlay.overlay
    width: Math.min(520, Overlay.overlay.width - 2 * Theme.space2xl)
    padding: Theme.space2xl
    visible: setup.needed

    readonly property var qualityText: ({
        fast: ["Speed", "Any computer"],
        balanced: ["Balance", "Most laptops"],
        accurate: ["Accuracy", "Needs a dedicated GPU"]
    })

    Overlay.modal: Rectangle { color: Theme.scrim }
    background: Rectangle {
        radius: Theme.radiusLg
        color: Theme.bgApp
        border.color: Theme.borderDefault
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: Theme.spaceXl
        enabled: !setup.installing

        AppText {
            role: "title"
            text: "Set up Lecture Transcriber"
        }
        AppText {
            Layout.fillWidth: true
            color: Theme.textSecondary
            wrapMode: Text.Wrap
            text: "Everything runs on your machine. Pick what matters to you and the right model will be downloaded."
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: Theme.spaceSm

            AppText {
                role: "bodyStrong"
                text: "Language of your lectures"
            }
            AppComboBox {
                Layout.fillWidth: true
                model: setup.languages
                currentIndex: model.indexOf(setup.language)
                onActivated: index => setup.setLanguage(model[index])
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: Theme.spaceSm

            AppText {
                role: "bodyStrong"
                text: "What matters more?"
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.spaceMd

                Repeater {
                    model: setup.qualities

                    AbstractButton {
                        id: option
                        required property string modelData
                        readonly property bool selected: setup.quality === modelData

                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        padding: Theme.spaceLg
                        onClicked: setup.setQuality(modelData)

                        background: Rectangle {
                            radius: Theme.radiusMd
                            color: option.selected ? Theme.bgSelected : Theme.bgInput
                            border.width: option.selected ? 2 : 1
                            border.color: option.selected ? Theme.accent : Theme.borderStrong
                        }
                        contentItem: ColumnLayout {
                            spacing: Theme.spaceXs

                            AppText {
                                role: "bodyStrong"
                                color: option.selected ? Theme.accent : Theme.textPrimary
                                text: wizard.qualityText[option.modelData][0]
                            }
                            AppText {
                                Layout.fillWidth: true
                                role: "caption"
                                color: Theme.textSecondary
                                wrapMode: Text.Wrap
                                text: wizard.qualityText[option.modelData][1]
                            }
                        }
                    }
                }
            }
        }

        AppText {
            Layout.fillWidth: true
            role: "caption"
            color: Theme.textTertiary
            wrapMode: Text.Wrap
            text: setup.download
        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: setup.installing
            spacing: Theme.spaceSm

            AppText {
                text: "Downloading " + setup.item
            }
            AppProgressBar {
                Layout.fillWidth: true
                value: setup.progress
            }
        }
        AppText {
            Layout.fillWidth: true
            visible: text !== ""
            role: "caption"
            color: Theme.danger
            wrapMode: Text.Wrap
            text: setup.message
        }

        AppButton {
            Layout.alignment: Qt.AlignRight
            kind: "primary"
            text: setup.installing ? "Downloading…" : "Download and start"
            onClicked: setup.install()
        }
    }
}
