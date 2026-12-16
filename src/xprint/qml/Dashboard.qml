import QtQuick
import QtQuick.Layouts
import "."

// Real start-up results only. Anything not built yet says so.
Item {
    id: dash
    property var checks: []
    property bool checksDone: false

    function find(key) {
        for (var i = 0; i < checks.length; i++) if (checks[i].key === key) return checks[i]
        return null
    }
    function count(state) {
        var n = 0
        for (var i = 0; i < checks.length; i++) if (checks[i].state === state) n++
        return n
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.s5
        spacing: Theme.s4

        RowLayout {
            spacing: Theme.s4
            Layout.fillWidth: true
            Repeater {
                model: [ { key: "printer", title: "AnkerMake M5" },
                         { key: "slicer", title: "Slicing engine" },
                         { key: "profiles", title: "Build volume" } ]
                Card {
                    required property var modelData
                    readonly property var c: dash.find(modelData.key)
                    title: modelData.title
                    Layout.fillWidth: true
                    Layout.preferredHeight: 128
                    Row {
                        spacing: 10
                        Icon {
                            name: c ? c.state : "dash"
                            color: c ? Theme.stateColor(c.state) : Theme.muted
                            width: 20; height: 20
                        }
                        Text {
                            width: parent.parent.width - 34
                            text: c ? c.detail : "checking..."
                            wrapMode: Text.Wrap
                            maximumLineCount: 3
                            elide: Text.ElideRight
                            color: Theme.text
                            font.family: Theme.body; font.pixelSize: 14
                        }
                    }
                }
            }
        }

        Card {
            title: "Start-up checks"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Column {
                width: parent.width
                spacing: 0
                Text {
                    text: dash.checksDone
                          ? dash.count("ok") + " ready   " + dash.count("warn") + " need you   " + dash.count("fail") + " failed"
                          : "Checking..."
                    color: Theme.muted
                    font.family: Theme.mono; font.pixelSize: 12
                    bottomPadding: Theme.s3
                }
                Repeater {
                    model: dash.checks
                    Rectangle {
                        required property var modelData
                        required property int index
                        width: parent.width; height: 44
                        color: index % 2 ? "transparent" : "#120D11"
                        Row {
                            anchors.verticalCenter: parent.verticalCenter
                            x: Theme.s3
                            spacing: Theme.s4
                            Icon { name: modelData.state; color: Theme.stateColor(modelData.state)
                                   width: 18; height: 18; anchors.verticalCenter: parent.verticalCenter }
                            Text { width: 180; text: modelData.label; color: Theme.text
                                   font.family: Theme.body; font.pixelSize: 14
                                   anchors.verticalCenter: parent.verticalCenter }
                            Text { width: dash.width - 320; text: modelData.detail; color: Theme.muted
                                   elide: Text.ElideRight
                                   font.family: Theme.body; font.pixelSize: 14
                                   anchors.verticalCenter: parent.verticalCenter }
                        }
                    }
                }
            }
        }
    }
}
