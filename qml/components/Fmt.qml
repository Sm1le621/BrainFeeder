pragma Singleton
import QtQuick

// Number formatting for token counts and money (USD).
QtObject {
    // 950 → "950", 12 345 → "12.3k", 2 400 000 → "2.4M"
    function tokens(n) {
        if (n < 0) return ""
        if (n < 1000) return String(n)
        if (n < 1000000) return (n / 1000).toLocaleString(Qt.locale(), "f", n < 10000 ? 1 : 0) + "k"
        return (n / 1000000).toLocaleString(Qt.locale(), "f", 1) + "M"
    }

    // 0 → "$0", 0.0004 → "<$0.001", 0.0123 → "$0.012", 3.456 → "$3.46"
    function usd(v) {
        if (v < 0) return ""
        if (v === 0) return "$0"
        if (v < 0.001) return "<$" + (0.001).toLocaleString(Qt.locale(), "f", 3)
        return "$" + v.toLocaleString(Qt.locale(), "f", v < 1 ? 3 : 2)
    }
}
