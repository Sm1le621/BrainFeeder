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

    // Light/dark palette for controls and the BrainFeederStyle popups (independent of Windows mode)
    palette {
        window: Theme.surface
        windowText: Theme.text
        base: Theme.surface
        alternateBase: Theme.surfaceRaised
        text: Theme.text
        button: Theme.surfaceRaised
        buttonText: Theme.text
        brightText: Theme.accentInk
        toolTipBase: Theme.surface
        toolTipText: Theme.text
        highlight: Theme.accent
        highlightedText: Theme.accentInk
        placeholderText: Theme.textFaint
        light: Theme.accentSoft
        midlight: Theme.selected
        mid: Theme.borderStrong
        dark: Theme.border
        shadow: Theme.shadow
    }

    // Theme: explicit choice or follow Windows
    Binding {
        target: Theme
        property: "dark"
        value: settings.theme === "dark" || (settings.theme === "system" && Qt.styleHints.colorScheme === Qt.ColorScheme.Dark)
    }

    property int currentPage: 0
    // Animated maximize: frameless windows get no native animation, so we grow the window to the
    // screen's work area ourselves. `zoomed` is our maximized state.
    property bool zoomed: false
    readonly property bool maximized: zoomed || visibility === Window.Maximized
    property rect normalGeometry: Qt.rect(0, 0, 0, 0)
    property rect animFrom: Qt.rect(0, 0, 0, 0)
    property rect animTo: Qt.rect(0, 0, 0, 0)
    property real animProgress: 1

    onAnimProgressChanged: {
        const p = animProgress
        settings.setWindowGeometry(
            Math.round(animFrom.x + (animTo.x - animFrom.x) * p),
            Math.round(animFrom.y + (animTo.y - animFrom.y) * p),
            Math.round(animFrom.width + (animTo.width - animFrom.width) * p),
            Math.round(animFrom.height + (animTo.height - animFrom.height) * p))
    }

    NumberAnimation {
        id: geometryAnim
        target: win
        property: "animProgress"
        from: 0
        to: 1
        duration: 280
        easing.type: Easing.OutCubic
    }

    function animateGeometry(target) {
        geometryAnim.stop()
        animFrom = Qt.rect(x, y, width, height)
        animTo = target
        geometryAnim.start()
    }

    function toggleMaximize() {
        if (visibility === Window.Maximized) {   // maximized by Windows itself (e.g. Win+↑)
            showNormal()
            return
        }
        if (zoomed) {
            zoomed = false
            settings.setRoundedCorners(true)
            animateGeometry(normalGeometry)
        } else {
            normalGeometry = Qt.rect(x, y, width, height)
            zoomed = true
            settings.setRoundedCorners(false)
            animateGeometry(settings.availableGeometry())
        }
    }

    // Dragging a maximized window restores its size under the cursor, like a normal Windows window
    function beginMove(scenePos) {
        if (zoomed) {
            geometryAnim.stop()
            const ratio = scenePos.x / width
            const gx = x + scenePos.x
            const gy = y + scenePos.y
            zoomed = false
            settings.setRoundedCorners(true)
            settings.setWindowGeometry(Math.round(gx - ratio * normalGeometry.width), Math.round(gy - Math.min(scenePos.y, 22)),
                                       normalGeometry.width, normalGeometry.height)
        }
        startSystemMove()
    }
    // Transparency off → fully opaque window
    readonly property real bgAlpha: settings.transparent ? settings.opacity : 1.0
    readonly property var pageTitles: [
        chat.currentTitle || qsTr("New chat"), qsTr("Skills"), qsTr("Additional Materials"), qsTr("Agent"), qsTr("Settings"),
        qsTr("Simulations")
    ]

    function notify(message, kind) { toast.show(message, kind) }
    function showError(code, detail) { toast.show(Errors.message(code, detail), "error") }

    background: Item {}

    Rectangle {
        id: frame
        anchors.fill: parent
        radius: win.maximized ? 0 : 14
        Behavior on radius { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        color: Theme.alpha(Theme.windowTint, win.bgAlpha)
        border.width: win.maximized ? 0 : 1
        border.color: Theme.dark ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(1, 1, 1, 0.7)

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
                color: Theme.alpha(Theme.contentTint, Math.min(1, win.bgAlpha + 0.34))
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

                        ChatPage { id: chatPage; onOpenAgentPage: win.currentPage = 3 }
                        SkillsPage {}
                        MaterialsPage {}
                        AgentPage { objectName: "agentPage" }
                        SettingsPage {}
                        SimulationsPage { onOpened: { win.currentPage = 0; chatPage.focusInput() } }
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

    // Server unavailable overlay
    Rectangle {
        anchors.fill: parent
        radius: frame.radius
        visible: appState.serverChecked && !appState.serverOk && !auth.isGuest
        color: Theme.alpha(Theme.windowTint, 0.97)
        z: 900
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            anchors.centerIn: parent
            width: Math.min(parent.width - 80, 480)
            spacing: 14
            Image {
                source: Qt.resolvedUrl("icons/app.svg")
                sourceSize: Qt.size(96, 96)
                Layout.preferredWidth: 48
                Layout.preferredHeight: 48
                Layout.alignment: Qt.AlignHCenter
            }
            Text {
                text: qsTr("No connection to the server")
                font.pixelSize: 20
                font.weight: Font.DemiBold
                color: Theme.text
                Layout.alignment: Qt.AlignHCenter
            }
            Text {
                text: qsTr("Check the server address and your internet connection.")
                color: Theme.textMuted
                wrapMode: Text.Wrap
                horizontalAlignment: Text.AlignHCenter
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                BFTextField {
                    id: serverField
                    objectName: "serverField"
                    Layout.fillWidth: true
                    text: appState.serverUrl
                    placeholderText: "http://127.0.0.1:8000"
                    onAccepted: appState.setServerUrl(text)
                }
                BFButton {
                    kind: "primary"
                    text: qsTr("Connect")
                    enabled: !appState.checking
                    onClicked: appState.setServerUrl(serverField.text)
                }
            }
            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                spacing: 8
                visible: appState.checking
                Spinner { running: appState.checking; size: 18 }
                Text { text: qsTr("Connecting…"); color: Theme.textMuted }
            }
            Text {
                visible: !appState.checking && appState.serverError !== ""
                text: appState.serverError
                color: Theme.textFaint
                font.pixelSize: Theme.fontSmall
                wrapMode: Text.Wrap
                horizontalAlignment: Text.AlignHCenter
                Layout.fillWidth: true
            }
            Text {
                Layout.fillWidth: true
                Layout.topMargin: 6
                text: qsTr("Running your own server? Start it in the project folder with <code>docker compose up -d</code>.")
                textFormat: Text.RichText
                color: Theme.textFaint
                font.pixelSize: Theme.fontSmall
                wrapMode: Text.Wrap
                horizontalAlignment: Text.AlignHCenter
            }
            BFButton {
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: 4
                iconName: "user"
                text: qsTr("Continue as guest (offline)")
                onClicked: auth.continueAsGuest(true)
            }
            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                spacing: 8
                BFButton { kind: "ghost"; text: qsTr("Retry"); enabled: !appState.checking; onClicked: appState.recheck() }
                BFButton { kind: "ghost"; text: qsTr("Quit"); onClicked: Qt.quit() }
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
    Connections { target: simLibrary; function onErrorOccurred(code, detail) { win.showError(code, detail) } }
    Connections { target: materials; function onErrorOccurred(code, detail) { win.showError(code, detail) } }
    Connections { target: agent; function onErrorOccurred(code) { win.showError(code, "") } }
    Connections {
        target: voice
        function onErrorOccurred(code, detail) { win.showError(code, detail) }
        function onVoiceMissing(language) {
            const text = language === "uk" ? qsTr("There is no Ukrainian voice in the system.")
                       : language === "ru" ? qsTr("There is no Russian voice in the system.")
                       : qsTr("There is no English voice in the system.")
            win.notify(voice.onWindows ? text + " " + qsTr("Add one in Windows Settings → Time & language → Speech.") : text, "info")
        }
    }
    Connections {
        target: localModels
        function onErrorOccurred(code, detail) { win.showError(code, detail) }
        function onPulled(name) { win.notify(qsTr("Model downloaded: %1").arg(name), "success") }
    }
    Connections {
        target: auth
        // While the login dialog is open it shows errors itself
        function onErrorOccurred(code) { if (!authDialog.opened) win.showError(code, "") }
        function onGoogleLinked() { win.notify(qsTr("Google account linked"), "success") }
        function onGoogleUnlinked() { win.notify(qsTr("Google account unlinked"), "success") }
        function onAccountDeleted() { win.currentPage = 0; win.notify(qsTr("Account deleted"), "success") }
    }

    // Formulas and diagrams are drawn in the colours of the theme
    function sendRichLook() {
        const hex = c => Qt.rgba(c.r, c.g, c.b, 1).toString()
        const over = (c, base) => Qt.tint(base, c).toString()
        const page = Theme.surface, soft = hex(Theme.accentSoft), text = hex(Theme.text), line = hex(Theme.textMuted)
        const vars = {
            darkMode: Theme.dark, background: hex(page), primaryColor: soft, primaryTextColor: text, primaryBorderColor: hex(Theme.accent),
            secondaryColor: hex(Theme.infoSoft), tertiaryColor: hex(Theme.note), lineColor: line, textColor: text, titleColor: text,
            edgeLabelBackground: hex(page), noteBkgColor: hex(Theme.note), noteTextColor: text, noteBorderColor: line,
            pieStrokeColor: hex(page), pieOuterStrokeColor: line, pieTitleTextColor: text, pieSectionTextColor: text, pieLegendTextColor: text
        }
        const palette = [Theme.accent, Theme.info, Theme.success, Theme.warning, Theme.danger, Theme.textMuted]
        for (let i = 0; i < 12; i++) {
            const c = over(Theme.alpha(palette[i % palette.length], i < 6 ? 0.32 : 0.18), page)
            vars["pie" + (i + 1)] = c
            vars["cScale" + i] = c
            vars["cScaleLabel" + i] = text
            vars["cScaleInv" + i] = hex(palette[i % palette.length])
        }
        rich.setLook({ text: text, font: Theme.fontFamily, px: Theme.fontBody + 1, scale: Math.max(2, Screen.devicePixelRatio), vars: vars })
    }
    Connections { target: Theme; function onDarkChanged() { win.sendRichLook() } }

    Component.onCompleted: {
        sendRichLook()
        if (appState.serverOk && !auth.loggedIn) authDialog.open()
    }
    Connections {
        target: auth
        function onUserChanged() { if (!auth.loggedIn && appState.serverOk) authDialog.open() }
        function onSessionExpired() { win.notify(qsTr("Your session has expired. Please sign in again."), "info") }
    }
    Connections {
        target: appState
        function onServerStatusChanged() {
            if (!appState.serverOk || auth.loggedIn || auth.isGuest) return
            auth.restore()   // the server came back: resume the remembered session if possible
            if (!auth.loggedIn) authDialog.open()
        }
    }
}
