import QtQuick

// Scrolls a Flickable with the mouse wheel and the touchpad like the system does: a notch of the
// wheel moves ``step`` pixels, a touchpad ``touchpadFactor`` times what the fingers move, and
// the view glides to its place instead of jumping.
WheelHandler {
    id: wheel
    property Flickable view: null
    property real step: 160
    property real touchpadFactor: 1.5
    property real goal: 0

    onWheel: event => {
        if (!view)
            return
        const delta = event.pixelDelta.y !== 0 ? event.pixelDelta.y * touchpadFactor
            : event.angleDelta.y / 120 * step
        const top = view.originY - view.topMargin
        const bottom = Math.max(top, view.originY + view.contentHeight + view.bottomMargin - view.height)
        view.cancelFlick()
        goal = Math.min(bottom, Math.max(top, (glide.running ? goal : view.contentY) - delta))
        glide.stop()
        glide.to = goal
        glide.start()
    }

    property NumberAnimation glide: NumberAnimation {
        target: wheel.view
        property: "contentY"
        duration: 140
        easing.type: Easing.OutCubic
    }
}
