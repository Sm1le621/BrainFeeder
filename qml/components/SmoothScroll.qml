import QtQuick

// Smooth mouse-wheel scrolling for a Flickable/ListView/GridView.
// Declare inside the view:  SmoothScroll {}   (it targets its parent by default)
// Touchpad (pixel) deltas are applied directly, mouse-wheel notches are animated.
WheelHandler {
    id: root
    // Children declared inside a ListView/Flickable are re-parented to its contentItem,
    // so the Flickable itself is usually parent.parent.
    property Flickable flickable: parent instanceof Flickable ? parent
                                : parent && parent.parent instanceof Flickable ? parent.parent : null
    property int duration: 320
    property real stepPx: 110          // pixels per wheel notch
    signal wheelMoved(real delta)       // > 0 = scrolling up
    signal scrollFinished()

    target: null
    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
    orientation: Qt.Vertical

    // angleY: wheel angle delta (120 per notch); pixelY: high-resolution touchpad delta
    function scrollBy(angleY, pixelY) {
        const f = flickable
        if (!f)
            return false
        const delta = pixelY !== 0 ? pixelY : angleY / 120 * stepPx
        if (delta === 0)
            return false
        const minY = f.originY - f.topMargin
        const maxY = Math.max(minY, f.originY + f.contentHeight - f.height + f.bottomMargin)
        root.wheelMoved(delta)
        const base = anim.running ? anim.to : f.contentY
        const targetY = Math.max(minY, Math.min(maxY, base - delta))
        if (pixelY !== 0) {
            anim.stop()
            f.contentY = targetY
            root.scrollFinished()
        } else {
            anim.from = f.contentY
            anim.to = targetY
            anim.restart()
        }
        return true
    }

    onWheel: event => { if (scrollBy(event.angleDelta.y, event.pixelDelta.y)) event.accepted = true }

    property NumberAnimation anim: NumberAnimation {
        target: root.flickable
        property: "contentY"
        duration: root.duration
        easing.type: Easing.OutCubic
        onFinished: root.scrollFinished()
    }
}
