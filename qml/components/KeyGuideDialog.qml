import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// "How to get an API key" popup: link to the provider console + short step-by-step guide.
Popup {
    id: root
    property string provider: "anthropic"
    property string providerName: ""
    property string url: ""

    function openFor(providerId, name, keyUrl) {
        provider = providerId
        providerName = name
        url = keyUrl
        open()
    }

    readonly property var guide: {
        switch (provider) {
        case "anthropic": return {
            steps: [
                qsTr("Open the Claude Console and sign in (or create an account)."),
                qsTr("Go to Settings → API keys and press “Create key”."),
                qsTr("Give the key a name and copy it — it starts with sk-ant- and is shown only once."),
                qsTr("Add credits in Settings → Billing: API usage is paid separately from a Claude subscription."),
                qsTr("Paste the key here and press “Save key”.")
            ],
            note: qsTr("Paid by usage. Haiku is the cheapest model, Opus the most capable.")
        }
        case "openai": return {
            steps: [
                qsTr("Open the OpenAI Platform and sign in."),
                qsTr("Go to API keys and press “Create new secret key”."),
                qsTr("Copy the key — it starts with sk- and is shown only once."),
                qsTr("Add a payment method or credits in Billing: a ChatGPT subscription does not include API access."),
                qsTr("Paste the key here and press “Save key”.")
            ],
            note: qsTr("Paid by usage. Smaller “mini” models are much cheaper.")
        }
        case "gemini": return {
            steps: [
                qsTr("Open Google AI Studio and sign in with your Google account."),
                qsTr("Press “Create API key” and choose (or create) a Google Cloud project."),
                qsTr("Copy the key — it starts with AIza."),
                qsTr("Paste the key here and press “Save key”.")
            ],
            note: qsTr("Has a free tier with request limits — a good way to start. Enable billing in AI Studio for higher limits.")
        }
        case "openrouter": return {
            steps: [
                qsTr("Open OpenRouter and sign in."),
                qsTr("Go to Settings → Keys and press “Create key”."),
                qsTr("Copy the key — it starts with sk-or- and is shown only once."),
                qsTr("Add credits for paid models; models marked “:free” work without credits but with limits."),
                qsTr("Paste the key here and press “Save key”.")
            ],
            note: qsTr("One key gives access to models from many companies (Claude, Gemini, GPT, Llama…).")
        }
        default: return { steps: [], note: "" }
        }
    }

    modal: true
    anchors.centerIn: Overlay.overlay
    width: 480
    padding: 24
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    Overlay.modal: Rectangle { color: Qt.rgba(0.95, 0.95, 0.97, 0.55) }
    background: Rectangle { radius: 18; color: Qt.rgba(1, 1, 1, 0.98); border.width: 1; border.color: Theme.border }
    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 160 }
            NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: 180; easing.type: Easing.OutCubic }
        }
    }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 120 } }

    contentItem: ColumnLayout {
        spacing: 14

        RowLayout {
            spacing: 12
            Rectangle {
                width: 38; height: 38; radius: 19
                color: Theme.accentSoft
                Icon { anchors.centerIn: parent; name: "key"; width: 19; height: 19 }
            }
            Text {
                Layout.fillWidth: true
                text: qsTr("How to get an API key — %1").arg(root.providerName)
                font.pixelSize: 17
                font.weight: Font.DemiBold
                color: Theme.text
                wrapMode: Text.Wrap
            }
            IconButton { icon: "close"; iconSize: 16; onClicked: root.close() }
        }

        // Steps
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 10
            Repeater {
                model: root.guide.steps
                delegate: RowLayout {
                    required property int index
                    required property string modelData
                    Layout.fillWidth: true
                    spacing: 12
                    Rectangle {
                        Layout.alignment: Qt.AlignTop
                        width: 24; height: 24; radius: 12
                        color: Theme.accent
                        Text { anchors.centerIn: parent; text: index + 1; color: "white"; font.pixelSize: 12; font.bold: true }
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.topMargin: 3
                        text: modelData
                        color: Theme.text
                        wrapMode: Text.Wrap
                        lineHeight: 1.1
                    }
                }
            }
        }

        // Note (pricing / free tier)
        Rectangle {
            Layout.fillWidth: true
            visible: root.guide.note !== ""
            implicitHeight: noteText.implicitHeight + 20
            radius: Theme.radiusMedium
            color: "#F6F4FF"
            border.width: 1
            border.color: Qt.rgba(0.42, 0.36, 0.9, 0.18)
            Text {
                id: noteText
                anchors.fill: parent
                anchors.margins: 10
                text: "💡  " + root.guide.note
                color: Theme.text
                font.pixelSize: Theme.fontSmall + 1
                wrapMode: Text.Wrap
            }
        }

        // Link
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 38
            radius: Theme.radiusMedium
            color: Theme.field
            border.width: 1
            border.color: Theme.border
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 4
                Text {
                    Layout.fillWidth: true
                    text: root.url
                    color: Theme.textMuted
                    font.pixelSize: Theme.fontSmall + 1
                    elide: Text.ElideMiddle
                }
                IconButton {
                    icon: "copy"
                    iconSize: 15
                    tooltip: qsTr("Copy link")
                    onClicked: {
                        clip.text = root.url
                        clip.selectAll()
                        clip.copy()
                        win.notify(qsTr("Link copied"), "success")
                    }
                }
            }
            TextEdit { id: clip; visible: false }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Item { Layout.fillWidth: true }
            BFButton { text: qsTr("Got it"); onClicked: root.close() }
            BFButton {
                kind: "primary"
                text: qsTr("Open website ↗")
                onClicked: Qt.openUrlExternally(root.url)
            }
        }
    }
}
