import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// Built-in simulations: open one next to the current chat.
Item {
    id: page
    signal opened()
    readonly property string lang: settings.language

    function subjectName(s) {
        switch (s) {
        case "physics": return qsTr("Physics")
        case "astronomy": return qsTr("Astronomy")
        case "electronics": return qsTr("Electronics")
        case "chemistry": return qsTr("Chemistry")
        case "biology": return qsTr("Biology")
        case "math": return qsTr("Mathematics")
        default: return s
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        anchors.topMargin: 8
        spacing: 20

        PageHeader {
            Layout.fillWidth: true
            title: qsTr("Simulations")
            subtitle: qsTr("Interactive models that open next to the chat. The tutor sees what they show and can change them for you.")
        }

        GridView {
            id: grid
            objectName: "simGrid"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: simHost.catalog
            readonly property int columns: Math.max(1, Math.floor(width / 300))
            cellWidth: width / columns
            cellHeight: 176
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            SmoothScroll {}

            delegate: Item {
                id: cell
                required property var modelData
                readonly property bool isOpen: simHost.simId === modelData.simId
                width: grid.cellWidth
                height: grid.cellHeight

                Card {
                    anchors.fill: parent
                    anchors.margins: 6
                    color: cardArea.containsMouse ? Theme.cardHover : Theme.card
                    border.color: cell.isOpen ? Theme.accent : Theme.border
                    Behavior on color { ColorAnimation { duration: Theme.animMs } }

                    MouseArea {
                        id: cardArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: openBtn.clicked()
                    }

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 6
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10
                            Rectangle {
                                width: 30; height: 30; radius: 9
                                color: Theme.accentSoft
                                Icon { anchors.centerIn: parent; name: "sim"; width: 17; height: 17 }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                Text {
                                    Layout.fillWidth: true
                                    text: Fmt.loc(cell.modelData.name, page.lang)
                                    color: Theme.text
                                    font.pixelSize: Theme.fontBody + 1
                                    font.weight: Font.DemiBold
                                    elide: Text.ElideRight
                                }
                                Text {
                                    text: page.subjectName(cell.modelData.subject)
                                    color: Theme.textFaint
                                    font.pixelSize: Theme.fontSmall
                                }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            text: Fmt.loc(cell.modelData.description, page.lang)
                            color: Theme.textMuted
                            font.pixelSize: Theme.fontSmall + 1
                            wrapMode: Text.Wrap
                            elide: Text.ElideRight
                        }
                        BFButton {
                            id: openBtn
                            objectName: "openSim_" + cell.modelData.simId
                            Layout.alignment: Qt.AlignRight
                            implicitHeight: 30
                            kind: cell.isOpen ? "secondary" : "primary"
                            text: cell.isOpen ? qsTr("Opened in chat") : qsTr("Open in chat")
                            onClicked: {
                                chat.setSimulation(cell.modelData.simId)
                                page.opened()
                            }
                        }
                    }
                }
            }
        }
    }
}
