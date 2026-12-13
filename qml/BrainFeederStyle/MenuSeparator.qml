import QtQuick
import QtQuick.Templates as T

T.MenuSeparator {
    id: control
    implicitWidth: 188
    implicitHeight: visible ? 9 : 0
    padding: 0
    leftPadding: 8
    rightPadding: 8
    contentItem: Item {
        implicitHeight: 9
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width
            height: 1
            color: Qt.rgba(0, 0, 0, 0.07)
        }
    }
}
