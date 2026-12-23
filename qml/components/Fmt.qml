pragma Singleton
import QtQuick

// Number formatting (token counts, money in USD, simulation readings) and localized manifest text.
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

    // seconds → "0:07", "4:30"
    function clock(s) { return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0") }

    // A simulation reading or parameter: about 4 significant digits, trailing zeros dropped
    // 2.00993 → "2.01", 0.01234 → "0.01234", 1500 → "1500", true → "on"
    function num(v) {
        if (typeof v === "boolean") return v ? qsTr("on") : qsTr("off")
        if (typeof v !== "number") return v === undefined || v === null ? "—" : String(v)
        if (!isFinite(v)) return "—"
        const a = Math.abs(v)
        if (a !== 0 && (a < 0.001 || a >= 1e7)) return v.toExponential(2)
        const digits = a === 0 ? 0 : Math.max(0, Math.min(6, 3 - Math.floor(Math.log10(a))))
        let s = v.toLocaleString(Qt.locale(), "f", digits)
        const dp = Qt.locale().decimalPoint
        if (digits > 0) s = s.replace(new RegExp("0+$"), "").replace(new RegExp("\\" + dp + "$"), "")
        return s
    }

    // A manifest unit ("m/s" or {"en": "d", "ru": "сут"}) after a number: " m/s", but "°" and "%" without a space
    function unit(u, lang) {
        const s = loc(u, lang)
        if (!s) return ""
        return s === "°" || s === "%" ? s : " " + s
    }

    // Manifest text: {"en": "…", "ru": "…"} or a plain string, in `lang`, else English, else any
    function loc(text, lang) {
        if (text === undefined || text === null) return ""
        if (typeof text !== "object") return String(text)
        if (text[lang]) return text[lang]
        if (text.en) return text.en
        for (const k in text) return text[k]
        return ""
    }
}
