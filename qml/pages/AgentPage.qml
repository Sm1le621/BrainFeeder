import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: page

    property string selProvider: agent.provider
    property string statusText: ""
    property bool statusOk: false
    readonly property var providerInfo: {
        for (const p of agent.providers) if (p.id === selProvider) return p
        return { id: "", name: "", keyUrl: "" }
    }
    readonly property bool keyStored: { agent.keysVersion; return agent.hasKey(selProvider) }
    readonly property bool busy: { agent.busyVersion; return agent.isBusy(selProvider) }
    readonly property bool dirty: selProvider !== agent.provider || modelBox.editText !== agent.model || rulesArea.text !== agent.rules

    function loadFromSaved() {
        selProvider = agent.provider
        modelBox.syncModel(agent.model)
        rulesArea.text = agent.rules
    }

    Component.onCompleted: loadFromSaved()
    Connections {
        target: agent
        function onSettingsChanged() { page.loadFromSaved() }
        function onConnectionTested(provider, ok, code, detail) {
            if (provider !== page.selProvider) return
            page.statusOk = ok
            page.statusText = ok ? qsTr("Connected. %1 models available.").arg(detail) : Errors.message(code, detail)
        }
        function onModelsChanged() { modelBox.syncModel(modelBox.editText) }
    }

    onSelProviderChanged: {
        statusText = ""
        keyField.text = ""
        modelBox.syncModel(selProvider === agent.provider ? agent.model : "")
    }

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: Math.min(parent.width - 56, 760)
            x: (parent.width - width) / 2
            spacing: 18

            Item { Layout.preferredHeight: 2 }

            PageHeader {
                Layout.fillWidth: true
                title: qsTr("Agent")
                subtitle: qsTr("Choose the AI provider and model, add your API key and describe how the agent should behave.")
            }

            // ---- Provider ----
            Text { text: qsTr("Provider"); font.weight: Font.DemiBold; color: Theme.text }
            GridLayout {
                Layout.fillWidth: true
                columns: page.width > 760 ? 4 : 2
                columnSpacing: 10
                rowSpacing: 10
                Repeater {
                    model: agent.providers
                    delegate: Rectangle {
                        id: provCard
                        required property var modelData
                        readonly property bool active: modelData.id === page.selProvider
                        readonly property bool hasKey: { agent.keysVersion; return agent.hasKey(modelData.id) }
                        Layout.fillWidth: true
                        Layout.preferredHeight: 64
                        radius: Theme.radiusMedium
                        color: active ? "white" : provArea.containsMouse ? Qt.rgba(1, 1, 1, 0.85) : Qt.rgba(1, 1, 1, 0.55)
                        border.width: active ? 2 : 1
                        border.color: active ? Theme.accent : Theme.border
                        Column {
                            anchors.left: parent.left
                            anchors.leftMargin: 14
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 4
                            Text { text: provCard.modelData.name; font.weight: Font.DemiBold; color: Theme.text }
                            Row {
                                spacing: 6
                                Rectangle { width: 7; height: 7; radius: 3.5; anchors.verticalCenter: parent.verticalCenter; color: provCard.hasKey ? Theme.success : Theme.textFaint }
                                Text { text: provCard.hasKey ? qsTr("key saved") : qsTr("no key"); font.pixelSize: Theme.fontSmall; color: Theme.textMuted }
                            }
                        }
                        MouseArea { id: provArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.selProvider = provCard.modelData.id }
                    }
                }
            }

            // ---- API key ----
            Card {
                Layout.fillWidth: true
                implicitHeight: keyCol.implicitHeight + 32
                ColumnLayout {
                    id: keyCol
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 10
                    RowLayout {
                        Layout.fillWidth: true
                        Icon { name: "key"; width: 18; height: 18 }
                        Text { text: qsTr("API key — %1").arg(page.providerInfo.name); font.weight: Font.DemiBold; color: Theme.text; Layout.fillWidth: true }
                        Text {
                            text: "<a style='color:#6C5CE7; text-decoration:none' href='" + page.providerInfo.keyUrl + "'>" + qsTr("Get a key") + " ↗</a>"
                            textFormat: Text.RichText
                            linkColor: Theme.accent
                            font.pixelSize: Theme.fontSmall + 1
                            onLinkActivated: link => Qt.openUrlExternally(link)
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        text: qsTr("Keys are stored only in the system credential store (Windows Credential Manager), never in the database.")
                        color: Theme.textMuted
                        font.pixelSize: Theme.fontSmall
                        wrapMode: Text.Wrap
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        BFTextField {
                            id: keyField
                            Layout.fillWidth: true
                            echoMode: showKey.checked ? TextInput.Normal : TextInput.Password
                            placeholderText: page.keyStored ? qsTr("•••••••• saved — paste a new key to replace") : qsTr("Paste your API key")
                            onAccepted: saveKeyBtn.clicked()
                        }
                        IconButton {
                            id: showKey
                            property bool checked: false
                            icon: "eye"
                            tooltip: checked ? qsTr("Hide") : qsTr("Show")
                            hoverColor: checked ? Theme.accentSoft : Theme.hover
                            color: checked ? Theme.accentSoft : "transparent"
                            onClicked: checked = !checked
                        }
                    }
                    RowLayout {
                        spacing: 8
                        BFButton {
                            id: saveKeyBtn
                            kind: "primary"
                            text: qsTr("Save key")
                            enabled: keyField.text.trim() !== ""
                            onClicked: {
                                agent.saveKey(page.selProvider, keyField.text)
                                keyField.text = ""
                                win.notify(qsTr("Key saved to keyring"), "success")
                                agent.testConnection(page.selProvider)
                            }
                        }
                        BFButton { text: qsTr("Test connection"); enabled: page.keyStored && !page.busy; onClicked: { page.statusText = ""; agent.testConnection(page.selProvider) } }
                        BFButton { kind: "danger"; text: qsTr("Delete key"); visible: page.keyStored; onClicked: { agent.deleteKey(page.selProvider); page.statusText = "" } }
                        BusyIndicator { running: page.busy; visible: running; implicitWidth: 28; implicitHeight: 28 }
                    }
                    Text {
                        visible: page.statusText !== ""
                        Layout.fillWidth: true
                        text: page.statusText
                        color: page.statusOk ? Theme.success : Theme.danger
                        font.pixelSize: Theme.fontSmall + 1
                        wrapMode: Text.Wrap
                    }
                }
            }

            // ---- Model ----
            Text { text: qsTr("Model"); font.weight: Font.DemiBold; color: Theme.text }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                ComboBox {
                    id: modelBox
                    Layout.fillWidth: true
                    implicitHeight: 40
                    editable: true
                    model: { agent.modelsVersion; return agent.modelsFor(page.selProvider) }
                    font.pixelSize: Theme.fontBody

                    function syncModel(name) {
                        const idx = find(name)
                        if (idx >= 0) currentIndex = idx
                        else { currentIndex = -1; if (name === "" && count > 0) currentIndex = 0 }
                        editText = (idx >= 0 || name === "") ? (currentIndex >= 0 ? textAt(currentIndex) : "") : name
                    }

                    contentItem: TextField {
                        leftPadding: 12
                        rightPadding: modelBox.indicator.width + 8
                        text: modelBox.editText
                        font: modelBox.font
                        color: Theme.text
                        placeholderText: qsTr("Model name")
                        placeholderTextColor: Theme.textFaint
                        selectByMouse: true
                        selectionColor: Theme.accentSoft
                        selectedTextColor: Theme.text
                        verticalAlignment: Text.AlignVCenter
                        background: null
                        onTextEdited: modelBox.editText = text
                        onAccepted: modelBox.accepted()
                    }
                    indicator: Text {
                        x: modelBox.width - width - 12
                        y: (modelBox.height - height) / 2
                        text: "⌄"
                        font.pixelSize: 18
                        color: Theme.textMuted
                    }
                    background: Rectangle {
                        radius: Theme.radiusMedium
                        color: Theme.field
                        border.width: modelBox.activeFocus ? 2 : 1
                        border.color: modelBox.activeFocus ? Theme.accent : Theme.border
                    }
                    popup.background: Rectangle {
                        radius: Theme.radiusMedium
                        color: "white"
                        border.width: 1
                        border.color: Theme.border
                    }
                }
                IconButton {
                    icon: "refresh"
                    tooltip: qsTr("Load the model list from the provider")
                    enabled: page.keyStored && !page.busy
                    onClicked: agent.refreshModels(page.selProvider)
                }
            }
            Text {
                Layout.fillWidth: true
                visible: modelBox.count === 0
                text: qsTr("Save an API key and press ⟳ to load the available models, or type a model name.")
                color: Theme.textMuted
                font.pixelSize: Theme.fontSmall
                wrapMode: Text.Wrap
            }

            // ---- Rules ----
            RowLayout {
                Layout.fillWidth: true
                Text { text: qsTr("Agent rules"); font.weight: Font.DemiBold; color: Theme.text; Layout.fillWidth: true }
                BFButton { kind: "ghost"; text: qsTr("Insert default rules"); onClicked: rulesArea.text = agent.defaultRules }
            }
            BFTextArea {
                id: rulesArea
                Layout.fillWidth: true
                Layout.preferredHeight: 220
                placeholderText: agent.defaultRules
            }
            Text {
                Layout.fillWidth: true
                text: qsTr("System instructions sent with every message. If empty, the default rules shown above are used.")
                color: Theme.textMuted
                font.pixelSize: Theme.fontSmall
                wrapMode: Text.Wrap
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.bottomMargin: 28
                Text {
                    visible: page.dirty
                    text: qsTr("Unsaved changes")
                    color: Theme.warning
                    font.pixelSize: Theme.fontSmall + 1
                }
                Item { Layout.fillWidth: true }
                BFButton { text: qsTr("Reset"); enabled: page.dirty; onClicked: page.loadFromSaved() }
                BFButton {
                    kind: "primary"
                    text: qsTr("Save settings")
                    enabled: page.dirty
                    onClicked: {
                        agent.save(page.selProvider, modelBox.editText, rulesArea.text)
                        win.notify(qsTr("Agent settings saved"), "success")
                    }
                }
            }
        }
    }
}
