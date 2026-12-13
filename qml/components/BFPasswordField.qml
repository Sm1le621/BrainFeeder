import QtQuick

// Text field with a show/hide ("eye") toggle for passwords and API keys.
BFTextField {
    id: root
    property bool revealed: false

    echoMode: revealed ? TextInput.Normal : TextInput.Password
    rightPadding: 44

    IconButton {
        anchors.right: parent.right
        anchors.rightMargin: 4
        anchors.verticalCenter: parent.verticalCenter
        icon: root.revealed ? "eye-off" : "eye"
        iconSize: 17
        tooltip: root.revealed ? qsTr("Hide") : qsTr("Show")
        onClicked: root.revealed = !root.revealed
    }
}
