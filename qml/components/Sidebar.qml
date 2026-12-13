import QtQuick
import QtQuick.Layouts
import QtQuick.Window

Rectangle {
    id: root
    property int currentIndex: 0
    property bool collapsed: false
    property real surfaceAlpha: 0.85
    signal selected(int index)
    signal profileClicked()

    radius: 12
    color: Qt.rgba(1, 1, 1, surfaceAlpha)
    border.width: 1
    border.color: Qt.rgba(1, 1, 1, 0.6)

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 10
        spacing: 4

        // Header: logo, app name, collapse toggle. Also a drag area for the window.
        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: root.collapsed ? 84 : 44

            DragHandler {
                target: null
                onActiveChanged: if (active) root.Window.window.startSystemMove()
            }

            Row {
                visible: !root.collapsed
                anchors.verticalCenter: parent.verticalCenter
                x: 6
                spacing: 10
                Image {
                    source: Qt.resolvedUrl("../icons/app.svg")
                    sourceSize: Qt.size(56, 56)
                    width: 28
                    height: 28
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    text: "BrainFeeder"
                    font.pixelSize: 16
                    font.weight: Font.DemiBold
                    color: Theme.text
                    anchors.verticalCenter: parent.verticalCenter
                }
            }

            Image {
                visible: root.collapsed
                source: Qt.resolvedUrl("../icons/app.svg")
                sourceSize: Qt.size(56, 56)
                width: 28
                height: 28
                anchors.horizontalCenter: parent.horizontalCenter
                y: 6
            }

            IconButton {
                icon: "sidebar"
                tooltip: root.collapsed ? qsTr("Expand sidebar") : qsTr("Collapse sidebar")
                anchors.right: root.collapsed ? undefined : parent.right
                anchors.horizontalCenter: root.collapsed ? parent.horizontalCenter : undefined
                anchors.verticalCenter: root.collapsed ? undefined : parent.verticalCenter
                y: root.collapsed ? 44 : 0
                onClicked: root.collapsed = !root.collapsed
            }
        }

        Item { Layout.preferredHeight: 6 }

        SidebarButton {
            Layout.fillWidth: true
            icon: "chat"
            text: qsTr("Chat")
            collapsed: root.collapsed
            active: root.currentIndex === 0
            onClicked: root.selected(0)
        }
        SidebarButton {
            Layout.fillWidth: true
            icon: "skills"
            text: qsTr("Skills")
            collapsed: root.collapsed
            active: root.currentIndex === 1
            onClicked: root.selected(1)
        }
        SidebarButton {
            Layout.fillWidth: true
            icon: "materials"
            text: qsTr("Additional Materials")
            collapsed: root.collapsed
            active: root.currentIndex === 2
            onClicked: root.selected(2)
        }
        SidebarButton {
            Layout.fillWidth: true
            icon: "agent"
            text: qsTr("Agent")
            collapsed: root.collapsed
            active: root.currentIndex === 3
            onClicked: root.selected(3)
        }

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            DragHandler {
                target: null
                onActiveChanged: if (active) root.Window.window.startSystemMove()
            }
        }

        SidebarButton {
            Layout.fillWidth: true
            icon: "settings"
            text: qsTr("Settings")
            collapsed: root.collapsed
            active: root.currentIndex === 4
            onClicked: root.selected(4)
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            Layout.topMargin: 4
            Layout.bottomMargin: 4
            color: Theme.border
        }

        ProfileCard {
            Layout.fillWidth: true
            collapsed: root.collapsed
            onClicked: root.profileClicked()
        }
    }
}
