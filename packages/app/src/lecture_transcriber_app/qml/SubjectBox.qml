import QtQuick.Controls

// Picks a subject; the first choice (id "") is named by emptyName.
ComboBox {
    id: box
    property string emptyName: "No subject"
    property string subjectId: ""
    signal picked(string id)

    model: [{ id: "", name: emptyName }].concat(subjects.items)
    textRole: "name"
    currentIndex: Math.max(0, model.findIndex(s => s.id === subjectId))
    onActivated: index => picked(model[index].id)
}
