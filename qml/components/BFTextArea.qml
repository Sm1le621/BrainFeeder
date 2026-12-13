import QtQuick
import QtQuick.Controls

// Scrollable multi-line field. Use `text` / `placeholderText` aliases.
ScrollView {
    id: root
    property alias text: area.text
    property alias placeholderText: area.placeholderText
    property alias area: area
    property bool monospace: false

    implicitHeight: 140
    clip: true

    background: Rectangle {
        radius: Theme.radiusMedium
        color: Theme.field
        border.width: area.activeFocus ? 2 : 1
        border.color: area.activeFocus ? Theme.accent : Theme.border
    }

    TextArea {
        id: area
        wrapMode: TextArea.Wrap
        padding: 12
        color: Theme.text
        placeholderTextColor: Theme.textFaint
        selectByMouse: true
        selectionColor: Theme.accentSoft
        selectedTextColor: Theme.text
        font.pixelSize: Theme.fontBody
        font.family: root.monospace ? Theme.monoFamily : Theme.fontFamily
        ContextMenu.menu: BFTextMenu { editor: area }
        background: null
    }
}
