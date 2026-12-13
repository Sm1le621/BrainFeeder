import QtQuick

// SVG icon. Implicit size follows the explicit size, so Layouts can't feed back into sourceSize.
Item {
    property string name
    width: 20
    height: 20
    implicitWidth: width
    implicitHeight: height

    Image {
        anchors.fill: parent
        source: parent.name ? Qt.resolvedUrl("../icons/" + parent.name + ".svg") : ""
        sourceSize: Qt.size(64, 64)
        fillMode: Image.PreserveAspectFit
        smooth: true
        mipmap: true
    }
}
