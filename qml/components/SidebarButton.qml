import QtQuick
import QtQuick.Controls

Rectangle {
    id: root
    property string icon
    property string text
    property bool active: false
    property bool collapsed: false
    signal clicked()

    height: 40
    radius: Theme.radiusMedium
    color: active ? Qt.rgba(1, 1, 1, 0.95) : area.pressed ? Theme.pressed : area.containsMouse ? Theme.hover : "transparent"
    border.width: active ? 1 : 0
    border.color: Theme.border

    Behavior on color { ColorAnimation { duration: Theme.animMs } }

    Row {
        anchors.verticalCenter: parent.verticalCenter
        x: root.collapsed ? (root.width - 20) / 2 : 12
        spacing: 12
        Icon {
            name: root.icon
            width: 20
            height: 20
            opacity: root.active ? 1 : 0.78
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            visible: !root.collapsed
            text: root.text
            color: Theme.text
            font.pixelSize: Theme.fontBody
            font.weight: root.active ? Font.DemiBold : Font.Normal
            elide: Text.ElideRight
            width: root.width - 56
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }

    ToolTip.visible: collapsed && area.containsMouse
    ToolTip.text: text
    ToolTip.delay: 300
}
