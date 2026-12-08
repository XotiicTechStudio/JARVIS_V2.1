// Holographic JARVIS: a male bust of light strands (geometry from avatar_geometry.py).
// State and voice level come from Python only; nothing here invents activity.
import QtQuick
import QtQuick.Shapes
import QtQuick.Effects
import QtQuick.Particles

Item {
    id: root
    property string jarvisState: "idle"
    property real level: 0
    property bool animate: true
    property real reveal: 1.0   // 0 = not yet materialised, 1 = fully visible

    readonly property var colors: ({
        idle: "#4fb8ff", listening: "#7cf3ff", thinking: "#5a7dff", speaking: "#bfefff",
        working: "#3dffd0", delegating: "#9a86ff", warning: "#ffb547", error: "#ff4d5e"
    })
    readonly property var speeds: ({
        idle: 1.0, listening: 1.5, thinking: 2.8, speaking: 1.8,
        working: 2.2, delegating: 2.4, warning: 1.1, error: 0.5
    })
    property color accent: colors[jarvisState] || "#4fb8ff"
    Behavior on accent { ColorAnimation { duration: 800 } }
    property real speed: speeds[jarvisState] || 1.0
    Behavior on speed { NumberAnimation { duration: 900 } }

    property real phase: 0
    FrameAnimation {
        running: root.animate && root.visible
        onTriggered: root.phase += frameTime * root.speed
    }
    readonly property real breath: Math.sin(root.phase * 0.9)
    readonly property bool alert: jarvisState === "warning" || jarvisState === "error"
    readonly property real alertPulse: alert ? 0.5 + 0.5 * Math.sin(root.phase * 3) : 0
    readonly property real fit: Math.min(width / 760, height / 800)

    Item {
        id: stage
        width: 760; height: 800
        anchors.centerIn: parent
        scale: root.fit * (1.0 + 0.004 * root.breath)
        transformOrigin: Item.Center

        // ---- sources (hidden; rendered through the effects) --------------------------
        Item {  // light strands only, white
            id: strands
            width: 760; height: 800
            visible: false
            layer.enabled: true
            layer.samples: 4
            Repeater {
                model: avatarGeometry
                Shape {
                    required property var modelData
                    anchors.fill: parent
                    ShapePath {
                        fillColor: "transparent"
                        strokeWidth: modelData.width
                        capStyle: ShapePath.RoundCap
                        joinStyle: ShapePath.RoundJoin
                        strokeColor: Qt.rgba(1, 1, 1, modelData.kind === "face"
                                                          ? modelData.alpha * 0.75 : modelData.alpha)
                        PathSvg { path: modelData.d }
                    }
                }
            }
        }

        Item {  // moving light bands: where they are, the strands light up
            id: bands
            width: 760; height: 800
            visible: false
            layer.enabled: true
            readonly property int count: root.jarvisState === "thinking" ? 6 : 3
            Repeater {
                model: bands.count
                Rectangle {
                    required property int index
                    width: 760; height: 140
                    y: ((root.phase * 80 + index * 1000 / bands.count) % 1000) - 160
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: "transparent" }
                        GradientStop { position: 0.5; color: "white" }
                        GradientStop { position: 1.0; color: "transparent" }
                    }
                }
            }
        }

        // ---- composition ------------------------------------------------------------
        Item {
            id: composed
            width: 760; height: 800
            visible: false
            layer.enabled: true

            Shape {  // dark body: the face reads as a void inside a shell of light
                anchors.fill: parent
                ShapePath {
                    strokeColor: "transparent"
                    fillGradient: LinearGradient {
                        x1: 0; y1: 80; x2: 0; y2: 760
                        GradientStop { position: 0.0; color: Qt.rgba(0.008, 0.02, 0.05, 0.94) }
                        GradientStop { position: 0.55; color: Qt.rgba(0.015, 0.04, 0.10, 0.70) }
                        GradientStop { position: 1.0; color: Qt.rgba(0.015, 0.04, 0.10, 0.0) }
                    }
                    PathSvg { path: avatarSilhouette }
                }
            }
            MultiEffect {  // aura
                source: strands
                anchors.fill: parent
                autoPaddingEnabled: false
                blurEnabled: true; blurMax: 64; blur: 1.0
                colorization: 1.0; colorizationColor: root.accent
                opacity: Math.min(1.0, 0.85 + 0.3 * root.level + 0.3 * root.alertPulse)
            }
            MultiEffect {  // tight glow
                source: strands
                anchors.fill: parent
                autoPaddingEnabled: false
                blurEnabled: true; blurMax: 16; blur: 0.7
                colorization: 1.0; colorizationColor: root.accent
                opacity: 1.0
            }
            MultiEffect {  // the strands themselves, tinted
                source: strands
                anchors.fill: parent
                autoPaddingEnabled: false
                colorization: 0.3; colorizationColor: root.accent
                opacity: 1.0
            }
            MultiEffect {  // light flowing down the strands
                source: strands
                anchors.fill: parent
                autoPaddingEnabled: false
                maskEnabled: true; maskSource: bands
                maskThresholdMin: 0.3; maskSpreadAtMin: 1.0
                colorization: 0.25; colorizationColor: root.accent
                opacity: 0.9
            }
            Rectangle {  // voice glow at the mouth: real audio level only
                x: 380 - width / 2; y: 316 - height / 2
                width: 60 + 50 * root.level; height: 20 + 18 * root.level; radius: height / 2
                color: root.accent
                opacity: 0.6 * root.level
                visible: root.level > 0.01
            }
        }

        // scan-line materialise: only the part above the line is visible
        Item {
            width: 760; height: 800 * root.reveal
            clip: true
            ShaderEffectSource {
                width: 760; height: 800
                sourceItem: composed
            }
        }
        Rectangle {  // the scan line itself
            visible: root.reveal > 0.001 && root.reveal < 0.999
            x: 60; width: 640; height: 3; radius: 1.5
            y: 800 * root.reveal - 1.5
            color: "white"
            layer.enabled: true
            layer.effect: MultiEffect {
                blurEnabled: true; blurMax: 24; blur: 0.8
                colorization: 0.6; colorizationColor: root.accent
            }
        }

        // ---- particles drifting off the shell ----------------------------------------
        ParticleSystem { id: sparks; running: root.animate && root.visible }
        ImageParticle {
            system: sparks
            source: "qrc:///particleresources/glowdot.png"
            color: root.accent
            colorVariation: 0.15
            alpha: 0.7
            entryEffect: ImageParticle.Fade
        }
        Emitter {  // head
            system: sparks
            x: 270; y: 80; width: 220; height: 290
            shape: EllipseShape { fill: false }
            emitRate: root.jarvisState === "listening" ? 40 : 14
            lifeSpan: 2600; lifeSpanVariation: 800
            size: 9; sizeVariation: 6; endSize: 2
            velocity: AngleDirection { angle: -90; angleVariation: 50; magnitude: 10; magnitudeVariation: 8 }
        }
        Emitter {  // shoulders
            system: sparks
            x: 120; y: 420; width: 520; height: 200
            shape: EllipseShape { fill: false }
            emitRate: root.jarvisState === "delegating" ? 60 : 18
            lifeSpan: 2800; lifeSpanVariation: 900
            size: 8; sizeVariation: 5; endSize: 1
            velocity: AngleDirection {
                angle: -90; angleVariation: 70
                magnitude: root.jarvisState === "delegating" ? 40 : 12; magnitudeVariation: 10
            }
        }
    }
}
