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
    required property var blockRefs     // fresh answers: SimHost change / task id per `bf:` block (-1: none)

    readonly property bool hasTokens: inputTokens >= 0 && outputTokens >= 0
    // `bf:` blocks: [] for a plain answer, else text / block / pending / invalid segments
    readonly property var segments: isUser ? [] : chat.answerSegments(content, streaming)
    readonly property bool hasBlocks: segments.length > 0
    readonly property bool isLast: ListView.view !== null && index === ListView.view.count - 1

    // SimHost id of the block at segment `i` (-1: not applied, e.g. an older answer)
    function refFor(i) {
        let k = 0
        for (let j = 0; j < i; j++) if (segments[j].kind === "block") k++
        return blockRefs && k < blockRefs.length ? blockRefs[k] : -1
    }
    function paramLabel(id) {
        for (const p of (simHost.manifest.params || [])) if (p.id === id) return Fmt.loc(p.label, settings.language) || id
        return id
    }
    function paramUnit(id) {
        for (const p of (simHost.manifest.params || [])) if (p.id === id) return Fmt.unit(p.unit, settings.language)
        return ""
    }
    function actionText(a) {
        return a === "play" ? qsTr("The simulation was started.") : a === "pause" ? qsTr("The simulation was paused.")
             : a === "reset" ? qsTr("The simulation was started over.") : ""
    }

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
        height: Math.max(root.hasBlocks ? segmentsColumn.implicitHeight : answer.implicitHeight, 24) + 28

        TextEdit {
            id: answer
            visible: !root.hasBlocks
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

        // An answer with `bf:` blocks: Markdown parts and a widget per block
        Column {
            id: segmentsColumn
            visible: root.hasBlocks
            width: parent.width
            spacing: 10
            Repeater {
                model: root.hasBlocks ? root.segments : []
                delegate: Loader {
                    required property var modelData
                    required property int index
                    width: segmentsColumn.width
                    sourceComponent: modelData.kind === "text" ? textSegment
                                   : modelData.kind === "block" ? (modelData.type === "sim" ? simChangeSegment
                                                                 : modelData.type === "sim-task" ? simTaskSegment
                                                                 : modelData.type === "sim-file" || modelData.type === "sim-edit" ? fileSegment : blockSegment)
                                   : modelData.kind === "pending" ? pendingSegment : invalidSegment
                    onLoaded: {
                        // a binding: blockRefs arrives with the finished answer, after the segments
                        if (item.ref !== undefined) item.ref = Qt.binding(() => root.refFor(index))
                        item.seg = modelData
                    }
                }
            }
        }

        Component {
            id: textSegment
            TextEdit {
                property var seg: ({})
                text: seg.text || ""
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.MarkdownText
                color: Theme.text
                selectionColor: Theme.accentSoft
                selectedTextColor: Theme.text
                font.pixelSize: Theme.fontBody + 1
                onLinkActivated: link => Qt.openUrlExternally(link)
            }
        }

        // `bf:sim-file` / `bf:sim-edit`: a file of the simulation builder, its code folded
        Component {
            id: fileSegment
            Rectangle {
                id: fileCard
                objectName: "simFile"
                property var seg: ({})
                property bool open: false
                readonly property int lines: (seg.text || "").split("\n").length
                implicitHeight: fileCol.implicitHeight + 16
                radius: Theme.radiusSmall
                color: Theme.card
                border.width: 1
                border.color: Theme.border
                Column {
                    id: fileCol
                    x: 12
                    y: 8
                    width: parent.width - 24
                    spacing: 8
                    Item {
                        width: parent.width
                        height: 22
                        Icon { id: fileIcon; name: fileCard.seg.type === "sim-edit" ? "edit" : "file"; width: 16; height: 16; anchors.verticalCenter: parent.verticalCenter }
                        Text {
                            anchors.left: fileIcon.right
                            anchors.leftMargin: 8
                            anchors.right: foldText.left
                            anchors.rightMargin: 8
                            anchors.verticalCenter: parent.verticalCenter
                            text: (fileCard.seg.attrs && fileCard.seg.attrs.path || "?") + " · "
                                  + (fileCard.seg.type === "sim-edit" ? qsTr("edits") : qsTr("%n line(s)", "", fileCard.lines))
                            textFormat: Text.PlainText
                            color: Theme.text
                            font.pixelSize: Theme.fontSmall + 1
                            elide: Text.ElideRight
                        }
                        Text {
                            id: foldText
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            text: fileCard.open ? qsTr("Hide code") : qsTr("Show code")
                            color: Theme.accent
                            font.pixelSize: Theme.fontSmall
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: fileCard.open = !fileCard.open
                        }
                    }
                    Loader {
                        width: parent.width
                        active: fileCard.open
                        visible: active
                        sourceComponent: TextEdit {
                            text: fileCard.seg.text || ""
                            readOnly: true
                            selectByMouse: true
                            wrapMode: TextEdit.WrapAnywhere
                            textFormat: TextEdit.PlainText
                            color: Theme.textMuted
                            selectionColor: Theme.accentSoft
                            selectedTextColor: Theme.text
                            font.family: Theme.monoFamily
                            font.pixelSize: Theme.fontSmall
                        }
                    }
                }
            }
        }

        // Placeholder until the block's widget exists (quizzes and cards: stage 6)
        Component {
            id: blockSegment
            Rectangle {
                property var seg: ({})
                implicitHeight: blockRow.implicitHeight + 24
                radius: Theme.radiusMedium
                color: Theme.card
                border.width: 1
                border.color: Theme.border
                Row {
                    id: blockRow
                    x: 14
                    y: 12
                    width: parent.width - 28
                    spacing: 12
                    Icon { name: "skills"; width: 20; height: 20; anchors.verticalCenter: parent.verticalCenter }
                    Column {
                        width: parent.width - 32
                        spacing: 2
                        Text {
                            width: parent.width
                            text: Theme.blockLabel(seg.type) + (seg.data && seg.data.title ? " — " + seg.data.title
                                  : seg.attrs && seg.attrs.path ? " — " + seg.attrs.path : "")
                            color: Theme.text
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                        }
                        Text {
                            width: parent.width
                            text: qsTr("This block will become interactive in a later version of BrainFeeder.")
                            color: Theme.textMuted
                            font.pixelSize: Theme.fontSmall
                            wrapMode: Text.Wrap
                        }
                    }
                }
            }
        }

        // `bf:sim`: what the tutor changed in the simulation, with Undo; older answers offer Apply
        Component {
            id: simChangeSegment
            Rectangle {
                id: simChange
                objectName: "simChange"
                property var seg: ({})
                property int ref: -1
                property int rev: 0
                readonly property var info: { rev; return ref >= 0 ? simHost.changeInfo(ref) : ({}) }
                readonly property bool applied: info.values !== undefined
                readonly property bool undone: applied && info.undone
                // values from the block itself, before it is applied
                readonly property var planned: {
                    const set = seg.data && seg.data.set ? seg.data.set : {}
                    return Object.keys(set).map(k => ({ id: k, value: set[k] }))
                }
                readonly property var rows: applied ? info.values.map(v => ({ id: v.id, old: v.old, value: v["new"] })) : planned
                readonly property string action: applied ? info.action : (seg.data && seg.data.action || "")
                readonly property string note: applied ? info.note : (seg.data && seg.data.note || "")
                Connections {
                    target: simHost
                    function onHistoryChanged() { simChange.rev++ }
                    function onChanged() { simChange.rev++ }
                }

                implicitHeight: simChangeCol.implicitHeight + 24
                radius: Theme.radiusMedium
                color: Theme.note
                border.width: 1
                border.color: Theme.border
                opacity: undone ? 0.75 : 1

                Column {
                    id: simChangeCol
                    x: 14
                    y: 12
                    width: parent.width - 28
                    spacing: 6
                    Row {
                        width: parent.width
                        spacing: 8
                        Icon { name: "sim"; width: 16; height: 16; anchors.verticalCenter: parent.verticalCenter }
                        Text {
                            width: parent.width - 24
                            anchors.verticalCenter: parent.verticalCenter
                            text: !simChange.applied ? qsTr("The tutor suggests changing the simulation")
                                  : simChange.undone ? qsTr("Change undone") : qsTr("The tutor changed the simulation")
                            color: Theme.text
                            font.weight: Font.DemiBold
                            font.pixelSize: Theme.fontSmall + 1
                            elide: Text.ElideRight
                        }
                    }
                    Repeater {
                        model: simChange.rows
                        delegate: Text {
                            required property var modelData
                            width: simChangeCol.width
                            text: root.paramLabel(modelData.id) + ": "
                                  + (modelData.old !== undefined ? Fmt.num(modelData.old) + " → " : "")
                                  + Fmt.num(modelData.value) + root.paramUnit(modelData.id)
                            color: Theme.text
                            font.pixelSize: Theme.fontSmall + 1
                            font.strikeout: simChange.undone
                            wrapMode: Text.Wrap
                        }
                    }
                    Text {
                        visible: text !== ""
                        width: parent.width
                        text: root.actionText(simChange.action)
                        color: Theme.textMuted
                        font.pixelSize: Theme.fontSmall + 1
                    }
                    Text {
                        visible: simChange.note !== ""
                        width: parent.width
                        text: simChange.note
                        color: Theme.textMuted
                        font.pixelSize: Theme.fontSmall + 1
                        font.italic: true
                        wrapMode: Text.Wrap
                    }
                    Row {
                        spacing: 8
                        BFButton {
                            objectName: "simUndo"
                            visible: simChange.applied && !simChange.undone && simChange.rows.length > 0
                            implicitHeight: 28
                            iconName: "undo"
                            text: qsTr("Undo")
                            onClicked: simHost.undo(simChange.ref)
                        }
                        BFButton {
                            objectName: "simApply"
                            visible: simHost.active && (!simChange.applied || simChange.undone)
                            implicitHeight: 28
                            text: simChange.applied ? qsTr("Apply again") : qsTr("Apply")
                            onClicked: {
                                const id = simHost.applyBlock(simChange.seg.data)
                                if (id >= 0) simChange.ref = id
                            }
                        }
                        Text {
                            visible: !simHost.active && !simChange.applied
                            anchors.verticalCenter: parent.verticalCenter
                            text: qsTr("Open the simulation to apply this change.")
                            color: Theme.textFaint
                            font.pixelSize: Theme.fontSmall
                        }
                    }
                }
            }
        }

        // `bf:sim-task`: a task the app checks on the simulation's live readings
        Component {
            id: simTaskSegment
            Rectangle {
                id: simTask
                objectName: "simTask"
                property var seg: ({})
                property int ref: -1
                property int rev: 0
                property bool showHint: false
                readonly property string status: { rev; return ref >= 0 ? simHost.taskStatus(ref) : "" }
                readonly property bool done: status === "done"
                readonly property string hint: seg.data && seg.data.hint || ""
                Connections {
                    target: simHost
                    function onHistoryChanged() { simTask.rev++ }
                    function onChanged() { simTask.rev++ }
                }

                implicitHeight: simTaskCol.implicitHeight + 24
                radius: Theme.radiusMedium
                color: done ? Theme.alpha(Theme.success, 0.08) : Theme.card
                border.width: 1
                border.color: done ? Theme.alpha(Theme.success, 0.5) : Theme.alpha(Theme.accent, 0.45)
                Behavior on color { ColorAnimation { duration: 250 } }

                Column {
                    id: simTaskCol
                    x: 14
                    y: 12
                    width: parent.width - 28
                    spacing: 6
                    Row {
                        spacing: 8
                        Icon { name: simTask.done ? "check" : "sim"; width: 16; height: 16; anchors.verticalCenter: parent.verticalCenter }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: simTask.done ? qsTr("Task done") : simTask.status === "active" ? qsTr("Task · in progress") : qsTr("Task")
                            color: simTask.done ? Theme.success : Theme.accent
                            font.weight: Font.DemiBold
                            font.pixelSize: Theme.fontSmall + 1
                        }
                    }
                    Text {
                        width: parent.width
                        text: simTask.seg.data && simTask.seg.data.goal || ""
                        color: Theme.text
                        font.pixelSize: Theme.fontBody
                        wrapMode: Text.Wrap
                    }
                    Text {
                        visible: simTask.showHint
                        width: parent.width
                        text: simTask.hint
                        color: Theme.textMuted
                        font.pixelSize: Theme.fontSmall + 1
                        font.italic: true
                        wrapMode: Text.Wrap
                    }
                    Row {
                        spacing: 8
                        BFButton {
                            visible: simTask.hint !== "" && !simTask.done
                            implicitHeight: 28
                            text: simTask.showHint ? qsTr("Hide hint") : qsTr("Hint")
                            onClicked: simTask.showHint = !simTask.showHint
                        }
                        BFButton {
                            objectName: "simTaskStart"
                            visible: simTask.status === "" && simHost.active
                            implicitHeight: 28
                            text: qsTr("Start task")
                            onClicked: {
                                const id = simHost.addTaskBlock(simTask.seg.data)
                                if (id >= 0) simTask.ref = id
                            }
                        }
                        Text {
                            visible: simTask.status === "" && !simHost.active
                            anchors.verticalCenter: parent.verticalCenter
                            text: qsTr("Open the simulation to do this task.")
                            color: Theme.textFaint
                            font.pixelSize: Theme.fontSmall
                        }
                    }
                }
            }
        }

        Component {
            id: pendingSegment
            Row {
                property var seg: ({})
                spacing: 10
                Spinner { size: 16; anchors.verticalCenter: parent.verticalCenter }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: qsTr("%1: preparing…").arg(Theme.blockLabel(seg.type) + (seg.attrs && seg.attrs.path ? " " + seg.attrs.path : ""))
                          + (seg.text ? " " + qsTr("%n line(s)", "", seg.text.split("\n").length) : "")
                    color: Theme.textMuted
                    font.pixelSize: Theme.fontSmall + 1
                }
            }
        }

        // A block the app could not read: its raw text, the reason and a way to ask again
        Component {
            id: invalidSegment
            Rectangle {
                property var seg: ({})
                implicitHeight: invalidColumn.implicitHeight + 24
                radius: Theme.radiusMedium
                color: Theme.card
                border.width: 1
                border.color: Theme.alpha(Theme.warning, 0.6)
                Column {
                    id: invalidColumn
                    x: 14
                    y: 12
                    width: parent.width - 28
                    spacing: 8
                    Text {
                        width: parent.width
                        text: qsTr("Could not read the “%1” block: %2").arg(Theme.blockLabel(seg.type)).arg(
                                  seg.error === "unknown_type" ? qsTr("this app version does not know this block type")
                                : seg.error === "truncated" ? qsTr("the answer was cut off")
                                : qsTr("the data is not valid JSON"))
                        color: Theme.warning
                        font.pixelSize: Theme.fontSmall + 1
                        wrapMode: Text.Wrap
                    }
                    TextEdit {
                        width: parent.width
                        visible: seg.type !== "sim-file" && seg.type !== "sim-edit"   // whole files: too long to show
                        text: visible ? seg.text || "" : ""
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.WrapAnywhere
                        textFormat: TextEdit.PlainText
                        color: Theme.textMuted
                        selectionColor: Theme.accentSoft
                        font.family: Theme.monoFamily
                        font.pixelSize: Theme.fontSmall
                    }
                    BFButton {
                        visible: root.isLast && !chat.generating && seg.error !== "unknown_type"
                                 && seg.type !== "sim-file" && seg.type !== "sim-edit"   // BuilderBar offers "Fix"
                        implicitHeight: 30
                        iconName: "refresh"
                        text: qsTr("Ask again")
                        onClicked: chat.send(qsTr("I could not read the bf:%1 block in your last answer. Please send that block again in full, with valid JSON.").arg(seg.type))
                    }
                }
            }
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
