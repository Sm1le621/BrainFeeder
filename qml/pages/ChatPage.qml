import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: page
    signal openAgentPage()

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
                    onClicked: { chat.newChat(); composer.focusInput() }
                }

                ListView {
                    id: chatList
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 2
                    model: chat.chats
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                    delegate: Rectangle {
                        id: chatItem
                        required property int chatId
                        required property string title
                        readonly property bool active: chatId === chat.currentChatId
                        width: chatList.width
                        height: 38
                        radius: Theme.radiusSmall
                        color: active ? Theme.selected : itemArea.containsMouse ? Theme.hover : "transparent"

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
                            onClicked: chat.selectChat(chatItem.chatId)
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
                            onClicked: chat.deleteChat(chatItem.chatId)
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

        // ---- Conversation ----
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true

            ListView {
                id: messagesView
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: composer.top
                anchors.bottomMargin: 8
                clip: true
                spacing: 18
                model: chat.messages
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                header: Item { height: 12 }
                footer: Item { height: 12 }

                property bool stickToBottom: true
                onMovementEnded: stickToBottom = atYEnd
                onCountChanged: { stickToBottom = true; Qt.callLater(positionViewAtEnd) }
                onContentHeightChanged: if (stickToBottom) Qt.callLater(positionViewAtEnd)

                delegate: MessageItem {
                    width: messagesView.width
                }
            }

            // Empty state
            ColumnLayout {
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

            Composer {
                id: composer
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 16
                anchors.horizontalCenter: parent.horizontalCenter
                width: Math.min(parent.width - 48, 800)
                onOpenAgentPage: page.openAgentPage()
            }
        }
    }
}
