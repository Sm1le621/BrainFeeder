pragma Singleton
import QtQuick

// Design tokens. `dark` is driven from Main.qml (Settings → theme); every colour below follows it.
QtObject {
    property bool dark: false

    readonly property string fontFamily: Qt.platform.os === "windows" ? "Segoe UI Variable Text" : "Inter"
    readonly property string monoFamily: Qt.platform.os === "windows" ? "Cascadia Mono" : "monospace"

    // --- text ---
    readonly property color text: dark ? "#ECECF1" : "#1E1E26"
    readonly property color textMuted: dark ? "#A3A3B2" : "#6E6E7C"
    readonly property color textFaint: dark ? "#757585" : "#9A9AA8"
    readonly property color icon: dark ? "#DCDCE6" : "#2E2E38"
    readonly property color accentInk: "#FFFFFF"

    // --- accent & states ---
    readonly property color accent: dark ? "#8B7CF6" : "#6C5CE7"
    readonly property color accentHover: dark ? "#9D90F8" : "#5B4BD8"
    readonly property color accentSoft: dark ? "#2E2A4D" : "#EFEBFF"
    readonly property color selection: dark ? "#4A3F99" : "#D6CEFF"
    readonly property color hover: dark ? Qt.rgba(1, 1, 1, 0.06) : Qt.rgba(0, 0, 0, 0.045)
    readonly property color pressed: dark ? Qt.rgba(1, 1, 1, 0.10) : Qt.rgba(0, 0, 0, 0.08)
    readonly property color selected: dark ? Qt.rgba(1, 1, 1, 0.09) : Qt.rgba(0, 0, 0, 0.065)
    readonly property color border: dark ? Qt.rgba(1, 1, 1, 0.09) : Qt.rgba(0, 0, 0, 0.08)
    readonly property color borderStrong: dark ? Qt.rgba(1, 1, 1, 0.16) : Qt.rgba(0, 0, 0, 0.14)

    // --- surfaces ---
    readonly property color windowTint: dark ? Qt.rgba(0.075, 0.075, 0.09, 1) : Qt.rgba(0.985, 0.985, 0.99, 1)
    readonly property color sidebarTint: dark ? Qt.rgba(0.12, 0.12, 0.145, 1) : Qt.rgba(1, 1, 1, 1)
    readonly property color contentTint: dark ? Qt.rgba(0.10, 0.10, 0.12, 1) : Qt.rgba(1, 1, 1, 1)
    readonly property color sidebarEdge: dark ? Qt.rgba(1, 1, 1, 0.06) : Qt.rgba(1, 1, 1, 0.6)
    readonly property color surface: dark ? "#22222A" : "#FCFCFE"          // popups, dialogs, menus
    readonly property color surfaceRaised: dark ? "#33333E" : "#FFFFFF"    // active segment / tab
    readonly property color card: dark ? Qt.rgba(1, 1, 1, 0.045) : Qt.rgba(1, 1, 1, 0.72)
    readonly property color cardHover: dark ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(1, 1, 1, 0.95)
    readonly property color field: dark ? Qt.rgba(1, 1, 1, 0.05) : Qt.rgba(1, 1, 1, 0.85)
    readonly property color fieldHover: dark ? Qt.rgba(1, 1, 1, 0.08) : "#FFFFFF"
    readonly property color button: dark ? Qt.rgba(1, 1, 1, 0.06) : Qt.rgba(1, 1, 1, 0.75)
    readonly property color buttonHover: dark ? Qt.rgba(1, 1, 1, 0.11) : "#FFFFFF"
    readonly property color composer: dark ? "#1D1D24" : Qt.rgba(1, 1, 1, 0.96)
    readonly property color overlay: dark ? Qt.rgba(0, 0, 0, 0.5) : Qt.rgba(0.95, 0.95, 0.97, 0.55)
    readonly property color shadow: dark ? Qt.rgba(0, 0, 0, 0.5) : Qt.rgba(0.2, 0.15, 0.45, 0.22)

    // --- status ---
    readonly property color danger: dark ? "#F2676B" : "#E5484D"
    readonly property color dangerSoft: dark ? "#3B2326" : "#FDECEC"
    readonly property color success: dark ? "#4CC07A" : "#2E9E5B"
    readonly property color warning: dark ? "#E3A13A" : "#C9790A"
    readonly property color info: dark ? "#6CB4EA" : "#2B7BB9"
    readonly property color infoSoft: dark ? "#1D3140" : "#E8F4FB"
    readonly property color note: dark ? "#26223F" : "#F6F4FF"

    function speedLabel(speed) {
        return speed === "fast" ? qsTr("Fast") : speed === "deep" ? qsTr("Deep") : qsTr("Balanced")
    }
    function speedHint(speed) {
        return speed === "fast" ? qsTr("Answers quickly, minimal reasoning")
             : speed === "deep" ? qsTr("Thinks longer for hard questions")
             : qsTr("Good balance of speed and quality")
    }
    // Built-in agent modes (src/brainfeeder/modes/*.md); fallback: the English name from the file
    function modeLabel(mode, fallback) {
        switch (mode) {
        case "": return qsTr("No mode")
        case "socratic": return qsTr("Socrates")
        case "examiner": return qsTr("Examiner")
        case "simple": return qsTr("Explain simply")
        case "conversation": return qsTr("Conversation partner")
        case "researcher": return qsTr("Researcher")
        case "builder": return qsTr("Builder")
        default: return fallback || mode
        }
    }
    function modeHint(mode, fallback) {
        switch (mode) {
        case "": return qsTr("The usual tutor, following your agent rules and skills")
        case "socratic": return qsTr("Leads you to the answer with questions instead of giving it")
        case "examiner": return qsTr("Tests your knowledge with questions and grades the answers")
        case "simple": return qsTr("Plain words, everyday analogies, no jargon")
        case "conversation": return qsTr("Practise a foreign language in a natural conversation")
        case "researcher": return qsTr("Learn by experiment: hypothesis, test, conclusion")
        case "builder": return qsTr("Describe a model and get a working interactive simulation")
        default: return fallback || ""
        }
    }
    // `bf:` blocks in answers (services/blocks.py)
    function blockLabel(type) {
        switch (type) {
        case "sim": return qsTr("Simulation change")
        case "sim-task": return qsTr("Simulation task")
        case "sim-file": return qsTr("Simulation file")
        case "sim-edit": return qsTr("Simulation edits")
        case "quiz": return qsTr("Quiz")
        case "grade": return qsTr("Grade")
        case "cards": return qsTr("Flashcards")
        case "plan": return qsTr("Study plan")
        default: return "bf:" + type
        }
    }
    function alpha(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }

    readonly property int radius: 14
    readonly property int radiusMedium: 10
    readonly property int radiusSmall: 8
    readonly property int animMs: 160

    readonly property int fontSmall: 12
    readonly property int fontBody: 14
    readonly property int fontTitle: 22
}
