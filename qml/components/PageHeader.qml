import QtQuick
import QtQuick.Layouts

RowLayout {
    id: root
    property string title
    property string subtitle
    default property alias actions: actionsRow.data
    spacing: 12

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4
        Text {
            text: root.title
            font.pixelSize: Theme.fontTitle
            font.weight: Font.DemiBold
            color: Theme.text
        }
        Text {
            visible: root.subtitle !== ""
            text: root.subtitle
            font.pixelSize: Theme.fontBody
            color: Theme.textMuted
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
    }

    Row {
        id: actionsRow
        spacing: 8
        Layout.alignment: Qt.AlignTop
    }
}
