import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: page

    ScrollView {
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
