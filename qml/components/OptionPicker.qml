import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Generic compact chooser in the style of ModelPicker: search field + list with `visibleRows` rows.
// options: [{ value, label, sublabel }]. Declare it inside the button that toggles it.
Popup {
    id: root
    property var options: []
    property string current
    property int visibleRows: 4
    readonly property int rowHeight: 44
    signal picked(string value)

    readonly property var rows: {
        const q = search.text.trim().toLowerCase()
        return options.filter(o => !q || (o.label + " " + (o.sublabel || "") + " " + o.value).toLowerCase().indexOf(q) >= 0)
    }

    function choose(row) {
        if (!row) return
        picked(row.value)
        close()
    }
    function moveHighlight(step) {
        list.currentIndex = Math.max(0, Math.min(rows.length - 1, list.currentIndex + step))
        list.positionViewAtIndex(list.currentIndex, ListView.Contain)
    }

    width: 300
    padding: 8
    implicitHeight: topPadding + bottomPadding + search.height + 8 + rowHeight * Math.min(visibleRows, Math.max(1, options.length))
    focus: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutsideParent  // the button toggles it

    onOpened: {
        search.text = ""
        search.forceActiveFocus()
        list.currentIndex = Math.max(0, rows.findIndex(r => r.value === current))
        list.positionViewAtIndex(list.currentIndex, ListView.Contain)
    }
    onRowsChanged: if (opened && search.text !== "") list.currentIndex = 0

    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 140 }
            NumberAnimation { property: "scale"; from: 0.97; to: 1; duration: 170; easing.type: Easing.OutCubic }
        }
    }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 100 } }

    background: Rectangle { radius: 14; color: Theme.surface; border.width: 1; border.color: Theme.border }

    contentItem: ColumnLayout {
        spacing: 8

        BFTextField {
            id: search
            Layout.fillWidth: true
            implicitHeight: 38
            leftPadding: 34
            placeholderText: qsTr("Search…")
            Text {
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: "⌕"
                font.pixelSize: 17
                color: Theme.textFaint
            }
            Keys.onDownPressed: root.moveHighlight(1)
            Keys.onUpPressed: root.moveHighlight(-1)
            onAccepted: root.choose(root.rows[list.currentIndex])
        }

        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: root.rowHeight * Math.min(root.visibleRows, Math.max(1, root.options.length))

            ListView {
                id: list
                anchors.fill: parent
                clip: true
                model: root.rows
                boundsBehavior: Flickable.StopAtBounds
                highlightMoveDuration: 0
                ScrollBar.vertical: ScrollBar { policy: list.contentHeight > list.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff; width: 6 }
                SmoothScroll { stepPx: root.rowHeight * 2 }

                delegate: Item {
                    id: rowItem
                    required property var modelData
                    required property int index
                    readonly property bool isCurrent: modelData.value === root.current
                    width: list.width - 8
                    height: root.rowHeight

                    Rectangle {
                        anchors.fill: parent
                        anchors.topMargin: 2
                        anchors.bottomMargin: 2
                        radius: 9
                        color: rowArea.pressed ? Theme.pressed
                             : rowItem.index === list.currentIndex || rowArea.containsMouse ? Theme.hover
                             : "transparent"
                        Behavior on color { ColorAnimation { duration: 90 } }
                    }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 8
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            Text {
                                Layout.fillWidth: true
                                text: rowItem.modelData.label
                                color: Theme.text
                                font.pixelSize: 13
                                font.weight: rowItem.isCurrent ? Font.DemiBold : Font.Normal
                                elide: Text.ElideRight
                            }
                            Text {
                                Layout.fillWidth: true
                                visible: !!rowItem.modelData.sublabel
                                text: rowItem.modelData.sublabel || ""
                                color: Theme.textFaint
                                font.pixelSize: 11
                                elide: Text.ElideRight
                            }
                        }
                        Icon { visible: rowItem.isCurrent; name: "check"; width: 16; height: 16 }
                    }
                    MouseArea {
                        id: rowArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.choose(rowItem.modelData)
                    }
                }
            }

            Text {
                anchors.centerIn: parent
                visible: root.rows.length === 0
                text: qsTr("Nothing found")
                color: Theme.textMuted
                font.pixelSize: 12
            }
        }
    }
}
