import QtQuick
import "."

Rectangle {
    id: card
    property string title: ""
    default property alias content: body.data
    color: Theme.panel
    radius: Theme.radius
    border.color: Theme.stroke
    border.width: 1
    implicitHeight: body.childrenRect.height + 56
    Rectangle { // crimson tab marking the card's title
        x: 0; y: 18; width: 3; height: 14; color: Theme.crimson
    }
    Text {
        x: Theme.s4; y: 16
        text: card.title.toUpperCase()
        color: Theme.muted
        font.family: Theme.display; font.pixelSize: 12; font.letterSpacing: 2.5
    }
    Item {
        id: body
        x: Theme.s4; y: 44
        width: card.width - 2 * Theme.s4
        height: card.height - 56
    }
}
