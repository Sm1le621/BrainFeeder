import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: page

    property string selProvider: agent.provider
    property string selModel: agent.model
    readonly property bool isLocal: selProvider === "local"
    property string statusText: ""
    property bool statusOk: false
    readonly property var providerInfo: {
        for (const p of agent.providers) if (p.id === selProvider) return p
        return { id: "", name: "", keyUrl: "" }
    }
    readonly property bool keyStored: { agent.keysVersion; return agent.hasKey(selProvider) }
    readonly property bool busy: { agent.busyVersion; return agent.isBusy(selProvider) }
    readonly property bool dirty: selProvider !== agent.provider || selModel !== agent.model || rulesArea.text !== agent.rules

    function loadFromSaved() {
        selProvider = agent.provider
        selModel = agent.model
        rulesArea.text = agent.rules
    }

    Component.onCompleted: loadFromSaved()

    KeyGuideDialog { id: keyGuide; objectName: "keyGuide" }
    Connections {
        target: agent
        function onSettingsChanged() { page.loadFromSaved() }
        function onConnectionTested(provider, ok, code, detail) {
            if (provider !== page.selProvider) return
            page.statusOk = ok
            page.statusText = ok ? qsTr("Connected. %1 models available.").arg(detail) : Errors.message(code, detail)
        }
    }

    onSelProviderChanged: {
        statusText = ""
        keyField.text = ""
        if (selProvider === agent.provider) {
            selModel = agent.model
        } else {
            const models = agent.modelsFor(selProvider)
            selModel = models.length ? models[0] : ""
        }
    }

    SmoothScroll { parent: pageScroll.contentItem; flickable: pageScroll.contentItem }

    ScrollView {
        id: pageScroll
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
                columns: page.width > 820 ? 5 : 3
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
                        color: active ? Theme.surfaceRaised : provArea.containsMouse ? Theme.cardHover : Theme.card
                        border.width: active ? 2 : 1
                        border.color: active ? Theme.accent : Theme.border
                        Column {
                            anchors.left: parent.left
                            anchors.leftMargin: 14
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 4
                            Text {
                                width: provCard.width - 24
                                text: provCard.modelData.id === "local" ? qsTr("Local models") : provCard.modelData.name
                                font.weight: Font.DemiBold
                                color: Theme.text
                                elide: Text.ElideRight
                            }
                            Row {
                                spacing: 6
                                Rectangle { width: 7; height: 7; radius: 3.5; anchors.verticalCenter: parent.verticalCenter; color: (provCard.modelData.id === "local" ? (localModels.ollamaRunning || localModels.lmstudioRunning) : provCard.hasKey) ? Theme.success : Theme.textFaint }
                                Text {
                                    text: provCard.modelData.id !== "local" ? (provCard.hasKey ? qsTr("key saved") : qsTr("no key"))
                                        : !localModels.checked ? "Ollama / LM Studio"
                                        : (localModels.ollamaRunning || localModels.lmstudioRunning) ? qsTr("models: %1").arg(localModels.models.count)
                                        : qsTr("not running")
                                    font.pixelSize: Theme.fontSmall
                                    color: Theme.textMuted
                                }
                            }
                        }
                        MouseArea { id: provArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.selProvider = provCard.modelData.id }
                    }
                }
            }

            // ---- Local models (instead of an API key) ----
            LocalModelsCard {
                Layout.fillWidth: true
                visible: page.isLocal
            }

            // ---- API key ----
            Card {
                Layout.fillWidth: true
                visible: !page.isLocal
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
                        Rectangle {
                            implicitWidth: getKeyRow.implicitWidth + 20
                            implicitHeight: 28
                            radius: 14
                            color: getKeyArea.containsMouse ? Theme.accentSoft : "transparent"
                            Behavior on color { ColorAnimation { duration: Theme.animMs } }
                            Row {
                                id: getKeyRow
                                anchors.centerIn: parent
                                spacing: 6
                                Text { text: "?"; color: Theme.accent; font.bold: true; font.pixelSize: Theme.fontSmall + 1 }
                                Text { text: qsTr("Get a key"); color: Theme.accent; font.pixelSize: Theme.fontSmall + 1 }
                            }
                            MouseArea {
                                id: getKeyArea
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: keyGuide.openFor(page.selProvider, page.providerInfo.name, page.providerInfo.keyUrl)
                            }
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
                        BFPasswordField {
                            id: keyField
                            Layout.fillWidth: true
                            placeholderText: page.keyStored ? qsTr("•••••••• saved — paste a new key to replace") : qsTr("Paste your API key")
                            onAccepted: saveKeyBtn.clicked()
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
                        Spinner { running: page.busy; Layout.alignment: Qt.AlignVCenter }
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
                // Model selector: looks like a field, opens the compact ModelPicker
                Rectangle {
                    id: modelField
                    objectName: "modelField"
                    Layout.fillWidth: true
                    implicitHeight: 40
                    radius: Theme.radiusMedium
                    color: modelArea.containsMouse ? Theme.fieldHover : Theme.field
                    border.width: modelPicker.opened ? 2 : 1
                    border.color: modelPicker.opened ? Theme.accent : Theme.border
                    Behavior on color { ColorAnimation { duration: Theme.animMs } }

                    Text {
                        anchors.left: parent.left
                        anchors.leftMargin: 12
                        anchors.right: chevron.left
                        anchors.rightMargin: 8
                        anchors.verticalCenter: parent.verticalCenter
                        text: page.selModel || qsTr("Choose a model")
                        color: page.selModel ? Theme.text : Theme.textFaint
                        elide: Text.ElideMiddle
                    }
                    Icon {
                        id: chevron
                        anchors.right: parent.right
                        anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        name: "chevron-down"
                        width: 16
                        height: 16
                        rotation: modelPicker.opened ? 180 : 0
                        Behavior on rotation { NumberAnimation { duration: 160 } }
                    }
                    MouseArea {
                        id: modelArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: modelPicker.opened ? modelPicker.close() : modelPicker.openFor([page.selProvider], page.selProvider, page.selModel)
                    }

                    ModelPicker {
                        id: modelPicker
                        objectName: "agentModelPicker"
                        y: modelField.height + 6
                        width: modelField.width
                        onPicked: (provider, model) => page.selModel = model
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
                visible: { agent.modelsVersion; return !page.isLocal && agent.modelsFor(page.selProvider).length === 0 }
                text: qsTr("Save an API key and press ⟳ to load the available models, or type a model name in the search field.")
                color: Theme.textMuted
                font.pixelSize: Theme.fontSmall
                wrapMode: Text.Wrap
            }

            // ---- Speed (cloud models only) ----
            Text { visible: !page.isLocal; text: qsTr("Response speed"); font.weight: Font.DemiBold; color: Theme.text }
            Rectangle {
                visible: !page.isLocal
                Layout.fillWidth: true
                implicitHeight: 58
                radius: Theme.radiusMedium
                color: Theme.hover
                Row {
                    anchors.fill: parent
                    anchors.margins: 4
                    Repeater {
                        model: ["fast", "balanced", "deep"]
                        delegate: Rectangle {
                            required property string modelData
                            readonly property bool active: agent.speed === modelData
                            width: parent.width / 3
                            height: parent.height
                            radius: Theme.radiusSmall
                            color: active ? Theme.surfaceRaised : speedOpt.containsMouse ? Theme.hover : "transparent"
                            Behavior on color { ColorAnimation { duration: Theme.animMs } }
                            Column {
                                anchors.centerIn: parent
                                spacing: 2
                                Text {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    text: Theme.speedLabel(modelData)
                                    color: Theme.text
                                    font.weight: parent.parent.active ? Font.DemiBold : Font.Normal
                                }
                                Text {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    text: Theme.speedHint(modelData)
                                    color: Theme.textMuted
                                    font.pixelSize: Theme.fontSmall - 1
                                }
                            }
                            MouseArea { id: speedOpt; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: agent.setSpeed(modelData) }
                        }
                    }
                }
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
                        agent.save(page.selProvider, page.selModel, rulesArea.text)
                        win.notify(qsTr("Agent settings saved"), "success")
                    }
                }
            }
        }
    }
}
