import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// Own and built-in simulations: open one next to the current chat, adapt it, or build a new one with AI.
Item {
    id: page
    signal opened()
    readonly property string lang: settings.language

    function subjectName(s) {
        switch (s) {
        case "physics": return qsTr("Physics")
        case "astronomy": return qsTr("Astronomy")
        case "electronics": return qsTr("Electronics")
        case "chemistry": return qsTr("Chemistry")
        case "biology": return qsTr("Biology")
        case "math": return qsTr("Mathematics")
        default: return s
        }
    }

    function openSim(simId) {
        chat.setSimulation(simId)
        page.opened()
    }
    // the builder works on an own copy; a simulation of the user's is changed directly
    function changeSim(simId) {
        const own = simId.startsWith("my-") ? simId : simLibrary.fork(simId)
        if (own === "") return
        chat.setMode("builder")
        openSim(own)
    }

    ConfirmDialog {
        id: confirmDelete
        property string simId
        onConfirmed: simLibrary.remove(simId)
    }

    // ---- version history ----
    Popup {
        id: history
        objectName: "simHistory"
        property string simId
        property string simName
        property var rows: []
        function openFor(id, name) {
            simId = id
            simName = name
            rows = simLibrary.versions(id)
            if (rows.length) open()
        }
        modal: true
        anchors.centerIn: Overlay.overlay
        width: 460
        padding: 22
        Overlay.modal: Rectangle { color: Theme.overlay }
        background: Rectangle { radius: 18; color: Theme.surface; border.width: 1; border.color: Theme.border }
        contentItem: ColumnLayout {
            spacing: 12
            Text { Layout.fillWidth: true; text: qsTr("Version history"); font.pixelSize: 17; font.weight: Font.DemiBold; color: Theme.text }
            Text { Layout.fillWidth: true; text: history.simName; textFormat: Text.PlainText; color: Theme.textMuted; font.pixelSize: Theme.fontSmall + 1; elide: Text.ElideRight }
            ListView {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(contentHeight, 320)
                clip: true
                spacing: 4
                model: history.rows
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                delegate: RowLayout {
                    id: versionRow
                    required property var modelData
                    width: ListView.view.width
                    height: 36
                    spacing: 8
                    Text {
                        Layout.fillWidth: true
                        text: qsTr("Version %1").arg(versionRow.modelData.number)
                              + " · " + new Date(versionRow.modelData.date).toLocaleString(Qt.locale(page.lang), Locale.ShortFormat)
                              + (versionRow.modelData.restoredFrom > 0 ? " · " + qsTr("copy of version %1").arg(versionRow.modelData.restoredFrom) : "")
                              + (versionRow.modelData.checksTotal > 0 ? " · " + qsTr("checks %1/%2").arg(versionRow.modelData.checksPassed).arg(versionRow.modelData.checksTotal) : "")
                        color: Theme.text
                        font.pixelSize: Theme.fontSmall + 1
                        elide: Text.ElideRight
                    }
                    Text { visible: versionRow.modelData.current; text: qsTr("current"); color: Theme.accent; font.pixelSize: Theme.fontSmall }
                    BFButton {
                        visible: !versionRow.modelData.current
                        implicitHeight: 28
                        text: qsTr("Restore")
                        onClicked: if (simLibrary.restore(history.simId, versionRow.modelData.number)) history.close()
                    }
                }
            }
            BFButton { Layout.alignment: Qt.AlignRight; text: qsTr("Close"); onClicked: history.close() }
        }
    }

    component SimCard: Item {
        id: cell
        property string simId
        property var name
        property var description
        property string subject
        property int version: 0          // > 0: the user's own
        property int checksPassed: 0
        property int checksTotal: 0
        readonly property bool own: version > 0
        readonly property bool isOpen: simHost.simId === simId
        readonly property string title: Fmt.loc(name, page.lang)
        height: 184

        Card {
            anchors.fill: parent
            anchors.margins: 6
            color: cardArea.containsMouse ? Theme.cardHover : Theme.card
            border.color: cell.isOpen ? Theme.accent : Theme.border
            Behavior on color { ColorAnimation { duration: Theme.animMs } }

            MouseArea {
                id: cardArea
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: page.openSim(cell.simId)
            }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 16
                spacing: 6
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Rectangle {
                        width: 30; height: 30; radius: 9
                        color: Theme.accentSoft
                        Icon { anchors.centerIn: parent; name: "sim"; width: 17; height: 17 }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        Text {
                            Layout.fillWidth: true
                            text: cell.title
                            textFormat: Text.PlainText
                            color: Theme.text
                            font.pixelSize: Theme.fontBody + 1
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                        }
                        Text {
                            Layout.fillWidth: true
                            text: [page.subjectName(cell.subject),
                                   cell.own ? qsTr("version %1").arg(cell.version) : "",
                                   cell.own && cell.checksTotal > 0 ? qsTr("checks %1/%2").arg(cell.checksPassed).arg(cell.checksTotal) : ""
                                  ].filter(x => x).join(" · ")
                            textFormat: Text.PlainText
                            color: cell.own && cell.checksPassed < cell.checksTotal ? Theme.warning : Theme.textFaint
                            font.pixelSize: Theme.fontSmall
                            elide: Text.ElideRight
                        }
                    }
                }
                Text {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    text: Fmt.loc(cell.description, page.lang)
                    textFormat: Text.PlainText
                    color: Theme.textMuted
                    font.pixelSize: Theme.fontSmall + 1
                    wrapMode: Text.Wrap
                    elide: Text.ElideRight
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    IconButton {
                        objectName: "changeSim_" + cell.simId
                        icon: "edit"
                        iconSize: 16
                        enabled: !chat.generating
                        tooltip: cell.own ? qsTr("Change with the builder") : qsTr("Make your own version")
                        onClicked: page.changeSim(cell.simId)
                    }
                    IconButton {
                        visible: cell.own
                        icon: "undo"
                        iconSize: 16
                        tooltip: qsTr("Version history")
                        onClicked: history.openFor(cell.simId, cell.title)
                    }
                    IconButton {
                        visible: cell.own
                        icon: "trash"
                        iconSize: 16
                        danger: true
                        tooltip: qsTr("Delete")
                        onClicked: {
                            confirmDelete.simId = cell.simId
                            confirmDelete.ask(qsTr("Delete simulation?"), qsTr("“%1” and all its versions will be deleted.").arg(cell.title))
                        }
                    }
                    Item { Layout.fillWidth: true }
                    BFButton {
                        objectName: "openSim_" + cell.simId
                        implicitHeight: 30
                        kind: cell.isOpen ? "secondary" : "primary"
                        text: cell.isOpen ? qsTr("Opened in chat") : qsTr("Open in chat")
                        onClicked: page.openSim(cell.simId)
                    }
                }
            }
        }
    }

    component SectionTitle: Text {
        color: Theme.textMuted
        font.pixelSize: Theme.fontBody
        font.weight: Font.DemiBold
        leftPadding: 6
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        anchors.topMargin: 8
        spacing: 20

        PageHeader {
            Layout.fillWidth: true
            title: qsTr("Simulations")
            subtitle: qsTr("Interactive models that open next to the chat. The tutor sees what they show and can change them for you.")
            BFButton {
                objectName: "createSim"
                kind: "primary"
                text: qsTr("Create with AI")
                enabled: !chat.generating
                onClicked: {
                    chat.newChat()
                    chat.setMode("builder")
                    page.opened()
                }
            }
        }

        Flickable {
            id: scroll
            objectName: "simGrid"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentHeight: sections.height
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            SmoothScroll {}
            readonly property int columns: Math.max(1, Math.floor(width / 300))
            readonly property real cellWidth: width / columns

            Column {
                id: sections
                width: scroll.width
                spacing: 10

                SectionTitle { text: qsTr("My simulations") }
                Text {
                    visible: mine.count === 0
                    width: parent.width
                    leftPadding: 6
                    bottomPadding: 8
                    text: qsTr("Nothing here yet. Describe a model to the AI, or make your own version of a built-in one.")
                    color: Theme.textFaint
                    font.pixelSize: Theme.fontSmall + 1
                    wrapMode: Text.Wrap
                }
                Grid {
                    columns: scroll.columns
                    Repeater {
                        id: mine
                        model: simLibrary.model
                        delegate: SimCard {
                            required property var model
                            width: scroll.cellWidth
                            simId: model.simId
                            name: model.name
                            description: model.description
                            subject: model.subject
                            version: model.version
                            checksPassed: model.checksPassed
                            checksTotal: model.checksTotal
                        }
                    }
                }

                SectionTitle { text: qsTr("Built-in") }
                Grid {
                    columns: scroll.columns
                    Repeater {
                        model: simHost.catalog
                        delegate: SimCard {
                            required property var modelData
                            width: scroll.cellWidth
                            simId: modelData.simId
                            name: modelData.name
                            description: modelData.description
                            subject: modelData.subject
                        }
                    }
                }
            }
        }
    }
}
