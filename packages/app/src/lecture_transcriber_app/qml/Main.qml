import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "theme"
import "controls"
import "pages"
import "recording"

ApplicationWindow {
    id: window
    property string section: "home"
    readonly property string error: actions.message || recorder.message

    width: 1100
    height: 720
    minimumWidth: 860
    minimumHeight: 600
    visible: true
    title: "Lecture Transcriber"
    color: Theme.bgApp

    // The default parts of the controls (menus, popups, dialogs, scroll bars) read the palette.
    palette {
        window: Theme.bgApp
        windowText: Theme.textPrimary
        base: Theme.bgInput
        text: Theme.textPrimary
        button: Theme.bgInput
        buttonText: Theme.textPrimary
        highlight: Theme.accent
        highlightedText: Theme.textOnAccent
        placeholderText: Theme.textTertiary
        mid: Theme.borderStrong
        light: Theme.bgSurface
        dark: Theme.borderStrong
        toolTipBase: Theme.bgApp
        toolTipText: Theme.textPrimary
    }

    Binding {
        target: Theme
        property: "mode"
        value: settings.values.appearance || "system"
    }

    Binding {
        target: Theme
        property: "scrollSpeed"
        value: settings.values.scroll_speed || "normal"
    }

    // The settings are needed here, not only in the Settings page: they hold the appearance.
    Connections {
        target: core
        function onReady() {
            settings.load()
        }
    }

    function show(name) {
        section = name
        const pages = { home: homePage, live: livePage, recordings: recordingsPage, queue: queuePage, subjects: subjectsPage, models: modelsPage, settings: settingsPage }
        stack.replace(null, pages[name], {}, StackView.Immediate)
    }

    function openRecording(recordingId, start) {
        transcript.open(recordingId, start)
        stack.push(transcriptPage)
    }

    Component {
        id: homePage
        HomePage {
            onOpened: (recordingId, start) => window.openRecording(recordingId, start)
            onQueueRequested: window.show("queue")
            onRecordingsRequested: window.show("recordings")
        }
    }
    Component {
        id: livePage
        LivePage {}
    }
    Component {
        id: recordingsPage
        RecordingsPage {
            onOpened: (recordingId, start) => window.openRecording(recordingId, start)
        }
    }
    Component {
        id: transcriptPage
        TranscriptPage {
            onBack: stack.pop()
        }
    }
    Component {
        id: queuePage
        QueuePage {
            onOpened: (recordingId, start) => window.openRecording(recordingId, start)
            onRecordingsRequested: window.show("recordings")
        }
    }
    Component {
        id: subjectsPage
        SubjectsPage {}
    }
    Component {
        id: modelsPage
        ModelsPage {
            onSettingsRequested: window.show("settings")
        }
    }
    Component {
        id: settingsPage
        SettingsPage {}
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Rectangle {
                Layout.preferredWidth: 220
                Layout.fillHeight: true
                color: Theme.bgSidebar

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: Theme.spaceLg
                    spacing: Theme.spaceXs

                    RowLayout {
                        Layout.fillWidth: true
                        Layout.leftMargin: Theme.spaceSm
                        Layout.bottomMargin: Theme.spaceXl
                        spacing: Theme.spaceMd

                        Rectangle {
                            Layout.preferredWidth: 32
                            Layout.preferredHeight: 32
                            radius: Theme.radiusMd
                            color: Theme.accent

                            Icon {
                                anchors.centerIn: parent
                                glyph: "mic"
                                color: Theme.textOnAccent
                            }
                        }
                        AppText {
                            Layout.fillWidth: true
                            role: "bodyStrong"
                            text: "Lecture Transcriber"
                            elide: Text.ElideRight
                        }
                    }

                    NavItem {
                        Layout.fillWidth: true
                        glyph: "home"
                        text: "Home"
                        current: window.section === "home"
                        onClicked: window.show("home")
                    }
                    NavItem {
                        Layout.fillWidth: true
                        glyph: "mic"
                        text: "Live"
                        alert: recorder.recording
                        current: window.section === "live"
                        onClicked: window.show("live")
                    }
                    NavItem {
                        Layout.fillWidth: true
                        glyph: "file"
                        text: "Recordings"
                        current: window.section === "recordings"
                        onClicked: window.show("recordings")
                    }
                    NavItem {
                        Layout.fillWidth: true
                        glyph: "tag"
                        text: "Subjects"
                        current: window.section === "subjects"
                        onClicked: window.show("subjects")
                    }
                    NavItem {
                        Layout.fillWidth: true
                        glyph: "box"
                        text: "Models"
                        current: window.section === "models"
                        onClicked: window.show("models")
                    }
                    NavItem {
                        Layout.fillWidth: true
                        glyph: "sliders"
                        text: "Settings"
                        current: window.section === "settings"
                        onClicked: window.show("settings")
                    }
                    Item { Layout.fillHeight: true }

                    // Always shown, also when the queue is empty; opens the Queue.
                    AbstractButton {
                        id: queueBlock
                        Layout.fillWidth: true
                        padding: Theme.spaceMd
                        onClicked: window.show("queue")
                        HoverHandler { cursorShape: Qt.PointingHandCursor }

                        contentItem: ColumnLayout {
                            spacing: Theme.spaceSm

                            RowLayout {
                                spacing: Theme.spaceSm

                                Icon {
                                    glyph: "queue"
                                    size: 16
                                    color: window.section === "queue" ? Theme.accent : Theme.textSecondary
                                }
                                AppText {
                                    Layout.fillWidth: true
                                    role: "captionStrong"
                                    text: queue.label
                                    color: window.section === "queue" ? Theme.accent : Theme.textSecondary
                                }
                            }
                            AppProgressBar {
                                Layout.fillWidth: true
                                visible: queue.active
                                indeterminate: queue.progress < 0
                                value: queue.progress
                            }
                        }
                        background: Rectangle {
                            radius: Theme.radiusMd
                            color: window.section === "queue" ? Theme.bgSelected
                                : queueBlock.hovered ? Theme.bgSurfaceHover : "transparent"
                        }
                    }
                }
            }

            Rectangle {
                Layout.preferredWidth: 1
                Layout.fillHeight: true
                color: Theme.borderDefault
            }

            StackView {
                id: stack
                clip: true
                Layout.fillWidth: true
                Layout.fillHeight: true
                initialItem: homePage
            }
        }

        RecorderBar {
            Layout.fillWidth: true
            showLive: window.section !== "live"
        }

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 32
            color: Theme.bgSidebar

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: Theme.spaceLg
                anchors.rightMargin: Theme.spaceLg

                AppText {
                    Layout.fillWidth: true
                    role: "caption"
                    elide: Text.ElideRight
                    text: window.error || settings.downloadLabel || core.status
                    color: window.error ? Theme.danger : Theme.textTertiary
                }
                RowLayout {
                    visible: recorder.recording
                    spacing: Theme.spaceSm

                    Rectangle {
                        Layout.preferredWidth: 8
                        Layout.preferredHeight: 8
                        radius: 4
                        color: Theme.record
                        SequentialAnimation on opacity {
                            loops: Animation.Infinite
                            running: recorder.recording && !recorder.stopping
                            NumberAnimation { to: 0.3; duration: 600 }
                            NumberAnimation { to: 1; duration: 600 }
                        }
                    }
                    AppText {
                        role: "captionStrong"
                        color: Theme.record
                        text: "REC"
                    }
                    RecordingClock {
                        role: "caption"
                        color: Theme.textSecondary
                    }
                }
                AppText {
                    role: "caption"
                    color: Theme.textTertiary
                    text: recorder.engineState
                }
            }
        }
    }

    // A red frame on every page while recording.
    Rectangle {
        anchors.fill: parent
        z: 1000
        color: "transparent"
        border.width: 3
        border.color: Theme.record
        visible: recorder.recording
    }

    // Asked when a recording is saved: its name, and whether to transcribe it now.
    AppDialog {
        id: savedDialog
        property string recordingId: ""
        property string recordingTitle: ""

        title: "Recording saved"
        standardButtons: Dialog.Yes | Dialog.No
        closePolicy: Popup.CloseOnEscape
        Component.onCompleted: {
            standardButton(Dialog.Yes).text = "Add to queue"
            standardButton(Dialog.No).text = "Keep for later"
        }
        onAboutToShow: nameField.text = recordingTitle
        onOpened: {
            nameField.forceActiveFocus()
            nameField.selectAll()
        }
        onAccepted: {
            save()
            queue.add(recordingId)
        }
        onRejected: save()

        function save() {
            const name = nameField.text.trim()
            if (name !== "" && name !== recordingTitle)
                actions.renameRecording(recordingId, name)
        }

        ColumnLayout {
            width: parent.width
            spacing: Theme.spaceMd

            AppText {
                Layout.fillWidth: true
                color: Theme.textSecondary
                wrapMode: Text.Wrap
                text: "Name it, and choose whether to transcribe it now. If not, it stays in \"To transcribe\"."
            }
            AppTextField {
                id: nameField
                Layout.fillWidth: true
                onAccepted: savedDialog.accept()
            }
        }
    }

    Connections {
        target: recorder
        function onFinished(id, title) {
            savedDialog.recordingId = id
            savedDialog.recordingTitle = title
            savedDialog.open()
        }
    }

    SetupWizard {}
}
