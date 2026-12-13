import QtQuick
import QtQuick.Controls

Rectangle {
    id: root
    property string icon
    property string tooltip
    property int iconSize: 18
    property color hoverColor: Theme.hover
    property bool danger: false
    signal clicked()

    width: 32
    height: 32
    radius: Theme.radiusSmall
    color: area.pressed ? Theme.pressed : area.containsMouse ? (danger ? Theme.dangerSoft : hoverColor) : "transparent"
    opacity: enabled ? 1 : 0.4

    Behavior on color { ColorAnimation { duration: Theme.animMs } }

    Icon {
        anchors.centerIn: parent
        name: root.icon
        width: root.iconSize
        height: root.iconSize
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }

    ToolTip.visible: tooltip !== "" && area.containsMouse
    ToolTip.text: tooltip
    ToolTip.delay: 500
}
