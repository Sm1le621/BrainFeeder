import QtQuick
import QtQuick.Controls
import "../components"

Item {
    id: root
    required property string role
    required property string content
    required property bool streaming
    required property string model
    required property int durationMs
    required property int inputTokens   // -1 = unknown
    required property int outputTokens
    required property real costUsd      // -1 = unknown
    required property int index

    readonly property bool hasTokens: inputTokens >= 0 && outputTokens >= 0

    // A user message without an answer (generation failed) gets a "Retry" button
    readonly property bool unanswered: isUser && !chat.generating && ListView.view && index === ListView.view.count - 1

    function seconds(ms) { return (ms / 1000).toLocaleString(Qt.locale(), "f", 1) }

    readonly property bool isUser: role === "user"
    readonly property real column: Math.min(width - 48, 780)
    readonly property real columnX: (width - column) / 2

    height: isUser ? bubble.height + (unanswered ? retryRow.height + 8 : 0) : assistant.height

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
            selectionColor: Theme.selection
            ContextMenu.menu: BFTextMenu { editor: userText }
            font.pixelSize: Theme.fontBody + 1
        }
    }

    Row {
        id: retryRow
        visible: root.unanswered
        anchors.top: bubble.bottom
        anchors.topMargin: 8
        x: root.columnX + root.column - width
        spacing: 8
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: qsTr("No answer received")
            color: Theme.textFaint
            font.pixelSize: Theme.fontSmall
        }
        BFButton {
            implicitHeight: 30
            iconName: "refresh"
            text: qsTr("Retry")
            onClicked: chat.retry()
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

        // Waiting status: animated dots + "Thinking… 3.4 s" / "Retrying (2/3)…"
        Row {
            id: statusRow
            visible: root.streaming && root.content === ""
            spacing: 10
            y: 4
            property real now: Date.now()
            Timer { interval: 100; repeat: true; running: statusRow.visible; onTriggered: statusRow.now = Date.now() }

            Row {
                spacing: 5
                anchors.verticalCenter: parent.verticalCenter
                Repeater {
                    model: 3
                    delegate: Rectangle {
                        required property int index
                        width: 7
                        height: 7
                        radius: 3.5
                        color: chat.state === "retrying" ? Theme.warning : Theme.accent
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
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: chat.state === "retrying"
                      ? (chat.activeModel !== agent.model
                         ? qsTr("Model is busy, trying %1…").arg(chat.activeModel)
                         : qsTr("Connection problem, retrying (%1/%2)…").arg(chat.attempt).arg(chat.maxAttempts))
                      : qsTr("Thinking… %1 s").arg(root.seconds(Math.max(0, statusRow.now - chat.startedAt)))
                color: chat.state === "retrying" ? Theme.warning : Theme.textMuted
                font.pixelSize: Theme.fontSmall + 1
            }
        }

        Row {
            anchors.bottom: parent.bottom
            spacing: 6
            visible: !root.streaming && root.content !== ""

            Text {
                anchors.verticalCenter: parent.verticalCenter
                visible: text !== ""
                text: [
                    root.model,
                    root.durationMs > 0 ? qsTr("%1 s").arg(root.seconds(root.durationMs)) : "",
                    root.hasTokens ? qsTr("%1 → %2 tokens").arg(Fmt.tokens(root.inputTokens)).arg(Fmt.tokens(root.outputTokens)) : "",
                    Fmt.usd(root.costUsd)
                ].filter(x => x).join(" · ")
                color: Theme.textFaint
                font.pixelSize: Theme.fontSmall
                HoverHandler { id: metaHover; enabled: root.hasTokens }
                ToolTip.visible: metaHover.hovered
                ToolTip.delay: 400
                ToolTip.text: qsTr("Input: %1 tokens (prompt, history and materials)").arg(root.inputTokens.toLocaleString(Qt.locale(), "f", 0))
                              + "\n" + qsTr("Output: %1 tokens").arg(root.outputTokens.toLocaleString(Qt.locale(), "f", 0))
                              + "\n" + (root.costUsd >= 0 ? qsTr("Cost: %1 (estimate)").arg(Fmt.usd(root.costUsd))
                                                         : qsTr("Cost unknown: add the model's price in Settings → Usage"))
            }

            IconButton {
                id: copyBtn
                property bool hovered: false
                opacity: answerHover.hovered || hovered ? 1 : 0.0
                Behavior on opacity { NumberAnimation { duration: 120 } }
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
