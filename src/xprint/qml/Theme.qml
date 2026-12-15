pragma Singleton
import QtQuick

QtObject {
    // XotiicTech crimson / black
    readonly property color crimson: "#A30F32"
    readonly property color hot: "#FF2855"
    readonly property color deep: "#500D20"
    readonly property color black: "#09070A"
    readonly property color panel: "#171217"
    readonly property color panel2: "#20151B"
    readonly property color text: "#F5EDF0"
    readonly property color muted: "#A99AA1"
    readonly property color stroke: "#2E2028"
    readonly property color warn: "#E0A030"
    readonly property color ok: "#F5EDF0"

    readonly property string display: "Bahnschrift"
    readonly property string body: "Segoe UI"
    readonly property string mono: "Cascadia Mono"

    readonly property int s1: 4
    readonly property int s2: 8
    readonly property int s3: 12
    readonly property int s4: 16
    readonly property int s5: 24
    readonly property int s6: 32
    readonly property int radius: 6

    function stateColor(s) { return s === "ok" ? ok : s === "warn" ? warn : hot }
    // 0..1 smoothstep of x between a and b (boot timing)
    function step(x, a, b) {
        var k = Math.max(0, Math.min(1, (x - a) / (b - a)))
        return k * k * (3 - 2 * k)
    }
}
