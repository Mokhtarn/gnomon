import QtQuick

// The command bar: the only part of Gnomon that takes keyboard focus. Enter sends the
// request, Esc closes; either way focus goes straight back to the app.
Item {
    id: root
    readonly property real k: bar.scale
    readonly property color ink: "#F4F4F5"
    readonly property color inkDim: "#A1A1AA"
    readonly property color accent: "#5B8CFF"
    readonly property string face: "Segoe UI Variable Display, Segoe UI"

    Rectangle {
        id: panel
        anchors.fill: parent
        anchors.margins: 10 * k
        radius: 18 * k
        color: "#F218181B"
        border.width: 1
        border.color: input.activeFocus ? Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.55) : "#33FFFFFF"
        Behavior on border.color { ColorAnimation { duration: 160 } }
        opacity: 0
        scale: 0.97

        states: State { name: "open"; when: bar.shown; PropertyChanges { target: panel; opacity: 1; scale: 1 } }
        transitions: Transition {
            NumberAnimation { properties: "opacity,scale"; duration: 140; easing.type: Easing.OutCubic }
        }

        Rectangle {                               // a small Gnomon mark
            id: mark
            width: 10 * k; height: 10 * k; radius: 5 * k
            color: root.accent
            anchors.left: parent.left; anchors.leftMargin: 20 * k
            anchors.verticalCenter: parent.verticalCenter
        }
        TextInput {
            id: input
            anchors.left: mark.right; anchors.leftMargin: 14 * k
            anchors.right: hint.left; anchors.rightMargin: 12 * k
            anchors.verticalCenter: parent.verticalCenter
            color: root.ink; font.family: root.face; font.pixelSize: 19 * k
            selectionColor: root.accent
            clip: true
            focus: true
            onAccepted: if (text.trim().length > 0) bar.submit(text.trim())
            Keys.onEscapePressed: bar.cancel()
            Text {
                anchors.fill: parent
                verticalAlignment: Text.AlignVCenter
                text: bar.placeholder
                color: root.inkDim; font: input.font
                visible: input.text.length === 0
                elide: Text.ElideRight
            }
        }
        Text {
            id: hint
            anchors.right: parent.right; anchors.rightMargin: 18 * k
            anchors.verticalCenter: parent.verticalCenter
            text: "Enter"
            color: "#71717A"; font.family: root.face; font.pixelSize: 12 * k
        }
    }

    Connections {
        target: bar
        function onOpened() { input.text = ""; input.forceActiveFocus() }
    }
}
