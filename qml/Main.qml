import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "components"
import "pages"

ApplicationWindow {
    id: win
    width: 1200
    height: 780
    minimumWidth: 900
    minimumHeight: 580
    visible: true
    title: "BrainFeeder"
    flags: Qt.Window | Qt.FramelessWindowHint
    color: "transparent"
    font.family: Theme.fontFamily
    font.pixelSize: Theme.fontBody

    palette {
        window: "#FCFCFE"
        windowText: Theme.text
        base: "#FFFFFF"
        alternateBase: "#F6F6FA"
        text: Theme.text
        button: "#FFFFFF"
        buttonText: Theme.text
        brightText: "#FFFFFF"
        toolTipBase: "#FCFCFE"
        toolTipText: Theme.text
        highlight: Theme.accent
        highlightedText: "#FFFFFF"
        placeholderText: Theme.textFaint
        light: Theme.accentSoft
        midlight: "#ECE9FB"
        mid: "#D9D9E2"
        dark: "#E2E2EA"
        shadow: "#B8B8C8"
    }

    property int currentPage: 0
    readonly property bool maximized: visibility === Window.Maximized
    readonly property real bgAlpha: settings.opacity
    readonly property var pageTitles: [
        chat.currentTitle || qsTr("New chat"), qsTr("Skills"), qsTr("Additional Materials"), qsTr("Agent"), qsTr("Settings")
    ]

    function notify(message, kind) { toast.show(message, kind) }
    function showError(code, detail) { toast.show(Errors.message(code, detail), "error") }

    background: Item {}

    Rectangle {
        id: frame
        anchors.fill: parent
        radius: win.maximized ? 0 : 14
        color: Qt.rgba(0.985, 0.985, 0.99, win.bgAlpha)
        border.width: win.maximized ? 0 : 1
        border.color: Qt.rgba(1, 1, 1, 0.7)

        RowLayout {
            anchors.fill: parent
            anchors.margins: 8
            spacing: 8

            Sidebar {
                id: sidebar
                objectName: "sidebar"
                Layout.fillHeight: true
                Layout.preferredWidth: collapsed ? 64 : 236
                surfaceAlpha: Math.min(1, win.bgAlpha + 0.22)
                currentIndex: win.currentPage
                onSelected: index => win.currentPage = index
                onProfileClicked: {
                    if (!auth.loggedIn) { authDialog.open(); return }
                    // The press that closed the menu is followed by this click: don't reopen it
                    if (profileMenu.opened || Date.now() - profileMenu.closedAt < 250) { profileMenu.close(); return }
                    profileMenu.popup()
                }
                Behavior on Layout.preferredWidth { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
            }

            Rectangle {
                id: content
                Layout.fillWidth: true
                Layout.fillHeight: true
                radius: 12
                color: Qt.rgba(1, 1, 1, Math.min(1, win.bgAlpha + 0.34))
                border.width: 1
                border.color: Theme.border
                clip: true

                ColumnLayout {
                    anchors.fill: parent
                    spacing: 0

                    TitleBar {
                        Layout.fillWidth: true
                        title: win.pageTitles[win.currentPage]
                    }

                    StackLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        currentIndex: win.currentPage

                        ChatPage { onOpenAgentPage: win.currentPage = 3 }
                        SkillsPage {}
                        MaterialsPage {}
                        AgentPage {}
                        SettingsPage {}
                    }
                }
            }
        }
    }

    Menu {
        id: profileMenu
        objectName: "profileMenu"
        property real closedAt: 0
        onClosed: closedAt = Date.now()
        MenuItem { text: qsTr("Settings"); onTriggered: win.currentPage = 4 }
        MenuItem { text: qsTr("Sign out"); onTriggered: auth.logout() }
    }

    AuthDialog { id: authDialog }

    Toast {
        id: toast
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.horizontalCenterOffset: (sidebar.width + 8) / 2  // centre over the content card
        anchors.top: parent.top
        anchors.topMargin: 58
    }

    // Database unavailable overlay
    Rectangle {
        anchors.fill: parent
        radius: frame.radius
        visible: !appState.dbOk
        color: Qt.rgba(0.98, 0.98, 0.99, 0.94)
        z: 900
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            anchors.centerIn: parent
            width: Math.min(parent.width - 80, 520)
            spacing: 14
            Text {
                text: qsTr("No connection to the database")
                font.pixelSize: 20
                font.weight: Font.DemiBold
                color: Theme.text
                Layout.alignment: Qt.AlignHCenter
            }
            Text {
                text: qsTr("Start Docker Desktop and run this command in the project folder:")
                color: Theme.textMuted
                wrapMode: Text.Wrap
                horizontalAlignment: Text.AlignHCenter
                Layout.fillWidth: true
            }
            Rectangle {
                Layout.alignment: Qt.AlignHCenter
                implicitWidth: cmd.implicitWidth + 32
                implicitHeight: cmd.implicitHeight + 16
                radius: Theme.radiusSmall
                color: "#1E1E26"
                Text { id: cmd; anchors.centerIn: parent; text: "docker compose up -d"; color: "white"; font.family: Theme.monoFamily }
            }
            Text {
                text: appState.dbError
                color: Theme.textFaint
                font.pixelSize: Theme.fontSmall
                wrapMode: Text.Wrap
                horizontalAlignment: Text.AlignHCenter
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                spacing: 8
                BFButton {
                    kind: "primary"
                    text: qsTr("Retry")
                    onClicked: if (appState.checkDb()) auth.restore()
                }
                BFButton { text: qsTr("Quit"); onClicked: Qt.quit() }
            }
        }
    }

    // Window resize handles (frameless window)
    component Edge: MouseArea {
        property int edges
        hoverEnabled: true
        enabled: !win.maximized
        z: 950
        onPressed: win.startSystemResize(edges)
    }
    Edge { edges: Qt.LeftEdge; cursorShape: Qt.SizeHorCursor; width: 5; anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: 10; bottomMargin: 10 } }
    Edge { edges: Qt.RightEdge; cursorShape: Qt.SizeHorCursor; width: 5; anchors { right: parent.right; top: parent.top; bottom: parent.bottom; topMargin: 10; bottomMargin: 10 } }
    Edge { edges: Qt.TopEdge; cursorShape: Qt.SizeVerCursor; height: 5; anchors { top: parent.top; left: parent.left; right: parent.right; leftMargin: 10; rightMargin: 10 } }
    Edge { edges: Qt.BottomEdge; cursorShape: Qt.SizeVerCursor; height: 5; anchors { bottom: parent.bottom; left: parent.left; right: parent.right; leftMargin: 10; rightMargin: 10 } }
    Edge { edges: Qt.TopEdge | Qt.LeftEdge; cursorShape: Qt.SizeFDiagCursor; width: 10; height: 10; anchors { top: parent.top; left: parent.left } }
    Edge { edges: Qt.TopEdge | Qt.RightEdge; cursorShape: Qt.SizeBDiagCursor; width: 10; height: 10; anchors { top: parent.top; right: parent.right } }
    Edge { edges: Qt.BottomEdge | Qt.LeftEdge; cursorShape: Qt.SizeBDiagCursor; width: 10; height: 10; anchors { bottom: parent.bottom; left: parent.left } }
    Edge { edges: Qt.BottomEdge | Qt.RightEdge; cursorShape: Qt.SizeFDiagCursor; width: 10; height: 10; anchors { bottom: parent.bottom; right: parent.right } }

    // Global error routing
    Connections { target: chat; function onErrorOccurred(code, detail) { win.showError(code, detail) } }
    Connections { target: skills; function onErrorOccurred(code, detail) { win.showError(code, detail) } }
    Connections { target: materials; function onErrorOccurred(code, detail) { win.showError(code, detail) } }
    Connections { target: agent; function onErrorOccurred(code) { win.showError(code, "") } }
    Connections {
        target: auth
        // While the login dialog is open it shows errors itself
        function onErrorOccurred(code) { if (!authDialog.opened) win.showError(code, "") }
        function onGoogleLinked() { win.notify(qsTr("Google account linked"), "success") }
        function onGoogleUnlinked() { win.notify(qsTr("Google account unlinked"), "success") }
        function onAccountDeleted() { win.currentPage = 0; win.notify(qsTr("Account deleted"), "success") }
    }

    Component.onCompleted: if (appState.dbOk && !auth.loggedIn) authDialog.open()
    Connections {
        target: auth
        function onUserChanged() { if (!auth.loggedIn && appState.dbOk) authDialog.open() }
    }
    Connections {
        target: appState
        function onDbStatusChanged() { if (appState.dbOk && !auth.loggedIn) authDialog.open() }
    }
}
