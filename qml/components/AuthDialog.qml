import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: root
    property bool registerMode: false
    property string errorText: ""
    property bool editingServer: false

    modal: true
    anchors.centerIn: Overlay.overlay
    width: 420
    padding: 28
    closePolicy: auth.loggedIn ? Popup.CloseOnEscape | Popup.CloseOnPressOutside : Popup.NoAutoClose

    onOpened: {
        errorText = ""
        password.text = ""
        confirm.text = ""
        password.revealed = false
        confirm.revealed = false
        if (registerMode)
            nickname.forceActiveFocus()
        else
            loginField.forceActiveFocus()
    }

    Overlay.modal: Rectangle { color: Theme.overlay }

    background: Rectangle {
        radius: 18
        color: Theme.surface
        border.width: 1
        border.color: Theme.border
    }

    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 180 } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 140 } }

    Connections {
        target: auth
        function onUserChanged() { if (auth.loggedIn) root.close() }
        function onErrorOccurred(code) { if (root.opened) root.errorText = Errors.message(code, "") }
    }

    function submit() {
        errorText = ""
        if (registerMode) {
            if (password.text !== confirm.text) {
                errorText = Errors.message("password_mismatch", "")
                return
            }
            auth.register(nickname.text, email.text, password.text, remember.checked)
        } else {
            auth.login(loginField.text, password.text, remember.checked)
        }
    }

    contentItem: ColumnLayout {
        spacing: 14

        Image {
            source: Qt.resolvedUrl("../icons/app.svg")
            sourceSize: Qt.size(96, 96)
            Layout.preferredWidth: 48
            Layout.preferredHeight: 48
            Layout.alignment: Qt.AlignHCenter
        }
        Text {
            text: root.registerMode ? qsTr("Create your account") : qsTr("Welcome to BrainFeeder")
            font.pixelSize: 20
            font.weight: Font.DemiBold
            color: Theme.text
            Layout.alignment: Qt.AlignHCenter
        }

        // Segmented switch
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 38
            radius: Theme.radiusMedium
            color: Theme.hover
            Row {
                anchors.fill: parent
                anchors.margins: 3
                Repeater {
                    model: [qsTr("Sign in"), qsTr("Register")]
                    delegate: Rectangle {
                        required property int index
                        required property string modelData
                        width: (parent.width) / 2
                        height: parent.height
                        radius: Theme.radiusSmall
                        color: (index === 1) === root.registerMode ? Theme.surfaceRaised : "transparent"
                        Text {
                            anchors.centerIn: parent
                            text: modelData
                            color: Theme.text
                            font.pixelSize: Theme.fontBody
                            font.weight: (index === 1) === root.registerMode ? Font.DemiBold : Font.Normal
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: { root.registerMode = index === 1; root.errorText = "" }
                        }
                    }
                }
            }
        }

        BFTextField {
            id: loginField
            visible: !root.registerMode
            Layout.fillWidth: true
            placeholderText: qsTr("Nickname or email")
            onAccepted: password.forceActiveFocus()
        }
        BFTextField {
            id: nickname
            visible: root.registerMode
            Layout.fillWidth: true
            placeholderText: qsTr("Nickname")
            onAccepted: email.forceActiveFocus()
        }
        BFTextField {
            id: email
            visible: root.registerMode
            Layout.fillWidth: true
            placeholderText: qsTr("Email")
            inputMethodHints: Qt.ImhEmailCharactersOnly
            onAccepted: password.forceActiveFocus()
        }
        BFPasswordField {
            id: password
            Layout.fillWidth: true
            placeholderText: qsTr("Password")
            onAccepted: root.registerMode ? confirm.forceActiveFocus() : root.submit()
        }
        BFPasswordField {
            id: confirm
            visible: root.registerMode
            Layout.fillWidth: true
            placeholderText: qsTr("Repeat password")
            onAccepted: root.submit()
        }

        CheckBox {
            id: remember
            checked: true
            text: qsTr("Remember me on this computer")
            padding: 0
            indicator: Rectangle {
                implicitWidth: 18
                implicitHeight: 18
                y: (remember.height - height) / 2
                radius: 5
                color: remember.checked ? Theme.accent : Theme.field
                border.width: remember.checked ? 0 : 1.5
                border.color: Theme.borderStrong
                Text { anchors.centerIn: parent; text: "✓"; color: Theme.accentInk; font.pixelSize: 12; font.bold: true; visible: remember.checked }
            }
            contentItem: Text {
                text: remember.text
                leftPadding: remember.indicator.width + 8
                color: Theme.textMuted
                font.pixelSize: Theme.fontSmall + 1
                verticalAlignment: Text.AlignVCenter
            }
        }

        Text {
            visible: root.errorText !== ""
            text: root.errorText
            color: Theme.danger
            wrapMode: Text.Wrap
            font.pixelSize: Theme.fontSmall + 1
            Layout.fillWidth: true
        }

        BFButton {
            kind: "primary"
            text: root.registerMode ? qsTr("Create account") : qsTr("Sign in")
            Layout.fillWidth: true
            Layout.preferredHeight: 42
            onClicked: root.submit()
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
            Text { text: qsTr("or"); color: Theme.textFaint; font.pixelSize: Theme.fontSmall }
            Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
        }

        BFButton {
            id: googleBtn
            visible: !auth.googleBusy
            Layout.fillWidth: true
            Layout.preferredHeight: 42
            enabled: auth.googleAvailable
            iconName: "google"
            text: qsTr("Continue with Google")
            onClicked: { root.errorText = ""; auth.signInWithGoogle(remember.checked) }
        }
        Text {
            visible: !auth.googleAvailable
            Layout.fillWidth: true
            text: qsTr("Google sign-in is not configured: add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env")
            color: Theme.textFaint
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
        }

        Rectangle {
            visible: auth.googleBusy
            Layout.fillWidth: true
            Layout.preferredHeight: 42
            radius: Theme.radiusMedium
            color: Theme.accentSoft
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 14
                anchors.rightMargin: 6
                spacing: 10
                Spinner { running: auth.googleBusy }
                Text {
                    Layout.fillWidth: true
                    text: qsTr("Continue in the browser window…")
                    color: Theme.text
                    font.pixelSize: Theme.fontSmall + 1
                    elide: Text.ElideRight
                }
                BFButton { kind: "ghost"; text: qsTr("Cancel"); implicitHeight: 32; onClicked: auth.cancelGoogle() }
            }
        }

        // Offline / no account
        BFButton {
            objectName: "guestButton"
            Layout.fillWidth: true
            Layout.preferredHeight: 40
            kind: "ghost"
            iconName: "user"
            text: qsTr("Continue as guest")
            onClicked: auth.continueAsGuest(remember.checked)
        }
        Text {
            Layout.fillWidth: true
            Layout.topMargin: -8
            text: qsTr("No account and no internet needed — data stays on this computer.")
            color: Theme.textFaint
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
        }

        // Which server this account lives on
        Rectangle { Layout.fillWidth: true; Layout.topMargin: 2; height: 1; color: Theme.border }
        RowLayout {
            visible: !root.editingServer
            Layout.fillWidth: true
            spacing: 6
            Text {
                Layout.fillWidth: true
                text: qsTr("Server: %1").arg(appState.serverUrl.replace(/^https?:\/\//, ""))
                color: Theme.textFaint
                font.pixelSize: Theme.fontSmall
                elide: Text.ElideMiddle
            }
            Text {
                text: qsTr("Change")
                color: Theme.accent
                font.pixelSize: Theme.fontSmall
                MouseArea {
                    anchors.fill: parent
                    anchors.margins: -4
                    cursorShape: Qt.PointingHandCursor
                    onClicked: { serverEdit.text = appState.serverUrl; root.editingServer = true; serverEdit.forceActiveFocus() }
                }
            }
        }
        RowLayout {
            visible: root.editingServer
            Layout.fillWidth: true
            spacing: 6
            BFTextField {
                id: serverEdit
                Layout.fillWidth: true
                implicitHeight: 34
                placeholderText: "https://brainfeeder.example.com"
                onAccepted: saveServer.clicked()
            }
            BFButton {
                id: saveServer
                implicitHeight: 34
                text: qsTr("Save")
                onClicked: { appState.setServerUrl(serverEdit.text); root.editingServer = false }
            }
        }
    }
}
