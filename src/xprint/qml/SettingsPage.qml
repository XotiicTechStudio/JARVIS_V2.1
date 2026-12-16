import QtQuick
import "."

Item {
    id: sp
    property var bridge
    Column {
        x: Theme.s5; y: Theme.s5
        spacing: Theme.s5
        width: parent.width - 2 * Theme.s5

        Card {
            title: "Start-up"
            width: Math.min(parent.width, 720); height: 200
            Column {
                spacing: Theme.s3
                Text { text: "Boot animation"; color: Theme.text; font.family: Theme.body; font.pixelSize: 14 }
                Choice {
                    options: [ {value: "full", label: "Full"}, {value: "fast", label: "Fast"},
                               {value: "skip", label: "Skip"} ]
                    value: sp.bridge ? sp.bridge.bootPref : "full"
                    onPicked: (v) => sp.bridge.setPref("boot", v)
                }
                Text { text: "The start-up checks still run when the animation is skipped."
                       color: Theme.muted; font.family: Theme.body; font.pixelSize: 13 }
            }
        }
        Card {
            title: "Sound and motion"
            width: Math.min(parent.width, 720); height: 250
            Column {
                spacing: Theme.s3
                Text { text: "Sounds"; color: Theme.text; font.family: Theme.body; font.pixelSize: 14 }
                Choice {
                    options: [ {value: false, label: "On"}, {value: true, label: "Off"} ]
                    value: sp.bridge ? sp.bridge.silentPref : false
                    onPicked: (v) => sp.bridge.setPref("silent", v)
                }
                Text { text: "Reduce motion"; color: Theme.text; font.family: Theme.body; font.pixelSize: 14 }
                Choice {
                    options: [ {value: "system", label: "Follow Windows"}, {value: "on", label: "On"},
                               {value: "off", label: "Off"} ]
                    value: sp.bridge ? sp.bridge.motionPref : "system"
                    onPicked: (v) => sp.bridge.setPref("reduced_motion", v)
                }
            }
        }
        Text {
            text: "XPRINT " + (sp.bridge ? sp.bridge.version : "") + "   |   A XOTIICTECH PRODUCT   |   XOTIICTECH.NET"
            color: Theme.muted; font.family: Theme.display; font.pixelSize: 11; font.letterSpacing: 2
        }
    }
}
