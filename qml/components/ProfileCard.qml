import QtQuick
import QtQuick.Controls

Rectangle {
    id: root
    property bool collapsed: false
    signal clicked()

    height: 54
    radius: Theme.radiusMedium
    color: area.pressed ? Theme.pressed : area.containsMouse ? Theme.hover : "transparent"
    Behavior on color { ColorAnimation { duration: Theme.animMs } }

    Row {
        anchors.verticalCenter: parent.verticalCenter
        x: root.collapsed ? (root.width - avatar.width) / 2 : 8
        spacing: 10

        Avatar {
            id: avatar
            name: auth.isGuest ? "" : auth.nickname
            anchors.verticalCenter: parent.verticalCenter
        }

        Column {
            visible: !root.collapsed
            anchors.verticalCenter: parent.verticalCenter
            width: root.width - avatar.width - 30
            spacing: 1
            Text {
                width: parent.width
                text: auth.isGuest ? qsTr("Guest") : auth.loggedIn ? auth.nickname : qsTr("Sign in")
                color: Theme.text
                font.pixelSize: Theme.fontBody
                font.weight: Font.DemiBold
                elide: Text.ElideRight
            }
            Text {
                width: parent.width
                text: auth.isGuest ? qsTr("Offline, on this device") : auth.loggedIn ? auth.email : qsTr("or create an account")
                color: Theme.textMuted
                font.pixelSize: Theme.fontSmall
                elide: Text.ElideRight
            }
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
    ToolTip.text: auth.isGuest ? qsTr("Guest") : auth.loggedIn ? auth.nickname : qsTr("Sign in")
}
