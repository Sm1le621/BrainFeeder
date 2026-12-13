import QtQuick

Rectangle {
    id: root
    property string kind: "info" // info | success | error

    function show(message, type) {
        label.text = message
        kind = type || "info"
        opacity = 1
        hideTimer.restart()
    }

    width: Math.min(label.implicitWidth + 40, parent.width - 80)
    height: label.implicitHeight + 22
    radius: 12
    color: kind === "error" ? "#2B1416" : "#1E1E26"
    opacity: 0
    visible: opacity > 0
    z: 1000

    Behavior on opacity { NumberAnimation { duration: 200 } }

    Rectangle {
        width: 4
        radius: 2
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 8 }
        color: root.kind === "error" ? Theme.danger : root.kind === "success" ? Theme.success : Theme.accent
    }

    Text {
        id: label
        anchors.centerIn: parent
        width: Math.min(implicitWidth, root.parent.width - 120)
        color: "white"
        font.pixelSize: Theme.fontBody
        wrapMode: Text.Wrap
    }

    MouseArea { anchors.fill: parent; onClicked: root.opacity = 0 }
    Timer { id: hideTimer; interval: root.kind === "error" ? 6000 : 3000; onTriggered: root.opacity = 0 }
}
