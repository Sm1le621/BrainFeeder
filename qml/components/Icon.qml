import QtQuick

// SVG icon recoloured for the current theme (image://icon provider, see bridge/icon_provider.py).
// Implicit size follows the explicit size, so Layouts can't feed back into sourceSize.
Item {
    id: root
    property string name
    property color color: Theme.icon
    width: 20
    height: 20
    implicitWidth: width
    implicitHeight: height

    Image {
        anchors.fill: parent
        source: root.name ? "image://icon/" + root.name + "/" + String(root.color).replace("#", "") : ""
        sourceSize: Qt.size(64, 64)
        fillMode: Image.PreserveAspectFit
        smooth: true
        mipmap: true
    }
}
