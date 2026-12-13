import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: page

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
                    spacing: 14

                    Text { text: qsTr("Appearance"); font.weight: Font.DemiBold; color: Theme.text }

                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: qsTr("Language"); color: Theme.text; Layout.fillWidth: true }
                        Rectangle {
                            implicitWidth: 220
                            implicitHeight: 36
                            radius: Theme.radiusMedium
                            color: Theme.hover
                            Row {
                                anchors.fill: parent
                                anchors.margins: 3
                                Repeater {
                                    model: [{ code: "ru", label: "Русский" }, { code: "en", label: "English" }]
                                    delegate: Rectangle {
                                        required property var modelData
                                        readonly property bool active: settings.language === modelData.code
                                        width: parent.width / 2
                                        height: parent.height
                                        radius: Theme.radiusSmall
                                        color: active ? "white" : "transparent"
                                        Text {
                                            anchors.centerIn: parent
                                            text: modelData.label
                                            color: Theme.text
                                            font.weight: parent.active ? Font.DemiBold : Font.Normal
                                        }
                                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: settings.setLanguage(modelData.code) }
                                    }
                                }
                            }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        Text { text: qsTr("Window opacity"); color: Theme.text; Layout.fillWidth: true }
                        Slider {
                            id: opacitySlider
                            from: 0.3
                            to: 1.0
                            value: settings.opacity
                            implicitWidth: 220
                            onMoved: settings.setOpacity(value)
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
                                color: "white"
                                border.width: 2
                                border.color: Theme.accent
                            }
                        }
                        Text { text: Math.round(opacitySlider.value * 100) + "%"; color: Theme.textMuted; Layout.preferredWidth: 40 }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        visible: settings.blurSupported
                        Text { text: qsTr("Blur the background behind the window"); color: Theme.text; Layout.fillWidth: true }
                        Switch {
                            id: blurSwitch
                            checked: settings.blur
                            onToggled: settings.setBlur(checked)
                            indicator: Rectangle {
                                implicitWidth: 40
                                implicitHeight: 22
                                x: blurSwitch.leftPadding
                                y: (blurSwitch.height - height) / 2
                                radius: 11
                                color: blurSwitch.checked ? Theme.accent : Theme.pressed
                                Behavior on color { ColorAnimation { duration: Theme.animMs } }
                                Rectangle {
                                    x: blurSwitch.checked ? parent.width - width - 3 : 3
                                    y: 3
                                    width: 16
                                    height: 16
                                    radius: 8
                                    color: "white"
                                    Behavior on x { NumberAnimation { duration: Theme.animMs } }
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
                        Avatar { name: auth.nickname; size: 44 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text { text: auth.loggedIn ? auth.nickname : qsTr("Not signed in"); font.weight: Font.DemiBold; color: Theme.text }
                            Text { visible: auth.loggedIn; text: auth.email; color: Theme.textMuted; font.pixelSize: Theme.fontSmall + 1 }
                        }
                        BFButton { visible: auth.loggedIn; iconName: "logout"; text: qsTr("Sign out"); onClicked: auth.logout() }
                    }

                    Rectangle { visible: auth.loggedIn; Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }

                    // ---- Google account link ----
                    RowLayout {
                        visible: auth.loggedIn
                        Layout.fillWidth: true
                        spacing: 12
                        Rectangle {
                            width: 44
                            height: 44
                            radius: 22
                            color: Qt.rgba(1, 1, 1, 0.9)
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
                    Text { text: "BrainFeeder 0.1.0"; color: Theme.textMuted }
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
