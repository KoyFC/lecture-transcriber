import QtQuick
import QtQuick.Layouts

Window {
    width: 480
    height: 320
    visible: true
    title: "Lecture Transcriber"

    Text {
        anchors.fill: parent
        anchors.margins: 16
        wrapMode: Text.Wrap
        text: core.status
    }
}
