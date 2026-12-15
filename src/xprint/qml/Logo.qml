import QtQuick
import QtQuick.Shapes
import "."

// The XPRINT mark: four beveled blades around a diamond core, drawn here (original geometry,\n// after the user's crimson X emblem direction; not traced, no console-brand artwork).
// progress 0 = blades apart and hidden, 1 = assembled.
Item {
    id: logo
    property real progress: 1
    property real glow: 1
    width: 100; height: 100

    readonly property var dirs: [[-1, -1], [1, -1], [1, 1], [-1, 1]]

    Item {
        width: 100; height: 100
        scale: logo.width / 100
        transformOrigin: Item.TopLeft

        Repeater {
            model: 4
            Shape {
                required property int index
                readonly property real p: Theme.step(logo.progress, index * 0.12, 0.55 + index * 0.12)
                width: 100; height: 100
                rotation: index * 90
                x: logo.dirs[index][0] * 38 * (1 - p)
                y: logo.dirs[index][1] * 38 * (1 - p)
                opacity: p
                antialiasing: true
                preferredRendererType: Shape.CurveRenderer
                ShapePath {   // upper face of the blade (lit)
                    fillColor: "#C4153D"
                    strokeColor: Theme.hot
                    strokeWidth: 0.7
                    joinStyle: ShapePath.MiterJoin
                    startX: 3.3; startY: 3.3
                    PathLine { x: 20.3; y: 6.1 }
                    PathLine { x: 22.4; y: 15.4 }
                    PathLine { x: 35.2; y: 22.4 }
                    PathLine { x: 47.2; y: 37.3 }
                    PathLine { x: 42.2; y: 42.2 }
                    PathLine { x: 3.3; y: 3.3 }
                }
                ShapePath {   // lower face (in shadow): the bevel
                    fillColor: Theme.deep
                    strokeColor: Theme.crimson
                    strokeWidth: 0.7
                    joinStyle: ShapePath.MiterJoin
                    startX: 3.3; startY: 3.3
                    PathLine { x: 42.2; y: 42.2 }
                    PathLine { x: 37.3; y: 47.2 }
                    PathLine { x: 22.4; y: 35.2 }
                    PathLine { x: 3.3; y: 3.3 }
                }
            }
        }
        Shape {   // diamond core
            width: 100; height: 100
            readonly property real p: Theme.step(logo.progress, 0.75, 1.0)
            scale: 0.3 + 0.7 * p
            opacity: p
            antialiasing: true
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                fillColor: Theme.hot
                strokeColor: Theme.text
                strokeWidth: 0.6
                startX: 50; startY: 41
                PathLine { x: 59; y: 50 }
                PathLine { x: 50; y: 59 }
                PathLine { x: 41; y: 50 }
                PathLine { x: 50; y: 41 }
            }
        }
    }
}
