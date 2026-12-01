import QtQuick

// Scrolls a Flickable with the mouse wheel and the touchpad at a normal speed (the default
// is slow). A notch of the wheel moves ``step`` pixels; a touchpad moves as the fingers do.
WheelHandler {
    id: wheel
    property Flickable view: null
    property real step: 120

    onWheel: event => {
        if (!view)
            return
        const delta = event.pixelDelta.y !== 0 ? event.pixelDelta.y : event.angleDelta.y / 120 * step
        const top = view.originY - view.topMargin
        const bottom = Math.max(top, view.originY + view.contentHeight + view.bottomMargin - view.height)
        view.cancelFlick()
        view.contentY = Math.min(bottom, Math.max(top, view.contentY - delta))
    }
}
