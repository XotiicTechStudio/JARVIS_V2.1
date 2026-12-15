import QtQuick
import QtQuick.Window
import "."

Window {
    id: win
    objectName: "main"
    width: 1360; height: 840
    minimumWidth: 1024; minimumHeight: 680
    visible: true
    color: Theme.black
    title: "XPRINT - Fabrication Control System"

    property string page: "dash"
    property bool booted: bridge.bootMode === "skip"
    property bool closing: false

    function showPage(p) { page = p }
    function finishBoot() { booted = true; shell.forceActiveFocus() }
    function powerOff() { if (!closing) { closing = true; shutdown.start() } }

    onClosing: (close) => {
        if (shutdown.t >= 1.8 || bridge.snapshot) return
        close.accepted = false
        powerOff()
    }

    Sfx { id: sfx; muted: bridge.silent; folder: bridge.soundFolder }

    // ---- the app ----
    Item {
        id: shell
        anchors.fill: parent
        opacity: win.booted ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: bridge.reducedMotion ? 0 : 500 } }

        Rectangle {   // top bar
            id: top
            width: parent.width; height: 56
            color: Theme.black
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.stroke }
            Logo { x: 22; anchors.verticalCenter: parent.verticalCenter; width: 28; height: 28 }
            Text {
                x: 62; anchors.verticalCenter: parent.verticalCenter
                text: "XPRINT"; color: Theme.text
                font.family: Theme.display; font.pixelSize: 18; font.letterSpacing: 6; font.weight: Font.DemiBold
            }
            Text {
                x: 170; anchors.verticalCenter: parent.verticalCenter
                text: "FABRICATION CONTROL SYSTEM"; color: Theme.hot
                font.family: Theme.display; font.pixelSize: 11; font.letterSpacing: 3
            }
            Text {
                anchors.right: power.left; anchors.rightMargin: Theme.s4
                anchors.verticalCenter: parent.verticalCenter
                text: "v" + bridge.version; color: Theme.muted
                font.family: Theme.mono; font.pixelSize: 11
            }
            Item {
                id: power
                width: 44; height: 44
                anchors.right: parent.right; anchors.rightMargin: Theme.s3
                anchors.verticalCenter: parent.verticalCenter
                Rectangle { anchors.fill: parent; radius: Theme.radius
                            color: pma.containsMouse ? Theme.deep : "transparent" }
                Icon { anchors.centerIn: parent; name: "power"
                       color: pma.containsMouse ? Theme.hot : Theme.muted }
                MouseArea { id: pma; anchors.fill: parent; hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor; onClicked: win.powerOff() }
            }
        }

        Rectangle {   // nav rail
            id: rail
            y: top.height; width: 80; height: parent.height - top.height - foot.height
            color: Theme.black
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Theme.stroke }
            Column {
                x: 4; y: Theme.s3
                Repeater {
                    model: [ ["dash", "dash", "Home"], ["studio", "studio", "Studio"],
                             ["library", "library", "Library"], ["printer", "printer", "Printer"],
                             ["history", "history", "History"], ["eufymake", "eufymake", "eufyMake"],
                             ["settings", "settings", "Settings"] ]
                    NavButton {
                        required property var modelData
                        icon: modelData[1]; label: modelData[2]
                        selected: win.page === modelData[0]
                        onClicked: win.page = modelData[0]
                    }
                }
            }
        }

        Item {
            id: content
            x: rail.width; y: top.height
            width: parent.width - rail.width; height: rail.height
            clip: true
            Dashboard { anchors.fill: parent; visible: win.page === "dash"
                        checks: bridge.checks; checksDone: bridge.checksDone }
            SettingsPage { anchors.fill: parent; visible: win.page === "settings"; bridge: bridge }
            Planned { anchors.fill: parent; visible: win.page === "studio"; title: "XPRINT Studio"
                      phase: "phase 2 and 3"
                      what: "3D build plate (235 x 235 x 250 mm), import STL / OBJ / 3MF, move, rotate, scale, mirror, duplicate, arrange, undo and redo, then real slicing with your eufyMake presets, a layer and toolpath preview, and G-code export." }
            Planned { anchors.fill: parent; visible: win.page === "library"; title: "Model library"
                      phase: "phase 4"; what: "Your models with thumbnails, search, categories and favourites." }
            Planned { anchors.fill: parent; visible: win.page === "printer"; title: "Printer"
                      phase: "phase 5"
                      what: "Live status from the M5 (temperatures, progress, layer, time left) once you sign in to eufyMake once. Only real data is shown. Pause, resume and stop always ask first." }
            Planned { anchors.fill: parent; visible: win.page === "history"; title: "Print history"
                      phase: "phase 4"; what: "Every print with its settings, time and result." }
            Planned { anchors.fill: parent; visible: win.page === "eufymake"; title: "eufyMake Studio"
                      phase: "phase 7"
                      what: "Find, open and hand models to your eufyMake Studio. XPRINT never changes its files." }
        }

        Rectangle {
            id: foot
            anchors.bottom: parent.bottom
            width: parent.width; height: 28
            color: Theme.black
            Rectangle { width: parent.width; height: 1; color: Theme.stroke }
            Text {
                anchors.centerIn: parent
                text: "A XOTIICTECH PRODUCT   |   XOTIICTECH.NET"
                color: Theme.muted
                font.family: Theme.display; font.pixelSize: 10; font.letterSpacing: 3
            }
        }
        focus: true
    }

    // ---- boot and shutdown ----
    Loader {
        id: bootLoader
        anchors.fill: parent
        active: !win.booted
        sourceComponent: Boot {
            speed: bridge.bootMode === "fast" ? 3 : 1
            still: bridge.reducedMotion
            running: !bridge.snapshot
            checks: bridge.checks
            checksDone: bridge.checksDone
            checksTotal: bridge.checksTotal
            sfx: sfx
            onFinished: win.finishBoot()
            Component.onCompleted: forceActiveFocus()
        }
    }
    Shutdown {
        id: shutdown
        anchors.fill: parent
        still: bridge.reducedMotion
        sfx: sfx
        visible: win.closing
        onFinished: bridge.quit()
    }

    Component.onCompleted: bridge.startChecks()
}
