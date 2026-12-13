import QtQuick

// Small themed loading spinner (an accent arc rotating on a faint ring).
Item {
    id: root
    property int size: 20
    property bool running: true
    property color color: Theme.accent

    width: size
    height: size
    implicitWidth: size
    implicitHeight: size
    visible: running

    Canvas {
        id: canvas
        anchors.fill: parent
        onPaint: {
            const ctx = getContext("2d")
            const r = width / 2 - 2
            ctx.reset()
            ctx.lineWidth = 2.5
            ctx.lineCap = "round"
            ctx.strokeStyle = Qt.rgba(root.color.r, root.color.g, root.color.b, 0.18)
            ctx.beginPath()
            ctx.arc(width / 2, height / 2, r, 0, Math.PI * 2)
            ctx.stroke()
            ctx.strokeStyle = root.color
            ctx.beginPath()
            ctx.arc(width / 2, height / 2, r, -Math.PI / 2, Math.PI / 3)
            ctx.stroke()
        }
        RotationAnimator on rotation {
            from: 0
            to: 360
            duration: 900
            loops: Animation.Infinite
            running: root.running && root.visible
        }
    }
}
