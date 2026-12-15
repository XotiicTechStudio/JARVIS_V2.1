import QtQuick
import "."

// A row of segment buttons (one is chosen).
Row {
    id: ch
    property var options: []      // [{value, label}]
    property var value
    signal picked(var value)
    spacing: 0
    Repeater {
        model: ch.options
        Rectangle {
            required property var modelData
            required property int index
            readonly property bool on: ch.value === modelData.value
            width: Math.max(96, lbl.implicitWidth + 28); height: 44
            color: on ? Theme.crimson : (ma.containsMouse ? Theme.panel2 : Theme.black)
            border.color: on ? Theme.hot : Theme.stroke
            radius: 0
            Text {
                id: lbl
                anchors.centerIn: parent
                text: modelData.label.toUpperCase()
                color: on ? Theme.text : Theme.muted
                font.family: Theme.display; font.pixelSize: 12; font.letterSpacing: 1.5
            }
            MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor; onClicked: ch.picked(modelData.value) }
        }
    }
}
