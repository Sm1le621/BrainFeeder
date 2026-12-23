import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: page

    function languageName(code) {
        return code === "uk" ? "Українська" : code === "en" ? "English" : "Русский"
    }

    component ThemedSwitch: Switch {
        id: sw
        indicator: Rectangle {
            implicitWidth: 40
            implicitHeight: 22
            x: sw.leftPadding
            y: (sw.height - height) / 2
            radius: 11
            color: sw.checked ? Theme.accent : Theme.pressed
            Behavior on color { ColorAnimation { duration: Theme.animMs } }
            Rectangle {
                x: sw.checked ? parent.width - width - 3 : 3
                y: 3
                width: 16
                height: 16
                radius: 8
                color: "white"
                Behavior on x { NumberAnimation { duration: Theme.animMs } }
            }
        }
    }

    Popup {
        id: deleteDialog
        objectName: "deleteAccountDialog"
        modal: true
        anchors.centerIn: Overlay.overlay
        width: 440
        padding: 24
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        onOpened: { confirmField.text = ""; confirmField.forceActiveFocus() }

        Overlay.modal: Rectangle { color: Theme.overlay }
        background: Rectangle { radius: 18; color: Theme.surface; border.width: 1; border.color: Theme.border }
        enter: Transition {
            ParallelAnimation {
                NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 160 }
                NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: 180; easing.type: Easing.OutCubic }
            }
        }
        exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 120 } }

        readonly property bool matches: confirmField.text.trim() === auth.nickname

        contentItem: ColumnLayout {
            spacing: 12
            RowLayout {
                spacing: 12
                Rectangle {
                    width: 38; height: 38; radius: 19
                    color: Theme.dangerSoft
                    Icon { anchors.centerIn: parent; name: "trash"; width: 18; height: 18 }
                }
                Text {
                    Layout.fillWidth: true
                    text: qsTr("Delete account “%1”?").arg(auth.nickname)
                    font.pixelSize: 17
                    font.weight: Font.DemiBold
                    color: Theme.text
                    wrapMode: Text.Wrap
                }
            }
            Text {
                Layout.fillWidth: true
                text: qsTr("This cannot be undone. The following will be deleted:")
                color: Theme.textMuted
                wrapMode: Text.Wrap
            }
            Column {
                Layout.fillWidth: true
                Layout.leftMargin: 6
                spacing: 4
                Repeater {
                    model: [
                        qsTr("all chats and messages"),
                        qsTr("skills and additional materials (including the uploaded files)"),
                        qsTr("agent settings and API keys saved on this computer"),
                        qsTr("the Google account link")
                    ]
                    delegate: Text {
                        required property string modelData
                        width: parent.width
                        text: "•  " + modelData
                        color: Theme.text
                        font.pixelSize: Theme.fontSmall + 1
                        wrapMode: Text.Wrap
                    }
                }
            }
            Text {
                Layout.fillWidth: true
                Layout.topMargin: 4
                text: qsTr("To confirm, type your nickname: <b>%1</b>").arg(auth.nickname)
                textFormat: Text.StyledText
                color: Theme.text
                wrapMode: Text.Wrap
            }
            BFTextField {
                id: confirmField
                Layout.fillWidth: true
                placeholderText: auth.nickname
                onAccepted: if (deleteDialog.matches) deleteBtn.clicked()
            }
            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 4
                spacing: 8
                Item { Layout.fillWidth: true }
                BFButton { text: qsTr("Cancel"); onClicked: deleteDialog.close() }
                BFButton {
                    id: deleteBtn
                    kind: "danger"
                    text: qsTr("Delete forever")
                    enabled: deleteDialog.matches
                    onClicked: if (auth.deleteAccount(confirmField.text)) deleteDialog.close()
                }
            }
        }
    }

    ConfirmDialog {
        id: confirmUnlink
        confirmText: qsTr("Unlink")
        onConfirmed: auth.unlinkGoogle()
    }

    SmoothScroll { parent: pageScroll.contentItem; flickable: pageScroll.contentItem }

    ScrollView {
        id: pageScroll
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: Math.min(parent.width - 56, 680)
            x: (parent.width - width) / 2
            spacing: 18

            Item { Layout.preferredHeight: 2 }

            PageHeader {
                Layout.fillWidth: true
                title: qsTr("Settings")
            }

            // ---- Appearance ----
            Card {
                Layout.fillWidth: true
                implicitHeight: appearance.implicitHeight + 32
                ColumnLayout {
                    id: appearance
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 16

                    Text { text: qsTr("Appearance"); font.weight: Font.DemiBold; color: Theme.text }

                    // Language: field that opens a compact searchable chooser
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        Text { text: qsTr("Language"); color: Theme.text; Layout.fillWidth: true }
                        Rectangle {
                            id: langField
                            objectName: "langField"
                            implicitWidth: 240
                            implicitHeight: 38
                            radius: Theme.radiusMedium
                            color: langArea.containsMouse ? Theme.fieldHover : Theme.field
                            border.width: langPicker.opened ? 2 : 1
                            border.color: langPicker.opened ? Theme.accent : Theme.border
                            Behavior on color { ColorAnimation { duration: Theme.animMs } }
                            Text {
                                anchors.left: parent.left
                                anchors.leftMargin: 12
                                anchors.verticalCenter: parent.verticalCenter
                                text: page.languageName(settings.language)
                                color: Theme.text
                            }
                            Icon {
                                anchors.right: parent.right
                                anchors.rightMargin: 12
                                anchors.verticalCenter: parent.verticalCenter
                                name: "chevron-down"
                                color: Theme.textMuted
                                width: 16
                                height: 16
                                rotation: langPicker.opened ? 180 : 0
                                Behavior on rotation { NumberAnimation { duration: 160 } }
                            }
                            MouseArea {
                                id: langArea
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: langPicker.opened ? langPicker.close() : langPicker.open()
                            }
                            OptionPicker {
                                id: langPicker
                                objectName: "langPicker"
                                y: langField.height + 6
                                width: langField.width
                                current: settings.language
                                options: [
                                    { value: "ru", label: "Русский", sublabel: qsTr("Russian") },
                                    { value: "uk", label: "Українська", sublabel: qsTr("Ukrainian") },
                                    { value: "en", label: "English", sublabel: qsTr("English") }
                                ]
                                onPicked: value => settings.setLanguage(value)
                            }
                        }
                    }

                    // Theme
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        Text { text: qsTr("Theme"); color: Theme.text; Layout.fillWidth: true }
                        Rectangle {
                            implicitWidth: 300
                            implicitHeight: 38
                            radius: Theme.radiusMedium
                            color: Theme.hover
                            Row {
                                anchors.fill: parent
                                anchors.margins: 3
                                Repeater {
                                    model: [
                                        { value: "light", label: qsTr("Light") },
                                        { value: "dark", label: qsTr("Dark") },
                                        { value: "system", label: qsTr("System") }
                                    ]
                                    delegate: Rectangle {
                                        required property var modelData
                                        readonly property bool active: settings.theme === modelData.value
                                        width: parent.width / 3
                                        height: parent.height
                                        radius: Theme.radiusSmall
                                        color: active ? Theme.surfaceRaised : themeOpt.containsMouse ? Theme.hover : "transparent"
                                        Behavior on color { ColorAnimation { duration: Theme.animMs } }
                                        Text {
                                            anchors.centerIn: parent
                                            text: modelData.label
                                            color: Theme.text
                                            font.weight: parent.active ? Font.DemiBold : Font.Normal
                                        }
                                        MouseArea { id: themeOpt; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: settings.setTheme(modelData.value) }
                                    }
                                }
                            }
                        }
                    }

                    // Transparency on/off
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text { text: qsTr("Window transparency"); color: Theme.text }
                            Text {
                                Layout.fillWidth: true
                                text: qsTr("See the desktop through the window background")
                                color: Theme.textMuted
                                font.pixelSize: Theme.fontSmall
                                wrapMode: Text.Wrap
                            }
                        }
                        ThemedSwitch { checked: settings.transparent; onToggled: settings.setTransparent(checked) }
                    }

                    // Transparency level + blur: only while transparency is on
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.leftMargin: 14
                        spacing: 14
                        visible: opacity > 0
                        opacity: settings.transparent ? 1 : 0
                        Layout.preferredHeight: settings.transparent ? implicitHeight : 0
                        clip: true
                        Behavior on opacity { NumberAnimation { duration: 180 } }
                        Behavior on Layout.preferredHeight { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            Text { text: qsTr("Transparency level"); color: Theme.textMuted; Layout.fillWidth: true }
                            Slider {
                                id: opacitySlider
                                objectName: "opacitySlider"
                                // the slider shows transparency (5–70 %); the setting stores opacity = 1 - transparency
                                from: 0.05
                                to: 0.7
                                value: 1 - settings.opacity
                                implicitWidth: 220
                                enabled: settings.transparent
                                onMoved: settings.setOpacity(1 - value)
                                background: Rectangle {
                                    x: opacitySlider.leftPadding
                                    y: opacitySlider.topPadding + opacitySlider.availableHeight / 2 - height / 2
                                    width: opacitySlider.availableWidth
                                    height: 4
                                    radius: 2
                                    color: Theme.pressed
                                    Rectangle { width: opacitySlider.visualPosition * parent.width; height: parent.height; radius: 2; color: Theme.accent }
                                }
                                handle: Rectangle {
                                    x: opacitySlider.leftPadding + opacitySlider.visualPosition * (opacitySlider.availableWidth - width)
                                    y: opacitySlider.topPadding + opacitySlider.availableHeight / 2 - height / 2
                                    width: 18
                                    height: 18
                                    radius: 9
                                    color: Theme.surfaceRaised
                                    border.width: 2
                                    border.color: Theme.accent
                                    scale: opacitySlider.pressed ? 1.15 : 1
                                    Behavior on scale { NumberAnimation { duration: 100 } }
                                }
                            }
                            Text {
                                text: Math.round(opacitySlider.value * 100) + "%"
                                color: Theme.textMuted
                                Layout.preferredWidth: 40
                                horizontalAlignment: Text.AlignRight
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            visible: settings.blurSupported
                            Text { text: qsTr("Blur the background behind the window"); color: Theme.textMuted; Layout.fillWidth: true }
                            ThemedSwitch { checked: settings.blur; onToggled: settings.setBlur(checked) }
                        }
                    }
                }
            }

            // ---- Voice ----
            Card {
                Layout.fillWidth: true
                visible: voice.canSpeak || voice.canRecord
                implicitHeight: voiceBox.implicitHeight + 32
                ColumnLayout {
                    id: voiceBox
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 14

                    Text { text: qsTr("Voice"); font.weight: Font.DemiBold; color: Theme.text }

                    RowLayout {
                        Layout.fillWidth: true
                        visible: voice.canSpeak
                        spacing: 12
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text { text: qsTr("Read answers aloud"); color: Theme.text }
                            Text {
                                Layout.fillWidth: true
                                text: qsTr("Every new answer is read with a voice of your system: free and without the internet")
                                color: Theme.textMuted
                                font.pixelSize: Theme.fontSmall
                                wrapMode: Text.Wrap
                            }
                        }
                        ThemedSwitch { objectName: "autoRead"; checked: voice.autoRead; onToggled: voice.setAutoRead(checked) }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        visible: voice.canRecord
                        spacing: 12
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text { text: qsTr("Dictation"); color: Theme.text }
                            Text {
                                Layout.fillWidth: true
                                text: voice.recognizer !== ""
                                      ? qsTr("Your recording is sent to %1 with your key. The provider bills it; it is not included in Usage below.").arg(agent.providerName(voice.recognizer))
                                      : qsTr("Needs an OpenAI or Google Gemini key: add one on the Agent page.")
                                color: Theme.textMuted
                                font.pixelSize: Theme.fontSmall
                                wrapMode: Text.Wrap
                            }
                        }
                        Rectangle {
                            implicitWidth: 300
                            implicitHeight: 38
                            radius: Theme.radiusMedium
                            color: Theme.hover
                            Row {
                                anchors.fill: parent
                                anchors.margins: 3
                                Repeater {
                                    model: [
                                        { value: "", label: qsTr("Automatic") },
                                        { value: "openai", label: "OpenAI" },
                                        { value: "gemini", label: "Gemini" }
                                    ]
                                    delegate: Rectangle {
                                        required property var modelData
                                        readonly property bool active: voice.provider === modelData.value
                                        width: parent.width / 3
                                        height: parent.height
                                        radius: Theme.radiusSmall
                                        color: active ? Theme.surfaceRaised : voiceOpt.containsMouse ? Theme.hover : "transparent"
                                        Behavior on color { ColorAnimation { duration: Theme.animMs } }
                                        Text {
                                            anchors.centerIn: parent
                                            text: modelData.label
                                            color: Theme.text
                                            font.weight: parent.active ? Font.DemiBold : Font.Normal
                                        }
                                        MouseArea { id: voiceOpt; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: voice.setProvider(modelData.value) }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // ---- Account ----
            Card {
                Layout.fillWidth: true
                implicitHeight: account.implicitHeight + 32
                ColumnLayout {
                    id: account
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 12

                    Text { text: qsTr("Account"); font.weight: Font.DemiBold; color: Theme.text }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        Avatar { name: auth.isGuest ? "" : auth.nickname; size: 44 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text { text: auth.isGuest ? qsTr("Guest") : auth.loggedIn ? auth.nickname : qsTr("Not signed in"); font.weight: Font.DemiBold; color: Theme.text }
                            Text { visible: auth.loggedIn; text: auth.isGuest ? qsTr("Offline, on this device") : auth.email; color: Theme.textMuted; font.pixelSize: Theme.fontSmall + 1 }
                        }
                        BFButton { visible: auth.loggedIn; iconName: "logout"; text: auth.isGuest ? qsTr("Leave guest mode") : qsTr("Sign out"); onClicked: auth.logout() }
                    }
                    Text {
                        visible: auth.isGuest
                        Layout.fillWidth: true
                        text: qsTr("Guest mode: chats, skills and materials are stored only on this computer (no server or internet needed). Cloud models still need internet; local models work fully offline.")
                        color: Theme.textFaint
                        font.pixelSize: Theme.fontSmall
                        wrapMode: Text.Wrap
                    }
                    Text {
                        visible: auth.loggedIn && !auth.isGuest
                        Layout.fillWidth: true
                        text: qsTr("Server: %1 — to switch servers, sign out and change it in the sign-in window.").arg(appState.serverUrl)
                        color: Theme.textFaint
                        font.pixelSize: Theme.fontSmall
                        wrapMode: Text.Wrap
                    }

                    Rectangle { visible: auth.loggedIn && !auth.isGuest; Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }

                    // ---- Google account link ----
                    RowLayout {
                        visible: auth.loggedIn && !auth.isGuest
                        Layout.fillWidth: true
                        spacing: 12
                        Rectangle {
                            width: 44
                            height: 44
                            radius: 22
                            color: Theme.surfaceRaised
                            border.width: 1
                            border.color: Theme.border
                            Icon { anchors.centerIn: parent; name: "google"; width: 20; height: 20 }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text { text: qsTr("Google account"); font.weight: Font.DemiBold; color: Theme.text }
                            Text {
                                Layout.fillWidth: true
                                text: auth.googleBusy ? qsTr("Continue in the browser window…")
                                    : auth.googleLinkedState ? qsTr("Linked — you can sign in with Google")
                                    : !auth.googleAvailable ? qsTr("Google sign-in is not configured")
                                    : qsTr("Not linked")
                                color: auth.googleLinkedState ? Theme.success : Theme.textMuted
                                font.pixelSize: Theme.fontSmall + 1
                                wrapMode: Text.Wrap
                            }
                        }
                        Spinner { running: auth.googleBusy }
                        BFButton {
                            visible: auth.googleBusy
                            kind: "ghost"
                            text: qsTr("Cancel")
                            onClicked: auth.cancelGoogle()
                        }
                        BFButton {
                            visible: !auth.googleBusy && !auth.googleLinkedState
                            enabled: auth.googleAvailable
                            kind: "primary"
                            text: qsTr("Link")
                            onClicked: auth.linkGoogle()
                        }
                        BFButton {
                            visible: !auth.googleBusy && auth.googleLinkedState
                            enabled: auth.hasPassword
                            kind: "danger"
                            text: qsTr("Unlink")
                            onClicked: confirmUnlink.ask(qsTr("Unlink Google account?"),
                                                         qsTr("You will still be able to sign in with your nickname or email and password."))
                        }
                    }
                    Text {
                        visible: auth.loggedIn && auth.googleLinkedState && !auth.hasPassword
                        Layout.fillWidth: true
                        text: qsTr("This account has no password, so Google cannot be unlinked.")
                        color: Theme.textFaint
                        font.pixelSize: Theme.fontSmall
                        wrapMode: Text.Wrap
                    }

                    Rectangle { visible: auth.loggedIn && !auth.isGuest; Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }

                    // ---- Danger zone ----
                    RowLayout {
                        visible: auth.loggedIn && !auth.isGuest
                        Layout.fillWidth: true
                        spacing: 12
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text { text: qsTr("Delete account"); font.weight: Font.DemiBold; color: Theme.danger }
                            Text {
                                Layout.fillWidth: true
                                text: qsTr("Permanently deletes your chats, skills, materials and saved API keys.")
                                color: Theme.textMuted
                                font.pixelSize: Theme.fontSmall + 1
                                wrapMode: Text.Wrap
                            }
                        }
                        BFButton {
                            kind: "danger"
                            iconName: "trash"
                            text: qsTr("Delete account")
                            onClicked: deleteDialog.open()
                        }
                    }
                }
            }

            // ---- Usage this month ----
            Card {
                id: usageCard
                Layout.fillWidth: true
                implicitHeight: usage.implicitHeight + 32

                property var rows: []
                readonly property real total: rows.reduce((s, r) => s + r.costUsd, 0)
                readonly property bool partial: rows.some(r => r.unpriced > 0)
                function refresh() { rows = auth.loggedIn ? chat.monthUsage() : [] }

                Component.onCompleted: refresh()
                Connections { target: page; function onVisibleChanged() { if (page.visible) usageCard.refresh() } }
                Connections { target: chat; function onUsageChanged() { if (page.visible) usageCard.refresh() } }

                ColumnLayout {
                    id: usage
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 10

                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: qsTr("Usage this month"); font.weight: Font.DemiBold; color: Theme.text; Layout.fillWidth: true }
                        Text {
                            visible: usageCard.rows.length > 0
                            text: (usageCard.partial ? "≥ " : "") + Fmt.usd(usageCard.total)
                            font.weight: Font.DemiBold
                            color: Theme.text
                        }
                    }

                    Text {
                        visible: usageCard.rows.length === 0
                        text: qsTr("No answers this month yet.")
                        color: Theme.textMuted
                        font.pixelSize: Theme.fontSmall + 1
                    }

                    Repeater {
                        model: usageCard.rows
                        delegate: RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 12
                            Text { text: modelData.name; color: Theme.text; Layout.fillWidth: true; elide: Text.ElideRight }
                            Text {
                                text: qsTr("%n answer(s)", "", modelData.answers) + " · " + qsTr("%1 tokens").arg(Fmt.tokens(modelData.tokens))
                                color: Theme.textMuted
                                font.pixelSize: Theme.fontSmall + 1
                            }
                            Text {
                                Layout.preferredWidth: 80
                                horizontalAlignment: Text.AlignRight
                                text: modelData.unpriced === modelData.answers ? "—"
                                      : (modelData.unpriced > 0 ? "≥ " : "") + Fmt.usd(modelData.costUsd)
                                color: Theme.text
                            }
                        }
                    }

                    Text {
                        Layout.fillWidth: true
                        text: qsTr("An estimate from token counts and list prices; the provider's bill is the exact figure. Claude prices are built in. For other models (shown as “—”), add prices to the prices file.")
                        color: Theme.textFaint
                        font.pixelSize: Theme.fontSmall
                        wrapMode: Text.Wrap
                    }

                    BFButton {
                        iconName: "edit"
                        text: qsTr("Open prices file")
                        onClicked: chat.openPricesFile()
                    }
                }
            }

            // ---- About ----
            Card {
                Layout.fillWidth: true
                Layout.bottomMargin: 28
                implicitHeight: about.implicitHeight + 32
                ColumnLayout {
                    id: about
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 6
                    Text { text: qsTr("About"); font.weight: Font.DemiBold; color: Theme.text }
                    Text { text: "BrainFeeder " + settings.version; color: Theme.textMuted }
                    Text {
                        Layout.fillWidth: true
                        text: qsTr("Chats, skills and materials are stored in PostgreSQL (Docker). API keys are stored in the system credential store.")
                        color: Theme.textMuted
                        font.pixelSize: Theme.fontSmall + 1
                        wrapMode: Text.Wrap
                    }
                }
            }
        }
    }
}
