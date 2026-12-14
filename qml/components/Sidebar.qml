import QtQuick
import QtQuick.Controls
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
    color: Theme.alpha(Theme.sidebarTint, surfaceAlpha)
    border.width: 1
    border.color: Theme.sidebarEdge

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 10
        spacing: 4

        // Header: logo, app name, collapse toggle. Also a drag area for the window.
        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: 44

            DragHandler {
                id: headerDrag
                target: null
                onActiveChanged: if (active) root.Window.window.beginMove(headerDrag.centroid.scenePressPosition)
            }

            // Expanded: logo + name on the left, collapse button on the right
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

            IconButton {
                visible: !root.collapsed
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                icon: "sidebar"
                tooltip: qsTr("Collapse sidebar")
                onClicked: root.collapsed = true
            }

            // Collapsed: a single button — shows the logo, turns into "expand" on hover
            Rectangle {
                id: expandBtn
                visible: root.collapsed
                anchors.centerIn: parent
                width: 40
                height: 40
                radius: Theme.radiusMedium
                color: expandArea.pressed ? Theme.pressed : expandArea.containsMouse ? Theme.hover : "transparent"
                Behavior on color { ColorAnimation { duration: Theme.animMs } }

                Image {
                    anchors.centerIn: parent
                    source: Qt.resolvedUrl("../icons/app.svg")
                    sourceSize: Qt.size(56, 56)
                    width: 28
                    height: 28
                    opacity: expandArea.containsMouse ? 0 : 1
                    scale: expandArea.containsMouse ? 0.8 : 1
                    Behavior on opacity { NumberAnimation { duration: 140 } }
                    Behavior on scale { NumberAnimation { duration: 140 } }
                }
                Icon {
                    anchors.centerIn: parent
                    name: "sidebar"
                    width: 20
                    height: 20
                    opacity: expandArea.containsMouse ? 1 : 0
                    scale: expandArea.containsMouse ? 1 : 0.8
                    Behavior on opacity { NumberAnimation { duration: 140 } }
                    Behavior on scale { NumberAnimation { duration: 140 } }
                }
                MouseArea {
                    id: expandArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.collapsed = false
                }
                ToolTip.visible: expandArea.containsMouse
                ToolTip.text: qsTr("Expand sidebar")
                ToolTip.delay: 400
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
            objectName: "simulationsButton"
            Layout.fillWidth: true
            icon: "sim"
            text: qsTr("Simulations")
            collapsed: root.collapsed
            active: root.currentIndex === 5
            onClicked: root.selected(5)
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
                id: spaceDrag
                target: null
                onActiveChanged: if (active) root.Window.window.beginMove(spaceDrag.centroid.scenePressPosition)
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
            objectName: "profileCard"
            Layout.fillWidth: true
            collapsed: root.collapsed
            onClicked: root.profileClicked()
        }
    }
}
