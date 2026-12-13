import QtQuick
import QtQuick.Layouts
import QtQuick.Window

Item {
    id: root
    property string title
    readonly property var win: root.Window.window
    readonly property bool maximized: win && win.visibility === Window.Maximized

    implicitHeight: 46

    DragHandler {
        target: null
        onActiveChanged: if (active) root.win.startSystemMove()
    }
    TapHandler {
        onDoubleTapped: root.maximized ? root.win.showNormal() : root.win.showMaximized()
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
            onClicked: root.maximized ? root.win.showNormal() : root.win.showMaximized()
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
