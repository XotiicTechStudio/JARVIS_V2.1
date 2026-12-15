import QtQuick
import "."

// Cinematic shutdown: the screen folds into the X, the blades fly apart, the core dies,
// the power rail collapses to a dot, black. t runs 0 -> 1.8 s.
Rectangle {
    id: sd
    objectName: "shutdown"
    color: "transparent"
    property real t: 0
    property bool still: false
    property bool running: false
    property var sfx
    signal finished()

    function start() { if (!running) { running = true; if (sfx) sfx.play("shutdown"); clock.start() } }
    NumberAnimation on t { id: clock; running: false; from: 0; to: 1.8
                           duration: sd.still ? 600 : 1800
                           onFinished: sd.finished() }

    Rectangle {
        anchors.fill: parent
        color: Theme.black
        opacity: Theme.step(sd.t, 0.0, 0.45)
    }
    Item {
        anchors.centerIn: parent
        width: 260; height: 260
        Core {
            anchors.fill: parent
            still: sd.still
            level: sd.still ? 0 : (1 - Theme.step(sd.t, 0.7, 1.3)) * Theme.step(sd.t, 0.1, 0.4)
        }
        Logo {
            anchors.centerIn: parent
            width: 120; height: 120
            progress: sd.still ? 1 : 1 - Theme.step(sd.t, 0.55, 1.2)
            opacity: Theme.step(sd.t, 0.15, 0.4) * (sd.still ? 1 - Theme.step(sd.t, 0.7, 1.4) : 1)
        }
    }
    Rectangle {
        anchors.centerIn: parent
        height: 1
        width: sd.still ? 0 : 600 * Theme.step(sd.t, 1.1, 1.3) * (1 - Theme.step(sd.t, 1.3, 1.65))
        color: Theme.hot
    }
    Rectangle {
        anchors.centerIn: parent
        width: 5; height: 5; radius: 2.5; color: Theme.text
        opacity: sd.still ? 0 : Theme.step(sd.t, 1.5, 1.6) * (1 - Theme.step(sd.t, 1.68, 1.8))
    }
}
