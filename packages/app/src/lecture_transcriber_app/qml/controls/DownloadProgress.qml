import QtQuick
import QtQuick.Layouts
import "../theme"

// How far the download the settings started is: what is downloaded, the percentage and a bar.
ColumnLayout {
    Layout.preferredWidth: 200
    spacing: Theme.spaceXs

    AppText {
        Layout.fillWidth: true
        role: "caption"
        color: Theme.textSecondary
        horizontalAlignment: Text.AlignRight
        elide: Text.ElideRight
        text: settings.downloadLabel
    }
    AppProgressBar {
        Layout.fillWidth: true
        indeterminate: settings.progress < 0
        value: Math.max(0, settings.progress)
    }
}
