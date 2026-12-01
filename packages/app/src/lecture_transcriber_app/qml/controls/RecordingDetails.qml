import QtQuick
import QtQuick.Layouts
import "../theme"

// What tells recordings with the same title apart: subject, date and length.
RowLayout {
    property var recording: ({ subjectColor: "", subjectName: "", created: "", duration: "" })

    spacing: Theme.spaceSm

    SubjectDot {
        subjectColor: recording.subjectColor
    }
    AppText {
        role: "caption"
        color: Theme.textSecondary
        text: recording.subjectName || "No subject"
    }
    AppText {
        role: "caption"
        color: Theme.textTertiary
        text: "·  " + recording.created + "  ·  " + recording.duration
    }
}
