import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Page {
    title: "Settings"
    Component.onCompleted: settings.load()

    GridLayout {
        anchors.margins: 16
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        columns: 2
        columnSpacing: 16
        rowSpacing: 12

        Label { text: "Microphone" }
        ComboBox {
            Layout.fillWidth: true
            model: settings.microphones
            currentIndex: Math.max(0, model.indexOf(settings.values.microphone))
            onActivated: index => settings.choose("microphone", index === 0 ? null : model[index])
        }

        Label { text: "Language" }
        ComboBox {
            Layout.fillWidth: true
            model: settings.languages
            currentIndex: Math.max(0, model.indexOf(settings.values.language))
            onActivated: index => settings.choose("language", model[index])
        }

        Label { text: "Model" }
        ComboBox {
            Layout.fillWidth: true
            enabled: settings.installing === ""
            model: settings.models
            textRole: "label"
            valueRole: "name"
            currentIndex: indexOfValue(settings.values.model)
            onActivated: index => settings.chooseModel(model[index].name)
        }

        Label { text: "Device" }
        ComboBox {
            Layout.fillWidth: true
            model: settings.devices
            currentIndex: Math.max(0, model.indexOf(settings.values.device))
            onActivated: index => settings.choose("device", model[index])
        }

        ColumnLayout {
            Layout.columnSpan: 2
            Layout.fillWidth: true
            visible: settings.engines.length > 0

            Label {
                text: "Extra engines"
                font.bold: true
            }
            Repeater {
                model: settings.engines
                RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    Label {
                        Layout.fillWidth: true
                        text: modelData.label
                    }
                    Button {
                        enabled: settings.installing === ""
                        text: modelData.installed ? "Remove" : "Download"
                        onClicked: modelData.installed
                            ? settings.removeEngine(modelData.variant)
                            : settings.installEngine(modelData.variant)
                    }
                }
            }
        }

        CheckBox {
            Layout.columnSpan: 2
            text: "Show subject colors"
            checked: settings.values.subject_colors !== false
            onToggled: settings.choose("subject_colors", checked)
        }

        ProgressBar {
            Layout.columnSpan: 2
            Layout.fillWidth: true
            visible: settings.installing !== ""
            value: settings.progress
        }

        Label {
            Layout.columnSpan: 2
            Layout.fillWidth: true
            text: settings.message
            color: "firebrick"
            wrapMode: Text.Wrap
        }
    }
}
