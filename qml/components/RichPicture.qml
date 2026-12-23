import QtQuick
import QtQuick.Controls

// A formula on its own line or a diagram (`rich`, bridge/rich_renderer.py). Its source is shown while
// the picture is made and if it can't be made. A wide formula scrolls, a wide diagram shrinks to fit.
Item {
    id: root
    property string kind: "display"       // "display" | "mermaid"
    property var seg: ({})
    readonly property var picture: { rich.revision; return rich.picture(kind, seg.text || "") }
    readonly property bool ready: picture.state === "ready"
    readonly property bool diagram: kind === "mermaid"
    readonly property real fit: ready && diagram ? Math.min(1, width / picture.width) : 1

    objectName: "richPicture"
    implicitHeight: ready ? picture.height * fit + (diagram ? 8 : 4) + (scroller.wide ? 10 : 0) : source.implicitHeight

    Flickable {
        id: scroller
        readonly property bool wide: root.ready && !root.diagram && root.picture.width > width
        visible: root.ready
        anchors.fill: parent
        contentWidth: wide ? root.picture.width : width
        clip: wide
        interactive: wide
        flickableDirection: Flickable.HorizontalFlick
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.horizontal: ScrollBar { policy: scroller.wide ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
        Image {
            x: Math.max(0, (scroller.width - width) / 2)
            y: root.diagram ? 4 : 2
            width: root.ready ? root.picture.width * root.fit : 0
            height: root.ready ? root.picture.height * root.fit : 0
            source: root.ready ? root.picture.source : ""
            smooth: true
            mipmap: root.fit < 1
        }
    }

    Column {
        id: source
        visible: !root.ready
        width: parent.width
        spacing: 4
        Text {
            visible: root.picture.state === "error"
            width: parent.width
            text: root.diagram ? qsTr("This diagram could not be drawn, here is its source:")
                               : qsTr("This formula could not be drawn, here is its source:")
            color: Theme.warning
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.Wrap
        }
        TextEdit {
            width: parent.width
            text: root.seg.text || ""
            readOnly: true
            selectByMouse: true
            wrapMode: TextEdit.WrapAnywhere
            textFormat: TextEdit.PlainText
            color: Theme.textMuted
            selectionColor: Theme.accentSoft
            selectedTextColor: Theme.text
            font.family: Theme.monoFamily
            font.pixelSize: Theme.fontSmall + 1
        }
    }
}
