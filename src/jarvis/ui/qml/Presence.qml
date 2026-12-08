// Presence view: the reactor or the holographic JARVIS, fed by the same real state.
// Changing `mode` plays the transformation (also used by the voice command from M5).
import QtQuick
import QtQuick.Effects

Item {
    id: view
    property string mode: "reactor"          // "reactor" | "hologram"
    property bool animate: true
    readonly property bool transforming: toHuman.running || toReactor.running
    readonly property string jarvisState: presence ? presence.state : "idle"
    readonly property real level: presence ? presence.level : 0

    Reactor {
        id: reactor
        anchors.fill: parent
        jarvisState: view.jarvisState
        level: view.level
        animate: view.animate && visible
        visible: opacity > 0.01
        transformOrigin: Item.Center
    }
    Avatar {
        id: avatar
        anchors.fill: parent
        jarvisState: view.jarvisState
        level: view.level
        animate: view.animate && visible
        visible: reveal > 0.001
        reveal: 0
    }

    // shockwave ring between the two forms
    Rectangle {
        id: shock
        anchors.centerIn: parent
        width: Math.min(view.width, view.height) * shock.grow
        height: width; radius: width / 2
        property real grow: 0.2
        color: "transparent"
        border.color: "#bff6ff"; border.width: 3
        opacity: 0
        layer.enabled: true
        layer.effect: MultiEffect { blurEnabled: true; blurMax: 32; blur: 0.7 }
    }

    function applyInstantly() {
        reactor.opacity = mode === "reactor" ? 1 : 0
        reactor.scale = 1
        reactor.boost = 0
        avatar.reveal = mode === "hologram" ? 1 : 0
    }
    Component.onCompleted: applyInstantly()

    onModeChanged: {
        toHuman.stop(); toReactor.stop()
        if (!view.animate) { applyInstantly(); return }
        if (mode === "hologram") toHuman.start(); else toReactor.start()
    }

    SequentialAnimation {
        id: toHuman
        NumberAnimation { target: reactor; property: "boost"; to: 1; duration: 450; easing.type: Easing.InQuad }
        ParallelAnimation {
            NumberAnimation { target: reactor; property: "scale"; to: 1.35; duration: 380; easing.type: Easing.InCubic }
            NumberAnimation { target: reactor; property: "opacity"; to: 0; duration: 380 }
            NumberAnimation { target: shock; property: "grow"; from: 0.25; to: 1.3; duration: 650; easing.type: Easing.OutCubic }
            SequentialAnimation {
                NumberAnimation { target: shock; property: "opacity"; to: 0.9; duration: 80 }
                NumberAnimation { target: shock; property: "opacity"; to: 0; duration: 570 }
            }
        }
        PropertyAction { target: reactor; property: "boost"; value: 0 }
        PropertyAction { target: reactor; property: "scale"; value: 1 }
        NumberAnimation { target: avatar; property: "reveal"; from: 0; to: 1; duration: 1500; easing.type: Easing.InOutSine }
    }

    SequentialAnimation {
        id: toReactor
        NumberAnimation { target: avatar; property: "reveal"; to: 0; duration: 1000; easing.type: Easing.InOutSine }
        PropertyAction { target: reactor; property: "scale"; value: 0.3 }
        PropertyAction { target: reactor; property: "boost"; value: 1 }
        ParallelAnimation {
            NumberAnimation { target: reactor; property: "opacity"; to: 1; duration: 500 }
            NumberAnimation { target: reactor; property: "scale"; to: 1; duration: 800; easing.type: Easing.OutBack }
            NumberAnimation { target: reactor; property: "boost"; to: 0; duration: 1100; easing.type: Easing.OutQuad }
            NumberAnimation { target: shock; property: "grow"; from: 0.1; to: 0.9; duration: 600; easing.type: Easing.OutCubic }
            SequentialAnimation {
                NumberAnimation { target: shock; property: "opacity"; to: 0.7; duration: 80 }
                NumberAnimation { target: shock; property: "opacity"; to: 0; duration: 520 }
            }
        }
    }
}
