import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Page {
    id: page
    signal opened(string recordingId)
    title: "Recordings"

    ListView {
        anchors.fill: parent
        model: recordings
        clip: true

        Label {
            anchors.centerIn: parent
            visible: parent.count === 0
            text: "No recordings yet"
        }

        delegate: ItemDelegate {
            width: ListView.view.width
            onClicked: page.opened(model.id)
            contentItem: RowLayout {
                Label {
                    Layout.fillWidth: true
                    text: model.title
                    elide: Text.ElideRight
                }
                Label { text: model.created; opacity: 0.6 }
                Label { text: model.duration; opacity: 0.6 }
                Label { text: model.status; opacity: 0.6 }
            }
        }
    }
}
