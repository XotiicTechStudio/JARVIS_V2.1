import QtQuick
import QtQuick.Effects
import "."

// Console-style boot: power -> energy core -> the X assembles -> brand reveal -> the REAL
// start-up checks as they finish -> dashboard. t is the boot clock in seconds.
Rectangle {
    id: boot
    objectName: "boot"
    color: Theme.black
    property real t: 0
    property real speed: 1          // 1 full, ~3 fast
    property bool still: false      // reduced motion: fades only
    property bool running: true     // false for snapshots (Python sets t)
    property var checks: []
    property bool checksDone: false
    property int checksTotal: 7
    property var sfx
    signal finished()

    readonly property real endT: 6.4
    property bool done: false
    property real _last: 0

    NumberAnimation on t {
        id: clock
        running: boot.running
        from: 0; to: 60; duration: 60000 / boot.speed
    }
    onTChanged: {
        var cues = [[0.05, "power"], [0.85, "core"], [2.0, "assemble"], [3.4, "reveal"]]
        for (var i = 0; i < cues.length; i++)
            if (_last < cues[i][0] && t >= cues[i][0] && sfx) sfx.play(cues[i][1])
        _last = t
        if (!done && running && t >= endT && checksDone) { done = true; leave.start() }
    }
    onChecksDoneChanged: if (!done && running && t >= endT && checksDone) { done = true; leave.start() }

    function skip() { if (!done) { done = true; clock.stop(); leave.start() } }

    SequentialAnimation {
        id: leave
        PauseAnimation { duration: boot.still ? 0 : 350 / boot.speed }
        NumberAnimation { target: boot; property: "opacity"; to: 0; duration: 450 }
        ScriptAction { script: boot.finished() }
    }

    // 1. power rail
    Rectangle {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 150
        height: 1
        width: boot.width * 0.7 * (boot.still ? 1 : Theme.step(boot.t, 0.0, 0.8))
        color: Theme.hot
        opacity: Theme.step(boot.t, 0.0, 0.3) * (1 - 0.6 * Theme.step(boot.t, 4.8, 5.4))
    }
    Rectangle {   // power dot
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 150
        width: 6; height: 6; radius: 3
        color: Theme.text
        opacity: Theme.step(boot.t, 0.0, 0.15) * (1 - Theme.step(boot.t, 0.6, 1.0))
    }

    // 2. energy core + 3. the X
    Item {
        id: mark
        width: 320; height: 320
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height / 2 - 230 - (boot.still ? 0 : 50) * Theme.step(boot.t, 3.4, 4.4)
        Core {
            anchors.fill: parent
            still: boot.still
            level: Theme.step(boot.t, 0.8, 1.9)
        }
        Logo {
            id: logo
            anchors.centerIn: parent
            width: 150; height: 150
            progress: boot.still ? Theme.step(boot.t, 2.0, 2.4) : Theme.step(boot.t, 2.0, 3.3)
            opacity: boot.still ? Theme.step(boot.t, 2.0, 2.4) : 1
            layer.enabled: true
            layer.effect: MultiEffect {
                shadowEnabled: true
                shadowColor: Theme.hot
                shadowBlur: 0.8
                shadowOpacity: 0.55 * Theme.step(boot.t, 3.0, 3.6)
                shadowHorizontalOffset: 0; shadowVerticalOffset: 0
            }
        }
    }

    // 4. brand
    Column {
        id: brand
        anchors.horizontalCenter: parent.horizontalCenter
        y: mark.y + mark.height - 10
        spacing: 6
        readonly property real p: Theme.step(boot.t, 3.4, 4.6)
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "XPRINT"
            color: Theme.text
            font.family: Theme.display; font.pixelSize: 54; font.weight: Font.DemiBold
            font.letterSpacing: boot.still ? 14 : 30 - 16 * brand.p
            opacity: brand.p
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "FABRICATION CONTROL SYSTEM"
            color: Theme.hot
            font.family: Theme.display; font.pixelSize: 15; font.letterSpacing: 6
            opacity: Theme.step(boot.t, 3.9, 4.7)
        }
        Item { width: 1; height: 10 }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "A XOTIICTECH PRODUCT   |   XOTIICTECH.NET"
            color: Theme.muted
            font.family: Theme.display; font.pixelSize: 11; font.letterSpacing: 4
            opacity: Theme.step(boot.t, 4.3, 5.0)
        }
    }

    // 5. the real start-up checks, one line as each one finishes
    Column {
        id: lines
        width: 560
        anchors.horizontalCenter: parent.horizontalCenter
        y: brand.y + brand.height + 34
        spacing: 5
        opacity: Theme.step(boot.t, 4.8, 5.2)
        Repeater {
            model: boot.checks
            Row {
                required property var modelData
                required property int index
                spacing: 12
                Text {
                    width: 40
                    text: modelData.state === "ok" ? "[ OK ]" : modelData.state === "warn" ? "[ !! ]" : "[FAIL]"
                    color: Theme.stateColor(modelData.state)
                    font.family: Theme.mono; font.pixelSize: 12
                }
                Text {
                    width: 150
                    text: modelData.label.toUpperCase()
                    color: Theme.text
                    font.family: Theme.mono; font.pixelSize: 12
                }
                Text {
                    width: 330
                    text: modelData.detail
                    elide: Text.ElideRight
                    color: Theme.muted
                    font.family: Theme.mono; font.pixelSize: 12
                }
            }
        }
        Text {
            visible: !boot.checksDone
            text: "CHECKING " + (boot.checks.length + 1) + " / " + boot.checksTotal + "..."
            color: Theme.muted
            font.family: Theme.mono; font.pixelSize: 12
        }
    }
    onChecksChanged: {
        if (!sfx || checks.length === 0 || t < 4.8) return
        sfx.play(checks[checks.length - 1].state === "ok" ? "tick" : "warn")
    }

    Text {
        anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.margins: Theme.s5
        text: "SKIP   ESC"
        color: Theme.muted
        font.family: Theme.display; font.pixelSize: 11; font.letterSpacing: 3
        opacity: 0.7
    }
    MouseArea { anchors.fill: parent; onClicked: boot.skip() }
    focus: true
    Keys.onEscapePressed: boot.skip()
    Keys.onSpacePressed: boot.skip()
    Keys.onReturnPressed: boot.skip()
}
