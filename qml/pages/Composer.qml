import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Rectangle {
    id: root
    signal openAgentPage()

    function focusInput() { input.forceActiveFocus() }
    function send() {
        if (chat.generating || input.text.trim() === "")
            return
        chat.send(input.text)
        input.text = ""
    }

    // dictated text goes where the cursor is, separated from the words around it
    function insertDictated(text) {
        if (input.selectedText !== "") input.remove(input.selectionStart, input.selectionEnd)
        const at = input.cursorPosition
        const before = at > 0 && !/\s/.test(input.text[at - 1]) ? " " : ""
        const after = at < input.text.length && !/\s/.test(input.text[at]) ? " " : ""
        input.insert(at, before + text + after)
        input.cursorPosition = at + before.length + text.length
        root.focusInput()
    }
    Connections { target: voice; function onRecognized(text) { root.insertDictated(text) } }

    readonly property bool narrow: width < 430        // the smallest window: the speed chip shows only its sign
    readonly property bool overBudget: chat.contextTokens > chat.contextWarnTokens

    implicitHeight: layout.implicitHeight + 20
    radius: 18
    color: Theme.composer
    border.width: 1
    border.color: input.activeFocus ? Theme.alpha(Theme.accent, 0.5) : Theme.borderStrong
    Behavior on border.color { ColorAnimation { duration: Theme.animMs } }

    ColumnLayout {
        id: layout
        anchors.fill: parent
        anchors.margins: 10
        spacing: 6

        // Attached context chips
        Flow {
            Layout.fillWidth: true
            spacing: 6
            visible: chipRepeater.count > 0

            Repeater {
                id: chipRepeater
                model: {
                    skills.model.count; materials.model.count  // dependencies
                    const out = []
                    for (const id of chat.activeSkillIds) {
                        for (let i = 0; i < skills.model.count; ++i) {
                            const s = skills.model.get(i)
                            if (s.skillId === id) out.push({ kind: "skill", id: id, label: s.name })
                        }
                    }
                    for (const id of chat.activeMaterialIds) {
                        for (let i = 0; i < materials.model.count; ++i) {
                            const m = materials.model.get(i)
                            if (m.materialId === id) out.push({ kind: "material", id: id, label: m.filename })
                        }
                    }
                    return out
                }
                delegate: Rectangle {
                    required property var modelData
                    height: 28
                    width: chipRow.implicitWidth + 16
                    radius: 14
                    color: modelData.kind === "skill" ? Theme.accentSoft : Theme.infoSoft
                    Row {
                        id: chipRow
                        anchors.centerIn: parent
                        spacing: 6
                        Icon {
                            name: modelData.kind === "skill" ? "skills" : "materials"
                            width: 14
                            height: 14
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Text {
                            text: modelData.label
                            font.pixelSize: Theme.fontSmall
                            color: Theme.text
                            elide: Text.ElideMiddle
                            width: Math.min(implicitWidth, 200)
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Text {
                            text: "×"
                            font.pixelSize: 15
                            color: Theme.textMuted
                            anchors.verticalCenter: parent.verticalCenter
                            MouseArea {
                                anchors.fill: parent
                                anchors.margins: -4
                                cursorShape: Qt.PointingHandCursor
                                onClicked: modelData.kind === "skill" ? chat.toggleSkill(modelData.id) : chat.toggleMaterial(modelData.id)
                            }
                        }
                    }
                }
            }
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(Math.max(input.implicitHeight, 44), 200)
            clip: true

            TextArea {
                id: input
                objectName: "composerInput"
                placeholderText: qsTr("Ask anything… (Enter to send, Shift+Enter for a new line)")
                placeholderTextColor: Theme.textFaint
                wrapMode: TextArea.Wrap
                color: Theme.text
                font.pixelSize: Theme.fontBody + 1
                selectByMouse: true
                selectionColor: Theme.accentSoft
                selectedTextColor: Theme.text
                background: null
                leftPadding: 6
                rightPadding: 6
                ContextMenu.menu: BFTextMenu { editor: input }
                Keys.onPressed: event => {
                    if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && !(event.modifiers & Qt.ShiftModifier)) {
                        root.send()
                        event.accepted = true
                    }
                }
            }
        }

        // Dictation: level and time while recording, then waiting for the text
        RowLayout {
            objectName: "dictation"
            Layout.fillWidth: true
            Layout.leftMargin: 6
            spacing: 10
            visible: voice.state !== ""

            Row {
                visible: voice.state === "recording"
                spacing: 3
                Layout.preferredHeight: 20
                Repeater {
                    model: 5
                    delegate: Rectangle {
                        required property int index
                        anchors.verticalCenter: parent.verticalCenter
                        width: 3
                        radius: 1.5
                        height: 4 + 16 * Math.max(0, voice.level - 0.3) / 0.7 * [0.55, 0.85, 1, 0.8, 0.5][index]
                        color: Theme.danger
                        Behavior on height { NumberAnimation { duration: 60 } }
                    }
                }
            }
            Spinner { visible: voice.state === "recognizing"; size: 16 }
            Text {
                Layout.fillWidth: true
                elide: Text.ElideRight
                color: Theme.textMuted
                font.pixelSize: Theme.fontSmall + 1
                text: voice.state === "recognizing"
                      ? qsTr("Recognizing speech…")
                      : qsTr("Recording %1 · it will be sent to %2").arg(Fmt.clock(voice.seconds)).arg(agent.providerName(voice.recognizer))
            }
            BFButton { objectName: "dictationCancel"; kind: "ghost"; implicitHeight: 30; text: qsTr("Cancel"); onClicked: voice.cancelRecording() }
            BFButton {
                objectName: "dictationDone"
                visible: voice.state === "recording"
                kind: "primary"
                implicitHeight: 30
                text: qsTr("Done")
                onClicked: voice.finishRecording()
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 6

            IconButton {
                icon: "clip"
                tooltip: qsTr("Attach skills and materials")
                onClicked: contextPopup.open()
            }

            Rectangle {
                id: modelChip
                objectName: "modelChip"
                implicitWidth: modelLabel.implicitWidth + 34
                implicitHeight: 28
                // the first to shrink (with "…") when the window is narrow
                Layout.fillWidth: true
                Layout.minimumWidth: 90
                Layout.maximumWidth: implicitWidth
                radius: 14
                color: chatPicker.opened ? Theme.accentSoft : modelArea.containsMouse ? Theme.hover : "transparent"
                Behavior on color { ColorAnimation { duration: Theme.animMs } }
                Text {
                    id: modelLabel
                    anchors.left: parent.left
                    anchors.leftMargin: 10
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(implicitWidth, parent.width - 34)
                    elide: Text.ElideRight
                    text: agent.providerName(agent.provider) + " · " + (agent.model || qsTr("no model"))
                    color: chatPicker.opened ? Theme.text : Theme.textMuted
                    font.pixelSize: Theme.fontSmall
                }
                Icon {
                    anchors.right: parent.right
                    anchors.rightMargin: 9
                    anchors.verticalCenter: parent.verticalCenter
                    name: "chevron-down"
                    width: 13
                    height: 13
                    rotation: chatPicker.opened ? 180 : 0
                    Behavior on rotation { NumberAnimation { duration: 160 } }
                }
                MouseArea {
                    id: modelArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        if (chatPicker.opened) { chatPicker.close(); return }
                        agent.keysVersion
                        const withKeys = agent.providers.filter(p => agent.hasKey(p.id)).map(p => p.id)
                        chatPicker.openFor(withKeys.length ? withKeys : [agent.provider], agent.provider, agent.model)
                    }
                }

                ModelPicker {
                    id: chatPicker
                    objectName: "chatModelPicker"
                    y: -height - 10
                    x: -10
                    onPicked: (provider, model) => {
                        agent.save(provider, model, agent.rules)
                        win.notify(qsTr("Model: %1").arg(model), "success")
                    }
                }
            }

            Rectangle {
                id: speedChip
                objectName: "speedChip"
                implicitWidth: speedLabel.implicitWidth + 34
                implicitHeight: 28
                radius: 14
                color: speedMenu.opened ? Theme.accentSoft : speedArea.containsMouse ? Theme.hover : "transparent"
                Behavior on color { ColorAnimation { duration: Theme.animMs } }
                Text {
                    id: speedLabel
                    anchors.left: parent.left
                    anchors.leftMargin: 10
                    anchors.verticalCenter: parent.verticalCenter
                    text: (agent.speed === "fast" ? "⚡ " : agent.speed === "deep" ? "◆ " : "◐ ") + (root.narrow ? "" : Theme.speedLabel(agent.speed))
                    color: speedMenu.opened ? Theme.text : Theme.textMuted
                    font.pixelSize: Theme.fontSmall
                }
                Icon {
                    anchors.right: parent.right
                    anchors.rightMargin: 9
                    anchors.verticalCenter: parent.verticalCenter
                    name: "chevron-down"
                    width: 13
                    height: 13
                    rotation: speedMenu.opened ? 180 : 0
                    Behavior on rotation { NumberAnimation { duration: 160 } }
                }
                MouseArea {
                    id: speedArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: speedMenu.opened ? speedMenu.close() : speedMenu.open()
                }
                ToolTip.visible: speedArea.containsMouse && !speedMenu.opened
                ToolTip.text: qsTr("Response speed: %1").arg(Theme.speedHint(agent.speed))

                Menu {
                    id: speedMenu
                    objectName: "speedMenu"
                    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutsideParent  // the chip toggles it
                    y: -implicitHeight - 8
                    width: 290
                    Repeater {
                        model: ["fast", "balanced", "deep"]
                        // Two-line item: name on top, description below, check mark on the right
                        delegate: MenuItem {
                            id: speedItem
                            required property string modelData
                            readonly property bool active: agent.speed === modelData
                            text: Theme.speedLabel(modelData)
                            topPadding: 8
                            bottomPadding: 8
                            onTriggered: agent.setSpeed(modelData)

                            contentItem: RowLayout {
                                spacing: 10
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Text {
                                        Layout.fillWidth: true
                                        text: speedItem.text
                                        color: Theme.text
                                        font.pixelSize: 13
                                        font.weight: speedItem.active ? Font.DemiBold : Font.Normal
                                        elide: Text.ElideRight
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        text: Theme.speedHint(speedItem.modelData)
                                        color: Theme.textMuted
                                        font.pixelSize: 11
                                        wrapMode: Text.Wrap
                                    }
                                }
                                Icon {
                                    Layout.alignment: Qt.AlignVCenter
                                    name: "check"
                                    width: 16
                                    height: 16
                                    opacity: speedItem.active ? 1 : 0
                                }
                            }
                        }
                    }
                }
            }

            Rectangle {
                id: modeChip
                objectName: "modeChip"
                implicitWidth: modeLabel.width + 34
                implicitHeight: 28
                radius: 14
                color: modeMenu.opened ? Theme.accentSoft : chat.chatMode !== "" ? Theme.alpha(Theme.accent, 0.12)
                       : modeArea.containsMouse ? Theme.hover : "transparent"
                Behavior on color { ColorAnimation { duration: Theme.animMs } }
                Text {
                    id: modeLabel
                    width: Math.min(implicitWidth, Math.max(40, root.width - (root.narrow ? 316 : 358)))  // keep the send button inside
                    elide: Text.ElideRight
                    anchors.left: parent.left
                    anchors.leftMargin: 10
                    anchors.verticalCenter: parent.verticalCenter
                    text: chat.chatMode === "" ? qsTr("Mode") : Theme.modeLabel(chat.chatMode)
                    color: modeMenu.opened || chat.chatMode !== "" ? Theme.text : Theme.textMuted
                    font.pixelSize: Theme.fontSmall
                }
                Icon {
                    anchors.right: parent.right
                    anchors.rightMargin: 9
                    anchors.verticalCenter: parent.verticalCenter
                    name: "chevron-down"
                    width: 13
                    height: 13
                    rotation: modeMenu.opened ? 180 : 0
                    Behavior on rotation { NumberAnimation { duration: 160 } }
                }
                MouseArea {
                    id: modeArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: modeMenu.opened ? modeMenu.close() : modeMenu.open()
                }
                ToolTip.visible: modeArea.containsMouse && !modeMenu.opened
                ToolTip.text: qsTr("How the tutor teaches in this chat: %1").arg(Theme.modeHint(chat.chatMode))

                Menu {
                    id: modeMenu
                    objectName: "modeMenu"
                    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutsideParent  // the chip toggles it
                    y: -implicitHeight - 8
                    width: 320
                    Repeater {
                        model: [{ modeId: "", name: "", description: "" }].concat(chat.modes)
                        delegate: MenuItem {
                            id: modeItem
                            required property var modelData
                            readonly property bool active: chat.chatMode === modelData.modeId
                            text: Theme.modeLabel(modelData.modeId, modelData.name)
                            topPadding: 8
                            bottomPadding: 8
                            onTriggered: chat.setMode(modelData.modeId)

                            contentItem: RowLayout {
                                spacing: 10
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Text {
                                        Layout.fillWidth: true
                                        text: modeItem.text
                                        color: Theme.text
                                        font.pixelSize: 13
                                        font.weight: modeItem.active ? Font.DemiBold : Font.Normal
                                        elide: Text.ElideRight
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        text: Theme.modeHint(modeItem.modelData.modeId, modeItem.modelData.description)
                                        color: Theme.textMuted
                                        font.pixelSize: 11
                                        wrapMode: Text.Wrap
                                    }
                                }
                                Icon {
                                    Layout.alignment: Qt.AlignVCenter
                                    name: "check"
                                    width: 16
                                    height: 16
                                    opacity: modeItem.active ? 1 : 0
                                }
                            }
                        }
                    }
                    MenuSeparator { visible: chat.chatMode !== ""; height: visible ? implicitHeight : 0 }
                    MenuItem {
                        objectName: "copyModeItem"
                        visible: chat.chatMode !== ""
                        height: visible ? implicitHeight : 0
                        text: qsTr("Copy to my skills to edit")
                        onTriggered: {
                            const id = chat.chatMode
                            if (skills.create(Theme.modeLabel(id), Theme.modeHint(id), chat.modeText(id)))
                                win.notify(qsTr("“%1” is now in Skills: edit it there and turn it on in a chat").arg(Theme.modeLabel(id)), "success")
                        }
                    }
                }
            }

            Item { Layout.fillWidth: true }

            IconButton {
                objectName: "micButton"
                visible: voice.canRecord
                enabled: voice.state === ""
                icon: "mic"
                tooltip: voice.recognizer !== ""
                         ? qsTr("Dictate. The recording goes to %1 with your key and is paid.").arg(agent.providerName(voice.recognizer))
                         : qsTr("Dictate (needs an OpenAI or Gemini key)")
                onClicked: voice.startRecording()
            }

            Rectangle {
                width: 34
                height: 34
                radius: 17
                readonly property bool canSend: input.text.trim() !== ""
                color: chat.generating ? Theme.text : canSend ? Theme.accent : Theme.pressed
                Behavior on color { ColorAnimation { duration: Theme.animMs } }

                Rectangle {
                    visible: chat.generating
                    anchors.centerIn: parent
                    width: 11
                    height: 11
                    radius: 2.5
                    color: Theme.dark ? "#16161B" : "white"
                }
                Text {
                    visible: !chat.generating
                    anchors.centerIn: parent
                    anchors.verticalCenterOffset: -1
                    text: "↑"
                    color: Theme.accentInk
                    font.pixelSize: 18
                    font.weight: Font.Bold
                }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: chat.generating ? chat.stop() : root.send()
                }
                ToolTip.visible: sendHover.hovered
                ToolTip.text: chat.generating ? qsTr("Stop") : qsTr("Send")
                ToolTip.delay: 500
                HoverHandler { id: sendHover }
            }
        }
    }

    // Skills / materials picker
    Popup {
        id: contextPopup
        y: -height - 8
        width: 360
        height: Math.min(440, pickerColumn.implicitHeight + 24)
        padding: 12
        background: Rectangle {
            radius: 14
            color: Theme.surface
            border.width: 1
            border.color: Theme.border
        }

        ScrollView {
            anchors.fill: parent
            clip: true
            contentWidth: availableWidth

            ColumnLayout {
                id: pickerColumn
                width: parent.width
                spacing: 4

                component PickerRow: Rectangle {
                    id: pickerRow
                    property string label
                    property string sublabel
                    property bool checked
                    signal toggled()
                    Layout.fillWidth: true
                    height: 40
                    radius: Theme.radiusSmall
                    color: rowArea.containsMouse ? Theme.hover : "transparent"
                    Rectangle {
                        id: box
                        width: 18
                        height: 18
                        radius: 5
                        x: 8
                        anchors.verticalCenter: parent.verticalCenter
                        color: pickerRow.checked ? Theme.accent : Theme.field
                        border.width: pickerRow.checked ? 0 : 1.5
                        border.color: Theme.borderStrong
                        Icon { anchors.centerIn: parent; name: "check"; width: 12; height: 12; visible: pickerRow.checked }
                    }
                    Column {
                        anchors.left: box.right
                        anchors.leftMargin: 10
                        anchors.right: parent.right
                        anchors.rightMargin: 8
                        anchors.verticalCenter: parent.verticalCenter
                        Text { width: parent.width; text: pickerRow.label; color: Theme.text; font.pixelSize: Theme.fontBody - 1; elide: Text.ElideRight }
                        Text { width: parent.width; visible: text !== ""; text: pickerRow.sublabel; color: Theme.textFaint; font.pixelSize: Theme.fontSmall - 1; elide: Text.ElideRight }
                    }
                    MouseArea { id: rowArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: pickerRow.toggled() }
                }

                Text { text: qsTr("Skills"); font.weight: Font.DemiBold; color: Theme.textMuted; font.pixelSize: Theme.fontSmall; Layout.leftMargin: 8 }
                Text {
                    visible: skills.model.count === 0
                    text: qsTr("No skills yet — add them on the Skills page.")
                    color: Theme.textFaint
                    font.pixelSize: Theme.fontSmall
                    Layout.leftMargin: 8
                }
                Repeater {
                    model: skills.model
                    delegate: PickerRow {
                        required property int skillId
                        required property string name
                        required property string description
                        label: name
                        sublabel: description
                        checked: chat.activeSkillIds.indexOf(skillId) >= 0
                        onToggled: chat.toggleSkill(skillId)
                    }
                }

                Item { Layout.preferredHeight: 6 }
                Text { text: qsTr("Additional Materials"); font.weight: Font.DemiBold; color: Theme.textMuted; font.pixelSize: Theme.fontSmall; Layout.leftMargin: 8 }
                Text {
                    visible: materials.model.count === 0
                    text: qsTr("No materials yet — upload them on the Additional Materials page.")
                    color: Theme.textFaint
                    font.pixelSize: Theme.fontSmall
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                    Layout.leftMargin: 8
                }
                Repeater {
                    model: materials.model
                    delegate: PickerRow {
                        required property int materialId
                        required property string filename
                        required property int charCount
                        label: filename
                        sublabel: qsTr("≈ %1k tokens").arg(Math.round(charCount / 300) / 10)
                        checked: chat.activeMaterialIds.indexOf(materialId) >= 0
                        onToggled: chat.toggleMaterial(materialId)
                    }
                }
            }
        }
    }

    // Context size and the chat's tokens/cost: a faint line under the box, so the controls row stays free
    Row {
        anchors.top: parent.bottom
        anchors.topMargin: 4
        anchors.right: parent.right
        anchors.rightMargin: 14
        spacing: 12

        Text {
            visible: chat.contextTokens > 0
            text: qsTr("context ≈ %1k tokens").arg(Math.round(chat.contextTokens / 100) / 10)
            color: root.overBudget ? Theme.warning : Theme.textFaint
            font.pixelSize: Theme.fontSmall
            ToolTip.visible: root.overBudget && warnHover.hovered
            ToolTip.text: qsTr("Large context: answers will be slower and more expensive, and the model may not fit it all.")
            HoverHandler { id: warnHover }
        }

        Text {
            visible: chat.chatTokens > 0
            text: chat.chatCostUsd >= 0
                  ? qsTr("chat: %1 tokens · %2").arg(Fmt.tokens(chat.chatTokens)).arg(Fmt.usd(chat.chatCostUsd))
                  : qsTr("chat: %1 tokens").arg(Fmt.tokens(chat.chatTokens))
            color: Theme.textFaint
            font.pixelSize: Theme.fontSmall
            ToolTip.visible: chatCostHover.hovered
            ToolTip.delay: 400
            ToolTip.text: qsTr("Tokens and estimated cost of all answers in this chat. The provider's bill is the exact figure.")
            HoverHandler { id: chatCostHover }
        }
    }
}
