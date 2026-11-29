import QtQuick
import QtQuick.Layouts

Window {
    width: 480
    height: 320
    visible: true
    title: "Lecture Transcriber"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        Text {
            Layout.fillWidth: true
            Layout.fillHeight: true
            wrapMode: Text.Wrap
            text: bridge.status
        }

        Rectangle {
            Layout.preferredWidth: 180
            Layout.preferredHeight: 40
            radius: 8
            color: "#222222"

            Text {
                anchors.centerIn: parent
                color: "white"
                text: "Transcribe sample"
            }
            MouseArea {
                anchors.fill: parent
                onClicked: bridge.transcribeSample()
            }
        }
    }
}
