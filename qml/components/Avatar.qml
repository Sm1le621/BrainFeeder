import QtQuick

Rectangle {
    id: root
    property string name
    property int size: 34

    width: size
    height: size
    radius: size / 2
    gradient: Gradient {
        orientation: Gradient.Horizontal
        GradientStop { position: 0.0; color: "#7C6CF2" }
        GradientStop { position: 1.0; color: "#4FB3E8" }
    }

    Text {
        anchors.centerIn: parent
        visible: root.name !== ""
        text: root.name.length ? root.name.charAt(0).toUpperCase() : ""
        color: "white"
        font.pixelSize: root.size * 0.42
        font.weight: Font.DemiBold
    }

    Icon {
        anchors.centerIn: parent
        visible: root.name === ""
        name: "user"
        width: root.size * 0.55
        height: width
        opacity: 0.9
    }
}
