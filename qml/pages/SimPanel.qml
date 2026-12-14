import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// The simulation open next to the chat: its sandboxed page, play / reset, parameter editors
// generated from the manifest and the live outputs. All state lives in SimHost (simHost).
Item {
    id: panel
    objectName: "simPanel"
    readonly property var manifest: simHost.manifest
    readonly property string lang: settings.language

    function css(c) { return "rgba(" + Math.round(c.r * 255) + "," + Math.round(c.g * 255) + "," + Math.round(c.b * 255) + "," + c.a.toFixed(3) + ")" }
    function sendLook() {
        simHost.setLook({
            bg: css(Theme.contentTint), surface: css(Theme.surface), text: css(Theme.text),
            muted: css(Theme.textMuted), accent: css(Theme.accent), border: css(Theme.borderStrong),
            success: css(Theme.success), warning: css(Theme.warning), danger: css(Theme.danger), dark: Theme.dark
        }, lang)
    }
    Component.onCompleted: sendLook()
    Connections { target: Theme; function onDarkChanged() { panel.sendLook() } }
    onLangChanged: sendLook()

    // ---- editors for one parameter, by type ----
    component ParamSlider: ColumnLayout {
        id: ps
        property var p: ({})
        readonly property var current: simHost.params[p.id]
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Text { text: Fmt.loc(ps.p.label, panel.lang); color: Theme.text; font.pixelSize: Theme.fontSmall + 1; elide: Text.ElideRight; Layout.fillWidth: true }
            Text {
                text: Fmt.num(ps.current) + Fmt.unit(ps.p.unit, panel.lang)
                color: Theme.textMuted
                font.pixelSize: Theme.fontSmall + 1
            }
        }
        Slider {
            id: slider
            objectName: "param_" + ps.p.id
            Layout.fillWidth: true
            from: ps.p.min
            to: ps.p.max
            stepSize: ps.p.step || 0
            snapMode: ps.p.step ? Slider.SnapAlways : Slider.NoSnap
            value: ps.current === undefined ? ps.p.min : ps.current
            onMoved: simHost.setParam(ps.p.id, value)
            ToolTip.visible: hovered && !!ps.p.description
            ToolTip.delay: 500
            ToolTip.text: Fmt.loc(ps.p.description, panel.lang)
            background: Rectangle {
                x: slider.leftPadding
                y: slider.topPadding + slider.availableHeight / 2 - height / 2
                width: slider.availableWidth
                height: 4
                radius: 2
                color: Theme.pressed
                Rectangle { width: slider.visualPosition * parent.width; height: parent.height; radius: 2; color: Theme.accent }
            }
            handle: Rectangle {
                x: slider.leftPadding + slider.visualPosition * (slider.availableWidth - width)
                y: slider.topPadding + slider.availableHeight / 2 - height / 2
                width: 16
                height: 16
                radius: 8
                color: Theme.surfaceRaised
                border.width: 2
                border.color: Theme.accent
                scale: slider.pressed ? 1.15 : 1
                Behavior on scale { NumberAnimation { duration: 100 } }
            }
        }
    }

    component ParamSwitch: RowLayout {
        id: pw
        property var p: ({})
        Text { text: Fmt.loc(pw.p.label, panel.lang); color: Theme.text; font.pixelSize: Theme.fontSmall + 1; elide: Text.ElideRight; Layout.fillWidth: true }
        Switch {
            id: sw
            objectName: "param_" + pw.p.id
            checked: simHost.params[pw.p.id] === true
            onToggled: simHost.setParam(pw.p.id, checked)
            indicator: Rectangle {
                implicitWidth: 36
                implicitHeight: 20
                x: sw.leftPadding
                y: (sw.height - height) / 2
                radius: 10
                color: sw.checked ? Theme.accent : Theme.pressed
                Behavior on color { ColorAnimation { duration: Theme.animMs } }
                Rectangle {
                    x: sw.checked ? parent.width - width - 3 : 3
                    y: 3
                    width: 14
                    height: 14
                    radius: 7
                    color: Theme.accentInk
                    Behavior on x { NumberAnimation { duration: Theme.animMs } }
                }
            }
        }
    }

    component ParamChoice: RowLayout {
        id: pc
        property var p: ({})
        readonly property var options: p.options || []
        readonly property var current: simHost.params[p.id]
        function labelOf(v) {
            for (const o of options) if (o.value === v) return Fmt.loc(o.label, panel.lang) || String(v)
            return String(v)
        }
        Text { text: Fmt.loc(pc.p.label, panel.lang); color: Theme.text; font.pixelSize: Theme.fontSmall + 1; elide: Text.ElideRight; Layout.fillWidth: true }
        BFButton {
            id: choiceBtn
            objectName: "param_" + pc.p.id
            implicitHeight: 28
            Layout.maximumWidth: panel.width * 0.55
            text: pc.labelOf(pc.current)
            onClicked: choiceMenu.open()
            Menu {
                id: choiceMenu
                y: choiceBtn.height + 4
                Repeater {
                    model: pc.options
                    delegate: MenuItem {
                        required property var modelData
                        text: Fmt.loc(modelData.label, panel.lang) || String(modelData.value)
                        checkable: true
                        checked: modelData.value === pc.current
                        onTriggered: simHost.setParam(pc.p.id, modelData.value)
                    }
                }
            }
        }
    }

    Component { id: sliderEditor; ParamSlider {} }
    Component { id: switchEditor; ParamSwitch {} }
    Component { id: choiceEditor; ParamChoice {} }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        anchors.topMargin: 4
        spacing: 10

        // ---- header ----
        RowLayout {
            Layout.fillWidth: true
            spacing: 4
            Rectangle {
                width: 28; height: 28; radius: 8
                color: Theme.accentSoft
                Icon { anchors.centerIn: parent; name: "sim"; width: 16; height: 16 }
            }
            Text {
                Layout.fillWidth: true
                Layout.leftMargin: 6
                text: Fmt.loc(panel.manifest.name, panel.lang)
                color: Theme.text
                font.pixelSize: Theme.fontBody + 1
                font.weight: Font.DemiBold
                elide: Text.ElideRight
            }
            Spinner { size: 14; visible: simHost.status === "loading" }
            IconButton {
                objectName: "simPlay"
                icon: simHost.playing ? "pause" : "play"
                iconSize: 16
                tooltip: simHost.playing ? qsTr("Pause") : qsTr("Play")
                enabled: simHost.status === "ready"
                onClicked: simHost.togglePlay()
            }
            IconButton {
                objectName: "simReset"
                icon: "refresh"
                iconSize: 16
                tooltip: qsTr("Start over")
                enabled: simHost.status === "ready"
                onClicked: simHost.action("reset")
            }
            IconButton {
                objectName: "simClose"
                icon: "close"
                iconSize: 16
                tooltip: qsTr("Close the simulation")
                onClicked: chat.setSimulation("")
            }
        }

        // ---- the page ----
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 160
            radius: Theme.radiusMedium
            color: Theme.contentTint
            border.width: 1
            border.color: Theme.border
            clip: true

            Loader {
                id: viewLoader
                anchors.fill: parent
                anchors.margins: 1
                active: simHost.active
                sourceComponent: SandboxedWebView {
                    id: view
                    page: simHost.url
                    onConsoleMessage: (level, message, line, source) => simHost.pageMessage(message)
                    Connections {
                        target: simHost
                        function onScript(js) { view.runJavaScript(js) }
                        function onReloadRequested() { view.reload() }
                    }
                }
            }

            // The page stopped answering (an endless loop in its code): offer a restart
            Rectangle {
                anchors.fill: parent
                visible: simHost.status === "hung"
                color: Theme.alpha(Theme.contentTint, 0.92)
                ColumnLayout {
                    anchors.centerIn: parent
                    width: Math.min(parent.width - 40, 320)
                    spacing: 10
                    Text {
                        Layout.fillWidth: true
                        text: qsTr("The simulation stopped responding.")
                        color: Theme.text
                        font.weight: Font.DemiBold
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.Wrap
                    }
                    BFButton {
                        Layout.alignment: Qt.AlignHCenter
                        kind: "primary"
                        iconName: "refresh"
                        text: qsTr("Restart")
                        onClicked: simHost.restart()
                    }
                }
            }
        }

        Text {
            Layout.fillWidth: true
            visible: simHost.errors.length > 0
            text: qsTr("Error in the simulation: %1").arg(simHost.errors.length ? simHost.errors[simHost.errors.length - 1] : "")
            color: Theme.warning
            font.pixelSize: Theme.fontSmall
            elide: Text.ElideRight
            maximumLineCount: 2
            wrapMode: Text.Wrap
        }

        // ---- parameters and outputs ----
        Flickable {
            id: controls
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(controlsColumn.implicitHeight, panel.height * 0.45)
            contentHeight: controlsColumn.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

            ColumnLayout {
                id: controlsColumn
                width: controls.width - 10
                spacing: 8

                Text {
                    text: qsTr("Parameters")
                    color: Theme.textFaint
                    font.pixelSize: Theme.fontSmall
                    font.weight: Font.DemiBold
                    visible: (panel.manifest.params || []).length > 0
                }
                Repeater {
                    model: panel.manifest.params || []
                    delegate: Loader {
                        required property var modelData
                        Layout.fillWidth: true
                        sourceComponent: modelData.type === "bool" ? switchEditor
                                       : modelData.type === "choice" ? choiceEditor : sliderEditor
                        onLoaded: item.p = modelData
                    }
                }

                Text {
                    Layout.topMargin: 6
                    text: qsTr("Readings")
                    color: Theme.textFaint
                    font.pixelSize: Theme.fontSmall
                    font.weight: Font.DemiBold
                    visible: (panel.manifest.outputs || []).length > 0
                }
                GridLayout {
                    Layout.fillWidth: true
                    columns: panel.width > 560 ? 2 : 1
                    columnSpacing: 12
                    rowSpacing: 4
                    Repeater {
                        model: panel.manifest.outputs || []
                        delegate: RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            spacing: 6
                            Text {
                                Layout.fillWidth: true
                                text: Fmt.loc(modelData.label, panel.lang)
                                color: Theme.textMuted
                                font.pixelSize: Theme.fontSmall
                                elide: Text.ElideRight
                            }
                            Text {
                                text: Fmt.num(simHost.outputs[modelData.id]) + (simHost.outputs[modelData.id] !== undefined ? Fmt.unit(modelData.unit, panel.lang) : "")
                                color: Theme.text
                                font.pixelSize: Theme.fontSmall
                            }
                        }
                    }
                }
            }
        }
    }
}
