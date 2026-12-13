import QtQuick
import QtQuick.Templates as T

T.MenuItem {
    id: control
    property string hint          // shortcut hint shown on the right, e.g. "Ctrl+C"
    property bool danger: false

    implicitWidth: Math.max(implicitBackgroundWidth + leftInset + rightInset,
                            implicitContentWidth + leftPadding + rightPadding)
    // Hidden items collapse so menus can adapt (e.g. read-only text)
    implicitHeight: visible ? Math.max(implicitBackgroundHeight + topInset + bottomInset,
                                       implicitContentHeight + topPadding + bottomPadding) : 0

    padding: 7
    leftPadding: 12
    rightPadding: 12
    hoverEnabled: true
    opacity: enabled ? 1 : 0.4

    contentItem: Item {
        implicitWidth: label.implicitWidth + (control.hint ? hintLabel.implicitWidth + 24 : 0)
        implicitHeight: label.implicitHeight
        Text {
            id: label
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            text: control.text
            font.pixelSize: 13
            color: control.danger ? "#E5484D" : "#1E1E26"
        }
        Text {
            id: hintLabel
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            text: control.hint
            font.pixelSize: 12
            color: "#9A9AA8"
        }
    }

    background: Rectangle {
        implicitWidth: 196
        implicitHeight: 32
        radius: 7
        color: !control.enabled ? "transparent"
             : control.down ? (control.danger ? "#FBDADA" : Qt.rgba(0, 0, 0, 0.08))
             : control.highlighted || control.hovered ? (control.danger ? "#FDECEC" : Qt.rgba(0, 0, 0, 0.045))
             : "transparent"
        Behavior on color { ColorAnimation { duration: 100 } }
    }
}
