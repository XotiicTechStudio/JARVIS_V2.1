import QtQuick
import QtQuick.Shapes
import "."

// Line icons drawn from SVG paths written for XPRINT (24 x 24 grid). No icon fonts, no emoji.
Item {
    id: icon
    property string name: "dash"
    property color color: Theme.muted
    property real line: 1.6
    width: 22; height: 22

    readonly property var paths: ({
        "dash": "M3 3h8v8H3zM13 3h8v5h-8zM13 10h8v11h-8zM3 13h8v8H3z",
        "studio": "M12 2l9 5v10l-9 5-9-5V7zM12 2v10M3 7l9 5 9-5",
        "library": "M4 3h4v18H4zM10 3h4v18h-4zM16 4l4-1 3 17-4 1z",
        "printer": "M4 3h16v18H4zM4 7h16M8 11h8l-2 5h-4zM12 16v3",
        "history": "M12 3a9 9 0 1 1-8.5 6M3 3v6h6M12 7v5l3 3",
        "eufymake": "M4 4h16v12H4zM9 20h6M12 16v4M8 9l3 3-3 3",
        "settings": "M12 8a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2",
        "power": "M12 3v9M6.3 6.3a8 8 0 1 0 11.4 0",
        "ok": "M5 12l4 4 10-10",
        "warn": "M12 3l10 18H2zM12 10v5M12 18v1",
        "fail": "M6 6l12 12M18 6L6 18"
    })

    Shape {
        anchors.fill: parent
        scale: icon.width / 24
        transformOrigin: Item.TopLeft
        width: 24; height: 24
        antialiasing: true
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            fillColor: "transparent"
            strokeColor: icon.color
            strokeWidth: icon.line
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: icon.paths[icon.name] || "" }
        }
    }
}
