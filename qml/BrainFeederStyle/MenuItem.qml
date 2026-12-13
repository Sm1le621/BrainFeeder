import QtQuick
import QtQuick.Templates as T

T.MenuItem {
    id: control

    implicitWidth: Math.max(implicitBackgroundWidth + leftInset + rightInset,
                            implicitContentWidth + leftPadding + rightPadding)
    implicitHeight: Math.max(implicitBackgroundHeight + topInset + bottomInset,
                             implicitContentHeight + topPadding + bottomPadding)

    padding: 8
    leftPadding: 12
    rightPadding: 12
    hoverEnabled: true

    contentItem: Text {
        text: control.text
        font.pixelSize: 14
        color: "#1E1E26"
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }

    background: Rectangle {
        implicitWidth: 188
        implicitHeight: 36
        radius: 8
        color: control.down ? Qt.rgba(0, 0, 0, 0.08) : control.highlighted || control.hovered ? Qt.rgba(0, 0, 0, 0.045) : "transparent"
    }
}
