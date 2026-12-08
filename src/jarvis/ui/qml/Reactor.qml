// The JARVIS reactor. State and level come from Python (PresenceBridge) only.
import QtQuick
import QtQuick.Shapes
import QtQuick.Effects

Item {
    id: root
    property string jarvisState: "idle"
    property real level: 0
    property bool animate: true
    property real boost: 0      // extra spin during transformations (0..1)

    readonly property var colors: ({
        idle: "#3ad8ff", listening: "#7cf3ff", thinking: "#4f8dff", speaking: "#c9f7ff",
        working: "#3dffd0", delegating: "#9a86ff", warning: "#ffb547", error: "#ff4d5e"
    })
    readonly property var speeds: ({
        idle: 1.0, listening: 1.6, thinking: 3.4, speaking: 1.8,
        working: 2.4, delegating: 2.8, warning: 1.2, error: 0.5
    })
    property color accent: colors[jarvisState] || "#3ad8ff"
    Behavior on accent { ColorAnimation { duration: 700 } }
    property real speed: speeds[jarvisState] || 1.0
    Behavior on speed { NumberAnimation { duration: 900; easing.type: Easing.InOutQuad } }

    property real phase: 0
    FrameAnimation {
        running: root.animate && root.visible
        onTriggered: root.phase += frameTime * root.speed * (1 + 6 * root.boost)
    }

    readonly property real s: Math.min(width, height)
    readonly property real cx: width / 2
    readonly property real cy: height / 2
    readonly property bool alert: jarvisState === "warning" || jarvisState === "error"
    readonly property real pulse: 0.5 + 0.5 * Math.sin(phase * (alert ? 3.0 : 2.0))

    Item {
        id: rig
        anchors.fill: parent

        // 1. outer tick ring
        Item {
            width: root.s * 0.92; height: width
            anchors.centerIn: parent
            rotation: root.phase * 4
            Repeater {
                model: 90
                Rectangle {
                    required property int index
                    width: index % 5 === 0 ? 3 : 1.5
                    height: index % 5 === 0 ? root.s * 0.03 : root.s * 0.015
                    radius: 1
                    color: root.accent
                    opacity: index % 5 === 0 ? 0.75 : 0.35
                    x: parent.width / 2 - width / 2
                    y: 0
                    transform: Rotation {
                        origin.x: width / 2; origin.y: root.s * 0.46
                        angle: index * 4
                    }
                }
            }
        }

        // 2. segmented arcs, clockwise
        Shape {
            anchors.fill: parent
            rotation: root.phase * 22
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: root.accent; strokeWidth: root.s * 0.012; fillColor: "transparent"
                capStyle: ShapePath.FlatCap
                PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.s * 0.38; radiusY: radiusX; startAngle: 0; sweepAngle: 70 }
            }
            ShapePath {
                strokeColor: root.accent; strokeWidth: root.s * 0.012; fillColor: "transparent"
                capStyle: ShapePath.FlatCap
                PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.s * 0.38; radiusY: radiusX; startAngle: 120; sweepAngle: 70 }
            }
            ShapePath {
                strokeColor: root.accent; strokeWidth: root.s * 0.012; fillColor: "transparent"
                capStyle: ShapePath.FlatCap
                PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.s * 0.38; radiusY: radiusX; startAngle: 240; sweepAngle: 70 }
            }
        }

        // 3. thin dashed ring, counter-clockwise
        Shape {
            anchors.fill: parent
            rotation: -root.phase * 14
            ShapePath {
                strokeColor: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.55)
                strokeWidth: 1.5; fillColor: "transparent"
                strokeStyle: ShapePath.DashLine; dashPattern: [6, 5]
                PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.s * 0.32; radiusY: radiusX; startAngle: 0; sweepAngle: 360 }
            }
            ShapePath {
                strokeColor: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.25)
                strokeWidth: 1; fillColor: "transparent"
                PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.s * 0.42; radiusY: radiusX; startAngle: 0; sweepAngle: 360 }
            }
        }

        // 4. voice waveform ring: bar length follows the real audio level (0 until voice exists)
        Item {
            width: root.s; height: width
            anchors.centerIn: parent
            visible: root.jarvisState === "listening" || root.jarvisState === "speaking"
            Repeater {
                model: 64
                Rectangle {
                    required property int index
                    readonly property real wobble: 0.5 + 0.5 * Math.sin(root.phase * 6 + index * 0.7)
                    width: 2; radius: 1
                    height: root.s * (0.01 + root.level * 0.07 * wobble)
                    color: root.accent; opacity: 0.8
                    x: parent.width / 2 - 1
                    y: parent.height / 2 - root.s * 0.27 - height
                    transform: Rotation {
                        origin.x: 1; origin.y: root.s * 0.27 + height
                        angle: index * 360 / 64
                    }
                }
            }
        }

        // 5. inner segment ring (arc-reactor coils)
        Item {
            width: root.s * 0.44; height: width
            anchors.centerIn: parent
            rotation: -root.phase * 9
            Repeater {
                model: 10
                Rectangle {
                    required property int index
                    width: root.s * 0.05; height: root.s * 0.028; radius: 2
                    color: "transparent"
                    border.color: root.accent; border.width: 1.5
                    opacity: 0.85
                    x: parent.width / 2 - width / 2
                    y: 0
                    transform: Rotation {
                        origin.x: width / 2; origin.y: root.s * 0.22
                        angle: index * 36
                    }
                }
            }
        }

        // 6. delegating: orbiting messengers
        Repeater {
            model: root.jarvisState === "delegating" ? 3 : 0
            Rectangle {
                required property int index
                readonly property real a: root.phase * 1.4 + index * 2.094
                width: root.s * 0.022; height: width; radius: width / 2
                color: root.accent
                x: root.cx + Math.cos(a) * root.s * 0.36 - width / 2
                y: root.cy + Math.sin(a) * root.s * 0.36 - height / 2
            }
        }

        // 7. core
        Shape {
            id: core
            readonly property real r: root.s * (0.1 + 0.012 * root.pulse + 0.03 * root.level)
            anchors.fill: parent
            ShapePath {
                strokeColor: root.accent; strokeWidth: 2
                fillGradient: RadialGradient {
                    centerX: root.cx; centerY: root.cy; centerRadius: core.r
                    focalX: root.cx; focalY: root.cy
                    GradientStop { position: 0.0; color: "#ffffff" }
                    GradientStop { position: 0.35; color: Qt.lighter(root.accent, 1.3) }
                    GradientStop { position: 1.0; color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.08) }
                }
                PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: core.r; radiusY: core.r; startAngle: 0; sweepAngle: 360 }
            }
        }
    }

    // glow under everything (GPU blur of the rig)
    MultiEffect {
        source: rig
        anchors.fill: rig
        z: -1
        blurEnabled: true
        blurMax: 64
        blur: 1.0
        brightness: 0.15 + (root.alert ? 0.2 * root.pulse : 0.0)
        opacity: 0.9
    }
}
