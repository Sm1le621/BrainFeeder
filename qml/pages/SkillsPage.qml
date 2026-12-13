import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"

Item {
    id: page

    FileDialog {
        id: importDialog
        title: qsTr("Import skills")
        fileMode: FileDialog.OpenFiles
        nameFilters: [qsTr("Markdown files (*.md *.markdown *.txt)")]
        onAccepted: skills.importFiles(selectedFiles)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        anchors.topMargin: 8
        spacing: 20

        PageHeader {
            Layout.fillWidth: true
            title: qsTr("Skills")
            subtitle: qsTr("Instructions for the agent written in Markdown, e.g. a Socratic tutor. Enable them in a chat with the paperclip button.")
            BFButton { iconName: "upload"; text: qsTr("Import .md"); onClicked: importDialog.open() }
            BFButton { kind: "primary"; text: qsTr("New skill"); onClicked: editor.openNew() }
        }

        GridView {
            id: grid
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: skills.model
            readonly property int columns: Math.max(1, Math.floor(width / 300))
            cellWidth: width / columns
            cellHeight: 156
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}

            delegate: Item {
                id: cell
                required property int skillId
                required property string name
                required property string description
                required property string content
                width: grid.cellWidth
                height: grid.cellHeight

                Card {
                    anchors.fill: parent
                    anchors.margins: 6
                    color: cardArea.containsMouse ? Qt.rgba(1, 1, 1, 0.95) : Qt.rgba(1, 1, 1, 0.72)
                    Behavior on color { ColorAnimation { duration: Theme.animMs } }

                    MouseArea {
                        id: cardArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: editor.openEdit(cell.skillId, cell.name, cell.description, cell.content)
                    }

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 6
                        RowLayout {
                            Layout.fillWidth: true
                            Rectangle {
                                width: 30; height: 30; radius: 9
                                color: Theme.accentSoft
                                Icon { anchors.centerIn: parent; name: "skills"; width: 17; height: 17 }
                            }
                            Text {
                                Layout.fillWidth: true
                                text: cell.name
                                font.pixelSize: Theme.fontBody + 1
                                font.weight: Font.DemiBold
                                color: Theme.text
                                elide: Text.ElideRight
                            }
                            IconButton {
                                icon: "trash"
                                iconSize: 15
                                danger: true
                                tooltip: qsTr("Delete")
                                opacity: cardArea.containsMouse || hovered ? 1 : 0
                                property bool hovered: false
                                HoverHandler { onHoveredChanged: parent.hovered = hovered }
                                onClicked: { confirmDelete.skillId = cell.skillId; confirmDelete.skillName = cell.name; confirmDelete.open() }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            text: cell.description || cell.content
                            color: Theme.textMuted
                            font.pixelSize: Theme.fontSmall + 1
                            wrapMode: Text.Wrap
                            elide: Text.ElideRight
                            maximumLineCount: 4
                            textFormat: Text.PlainText
                        }
                    }
                }
            }
        }
    }

    // Empty state
    ColumnLayout {
        visible: skills.model.count === 0
        anchors.centerIn: parent
        width: 420
        spacing: 10
        Icon { name: "skills"; width: 40; height: 40; opacity: 0.5; Layout.alignment: Qt.AlignHCenter }
        Text {
            text: qsTr("No skills yet")
            font.pixelSize: 18
            font.weight: Font.DemiBold
            color: Theme.text
            Layout.alignment: Qt.AlignHCenter
        }
        Text {
            text: qsTr("Paste the text of a skill or import a SKILL.md file. The optional frontmatter (name, description) is read automatically.")
            color: Theme.textMuted
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
            Layout.fillWidth: true
        }
    }

    Dialog {
        id: confirmDelete
        property int skillId: 0
        property string skillName: ""
        anchors.centerIn: Overlay.overlay
        modal: true
        title: qsTr("Delete skill?")
        standardButtons: Dialog.Ok | Dialog.Cancel
        Label { text: qsTr("“%1” will be removed from all chats.").arg(confirmDelete.skillName) }
        onAccepted: skills.remove(skillId)
    }

    // ---- editor ----
    Popup {
        id: editor
        property int skillId: 0
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(page.width - 60, 720)
        height: Math.min(page.height - 40, 640)
        padding: 24
        Overlay.modal: Rectangle { color: Qt.rgba(0.95, 0.95, 0.97, 0.55) }
        background: Rectangle { radius: 18; color: Qt.rgba(1, 1, 1, 0.98); border.width: 1; border.color: Theme.border }

        function openNew() {
            skillId = 0
            nameField.text = ""
            descField.text = ""
            contentArea.text = ""
            open()
            contentArea.area.forceActiveFocus()
        }
        function openEdit(id, name, description, content) {
            skillId = id
            nameField.text = name
            descField.text = description
            contentArea.text = content
            open()
        }
        function save() {
            const ok = skillId
                ? skills.update(skillId, nameField.text, descField.text, contentArea.text)
                : skills.create(nameField.text, descField.text, contentArea.text)
            if (ok) close()
        }

        contentItem: ColumnLayout {
            spacing: 12
            Text {
                text: editor.skillId ? qsTr("Edit skill") : qsTr("New skill")
                font.pixelSize: 18
                font.weight: Font.DemiBold
                color: Theme.text
            }
            BFTextField { id: nameField; Layout.fillWidth: true; placeholderText: qsTr("Name (taken from frontmatter or the first heading if empty)") }
            BFTextField { id: descField; Layout.fillWidth: true; placeholderText: qsTr("Short description (optional)") }
            BFTextArea {
                id: contentArea
                Layout.fillWidth: true
                Layout.fillHeight: true
                monospace: true
                placeholderText: "---\nname: socratic-tutor\ndescription: Teaches by asking guiding questions\n---\n\n# Socratic tutor\n\nNever give the final answer right away..."
                area.onTextChanged: {
                    if (!editor.skillId && nameField.text === "" && contentArea.text.startsWith("---")) {
                        const parsed = skills.parseMarkdown(contentArea.text)
                        if (parsed.name) nameField.text = parsed.name
                        if (parsed.description && descField.text === "") descField.text = parsed.description
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                BFButton { text: qsTr("Cancel"); onClicked: editor.close() }
                BFButton { kind: "primary"; text: qsTr("Save"); enabled: contentArea.text.trim() !== ""; onClicked: editor.save() }
            }
        }
    }
}
