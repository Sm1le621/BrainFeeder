import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Themed confirmation dialog. Call ask(title, message) and handle onConfirmed.
Popup {
    id: root
    property string title
    property string message
    property string confirmText: qsTr("Delete")
    property bool destructive: true
    signal confirmed()

    function ask(t, m) {
        title = t
        message = m
        open()
    }

    modal: true
    anchors.centerIn: Overlay.overlay
    width: 400
    padding: 24
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    Overlay.modal: Rectangle { color: Qt.rgba(0.95, 0.95, 0.97, 0.55) }
    background: Rectangle { radius: 18; color: Qt.rgba(1, 1, 1, 0.98); border.width: 1; border.color: Theme.border }

    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 160 }
            NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: 180; easing.type: Easing.OutCubic }
        }
    }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 120 } }

    contentItem: ColumnLayout {
        spacing: 12
        RowLayout {
            spacing: 12
            Rectangle {
                width: 36
                height: 36
                radius: 18
                color: root.destructive ? Theme.dangerSoft : Theme.accentSoft
                Icon { anchors.centerIn: parent; name: root.destructive ? "trash" : "check"; width: 18; height: 18 }
            }
            Text {
                Layout.fillWidth: true
                text: root.title
                font.pixelSize: 17
                font.weight: Font.DemiBold
                color: Theme.text
                wrapMode: Text.Wrap
            }
        }
        Text {
            Layout.fillWidth: true
            text: root.message
            color: Theme.textMuted
            wrapMode: Text.Wrap
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 6
            spacing: 8
            Item { Layout.fillWidth: true }
            BFButton { text: qsTr("Cancel"); onClicked: root.close() }
            BFButton {
                kind: root.destructive ? "danger" : "primary"
                text: root.confirmText
                onClicked: { root.close(); root.confirmed() }
            }
        }
    }
}
