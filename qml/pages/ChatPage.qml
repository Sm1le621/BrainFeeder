import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: page
    signal openAgentPage()

    function focusInput() { composer.focusInput() }

    function switchChat(chatId) {
        if (chat.generating || chatId === chat.currentChatId && chatId !== 0)
            return
        if (chatId === 0) chat.newChat()
        else chat.selectChat(chatId)
        switchAnim.restart()
    }

    Popup {
        id: renameDialog
        property int chatId: 0
        function openFor(id, title) {
            chatId = id
            titleField.text = title
            open()
            titleField.selectAll()
            titleField.forceActiveFocus()
        }
        function save() {
            if (titleField.text.trim() !== "") chat.renameChat(chatId, titleField.text)
            close()
        }
        modal: true
        anchors.centerIn: Overlay.overlay
        width: 400
        padding: 22
        Overlay.modal: Rectangle { color: Theme.overlay }
        background: Rectangle { radius: 18; color: Theme.surface; border.width: 1; border.color: Theme.border }
        enter: Transition {
            ParallelAnimation {
                NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 150 }
                NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: 170; easing.type: Easing.OutCubic }
            }
        }
        exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 110 } }
        contentItem: ColumnLayout {
            spacing: 14
            Text { text: qsTr("Rename chat"); font.pixelSize: 17; font.weight: Font.DemiBold; color: Theme.text }
            BFTextField { id: titleField; Layout.fillWidth: true; placeholderText: qsTr("Chat title"); onAccepted: renameDialog.save() }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Item { Layout.fillWidth: true }
                BFButton { text: qsTr("Cancel"); onClicked: renameDialog.close() }
                BFButton { kind: "primary"; text: qsTr("Save"); enabled: titleField.text.trim() !== ""; onClicked: renameDialog.save() }
            }
        }
    }

    ConfirmDialog {
        id: confirmDeleteChat
        objectName: "confirmDeleteChat"
        property int chatId: 0
        onConfirmed: chat.deleteChat(chatId)
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // ---- Chat history column ----
        Item {
            Layout.preferredWidth: 236
            Layout.fillHeight: true

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 12
                anchors.topMargin: 4
                spacing: 8

                BFButton {
                    Layout.fillWidth: true
                    iconName: "plus"
                    text: qsTr("New chat")
                    enabled: !chat.generating
                    onClicked: { page.switchChat(0); composer.focusInput() }
                }

                ListView {
                    id: chatList
                    objectName: "chatList"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 2
                    model: chat.chats
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    SmoothScroll {}

                    delegate: Rectangle {
                        id: chatItem
                        required property int chatId
                        required property string title
                        readonly property bool active: chatId === chat.currentChatId
                        width: chatList.width
                        height: 38
                        radius: Theme.radiusSmall
                        color: active ? Theme.selected : itemArea.containsMouse ? Theme.hover : "transparent"
                        Behavior on color { ColorAnimation { duration: Theme.animMs } }

                        function askDelete() {
                            confirmDeleteChat.chatId = chatItem.chatId
                            confirmDeleteChat.ask(qsTr("Delete chat?"), qsTr("“%1” and all its messages will be deleted.").arg(chatItem.title || qsTr("New chat")))
                        }

                        ContextMenu.menu: Menu {
                            MenuItem { text: qsTr("Open"); onTriggered: page.switchChat(chatItem.chatId) }
                            MenuItem { text: qsTr("Rename"); onTriggered: renameDialog.openFor(chatItem.chatId, chatItem.title) }
                            MenuSeparator {}
                            MenuItem { text: qsTr("Delete chat"); danger: true; enabled: !(chat.generating && chatItem.active); onTriggered: chatItem.askDelete() }
                        }

                        Text {
                            anchors.left: parent.left
                            anchors.leftMargin: 10
                            anchors.right: delBtn.left
                            anchors.verticalCenter: parent.verticalCenter
                            text: chatItem.title || qsTr("New chat")
                            color: Theme.text
                            font.pixelSize: Theme.fontBody - 1
                            font.weight: chatItem.active ? Font.Medium : Font.Normal
                            elide: Text.ElideRight
                        }
                        MouseArea {
                            id: itemArea
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: page.switchChat(chatItem.chatId)
                        }
                        IconButton {
                            id: delBtn
                            visible: itemArea.containsMouse || hovered
                            property bool hovered: false
                            anchors.right: parent.right
                            anchors.rightMargin: 3
                            anchors.verticalCenter: parent.verticalCenter
                            width: 28
                            height: 28
                            icon: "trash"
                            iconSize: 15
                            danger: true
                            tooltip: qsTr("Delete chat")
                            onClicked: chatItem.askDelete()
                        }
                    }
                }

                Text {
                    visible: chatList.count === 0
                    text: qsTr("Your conversations will appear here.")
                    color: Theme.textFaint
                    font.pixelSize: Theme.fontSmall + 1
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                    Layout.bottomMargin: 8
                }
            }

            Rectangle {
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                width: 1
                color: Theme.border
            }
        }

        // ---- Conversation | simulation (when one is open) ----
        SplitView {
            id: split
            Layout.fillWidth: true
            Layout.fillHeight: true
            orientation: Qt.Horizontal

            handle: Item {
                implicitWidth: 7
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: SplitHandle.hovered || SplitHandle.pressed ? 3 : 1
                    height: parent.height
                    radius: 1.5
                    color: SplitHandle.pressed ? Theme.accent : SplitHandle.hovered ? Theme.borderStrong : Theme.border
                    Behavior on width { NumberAnimation { duration: Theme.animMs } }
                }
            }

            Item {
                id: conversation
                SplitView.fillWidth: true
                SplitView.minimumWidth: 360

                // Chat switch: messages (or the empty state) fade in and slide up; the composer stays put.
                ParallelAnimation {
                    id: switchAnim
                    NumberAnimation { targets: [messagesView, emptyState]; property: "opacity"; from: 0; to: 1; duration: 240; easing.type: Easing.OutQuad }
                    NumberAnimation { targets: [listShift, emptyShift]; property: "y"; from: 14; to: 0; duration: 300; easing.type: Easing.OutCubic }
                }

                ListView {
                    id: messagesView
                    objectName: "messagesView"
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: builderBar.top
                    anchors.bottomMargin: 8
                    clip: true
                    spacing: 18
                    transform: Translate { id: listShift }
                    model: chat.messages
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    header: Item { height: 12 }
                    footer: Item { height: 12 }

                    // the question being edited (-1: none) and its new text
                    property int editRow: -1
                    property string editText: ""
                    function startEdit(row, text) { editText = text; editRow = row }
                    function stopEdit() { editRow = -1; editText = "" }
                    Connections {
                        target: chat
                        function onChatChanged() { messagesView.stopEdit() }
                        function onBranchChanged(row) {   // stay at the message whose version changed
                            messagesView.stopEdit()
                            messagesView.stickToBottom = false
                            Qt.callLater(messagesView.positionViewAtIndex, row, ListView.Contain)
                        }
                    }

                    property bool stickToBottom: true
                    SmoothScroll {
                        onWheelMoved: delta => { if (delta > 0) messagesView.stickToBottom = false }
                        onScrollFinished: messagesView.stickToBottom = messagesView.atYEnd
                    }
                    onMovementEnded: stickToBottom = atYEnd
                    onCountChanged: { stickToBottom = true; Qt.callLater(positionViewAtEnd) }
                    onContentHeightChanged: if (stickToBottom) Qt.callLater(positionViewAtEnd)

                    delegate: MessageItem {
                        width: messagesView.width
                    }
                    add: Transition {
                        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 260; easing.type: Easing.OutQuad }
                        NumberAnimation { property: "scale"; from: 0.98; to: 1; duration: 260; easing.type: Easing.OutCubic }
                    }
                }

                // Empty state
                ColumnLayout {
                    id: emptyState
                    transform: Translate { id: emptyShift }
                    visible: messagesView.count === 0
                    anchors.centerIn: messagesView
                    width: Math.min(parent.width - 80, 520)
                    spacing: 12
                    Image {
                        source: Qt.resolvedUrl("../icons/app.svg")
                        sourceSize: Qt.size(112, 112)
                        Layout.preferredWidth: 56
                        Layout.preferredHeight: 56
                        Layout.alignment: Qt.AlignHCenter
                        opacity: 0.9
                    }
                    Text {
                        text: qsTr("What shall we learn today?")
                        font.pixelSize: 24
                        font.weight: Font.DemiBold
                        color: Theme.text
                        Layout.alignment: Qt.AlignHCenter
                    }
                    Text {
                        text: qsTr("Attach skills and study materials with the paperclip button, then ask your question.")
                        color: Theme.textMuted
                        wrapMode: Text.Wrap
                        horizontalAlignment: Text.AlignHCenter
                        Layout.fillWidth: true
                    }
                    Text {
                        text: qsTr("Model: %1 · %2").arg(agent.providerName(agent.provider)).arg(agent.model || "—")
                        color: Theme.textFaint
                        font.pixelSize: Theme.fontSmall
                        Layout.alignment: Qt.AlignHCenter
                    }
                }

                BuilderBar {
                    id: builderBar
                    anchors.bottom: composer.top
                    anchors.bottomMargin: height > 0 ? 8 : 0
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: composer.width
                }

                Composer {
                    id: composer
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 26  // room for the context / cost line under it
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: Math.min(parent.width - 48, 800)
                    onOpenAgentPage: page.openAgentPage()
                }
            }

            SimPanel {
                visible: simHost.active
                SplitView.preferredWidth: Math.max(380, page.width * 0.4)
                SplitView.minimumWidth: 300
                SplitView.maximumWidth: page.width - 236 - 360
            }
        }
    }
}
