import QtQuick
import QtQuick.Effects

// Light notification card that slides down from the top of the window.
Item {
    id: root
    property string kind: "info" // info | success | error
    readonly property color tone: kind === "error" ? Theme.danger : kind === "success" ? Theme.success : Theme.accent

    function show(message, type) {
        label.text = message
        kind = type || "info"
        shown = true
        hideTimer.restart()
    }

    property bool shown: false
    width: Math.min(card.implicitWidth, parent.width - 80)
    height: card.implicitHeight
    z: 1000
    visible: opacity > 0
    opacity: shown ? 1 : 0
    transform: Translate { y: root.shown ? 0 : -16; Behavior on y { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } } }
    Behavior on opacity { NumberAnimation { duration: 200 } }

    MultiEffect {
        source: card
        anchors.fill: card
        shadowEnabled: true
        shadowColor: Qt.rgba(0.2, 0.15, 0.45, 0.22)
        shadowBlur: 0.9
        shadowVerticalOffset: 6
    }

    Rectangle {
        id: card
        width: root.width
        implicitWidth: row.implicitWidth + 28
        implicitHeight: Math.max(row.implicitHeight + 22, 48)
        radius: 14
        color: Qt.rgba(1, 1, 1, 0.98)
        border.width: 1
        border.color: Qt.rgba(root.tone.r, root.tone.g, root.tone.b, 0.25)

        Row {
            id: row
            anchors.verticalCenter: parent.verticalCenter
            x: 14
            spacing: 12

            Rectangle {
                width: 24
                height: 24
                radius: 12
                anchors.verticalCenter: parent.verticalCenter
                color: Qt.rgba(root.tone.r, root.tone.g, root.tone.b, 0.13)
                Text {
                    anchors.centerIn: parent
                    text: root.kind === "error" ? "!" : root.kind === "success" ? "✓" : "i"
                    color: root.tone
                    font.pixelSize: 13
                    font.bold: true
                }
            }

            Text {
                id: label
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, root.parent ? root.parent.width - 170 : 480)
                color: Theme.text
                font.pixelSize: Theme.fontBody
                wrapMode: Text.Wrap
            }

            Text {
                text: "×"
                anchors.verticalCenter: parent.verticalCenter
                color: Theme.textFaint
                font.pixelSize: 18
                MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor; onClicked: root.shown = false }
            }
        }

        HoverHandler { id: hover; onHoveredChanged: hovered ? hideTimer.stop() : hideTimer.restart() }
    }

    Timer { id: hideTimer; interval: root.kind === "error" ? 6000 : 3200; onTriggered: root.shown = false }
}
