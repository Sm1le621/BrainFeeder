import QtQuick
import QtQuick.Controls

// Themed on/off switch.
Switch {
    id: sw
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
