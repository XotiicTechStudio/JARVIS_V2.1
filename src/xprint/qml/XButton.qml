import QtQuick
import "."

Rectangle {
    id: b
    property string text: ""
    property string icon: ""
    property bool primary: false
    property bool danger: false
    property string tip: ""
    signal clicked()
    implicitWidth: Math.max(44, row.implicitWidth + 24)
    implicitHeight: 40
    radius: 4
    opacity: enabled ? 1 : 0.35
    color: primary ? (ma.pressed ? Theme.deep : ma.containsMouse ? Theme.hot : Theme.crimson)
                   : (ma.pressed ? Theme.deep : ma.containsMouse ? Theme.panel2 : Theme.panel)
    border.color: primary ? Theme.hot : (danger && ma.containsMouse ? Theme.hot : Theme.stroke)
    Behavior on color { ColorAnimation { duration: 90 } }
    Row {
        id: row
        anchors.centerIn: parent
        spacing: 8
        Icon { visible: b.icon !== ""; name: b.icon; width: 18; height: 18
               color: b.primary ? Theme.text : Theme.muted; anchors.verticalCenter: parent.verticalCenter }
        Text { visible: b.text !== ""; text: b.text.toUpperCase(); color: Theme.text
               font.family: Theme.display; font.pixelSize: 11; font.letterSpacing: 1.4
               anchors.verticalCenter: parent.verticalCenter }
    }
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; enabled: b.enabled
                cursorShape: Qt.PointingHandCursor; onClicked: b.clicked() }
}
