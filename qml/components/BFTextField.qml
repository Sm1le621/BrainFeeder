import QtQuick
import QtQuick.Controls

TextField {
    id: root
    implicitHeight: 40
    leftPadding: 12
    rightPadding: 12
    font.pixelSize: Theme.fontBody
    color: Theme.text
    placeholderTextColor: Theme.textFaint
    selectByMouse: true
    selectionColor: Theme.accentSoft
    selectedTextColor: Theme.text
    ContextMenu.menu: BFTextMenu { editor: root }

    background: Rectangle {
        radius: Theme.radiusMedium
        color: Theme.field
        border.width: root.activeFocus ? 2 : 1
        border.color: root.activeFocus ? Theme.accent : Theme.border
        Behavior on border.color { ColorAnimation { duration: Theme.animMs } }
    }
}
