import QtQuick
import QtQuick.Controls

// kind: "primary" | "secondary" | "danger" | "ghost"
Button {
    id: root
    property string kind: "secondary"
    property string iconName: ""

    implicitHeight: 36
    leftPadding: iconName ? 12 : 16
    rightPadding: 16
    font.pixelSize: Theme.fontBody
    font.weight: kind === "primary" ? Font.DemiBold : Font.Medium
    hoverEnabled: true
    opacity: enabled ? 1 : 0.45

    contentItem: Row {
        spacing: 8
        Icon {
            visible: root.iconName !== ""
            name: root.iconName
            width: 16
            height: 16
            anchors.verticalCenter: parent.verticalCenter
            opacity: root.kind === "primary" ? 0 : 1
        }
        Text {
            text: root.text
            font: root.font
            color: root.kind === "primary" ? "white" : root.kind === "danger" ? Theme.danger : Theme.text
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    background: Rectangle {
        radius: Theme.radiusMedium
        color: {
            if (root.kind === "primary")
                return root.down ? Qt.darker(Theme.accent, 1.15) : root.hovered ? Theme.accentHover : Theme.accent
            if (root.kind === "danger")
                return root.down ? Qt.darker(Theme.dangerSoft, 1.05) : root.hovered ? Theme.dangerSoft : Qt.rgba(1, 1, 1, 0.7)
            if (root.kind === "ghost")
                return root.down ? Theme.pressed : root.hovered ? Theme.hover : "transparent"
            return root.down ? Theme.pressed : root.hovered ? Qt.rgba(1, 1, 1, 1) : Qt.rgba(1, 1, 1, 0.75)
        }
        border.width: root.kind === "primary" || root.kind === "ghost" ? 0 : 1
        border.color: root.kind === "danger" ? Qt.rgba(0.9, 0.28, 0.3, 0.35) : Theme.border
        Behavior on color { ColorAnimation { duration: Theme.animMs } }
    }
}
