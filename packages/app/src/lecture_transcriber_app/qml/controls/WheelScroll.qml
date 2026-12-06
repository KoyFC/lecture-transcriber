import QtQuick
import "../theme"

// Scrolls a Flickable with the mouse wheel and the touchpad as browsers do. Qt on Wayland reports
// every wheel as a touchpad, so both kinds of device are accepted. A wheel, high-resolution ones
// included, reports how far it turned in ``angleDelta`` (120 a notch) and the view glides ``step``
// pixels a notch, in proportion. A touchpad reports the phases of the gesture: the view follows
// the fingers, ``Theme.touchpadFactor`` times as far as they move (the speed set in Settings), and
// coasts on with their speed once they lift. A touchpad that sends no phases, only pixels, moves
// the view by the same distance with a glide.
WheelHandler {
    id: wheel
    property Flickable view: null
    property real step: 132
    property real goal: 0
    property real speed: 0  // pixels per second the fingers last moved the view, up positive
    property real lastTime: 0

    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad

    property real friction: 2500  // pixels per second squared: how fast a coast slows down

    onWheel: event => {
        if (!view)
            return
        if (settings.debugWheel)
            console.log("wheel", event.phase, event.pixelDelta.y, event.angleDelta.y)
        view.cancelFlick()
        if (event.phase === Qt.ScrollEnd)
            coast()
        else if (event.phase !== Qt.NoScrollPhase)
            follow(fingerDelta(event) * Theme.touchpadFactor)
        else if (event.angleDelta.y !== 0)
            glideBy(event.angleDelta.y / 120 * step)
        else
            glideBy(event.pixelDelta.y * Theme.touchpadFactor)
    }

    // How far the fingers moved, in pixels; some systems only say it as an angle (15 pixels a notch).
    function fingerDelta(event) {
        return event.pixelDelta.y !== 0 ? event.pixelDelta.y : event.angleDelta.y / 8
    }

    function bounded(y) {
        const top = view.originY - view.topMargin
        const bottom = Math.max(top, view.originY + view.contentHeight + view.bottomMargin - view.height)
        return Math.min(bottom, Math.max(top, y))
    }

    function glideBy(delta) {
        goal = bounded((glide.running ? goal : view.contentY) - delta)
        glide.stop()
        glide.duration = 200
        glide.easing.type = Easing.OutCubic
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
        if (Math.abs(speed) > 100) {
            // Our own coast: the Flickable would cap its speed and stop it with its own friction.
            const seconds = Math.abs(speed) / friction
            goal = bounded(view.contentY - speed * seconds / 2)
            glide.stop()
            glide.duration = seconds * 1000
            glide.easing.type = Easing.OutQuad
            glide.to = goal
            glide.start()
        }
        speed = 0
    }

    property NumberAnimation glide: NumberAnimation {
        target: wheel.view
        property: "contentY"
        duration: 200
        easing.type: Easing.OutCubic
    }
}
