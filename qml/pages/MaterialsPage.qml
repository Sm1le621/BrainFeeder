import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"

Item {
    id: page

    FileDialog {
        id: uploadDialog
        title: qsTr("Upload materials")
        fileMode: FileDialog.OpenFiles
        nameFilters: [qsTr("Documents (*.pdf *.txt *.md *.markdown)")]
        onAccepted: materials.importFiles(selectedFiles)
    }

    function formatNumber(n) { return Number(n).toLocaleString(Qt.locale(settings.language === "ru" ? "ru_RU" : "en_US"), "f", 0) }

    DropArea {
        id: drop
        anchors.fill: parent
        onDropped: drop => { if (drop.hasUrls) materials.importFiles(drop.urls) }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        anchors.topMargin: 8
        spacing: 20

        PageHeader {
            Layout.fillWidth: true
            title: qsTr("Additional Materials")
            subtitle: qsTr("Books, handouts and notes (PDF, TXT, MD). Attach them to a chat — the full text is passed to the agent.")
            Item { width: 36; height: 36; visible: materials.busy; Spinner { anchors.centerIn: parent; running: materials.busy; size: 22 } }
            BFButton { kind: "primary"; text: qsTr("Upload files"); onClicked: uploadDialog.open() }
        }

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 8
            model: materials.model
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}

            delegate: Card {
                id: row
                required property int materialId
                required property string filename
                required property string mime
                required property int charCount
                required property string preview
                width: list.width
                height: 68
                color: rowArea.containsMouse ? Qt.rgba(1, 1, 1, 0.95) : Qt.rgba(1, 1, 1, 0.72)

                MouseArea {
                    id: rowArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: viewer.show(row.materialId, row.filename)
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 12
                    spacing: 14
                    Rectangle {
                        width: 38; height: 38; radius: 10
                        color: row.mime === "application/pdf" ? "#FDECEC" : "#E8F4FB"
                        Text {
                            anchors.centerIn: parent
                            text: row.mime === "application/pdf" ? "PDF" : row.mime === "text/markdown" ? "MD" : "TXT"
                            font.pixelSize: 11
                            font.weight: Font.Bold
                            color: row.mime === "application/pdf" ? Theme.danger : "#2B7BB9"
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Text { Layout.fillWidth: true; text: row.filename; color: Theme.text; font.weight: Font.Medium; elide: Text.ElideMiddle }
                        Text {
                            text: qsTr("%1 characters · ≈ %2 tokens").arg(page.formatNumber(row.charCount)).arg(page.formatNumber(Math.round(row.charCount / 3)))
                            color: Theme.textMuted
                            font.pixelSize: Theme.fontSmall
                        }
                    }
                    IconButton { icon: "eye"; tooltip: qsTr("View text"); onClicked: viewer.show(row.materialId, row.filename) }
                    IconButton {
                        icon: "trash"
                        danger: true
                        tooltip: qsTr("Delete")
                        onClicked: { confirmDelete.materialId = row.materialId; confirmDelete.name = row.filename; confirmDelete.open() }
                    }
                }
            }
        }
    }

    // Empty state
    ColumnLayout {
        visible: materials.model.count === 0 && !materials.busy
        anchors.centerIn: parent
        width: 420
        spacing: 10
        Icon { name: "materials"; width: 40; height: 40; opacity: 0.5; Layout.alignment: Qt.AlignHCenter }
        Text { text: qsTr("No materials yet"); font.pixelSize: 18; font.weight: Font.DemiBold; color: Theme.text; Layout.alignment: Qt.AlignHCenter }
        Text {
            text: qsTr("Drag & drop PDF, TXT or MD files here or press “Upload files”.")
            color: Theme.textMuted
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
            Layout.fillWidth: true
        }
    }

    // Drag highlight
    Rectangle {
        anchors.fill: parent
        anchors.margins: 12
        radius: 14
        visible: drop.containsDrag
        color: Qt.rgba(0.42, 0.36, 0.9, 0.07)
        border.width: 2
        border.color: Theme.accent
        Text { anchors.centerIn: parent; text: qsTr("Drop files to upload"); color: Theme.accent; font.pixelSize: 18; font.weight: Font.DemiBold }
    }

    Dialog {
        id: confirmDelete
        property int materialId: 0
        property string name: ""
        anchors.centerIn: Overlay.overlay
        modal: true
        title: qsTr("Delete material?")
        standardButtons: Dialog.Ok | Dialog.Cancel
        Label { text: qsTr("“%1” will be removed from all chats.").arg(confirmDelete.name) }
        onAccepted: materials.remove(materialId)
    }

    Popup {
        id: viewer
        property string title: ""
        function show(id, name) {
            title = name
            viewerText.text = materials.fullText(id)
            open()
        }
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(page.width - 60, 820)
        height: page.height - 40
        padding: 20
        Overlay.modal: Rectangle { color: Qt.rgba(0.95, 0.95, 0.97, 0.55) }
        background: Rectangle { radius: 18; color: Qt.rgba(1, 1, 1, 0.98); border.width: 1; border.color: Theme.border }
        contentItem: ColumnLayout {
            spacing: 12
            RowLayout {
                Layout.fillWidth: true
                Text { Layout.fillWidth: true; text: viewer.title; font.pixelSize: 17; font.weight: Font.DemiBold; color: Theme.text; elide: Text.ElideMiddle }
                IconButton { icon: "close"; onClicked: viewer.close() }
            }
            BFTextArea {
                id: viewerText
                Layout.fillWidth: true
                Layout.fillHeight: true
                area.readOnly: true
            }
        }
    }
}
