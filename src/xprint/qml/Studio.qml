import QtQuick
import QtQuick3D
import QtQuick.Dialogs
import XPrint.Studio
import "."

// XPRINT Studio, part 1: the build plate. Left-drag a model to move it, left-drag empty space to
// orbit, right-drag to pan, wheel to zoom. Everything here edits core.plate through `studio`.
Item {
    id: st
    objectName: "studioPage"
    property var studio
    readonly property var bed: studio ? studio.bed : [235, 235, 250]
    property var sel: null

    // camera
    property real yaw: -28
    property real pitch: -32
    property real dist: 700
    property vector3d target: Qt.vector3d(0, 75, 0)

    ListModel { id: models }

    function sync() {
        var its = studio.items
        var same = its.length === models.count
        for (var i = 0; same && i < its.length; i++) same = models.get(i).itemId === its[i].id
        if (!same) {
            models.clear()
            for (var j = 0; j < its.length; j++)
                models.append({ itemId: its[j].id, px: its[j].x, py: its[j].y, rev: its[j].rev,
                                warn: its[j].warnings.length > 0 })
        } else {
            for (var k = 0; k < its.length; k++) {
                models.setProperty(k, "px", its[k].x)
                models.setProperty(k, "py", its[k].y)
                models.setProperty(k, "rev", its[k].rev)
                models.setProperty(k, "warn", its[k].warnings.length > 0)
            }
        }
        sel = null
        for (var m = 0; m < its.length; m++) if (its[m].id === studio.selected) sel = its[m]
    }
    Connections {
        target: st.studio
        function onChanged() { st.sync() }
        function onMessage(text) { toast.show(text) }
    }
    Component.onCompleted: if (studio) sync()

    function bedPoint(mx, my) {
        var a = view.mapTo3DScene(Qt.vector3d(mx, my, 0))
        var b = view.mapTo3DScene(Qt.vector3d(mx, my, 1000))
        if (Math.abs(a.y - b.y) < 1e-6) return null
        var t = a.y / (a.y - b.y)
        if (t < 0) return null
        return Qt.point(a.x + (b.x - a.x) * t + bed[0] / 2, bed[1] / 2 - (a.z + (b.z - a.z) * t))
    }
    // window position of a bed point (used by the drag test and later by labels)
    function screenOf(bx, by, bz) {
        var p = view.mapFrom3DScene(Qt.vector3d(bx - bed[0] / 2, bz, bed[1] / 2 - by))
        var w = view.mapToItem(null, p.x, p.y)
        return [w.x, w.y]
    }
    function resetView() { yaw = -28; pitch = -32; dist = 700; target = Qt.vector3d(0, 75, 0) }

    // ---- toolbar ----
    Rectangle {
        id: bar
        width: parent.width; height: 60
        color: Theme.black
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.stroke }
        Row {
            x: Theme.s4; anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.s2
            XButton { text: "Import"; icon: "import"; primary: true; onClicked: picker.open() }
            Item { width: Theme.s3; height: 1 }
            XButton { icon: "undo"; enabled: st.studio && st.studio.canUndo; onClicked: st.studio.undo() }
            XButton { icon: "redo"; enabled: st.studio && st.studio.canRedo; onClicked: st.studio.redo() }
            Item { width: Theme.s3; height: 1 }
            XButton { text: "Arrange"; icon: "arrange"; enabled: models.count > 0; onClicked: st.studio.arrange() }
            XButton { text: "Duplicate"; icon: "copy"; enabled: st.sel !== null; onClicked: st.studio.duplicate() }
            XButton { text: "Delete"; icon: "trash"; danger: true; enabled: st.sel !== null; onClicked: st.studio.remove() }
            Item { width: Theme.s3; height: 1 }
            XButton { icon: "focus"; onClicked: st.resetView() }
        }
        Text {
            anchors.right: parent.right; anchors.rightMargin: Theme.s4; anchors.verticalCenter: parent.verticalCenter
            text: st.studio && st.studio.busy ? "LOADING MODEL..." : ""
            color: Theme.hot; font.family: Theme.display; font.pixelSize: 11; font.letterSpacing: 2
        }
    }

    // ---- the 3D plate ----
    View3D {
        id: view
        objectName: "plateView"
        camera: cam
        anchors { left: parent.left; top: bar.bottom; right: inspector.left; bottom: status.top }
        environment: SceneEnvironment {
            clearColor: Theme.black
            backgroundMode: SceneEnvironment.Color
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.High
        }
        Node {
            position: st.target
            eulerRotation: Qt.vector3d(st.pitch, st.yaw, 0)
            PerspectiveCamera { id: cam; z: st.dist; clipNear: 1; clipFar: 6000; fieldOfView: 38 }
        }
        DirectionalLight { eulerRotation: Qt.vector3d(-55, -35, 0); brightness: 1.15 }
        DirectionalLight { eulerRotation: Qt.vector3d(-15, 150, 0); brightness: 0.35; color: "#FFD3DD" }

        Model {   // bed surface
            source: "#Rectangle"
            eulerRotation.x: -90
            y: -0.3
            scale: Qt.vector3d(st.bed[0] / 100, st.bed[1] / 100, 1)
            materials: PrincipledMaterial { baseColor: "#151015"; roughness: 0.85; lighting: PrincipledMaterial.NoLighting }
        }
        Model {
            geometry: BedGeometry { kind: "grid"; bed: st.bed }
            materials: PrincipledMaterial { baseColor: "#33232C"; lighting: PrincipledMaterial.NoLighting }
        }
        Model {
            geometry: BedGeometry { kind: "volume"; bed: st.bed }
            materials: PrincipledMaterial { baseColor: "#6A1830"; lighting: PrincipledMaterial.NoLighting }
        }
        Model {   // front edge marker
            source: "#Cube"
            position: Qt.vector3d(0, 0, st.bed[1] / 2 + 5)
            scale: Qt.vector3d(0.5, 0.004, 0.025)
            materials: PrincipledMaterial { baseColor: Theme.crimson; lighting: PrincipledMaterial.NoLighting }
        }
        Repeater3D {
            model: models
            Model {
                id: mdl
                required property int itemId
                required property real px
                required property real py
                required property int rev
                required property bool warn
                readonly property bool chosen: st.studio && st.studio.selected === itemId
                pickable: true
                position: Qt.vector3d(px - st.bed[0] / 2, 0, st.bed[1] / 2 - py)
                geometry: MeshGeometry { itemId: mdl.itemId; revision: mdl.rev }
                materials: PrincipledMaterial {
                    baseColor: warn ? "#FF2855" : chosen ? "#F3D2DA" : "#9C9096"
                    emissiveFactor: chosen ? Qt.vector3d(0.12, 0.02, 0.05) : Qt.vector3d(0, 0, 0)
                    roughness: 0.55
                    metalness: 0.1
                    cullMode: Material.NoCulling
                }
            }
        }
    }

    MouseArea {
        anchors.fill: view
        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
        property int mode: 0     // 1 move, 2 orbit, 3 pan
        property point last
        property point grab
        property bool moved: false
        onPressed: (m) => {
            last = Qt.point(m.x, m.y); moved = false
            if (m.button === Qt.LeftButton) {
                var hit = view.pick(m.x, m.y).objectHit
                if (hit && hit.itemId !== undefined) {
                    st.studio.select(hit.itemId)
                    var p = st.bedPoint(m.x, m.y)
                    var it = st.sel
                    if (p && it) { grab = Qt.point(p.x - it.x, p.y - it.y); mode = 1; st.studio.beginDrag(); return }
                }
                mode = 2
            } else mode = 3
        }
        onPositionChanged: (m) => {
            var dx = m.x - last.x, dy = m.y - last.y
            if (Math.abs(dx) + Math.abs(dy) > 2) moved = true
            if (mode === 1) {
                var p = st.bedPoint(m.x, m.y)
                if (p) st.studio.dragTo(p.x - grab.x, p.y - grab.y)
            } else if (mode === 2) {
                st.yaw -= dx * 0.3
                st.pitch = Math.max(-89, Math.min(-5, st.pitch - dy * 0.3))
            } else if (mode === 3) {
                var k = st.dist / 900, r = st.yaw * Math.PI / 180
                st.target = Qt.vector3d(st.target.x - (Math.cos(r) * dx + Math.sin(r) * dy) * k,
                                        st.target.y,
                                        st.target.z - (-Math.sin(r) * dx + Math.cos(r) * dy) * k)
            }
            last = Qt.point(m.x, m.y)
        }
        onReleased: (m) => {
            if (mode === 1) st.studio.endDrag()
            else if (mode === 2 && !moved) st.studio.select(0)
            mode = 0
        }
        onWheel: (w) => { st.dist = Math.max(80, Math.min(1600, st.dist * (w.angleDelta.y > 0 ? 0.9 : 1.11))) }
    }
    DropArea {
        anchors.fill: view
        onDropped: (d) => { if (d.hasUrls) st.studio.importUrls(d.urls) }
    }
    Column {
        visible: models.count === 0
        anchors.centerIn: view
        spacing: 8
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "THE PLATE IS EMPTY"
               color: Theme.text; font.family: Theme.display; font.pixelSize: 16; font.letterSpacing: 4 }
        Text { anchors.horizontalCenter: parent.horizontalCenter
               text: "Drop STL, OBJ or 3MF files here, or press Import."
               color: Theme.muted; font.family: Theme.body; font.pixelSize: 13 }
    }

    // ---- inspector ----
    Rectangle {
        id: inspector
        anchors { right: parent.right; top: bar.bottom; bottom: status.top }
        width: 300
        color: Theme.panel
        Rectangle { width: 1; height: parent.height; color: Theme.stroke }
        Flickable {
            anchors.fill: parent; anchors.margins: Theme.s4
            contentHeight: col.height
            clip: true
            Column {
                id: col
                width: parent.width
                spacing: Theme.s3
                Text { text: st.sel ? st.sel.name : "NOTHING SELECTED"; color: Theme.text; width: parent.width
                       elide: Text.ElideRight; font.family: Theme.display; font.pixelSize: 15; font.letterSpacing: 1 }
                Text {
                    width: parent.width; wrapMode: Text.Wrap
                    color: Theme.muted; font.family: Theme.body; font.pixelSize: 12
                    text: st.sel ? st.sel.w.toFixed(1) + " x " + st.sel.d.toFixed(1) + " x " + st.sel.h.toFixed(1) + " mm   |   " + st.sel.tris.toLocaleString(Qt.locale(), "f", 0) + " triangles"
                                 : "Click a model on the plate. Bed: " + st.bed[0] + " x " + st.bed[1] + " x " + st.bed[2] + " mm."
                }
                Repeater {
                    model: st.sel ? st.sel.warnings : []
                    Row {
                        required property string modelData
                        spacing: 8
                        Icon { name: "warn"; color: Theme.hot; width: 16; height: 16 }
                        Text { width: 240; text: modelData; wrapMode: Text.Wrap; color: Theme.hot
                               font.family: Theme.body; font.pixelSize: 12 }
                    }
                }

                Column {
                    visible: st.sel !== null
                    width: parent.width
                    spacing: Theme.s3
                    Text { text: "POSITION"; color: Theme.muted; font.family: Theme.display; font.pixelSize: 11; font.letterSpacing: 2; topPadding: 8 }
                    Row {
                        spacing: Theme.s2
                        NumField { label: "X"; suffix: "mm"; width: 130; value: st.sel ? st.sel.x : 0
                                   onEdited: (v) => st.studio.moveTo(v, st.sel.y) }
                        NumField { label: "Y"; suffix: "mm"; width: 130; value: st.sel ? st.sel.y : 0
                                   onEdited: (v) => st.studio.moveTo(st.sel.x, v) }
                    }
                    Text { text: "ROTATE"; color: Theme.muted; font.family: Theme.display; font.pixelSize: 11; font.letterSpacing: 2; topPadding: 8 }
                    Row {
                        spacing: Theme.s2
                        XButton { text: "X 90"; onClicked: st.studio.rotate("x", 90) }
                        XButton { text: "Y 90"; onClicked: st.studio.rotate("y", 90) }
                        XButton { text: "Z 90"; onClicked: st.studio.rotate("z", 90) }
                    }
                    Row {
                        spacing: Theme.s2
                        NumField { id: turn; label: "Z"; suffix: "deg"; width: 130; value: 15; decimals: 0 }
                        XButton { text: "Turn"; icon: "rotate"; onClicked: st.studio.rotate("z", turn.value) }
                    }
                    Text { text: "SCALE"; color: Theme.muted; font.family: Theme.display; font.pixelSize: 11; font.letterSpacing: 2; topPadding: 8 }
                    Row {
                        spacing: Theme.s2
                        NumField { label: "X"; suffix: "%"; width: 84; decimals: 0; value: st.sel ? st.sel.scale[0] : 100
                                   onEdited: (v) => st.studio.scaleAxis("x", v) }
                        NumField { label: "Y"; suffix: "%"; width: 84; decimals: 0; value: st.sel ? st.sel.scale[1] : 100
                                   onEdited: (v) => st.studio.scaleAxis("y", v) }
                        NumField { label: "Z"; suffix: "%"; width: 84; decimals: 0; value: st.sel ? st.sel.scale[2] : 100
                                   onEdited: (v) => st.studio.scaleAxis("z", v) }
                    }
                    Row {
                        spacing: Theme.s2
                        XButton { text: "50%"; onClicked: st.studio.scaleAll(50) }
                        XButton { text: "100%"; onClicked: st.studio.scaleAll(100) }
                        XButton { text: "200%"; onClicked: st.studio.scaleAll(200) }
                    }
                    Text { text: "MIRROR"; color: Theme.muted; font.family: Theme.display; font.pixelSize: 11; font.letterSpacing: 2; topPadding: 8 }
                    Row {
                        spacing: Theme.s2
                        XButton { text: "X"; icon: "mirror"; onClicked: st.studio.mirror("x") }
                        XButton { text: "Y"; icon: "mirror"; onClicked: st.studio.mirror("y") }
                        XButton { text: "Z"; icon: "mirror"; onClicked: st.studio.mirror("z") }
                    }
                }
            }
        }
    }

    // ---- status strip ----
    Rectangle {
        id: status
        anchors.bottom: parent.bottom
        width: parent.width; height: 34
        color: Theme.black
        Rectangle { width: parent.width; height: 1; color: Theme.stroke }
        Text {
            x: Theme.s4; anchors.verticalCenter: parent.verticalCenter
            text: models.count + (models.count === 1 ? " MODEL" : " MODELS") + "   |   "
                  + (st.studio && st.studio.warningCount ? st.studio.warningCount + " NEED ATTENTION" : "ALL ON THE BED")
                  + "   |   BED " + st.bed[0] + " x " + st.bed[1] + " x " + st.bed[2] + " MM"
            color: st.studio && st.studio.warningCount ? Theme.hot : Theme.muted
            font.family: Theme.mono; font.pixelSize: 11
        }
        Text {
            anchors.right: parent.right; anchors.rightMargin: Theme.s4; anchors.verticalCenter: parent.verticalCenter
            text: "DRAG MODEL: MOVE   DRAG: ORBIT   RIGHT-DRAG: PAN   WHEEL: ZOOM   CTRL+Z / CTRL+Y   DEL"
            color: Theme.muted; font.family: Theme.mono; font.pixelSize: 10
        }
    }

    Rectangle {
        id: toast
        property string text: ""
        function show(t) { text = t; opacity = 1; hide.restart() }
        anchors.horizontalCenter: view.horizontalCenter
        y: bar.height + 16
        width: Math.min(view.width - 40, tt.implicitWidth + 32); height: 40
        radius: 4; color: Theme.panel2; border.color: Theme.crimson
        opacity: 0
        Behavior on opacity { NumberAnimation { duration: 200 } }
        Text { id: tt; anchors.centerIn: parent; text: toast.text; color: Theme.text
               width: parent.width - 32; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
               font.family: Theme.body; font.pixelSize: 13 }
        Timer { id: hide; interval: 4500; onTriggered: toast.opacity = 0 }
    }

    FileDialog {
        id: picker
        title: "Add models to the plate"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["3D models (*.stl *.obj *.3mf)"]
        onAccepted: st.studio.importUrls(selectedFiles)
    }

    Shortcut { enabled: st.visible; sequences: [StandardKey.Undo]; onActivated: st.studio.undo() }
    Shortcut { enabled: st.visible; sequences: [StandardKey.Redo, "Ctrl+Y"]; onActivated: st.studio.redo() }
    Shortcut { enabled: st.visible; sequences: [StandardKey.Delete]; onActivated: st.studio.remove() }
    Shortcut { enabled: st.visible; sequence: "Ctrl+D"; onActivated: st.studio.duplicate() }
    Shortcut { enabled: st.visible; sequence: "Ctrl+I"; onActivated: picker.open() }
    Shortcut { enabled: st.visible; sequence: "R"; onActivated: st.studio.rotate("z", 90) }
}
