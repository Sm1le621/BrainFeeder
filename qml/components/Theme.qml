pragma Singleton
import QtQuick

QtObject {
    readonly property string fontFamily: Qt.platform.os === "windows" ? "Segoe UI Variable Text" : "Inter"
    readonly property string monoFamily: Qt.platform.os === "windows" ? "Cascadia Mono" : "monospace"

    readonly property color text: "#1E1E26"
    readonly property color textMuted: "#6E6E7C"
    readonly property color textFaint: "#9A9AA8"
    readonly property color accent: "#6C5CE7"
    readonly property color accentHover: "#5B4BD8"
    readonly property color accentSoft: "#EFEBFF"
    readonly property color hover: Qt.rgba(0, 0, 0, 0.045)
    readonly property color pressed: Qt.rgba(0, 0, 0, 0.08)
    readonly property color selected: Qt.rgba(0, 0, 0, 0.065)
    readonly property color border: Qt.rgba(0, 0, 0, 0.08)
    readonly property color borderStrong: Qt.rgba(0, 0, 0, 0.14)
    readonly property color field: Qt.rgba(1, 1, 1, 0.85)
    readonly property color danger: "#E5484D"
    readonly property color dangerSoft: "#FDECEC"
    readonly property color success: "#2E9E5B"
    readonly property color warning: "#C9790A"

    function speedLabel(speed) {
        return speed === "fast" ? qsTr("Fast") : speed === "deep" ? qsTr("Deep") : qsTr("Balanced")
    }
    function speedHint(speed) {
        return speed === "fast" ? qsTr("Answers quickly, minimal reasoning")
             : speed === "deep" ? qsTr("Thinks longer for hard questions")
             : qsTr("Good balance of speed and quality")
    }

    readonly property int radius: 14
    readonly property int radiusMedium: 10
    readonly property int radiusSmall: 8
    readonly property int animMs: 160

    readonly property int fontSmall: 12
    readonly property int fontBody: 14
    readonly property int fontTitle: 22
}
