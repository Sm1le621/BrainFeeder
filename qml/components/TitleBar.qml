import QtQuick
import QtQuick.Layouts
import QtQuick.Window

Item {
    id: root
    property string title
    readonly property var win: root.Window.window
    readonly property bool maximized: win && win.maximized

    implicitHeight: 46

    DragHandler {
        id: drag
        target: null
        onActiveChanged: if (active) root.win.beginMove(drag.centroid.scenePressPosition)
    }
    TapHandler {
        onDoubleTapped: root.win.toggleMaximize()
    }

    Text {
        anchors.verticalCenter: parent.verticalCenter
        anchors.left: parent.left
        anchors.leftMargin: 20
        anchors.right: buttons.left
        anchors.rightMargin: 12
        text: root.title
        color: Theme.textMuted
        font.pixelSize: Theme.fontBody
        font.weight: Font.Medium
        elide: Text.ElideRight
    }

    Row {
        id: buttons
        anchors.right: parent.right
        anchors.rightMargin: 8
        anchors.verticalCenter: parent.verticalCenter
        spacing: 2

        IconButton {
            icon: "minimize"
            iconSize: 16
            tooltip: qsTr("Minimize")
            onClicked: root.win.showMinimized()
        }
        IconButton {
            icon: "maximize"
            iconSize: 14
            tooltip: root.maximized ? qsTr("Restore") : qsTr("Maximize")
            onClicked: root.win.toggleMaximize()
        }
        IconButton {
            icon: "close"
            iconSize: 16
            tooltip: qsTr("Close")
            danger: true
            onClicked: root.win.close()
        }
    }
}
