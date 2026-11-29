import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: wizard
    modal: true
    closePolicy: Popup.NoAutoClose
    anchors.centerIn: Overlay.overlay
    width: Math.min(480, Overlay.overlay.width - 32)
    padding: 20
    visible: setup.needed

    ColumnLayout {
        anchors.fill: parent
        spacing: 12
        enabled: !setup.installing

        Label {
            text: "Set up Lecture Transcriber"
            font.bold: true
            font.pixelSize: 18
        }

        Label { text: "Language of your lectures" }
        ComboBox {
            Layout.fillWidth: true
            model: setup.languages
            currentIndex: model.indexOf(setup.language)
            onActivated: index => setup.setLanguage(model[index])
        }

        Label { text: "What matters more?" }
        Repeater {
            model: setup.qualities
            RadioButton {
                required property string modelData
                text: modelData === "fast" ? "Speed (any computer)"
                    : modelData === "balanced" ? "Balance"
                    : "Accuracy (needs a dedicated GPU)"
                checked: setup.quality === modelData
                onClicked: setup.setQuality(modelData)
            }
        }

        Label {
            text: setup.download
            opacity: 0.7
        }

        ProgressBar {
            Layout.fillWidth: true
            visible: setup.installing
            value: setup.progress
        }
        Label {
            visible: setup.installing
            text: "Downloading " + setup.item
        }
        Label {
            Layout.fillWidth: true
            text: setup.message
            color: "firebrick"
            wrapMode: Text.Wrap
        }

        Button {
            Layout.alignment: Qt.AlignRight
            text: "Download and start"
            onClicked: setup.install()
        }
    }
}
