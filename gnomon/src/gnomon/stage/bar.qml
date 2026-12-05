import QtQuick

// The command bar: the only part of Gnomon that takes keyboard focus. Enter sends the
// request; Esc, the ✕ or Enter with nothing typed close it; either way focus goes straight
// back to the app. (Esc also works without focus: the app registers it while the bar is open.)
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
            cursorVisible: activeFocus || bar.shown
            // our own blinking caret (live 12-05: no cursor showed where typing would go)
            cursorDelegate: Rectangle {
                width: 2 * k; radius: 1 * k
                color: root.accent
                SequentialAnimation on opacity {
                    loops: Animation.Infinite; running: true
                    NumberAnimation { to: 1; duration: 0 }
                    PauseAnimation { duration: 530 }
                    NumberAnimation { to: 0; duration: 120 }
                    PauseAnimation { duration: 410 }
                }
            }
            onAccepted: text.trim().length > 0 ? bar.submit(text.trim()) : bar.cancel()
            Keys.onEscapePressed: bar.cancel()
            Text {
                anchors.fill: parent
                verticalAlignment: Text.AlignVCenter
                z: -1                                 // under the caret
                text: bar.placeholder
                color: root.inkDim; font: input.font
                visible: input.text.length === 0
                elide: Text.ElideRight
            }
        }
        Row {                                     // key hints: what Enter and Esc do
            id: hint
            anchors.right: closeBtn.left; anchors.rightMargin: 12 * k
            anchors.verticalCenter: parent.verticalCenter
            spacing: 6 * k
            Repeater {
                model: [["Enter", "ask"], ["Esc", "close"]]
                Row {
                    spacing: 5 * k
                    visible: index === 1 || input.text.trim().length > 0
                    Rectangle {
                        width: keyText.implicitWidth + 10 * k; height: 18 * k; radius: 5 * k
                        anchors.verticalCenter: parent.verticalCenter
                        color: "#27272A"; border.width: 1; border.color: "#3F3F46"
                        Text { id: keyText; anchors.centerIn: parent; text: modelData[0]
                               color: root.inkDim; font.family: root.face; font.pixelSize: 11 * k }
                    }
                    Text { anchors.verticalCenter: parent.verticalCenter; text: modelData[1]
                           color: "#71717A"; font.family: root.face; font.pixelSize: 12 * k }
                }
            }
        }
        Rectangle {                               // close without asking
            id: closeBtn
            width: 26 * k; height: 26 * k; radius: 13 * k
            anchors.right: parent.right; anchors.rightMargin: 14 * k
            anchors.verticalCenter: parent.verticalCenter
            color: closeArea.containsMouse ? "#3F3F46" : "transparent"
            Behavior on color { ColorAnimation { duration: 120 } }
            Text { anchors.centerIn: parent; text: "✕"; font.pixelSize: 12 * k
                   color: closeArea.containsMouse ? root.ink : root.inkDim }
            MouseArea { id: closeArea; anchors.fill: parent; hoverEnabled: true; onClicked: bar.cancel() }
        }
    }

    Connections {
        target: bar
        function onOpened() { input.text = ""; input.forceActiveFocus() }
    }
}
