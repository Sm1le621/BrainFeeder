import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// Local models (Ollama / LM Studio): replaces the API-key card for the "local" provider.
Card {
    id: root
    property string guideTab: "ollama"   // "ollama" | "lmstudio"

    implicitHeight: col.implicitHeight + 32
    Component.onCompleted: localModels.refresh()

    function formatSize(bytes) {
        if (!bytes) return ""
        const gb = bytes / 1073741824
        return gb >= 1 ? qsTr("%1 GB").arg(gb.toLocaleString(Qt.locale(), "f", 1))
                       : qsTr("%1 MB").arg(Math.round(bytes / 1048576))
    }
    function link(url, label) {
        return "<a style='color:" + Theme.accent + "; text-decoration:none; font-weight:600' href='" + url + "'>" + label + "</a>"
    }

    ConfirmDialog {
        id: confirmRemove
        property string modelName
        onConfirmed: localModels.remove(modelName)
    }

    ColumnLayout {
        id: col
        anchors.fill: parent
        anchors.margins: 16
        spacing: 14

        // ---- header + runtime status ----
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Icon { name: "agent"; width: 18; height: 18 }
            Text { text: qsTr("Models on this computer"); font.weight: Font.DemiBold; color: Theme.text; Layout.fillWidth: true }
            Spinner { running: localModels.refreshing; size: 18 }
            IconButton { icon: "refresh"; tooltip: qsTr("Refresh"); onClicked: localModels.refresh() }
        }

        RowLayout {
            spacing: 8
            Repeater {
                model: [
                    { name: "Ollama", running: localModels.ollamaRunning },
                    { name: "LM Studio", running: localModels.lmstudioRunning }
                ]
                delegate: Rectangle {
                    required property var modelData
                    implicitWidth: statusRow.implicitWidth + 20
                    implicitHeight: 26
                    radius: 13
                    color: modelData.running ? Theme.alpha(Theme.success, 0.12) : Theme.hover
                    Row {
                        id: statusRow
                        anchors.centerIn: parent
                        spacing: 6
                        Rectangle {
                            width: 7; height: 7; radius: 3.5
                            anchors.verticalCenter: parent.verticalCenter
                            color: modelData.running ? Theme.success : Theme.textFaint
                        }
                        Text {
                            text: modelData.name + " · " + (!localModels.checked ? "…" : modelData.running ? qsTr("running") : qsTr("not found"))
                            color: modelData.running ? Theme.success : Theme.textMuted
                            font.pixelSize: Theme.fontSmall
                        }
                    }
                }
            }
        }

        // ---- tutorial ----
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: guideCol.implicitHeight + 24
            radius: Theme.radiusMedium
            color: Theme.note
            border.width: 1
            border.color: Theme.alpha(Theme.accent, 0.18)

            ColumnLayout {
                id: guideCol
                anchors.fill: parent
                anchors.margins: 12
                spacing: 10

                RowLayout {
                    Layout.fillWidth: true
                    Text { text: qsTr("How to download a model"); font.weight: Font.DemiBold; color: Theme.text; Layout.fillWidth: true }
                    Rectangle {
                        implicitWidth: 210
                        implicitHeight: 30
                        radius: 8
                        color: Theme.hover
                        Row {
                            anchors.fill: parent
                            anchors.margins: 2
                            Repeater {
                                model: [{ id: "ollama", label: "Ollama" }, { id: "lmstudio", label: "LM Studio" }]
                                delegate: Rectangle {
                                    required property var modelData
                                    width: parent.width / 2
                                    height: parent.height
                                    radius: 6
                                    color: root.guideTab === modelData.id ? Theme.surfaceRaised : "transparent"
                                    Text {
                                        anchors.centerIn: parent
                                        text: modelData.label
                                        color: Theme.text
                                        font.pixelSize: Theme.fontSmall
                                        font.weight: root.guideTab === modelData.id ? Font.DemiBold : Font.Normal
                                    }
                                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.guideTab = modelData.id }
                                }
                            }
                        }
                    }
                }

                Repeater {
                    model: root.guideTab === "ollama" ? [
                        qsTr("Install Ollama from %1 (or run <code>winget install Ollama.Ollama</code>). It runs in the background.").arg(root.link("https://ollama.com/download", "ollama.com")),
                        qsTr("Find a model on %1: add “GGUF” to the search (e.g. <i>Qwen2.5-7B-Instruct-GGUF</i>). With 8–16 GB of RAM pick 3–8B models in Q4_K_M quantization.").arg(root.link("https://huggingface.co/models?library=gguf&sort=trending", "Hugging Face")),
                        qsTr("Paste the repository link below — optionally with a quantization, e.g. <code>hf.co/bartowski/Qwen2.5-7B-Instruct-GGUF:Q4_K_M</code> — or a name from the Ollama library (<code>llama3.2</code>, <code>qwen2.5:7b</code>) and press “Download”.")
                    ] : [
                        qsTr("Install LM Studio from %1.").arg(root.link("https://lmstudio.ai", "lmstudio.ai")),
                        qsTr("Open the Discover tab, search for a model (it searches Hugging Face) and press Download."),
                        qsTr("Open the Developer tab and turn on “Start server” (port 1234). Downloaded models will appear in the list below.")
                    ]
                    delegate: RowLayout {
                        required property int index
                        required property string modelData
                        Layout.fillWidth: true
                        spacing: 10
                        Rectangle {
                            Layout.alignment: Qt.AlignTop
                            width: 20; height: 20; radius: 10
                            color: Theme.accent
                            Text { anchors.centerIn: parent; text: index + 1; color: Theme.accentInk; font.pixelSize: 11; font.bold: true }
                        }
                        Text {
                            Layout.fillWidth: true
                            Layout.topMargin: 1
                            // RichText: needed for <code> and styled links
                            text: "<style>code{font-family:'" + Theme.monoFamily + "'; background-color:" + Theme.hover + ";}</style>" + modelData
                            textFormat: Text.RichText
                            color: Theme.text
                            font.pixelSize: Theme.fontSmall + 1
                            wrapMode: Text.Wrap
                            onLinkActivated: link => Qt.openUrlExternally(link)
                            HoverHandler { cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
                        }
                    }
                }
            }
        }

        // ---- download (Ollama) ----
        RowLayout {
            Layout.fillWidth: true
            visible: !localModels.pulling
            spacing: 8
            BFTextField {
                id: pullField
                Layout.fillWidth: true
                placeholderText: qsTr("hf.co/… link or Ollama model name")
                enabled: localModels.ollamaRunning
                onAccepted: downloadBtn.clicked()
            }
            BFButton {
                id: downloadBtn
                kind: "primary"
                text: qsTr("Download")
                enabled: localModels.ollamaRunning && pullField.text.trim() !== ""
                onClicked: { localModels.pull(pullField.text); pullField.text = "" }
            }
        }
        Text {
            visible: localModels.checked && !localModels.ollamaRunning && !localModels.pulling
            Layout.fillWidth: true
            text: qsTr("Downloading from here needs Ollama running. Models from LM Studio are downloaded inside LM Studio.")
            color: Theme.textFaint
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.Wrap
        }

        // progress
        ColumnLayout {
            visible: localModels.pulling
            Layout.fillWidth: true
            spacing: 6
            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true
                    text: qsTr("Downloading %1…").arg(localModels.pullName)
                    color: Theme.text
                    elide: Text.ElideMiddle
                }
                Text {
                    visible: localModels.pullFraction >= 0
                    text: Math.round(localModels.pullFraction * 100) + "%"
                    color: Theme.textMuted
                }
                BFButton { kind: "ghost"; text: qsTr("Cancel"); implicitHeight: 30; onClicked: localModels.cancelPull() }
            }
            Rectangle {
                Layout.fillWidth: true
                height: 6
                radius: 3
                color: Theme.pressed
                clip: true
                Rectangle {
                    id: bar
                    height: parent.height
                    radius: 3
                    color: Theme.accent
                    width: localModels.pullFraction >= 0 ? parent.width * localModels.pullFraction : parent.width * 0.3
                    x: 0
                    Behavior on width { NumberAnimation { duration: 200 } }
                    // indeterminate: slide back and forth until sizes are known
                    SequentialAnimation on x {
                        running: localModels.pulling && localModels.pullFraction < 0
                        loops: Animation.Infinite
                        NumberAnimation { from: 0; to: bar.parent.width * 0.7; duration: 900; easing.type: Easing.InOutQuad }
                        NumberAnimation { from: bar.parent.width * 0.7; to: 0; duration: 900; easing.type: Easing.InOutQuad }
                    }
                }
            }
            Text {
                text: localModels.pullStatus
                color: Theme.textFaint
                font.pixelSize: Theme.fontSmall
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
        }

        // ---- downloaded models ----
        Text { text: qsTr("Downloaded models"); font.weight: Font.DemiBold; color: Theme.text; Layout.topMargin: 2 }
        Text {
            visible: localModels.models.count === 0
            Layout.fillWidth: true
            text: !localModels.checked ? qsTr("Checking…")
                : (localModels.ollamaRunning || localModels.lmstudioRunning) ? qsTr("No models yet — download one using the steps above.")
                : qsTr("Ollama and LM Studio were not found. Install one of them using the steps above.")
            color: Theme.textMuted
            font.pixelSize: Theme.fontSmall + 1
            wrapMode: Text.Wrap
        }
        Repeater {
            model: localModels.models
            delegate: Rectangle {
                id: modelRow
                required property string modelId
                required property string name
                required property string runtime
                required property var size
                Layout.fillWidth: true
                implicitHeight: 46
                radius: Theme.radiusMedium
                color: rowHover.hovered ? Theme.hover : "transparent"
                HoverHandler { id: rowHover }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 4
                    spacing: 10
                    Rectangle {
                        implicitWidth: rtText.implicitWidth + 14
                        implicitHeight: 20
                        radius: 10
                        color: modelRow.runtime === "Ollama" ? Theme.accentSoft : Theme.infoSoft
                        Text {
                            id: rtText
                            anchors.centerIn: parent
                            text: modelRow.runtime
                            color: modelRow.runtime === "Ollama" ? Theme.accent : Theme.info
                            font.pixelSize: 10
                            font.weight: Font.Medium
                        }
                    }
                    Text { Layout.fillWidth: true; text: modelRow.name; color: Theme.text; elide: Text.ElideMiddle }
                    Text { text: root.formatSize(modelRow.size); color: Theme.textFaint; font.pixelSize: Theme.fontSmall }
                    IconButton {
                        visible: modelRow.runtime === "Ollama"
                        icon: "trash"
                        iconSize: 15
                        danger: true
                        tooltip: qsTr("Delete from disk")
                        onClicked: {
                            confirmRemove.modelName = modelRow.name
                            confirmRemove.ask(qsTr("Delete model?"), qsTr("“%1” will be deleted from this computer.").arg(modelRow.name))
                        }
                    }
                }
            }
        }
    }
}
