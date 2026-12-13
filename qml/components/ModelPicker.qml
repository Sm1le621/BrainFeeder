import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Compact model chooser: search field + list showing exactly `visibleRows` rows.
// Open it with openFor(...); listen to picked(provider, model).
Popup {
    id: root
    property var providerIds: []          // providers whose models are listed (grouped if > 1)
    property string currentProvider
    property string currentModel
    property bool allowCustom: true       // offer "Use «typed text»" when nothing matches exactly
    property int visibleRows: 4
    readonly property int rowHeight: 40
    signal picked(string provider, string model)

    function openFor(providers, provider, model) {
        providerIds = providers
        currentProvider = provider
        currentModel = model
        search.text = ""
        open()
        // Load the real model lists once per provider that has a key
        for (const p of providers)
            if (agent.hasKey(p) && !agent.hasFetchedModels(p) && !agent.isBusy(p))
                agent.refreshModels(p)
    }

    readonly property var rows: {
        agent.modelsVersion  // re-evaluate when lists arrive
        const q = search.text.trim().toLowerCase()
        const out = []
        let exact = false
        // "Recommended" section on top (hidden while searching)
        const rec = []
        if (!q) {
            for (const p of providerIds)
                for (const r of agent.recommendedFor(p))
                    rec.push({ kind: "model", provider: p, model: r.model, label: r.model, tag: r.tag })
            if (rec.length) {
                out.push({ kind: "header", provider: "", model: "", label: qsTr("Recommended") })
                for (const r of rec) out.push(r)
            }
        }
        for (const p of providerIds) {
            const models = agent.modelsFor(p).filter(m => !q || m.toLowerCase().indexOf(q) >= 0)
            if (models.length === 0)
                continue
            if (providerIds.length > 1 || rec.length)
                out.push({ kind: "header", provider: p, model: "", label: providerIds.length > 1 ? agent.providerName(p) : qsTr("All models") })
            for (const m of models) {
                if (m.toLowerCase() === q) exact = true
                out.push({ kind: "model", provider: p, model: m, label: m })
            }
        }
        if (allowCustom && q !== "" && !exact) {
            const p = providerIds.indexOf(currentProvider) >= 0 ? currentProvider : providerIds[0]
            out.push({ kind: "custom", provider: p, model: search.text.trim(), label: search.text.trim() })
        }
        return out
    }
    readonly property bool loading: {
        agent.busyVersion
        for (const p of providerIds) if (agent.isBusy(p)) return true
        return false
    }

    function tagLabel(tag) {
        switch (tag) {
        case "smartest": return qsTr("smartest")
        case "balanced": return qsTr("fast & smart")
        case "fastest": return qsTr("fastest")
        case "balanced_free": return qsTr("fast & smart · free tier")
        case "fastest_free": return qsTr("fastest · free tier")
        default: return ""
        }
    }

    function choose(row) {
        if (!row || row.kind === "header")
            return
        picked(row.provider, row.model)
        close()
    }
    function moveHighlight(step) {
        let i = list.currentIndex
        for (let n = 0; n < rows.length; ++n) {
            i = Math.max(0, Math.min(rows.length - 1, i + step))
            if (rows[i].kind !== "header")
                break
        }
        list.currentIndex = i
        list.positionViewAtIndex(i, ListView.Contain)
    }

    width: 340
    padding: 8
    implicitHeight: topPadding + bottomPadding + search.height + 8 + rowHeight * visibleRows
    modal: false
    focus: true
    // Pressing the button that opened the picker must not count as "outside": otherwise the press
    // closes it and the click re-opens it. The button toggles it instead.
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutsideParent

    onOpened: { search.forceActiveFocus(); list.currentIndex = rows.findIndex(r => r.kind !== "header" && r.provider === currentProvider && r.model === currentModel); list.positionViewAtIndex(Math.max(0, list.currentIndex), ListView.Contain) }
    onRowsChanged: if (opened && search.text !== "") list.currentIndex = rows.findIndex(r => r.kind !== "header")

    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 140 }
            NumberAnimation { property: "scale"; from: 0.97; to: 1; duration: 170; easing.type: Easing.OutCubic }
        }
    }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 100 } }

    background: Rectangle {
        radius: 14
        color: "#FCFCFE"
        border.width: 1
        border.color: Qt.rgba(0, 0, 0, 0.09)
    }

    contentItem: ColumnLayout {
        spacing: 8

        BFTextField {
            id: search
            Layout.fillWidth: true
            implicitHeight: 38
            leftPadding: 34
            placeholderText: qsTr("Search models…")
            Text {
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: "⌕"
                font.pixelSize: 17
                color: Theme.textFaint
            }
            Keys.onDownPressed: root.moveHighlight(1)
            Keys.onUpPressed: root.moveHighlight(-1)
            onAccepted: root.choose(root.rows[list.currentIndex] || root.rows.find(r => r.kind !== "header"))
        }

        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: root.rowHeight * root.visibleRows

            ListView {
                id: list
                anchors.fill: parent
                clip: true
                model: root.rows
                boundsBehavior: Flickable.StopAtBounds
                highlightMoveDuration: 0
                ScrollBar.vertical: ScrollBar { policy: list.contentHeight > list.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff; width: 6 }
                SmoothScroll { stepPx: root.rowHeight * 2 }  // whole rows per notch: no half-cut rows

                delegate: Item {
                    id: rowItem
                    required property var modelData
                    required property int index
                    readonly property bool isHeader: modelData.kind === "header"
                    readonly property bool isCurrent: modelData.kind === "model" && modelData.provider === root.currentProvider && modelData.model === root.currentModel
                    width: list.width - 8
                    height: root.rowHeight

                    Rectangle {
                        anchors.fill: parent
                        anchors.topMargin: 2
                        anchors.bottomMargin: 2
                        visible: !rowItem.isHeader
                        radius: 9
                        color: rowArea.pressed ? Theme.pressed
                             : rowItem.index === list.currentIndex || rowArea.containsMouse ? Theme.hover
                             : "transparent"
                        Behavior on color { ColorAnimation { duration: 90 } }
                    }

                    Text {
                        visible: rowItem.isHeader
                        anchors.left: parent.left
                        anchors.leftMargin: 10
                        anchors.bottom: parent.bottom
                        anchors.bottomMargin: 6
                        text: rowItem.modelData.label
                        color: Theme.textFaint
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        font.capitalization: Font.AllUppercase
                    }

                    RowLayout {
                        visible: !rowItem.isHeader
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 8
                        Text {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 60
                            text: rowItem.modelData.kind === "custom" ? qsTr("Use “%1”").arg(rowItem.modelData.label) : rowItem.modelData.label
                            color: rowItem.modelData.kind === "custom" ? Theme.accent : Theme.text
                            font.pixelSize: 13
                            font.weight: rowItem.isCurrent ? Font.DemiBold : Font.Normal
                            elide: Text.ElideMiddle
                        }
                        Rectangle {
                            visible: !!rowItem.modelData.tag
                            implicitWidth: tagText.implicitWidth + 14
                            implicitHeight: 20
                            radius: 10
                            color: Theme.accentSoft
                            Text {
                                id: tagText
                                anchors.centerIn: parent
                                text: root.tagLabel(rowItem.modelData.tag || "")
                                color: Theme.accent
                                font.pixelSize: 10
                                font.weight: Font.Medium
                            }
                        }
                        Icon { visible: rowItem.isCurrent; name: "check"; width: 16; height: 16 }
                    }

                    MouseArea {
                        id: rowArea
                        anchors.fill: parent
                        enabled: !rowItem.isHeader
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.choose(rowItem.modelData)
                    }
                }
            }

            // Empty / loading state
            Column {
                anchors.centerIn: parent
                width: parent.width - 32
                spacing: 8
                visible: root.rows.length === 0
                Spinner { anchors.horizontalCenter: parent.horizontalCenter; running: root.loading }
                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    color: Theme.textMuted
                    font.pixelSize: 12
                    text: root.loading ? qsTr("Loading models…")
                        : search.text !== "" ? qsTr("Nothing found")
                        : root.providerIds.length === 0 ? qsTr("Add an API key on the Agent page to choose a model.")
                        : qsTr("No models yet. Save an API key and refresh the list.")
                }
            }
        }
    }
}
