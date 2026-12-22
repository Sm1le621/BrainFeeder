import QtQuick
import QtQuick.Layouts
import "../components"

// The simulation builder above the composer: the draft's checks and errors, "Fix", "Save";
// in the builder mode also what the next answer will cost.
Rectangle {
    id: bar
    objectName: "builderBar"
    readonly property bool builderMode: chat.chatMode === "builder"
    readonly property bool busy: chat.generating || simDraft.checking
    readonly property int problemCount: simDraft.problems.length
    readonly property bool localModel: { agent.provider; return !agent.needsKey(agent.provider) }
    property bool showProblems: false

    function fix(automatic) {
        chat.fixDraft(qsTr("The simulation has errors, please fix them:"), automatic)
    }
    Connections {
        target: simDraft
        function onAutoFixRequested() { bar.fix(true) }
    }

    visible: simDraft.active || builderMode
    height: visible ? col.implicitHeight + 20 : 0
    radius: Theme.radiusMedium
    color: Theme.card
    border.width: 1
    border.color: simDraft.active && !busy && problemCount > 0 ? Theme.alpha(Theme.warning, 0.6) : Theme.border

    ColumnLayout {
        id: col
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 10
        anchors.leftMargin: 14
        spacing: 6

        RowLayout {
            Layout.fillWidth: true
            visible: simDraft.active
            spacing: 8
            Icon { name: "sim"; width: 16; height: 16 }
            Text {
                Layout.fillWidth: true
                text: Fmt.loc(simDraft.name, settings.language) || qsTr("Simulation draft")
                textFormat: Text.PlainText
                color: Theme.text
                font.weight: Font.DemiBold
                font.pixelSize: Theme.fontSmall + 1
                elide: Text.ElideRight
            }
            Spinner { size: 14; visible: simDraft.checking }
            Text {
                objectName: "builderChecks"
                visible: simDraft.valid
                text: simDraft.checking ? qsTr("Checking…")
                      : qsTr("Checks %1/%2").arg(simDraft.checksPassed).arg(simDraft.checksTotal)
                        + (simDraft.checksTotal > 0 && simDraft.checksPassed === simDraft.checksTotal ? " ✓" : "")
                color: simDraft.checking ? Theme.textMuted
                     : simDraft.checksTotal > 0 && simDraft.checksPassed === simDraft.checksTotal ? Theme.success : Theme.warning
                font.pixelSize: Theme.fontSmall + 1
            }
        }

        RowLayout {
            Layout.fillWidth: true
            visible: simDraft.active && !bar.busy && bar.problemCount > 0
            spacing: 8
            Text {
                Layout.fillWidth: true
                text: qsTr("Problems found: %1").arg(bar.problemCount) + (bar.showProblems ? "" : " — " + simDraft.problems[0])
                textFormat: Text.PlainText
                color: Theme.warning
                font.pixelSize: Theme.fontSmall + 1
                elide: Text.ElideRight
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: bar.showProblems = !bar.showProblems }
            }
        }
        Text {
            Layout.fillWidth: true
            visible: simDraft.active && !bar.busy && bar.problemCount > 0 && bar.showProblems
            text: simDraft.problems.map(p => "• " + p).join("\n")
            textFormat: Text.PlainText
            color: Theme.textMuted
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.Wrap
            maximumLineCount: 12
            elide: Text.ElideRight
        }

        // right to left: Save, Fix, Show; wraps when the panel leaves little room
        Flow {
            Layout.fillWidth: true
            visible: simDraft.active
            layoutDirection: Qt.RightToLeft
            spacing: 8
            BFButton {
                objectName: "builderSave"
                implicitHeight: 28
                kind: bar.problemCount === 0 ? "primary" : "secondary"
                enabled: simDraft.valid && !bar.busy
                text: simDraft.isUpdate ? qsTr("Save new version") : qsTr("Save to my simulations")
                onClicked: chat.saveDraft()
            }
            BFButton {
                objectName: "builderFix"
                visible: !bar.busy && bar.problemCount > 0
                implicitHeight: 28
                iconName: "refresh"
                text: qsTr("Fix the errors")
                onClicked: bar.fix(false)
            }
            BFButton {
                objectName: "builderShow"
                visible: simDraft.valid && !simDraft.shown
                implicitHeight: 28
                text: qsTr("Show")
                onClicked: chat.setSimulation(simDraft.simId)
            }
        }

        Text {
            objectName: "builderHint"
            visible: bar.builderMode
            Layout.fillWidth: true
            text: bar.localModel
                  ? qsTr("Local models rarely manage a whole simulation: a strong cloud model works better.")
                  : (simDraft.active ? qsTr("Describe what to change.") : qsTr("Describe the model you want, e.g. “a solar eclipse”."))
                    + " " + (chat.builderCostUsd >= 0 ? qsTr("About %1 per answer; a strong model works best.").arg(Fmt.usd(chat.builderCostUsd))
                                                      : qsTr("Answers are long (10–30k tokens); a strong model works best."))
            color: bar.localModel ? Theme.warning : Theme.textMuted
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.Wrap
        }
        RowLayout {
            Layout.fillWidth: true
            visible: bar.builderMode
            spacing: 8
            Text {
                Layout.fillWidth: true
                elide: Text.ElideRight
                text: qsTr("Fix errors automatically")
                color: Theme.textMuted
                font.pixelSize: Theme.fontSmall
            }
            BFSwitch {
                objectName: "builderAutoFix"
                checked: simDraft.autoFix
                onToggled: simDraft.autoFix = checked
            }
        }
    }
}
