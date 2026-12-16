import QtQuick
import "."

Item {
    id: nb
    property string icon: "dash"
    property string label: ""
    property bool selected: false
    signal clicked()
    width: 72; height: 64

    Rectangle {
        anchors.fill: parent; anchors.margins: 4
        radius: Theme.radius
        color: nb.selected ? Theme.panel2 : (ma.containsMouse ? "#140F13" : "transparent")
        Behavior on color { ColorAnimation { duration: 120 } }
    }
    Rectangle {
        x: 0; anchors.verticalCenter: parent.verticalCenter
        width: 3; height: nb.selected ? 28 : 0; color: Theme.hot
        Behavior on height { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
    }
    Icon {
        anchors.horizontalCenter: parent.horizontalCenter; y: 12
        name: nb.icon
        color: nb.selected ? Theme.text : Theme.muted
    }
    Text {
        anchors.horizontalCenter: parent.horizontalCenter; y: 40
        text: nb.label.toUpperCase()
        color: nb.selected ? Theme.text : Theme.muted
        font.family: Theme.display; font.pixelSize: 9; font.letterSpacing: 1.2
    }
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; onClicked: nb.clicked()
                cursorShape: Qt.PointingHandCursor }
}
