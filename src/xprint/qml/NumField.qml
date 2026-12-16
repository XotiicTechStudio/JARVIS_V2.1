import QtQuick
import "."

// A number box: Enter or leaving the box applies it; bad input is ignored.
Rectangle {
    id: f
    property real value: 0
    property int decimals: 1
    property string suffix: ""
    property string label: ""
    signal edited(real value)
    implicitWidth: 92; implicitHeight: 40
    radius: 4
    color: Theme.black
    border.color: input.activeFocus ? Theme.hot : Theme.stroke
    Text { x: 8; anchors.verticalCenter: parent.verticalCenter; text: f.label
           color: Theme.muted; font.family: Theme.display; font.pixelSize: 11 }
    TextInput {
        id: input
        anchors.fill: parent
        anchors.leftMargin: f.label ? 24 : 8
        anchors.rightMargin: f.suffix ? 30 : 8
        verticalAlignment: TextInput.AlignVCenter
        horizontalAlignment: TextInput.AlignRight
        color: Theme.text
        selectByMouse: true
        selectionColor: Theme.crimson
        font.family: Theme.mono; font.pixelSize: 13
        validator: DoubleValidator { decimals: f.decimals; notation: DoubleValidator.StandardNotation }
        text: f.value.toFixed(f.decimals)
        function apply() {
            var v = parseFloat(text)
            if (!isNaN(v) && Math.abs(v - f.value) > 1e-9) f.edited(v)
            else text = f.value.toFixed(f.decimals)
        }
        onAccepted: { apply(); focus = false }
        onActiveFocusChanged: if (!activeFocus) apply()
    }
    Connections { target: f; function onValueChanged() { if (!input.activeFocus) input.text = f.value.toFixed(f.decimals) } }
    Text { anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
           text: f.suffix; color: Theme.muted; font.family: Theme.mono; font.pixelSize: 11 }
}
