import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Page {
    title: transcript.title

    ListView {
        anchors.fill: parent
        anchors.margins: 12
        model: transcript
        clip: true
        spacing: 8

        delegate: RowLayout {
            width: ListView.view.width
            spacing: 12
            Label {
                Layout.alignment: Qt.AlignTop
                text: model.time
                opacity: 0.6
            }
            TextEdit {
                Layout.fillWidth: true
                text: model.text
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                color: palette.windowText
            }
        }
    }
}
