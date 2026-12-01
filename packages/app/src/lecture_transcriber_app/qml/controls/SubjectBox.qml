// Picks a subject; the first choice (id "") is named by emptyName.
AppComboBox {
    id: box
    property string emptyName: "No subject"
    property string subjectId: ""
    property bool withUnassigned: false  // also offer the recordings that have no subject
    signal picked(string id)

    model: [{ id: "", name: emptyName }]
        .concat(withUnassigned ? [{ id: "__none__", name: "No subject" }] : [])
        .concat(subjects.items)
    textRole: "name"
    currentIndex: Math.max(0, model.findIndex(s => s.id === subjectId))
    onActivated: index => picked(model[index].id)
}
