import QtQuick
import QtQuick.Controls

// Themed right-click menu for text inputs (TextField/TextArea/TextEdit).
// Usage:  ContextMenu.menu: BFTextMenu { editor: myField }
// For read-only editors only Copy / Select all are shown.
Menu {
    id: menu
    required property Item editor
    readonly property bool editable: editor && !editor.readOnly
    readonly property bool hasSelection: editor && editor.selectedText.length > 0
    readonly property bool secret: editor && editor.echoMode !== undefined && editor.echoMode !== TextInput.Normal

    popupType: Popup.Item

    MenuItem {
        text: qsTr("Undo")
        hint: "Ctrl+Z"
        visible: menu.editable
        enabled: menu.editor.canUndo
        onTriggered: menu.editor.undo()
    }
    MenuItem {
        text: qsTr("Redo")
        hint: "Ctrl+Y"
        visible: menu.editable
        enabled: menu.editor.canRedo
        onTriggered: menu.editor.redo()
    }
    MenuSeparator { visible: menu.editable }
    MenuItem {
        text: qsTr("Cut")
        hint: "Ctrl+X"
        visible: menu.editable
        enabled: menu.hasSelection && !menu.secret
        onTriggered: menu.editor.cut()
    }
    MenuItem {
        text: qsTr("Copy")
        hint: "Ctrl+C"
        enabled: menu.hasSelection && !menu.secret
        onTriggered: menu.editor.copy()
    }
    MenuItem {
        text: qsTr("Paste")
        hint: "Ctrl+V"
        visible: menu.editable
        enabled: menu.editor.canPaste
        onTriggered: menu.editor.paste()
    }
    MenuItem {
        text: qsTr("Delete")
        visible: menu.editable
        enabled: menu.hasSelection
        onTriggered: menu.editor.remove(menu.editor.selectionStart, menu.editor.selectionEnd)
    }
    MenuSeparator {}
    MenuItem {
        text: qsTr("Select all")
        hint: "Ctrl+A"
        enabled: menu.editor.length > 0
        onTriggered: menu.editor.selectAll()
    }
}
