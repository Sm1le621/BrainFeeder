import QtQuick
import QtQuick.Controls
import "../components"

Item {
    id: root
    required property string role
    required property string content
    required property bool streaming

    readonly property bool isUser: role === "user"
    readonly property real column: Math.min(width - 48, 780)
    readonly property real columnX: (width - column) / 2

    height: isUser ? bubble.height : assistant.height

    // ---- user bubble ----
    Text {
        id: measure
        visible: false
        text: root.content
        font.pixelSize: Theme.fontBody + 1
        textFormat: Text.PlainText
    }

    Rectangle {
        id: bubble
        visible: root.isUser
        width: Math.min(root.column * 0.8, measure.implicitWidth + 32)
        height: userText.implicitHeight + 22
        x: root.columnX + root.column - width
        radius: 16
        color: Theme.accentSoft

        TextEdit {
            id: userText
            anchors.fill: parent
            anchors.margins: 11
            anchors.leftMargin: 16
            anchors.rightMargin: 16
            text: root.content
            readOnly: true
            selectByMouse: true
            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.PlainText
            color: Theme.text
            selectionColor: "#D6CEFF"
            ContextMenu.menu: BFTextMenu { editor: userText }
            font.pixelSize: Theme.fontBody + 1
        }
    }

    // ---- assistant message ----
    Item {
        id: assistant
        visible: !root.isUser
        x: root.columnX
        width: root.column
        height: Math.max(answer.implicitHeight, 24) + 28

        TextEdit {
            id: answer
            width: parent.width
            text: root.content
            readOnly: true
            selectByMouse: true
            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.MarkdownText
            color: Theme.text
            selectionColor: Theme.accentSoft
            selectedTextColor: Theme.text
            font.pixelSize: Theme.fontBody + 1
            onLinkActivated: link => Qt.openUrlExternally(link)
            ContextMenu.menu: BFTextMenu { editor: answer }
            HoverHandler { id: answerHover; cursorShape: answer.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
        }

        // typing indicator
        Row {
            visible: root.streaming && root.content === ""
            spacing: 5
            y: 6
            Repeater {
                model: 3
                delegate: Rectangle {
                    required property int index
                    width: 7
                    height: 7
                    radius: 3.5
                    color: Theme.accent
                    SequentialAnimation on opacity {
                        loops: Animation.Infinite
                        PauseAnimation { duration: index * 150 }
                        NumberAnimation { from: 0.25; to: 1; duration: 350 }
                        NumberAnimation { from: 1; to: 0.25; duration: 350 }
                        PauseAnimation { duration: (2 - index) * 150 }
                    }
                }
            }
        }

        Row {
            anchors.bottom: parent.bottom
            spacing: 2
            visible: !root.streaming && root.content !== ""
            opacity: answerHover.hovered || copyBtn.hovered ? 1 : 0.0
            Behavior on opacity { NumberAnimation { duration: 120 } }

            IconButton {
                id: copyBtn
                property bool hovered: false
                width: 26
                height: 26
                icon: "copy"
                iconSize: 14
                tooltip: qsTr("Copy")
                onClicked: {
                    clip.text = root.content
                    clip.selectAll()
                    clip.copy()
                }
                HoverHandler { onHoveredChanged: copyBtn.hovered = hovered }
            }
        }

        TextEdit { id: clip; visible: false }
    }
}
