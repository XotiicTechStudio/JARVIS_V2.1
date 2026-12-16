import QtQuick
import QtQuick.Shapes
import "."

// The energy core behind the logo: rotating arc rings and a soft centre.
Item {
    id: core
    property real level: 1      // 0..1 how charged
    property bool still: false  // reduced motion: no spinning
    width: 320; height: 320

    Rectangle {
        anchors.centerIn: parent
        width: parent.width * (0.35 + 0.25 * core.level); height: width; radius: width / 2
        opacity: 0.5 * core.level
        gradient: Gradient {
            orientation: Gradient.Vertical
            GradientStop { position: 0; color: Theme.deep }
            GradientStop { position: 1; color: Theme.black }
        }
    }
    Repeater {
        model: [ { r: 0.48, span: 250, w: 1.2, speed: 9000, dir: 1 },
                 { r: 0.40, span: 120, w: 2.5, speed: 6000, dir: -1 },
                 { r: 0.33, span: 300, w: 0.8, speed: 14000, dir: 1 } ]
        Shape {
            required property var modelData
            anchors.fill: parent
            opacity: core.level
            antialiasing: true
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                fillColor: "transparent"
                strokeColor: modelData.w > 2 ? Theme.hot : Theme.crimson
                strokeWidth: modelData.w
                capStyle: ShapePath.FlatCap
                PathAngleArc {
                    centerX: core.width / 2; centerY: core.height / 2
                    radiusX: core.width * modelData.r; radiusY: radiusX
                    startAngle: 0; sweepAngle: modelData.span * core.level
                }
            }
            RotationAnimation on rotation {
                running: !core.still && core.visible && core.level > 0
                from: 0; to: 360 * modelData.dir; duration: modelData.speed
                loops: Animation.Infinite
            }
        }
    }
}
