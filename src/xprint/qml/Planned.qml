import QtQuick
import "."

// A page that isn't built yet: says so plainly (no fake content).
Item {
    property string title: ""
    property string phase: ""
    property string what: ""
    Column {
        anchors.centerIn: parent
        spacing: Theme.s3
        width: 520
        Text { text: title.toUpperCase(); color: Theme.text
               font.family: Theme.display; font.pixelSize: 26; font.letterSpacing: 4 }
        Rectangle { width: 48; height: 2; color: Theme.crimson }
        Text { text: "Not built yet - coming in " + phase + "."; color: Theme.hot
               font.family: Theme.body; font.pixelSize: 14 }
        Text { width: parent.width; text: what; wrapMode: Text.Wrap; color: Theme.muted
               font.family: Theme.body; font.pixelSize: 14; lineHeight: 1.3 }
    }
}
