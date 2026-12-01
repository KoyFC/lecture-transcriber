import QtQuick

// Scrolls a Flickable with the mouse wheel and the touchpad as browsers do. Qt on Wayland reports
// every wheel as a touchpad, so both kinds of device are accepted. A wheel, high-resolution ones
// included, reports how far it turned in ``angleDelta`` (120 a notch) and the view glides ``step``
// pixels a notch, in proportion. A touchpad reports the phases of the gesture: the view follows
// ``pixelDelta`` while the fingers move and coasts on with their speed once they lift.
WheelHandler {
    id: wheel
    property Flickable view: null
    property real step: 132
    property real goal: 0
    property real speed: 0  // pixels per second the fingers last moved the view, up positive
    property real lastTime: 0

    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad

    onWheel: event => {
        if (!view)
            return
        view.cancelFlick()
        if (event.phase === Qt.NoScrollPhase)
            glideBy(event.angleDelta.y / 120 * step)
        else if (event.phase === Qt.ScrollEnd)
            coast()
        else
            follow(event.pixelDelta.y)
    }

    function bounded(y) {
        const top = view.originY - view.topMargin
        const bottom = Math.max(top, view.originY + view.contentHeight + view.bottomMargin - view.height)
        return Math.min(bottom, Math.max(top, y))
    }

    function glideBy(delta) {
        goal = bounded((glide.running ? goal : view.contentY) - delta)
        glide.stop()
        glide.to = goal
        glide.start()
    }

    function follow(delta) {
        glide.stop()
        view.contentY = bounded(view.contentY - delta)
        const now = Date.now()
        const seconds = Math.max(0.008, (now - lastTime) / 1000)
        speed = lastTime > 0 && now - lastTime < 100 ? 0.5 * speed + 0.5 * delta / seconds : 0
        lastTime = now
    }

    function coast() {
        lastTime = 0
        if (Math.abs(speed) > 100)
            view.flick(0, speed)
        speed = 0
    }

    property NumberAnimation glide: NumberAnimation {
        target: wheel.view
        property: "contentY"
        duration: 200
        easing.type: Easing.OutCubic
    }
}
