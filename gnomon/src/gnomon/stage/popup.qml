import QtQuick

// The question popup (SIDE_QUESTIONS.md): the session's side questions and answers, newest at
// the bottom, with the input under them. Drag by the header, resize from the corner grip.
// Enter sends; Esc gives the keyboard back to the app (closes when nothing is typed).
Item {
    id: root
    readonly property real k: popup.scale
    readonly property color ink: "#F4F4F5"
    readonly property color inkDim: "#A1A1AA"
    readonly property color inkFaint: "#71717A"
    readonly property color accent: "#5B8CFF"
    readonly property color line: "#26FFFFFF"
    readonly property string face: "Segoe UI Variable Display, Segoe UI"
    property var live: popup.live
    property bool streaming: !!live.q
    // Screen (decision 104): a fresh screenshot of the app goes with each question. On by default
    // and sticky: it stays as the user left it (click the camera, or Ctrl+S in the input).
    property bool screen: true

    Rectangle {
        id: panel
        anchors.fill: parent
        anchors.margins: 6 * k
        radius: 14 * k
        color: "#F218181B"
        border.width: 1
        border.color: input.activeFocus ? Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.45) : root.line
        Behavior on border.color { ColorAnimation { duration: 160 } }
        opacity: popup.shown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }

        // ── header: drag handle, title, close ──────────────────────────────
        Item {
            id: header
            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
            height: 34 * k
            MouseArea { anchors.fill: parent; onPressed: popup.startMove(); cursorShape: Qt.SizeAllCursor }
            Rectangle {
                id: mark
                width: 8 * k; height: 8 * k; radius: 4 * k; color: root.accent
                anchors.left: parent.left; anchors.leftMargin: 14 * k; anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                anchors.left: mark.right; anchors.leftMargin: 9 * k
                anchors.right: newBtn.visible ? newBtn.left : closeBtn.left; anchors.rightMargin: 8 * k
                anchors.verticalCenter: parent.verticalCenter
                text: popup.title || "Questions"
                color: root.inkDim; font.family: root.face; font.pixelSize: 12.5 * k; font.weight: Font.Medium
                elide: Text.ElideRight
            }
            Rectangle {                                   // New session: forget this popup's questions
                id: newBtn
                visible: popup.turns.length > 0 || root.streaming
                width: newLabel.implicitWidth + 20 * k; height: 24 * k; radius: 12 * k
                anchors.right: closeBtn.left; anchors.rightMargin: 6 * k; anchors.verticalCenter: parent.verticalCenter
                color: newArea.containsMouse ? "#3F3F46" : "transparent"
                border.width: 1; border.color: root.line
                Text { id: newLabel; anchors.centerIn: parent; text: "New session"
                       font.family: root.face; font.pixelSize: 11.5 * k; font.weight: Font.Medium
                       color: newArea.containsMouse ? root.ink : root.inkDim }
                MouseArea { id: newArea; anchors.fill: parent; hoverEnabled: true; onClicked: popup.newSession() }
            }
            Rectangle {
                id: closeBtn
                width: 24 * k; height: 24 * k; radius: 12 * k
                anchors.right: parent.right; anchors.rightMargin: 8 * k; anchors.verticalCenter: parent.verticalCenter
                color: closeArea.containsMouse ? "#3F3F46" : "transparent"
                Text { anchors.centerIn: parent; text: "✕"; font.pixelSize: 11 * k
                       color: closeArea.containsMouse ? root.ink : root.inkDim }
                MouseArea { id: closeArea; anchors.fill: parent; hoverEnabled: true; onClicked: popup.dismiss() }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: root.line }
        }

        // ── the thread ─────────────────────────────────────────────────────
        Flickable {
            id: flick
            anchors.left: parent.left; anchors.right: parent.right
            anchors.top: header.bottom; anchors.bottom: inputBox.top
            anchors.margins: 12 * k
            contentWidth: width
            contentHeight: thread.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            property bool follow: true            // stick to the newest unless you scrolled up
            onMovementEnded: follow = contentY >= contentHeight - height - 24 * k
            onContentHeightChanged: if (follow) contentY = Math.max(0, contentHeight - height)
            onHeightChanged: if (follow) contentY = Math.max(0, contentHeight - height)

            Column {
                id: thread
                width: flick.width
                spacing: 14 * k

                Text {                            // empty state
                    visible: popup.turns.length === 0 && !root.streaming
                    width: parent.width
                    text: "Ask anything about what's on screen: why a step, what a control does, why not another way. Gnomon already sees the app and your plan."
                    color: root.inkFaint; font.family: root.face; font.pixelSize: 13 * k
                    wrapMode: Text.WordWrap; lineHeight: 1.15
                }

                Repeater {
                    model: popup.turns
                    Column {
                        width: thread.width
                        spacing: 4 * k
                        Text {
                            width: parent.width
                            text: (modelData.more ? "More on: " : "") + modelData.q
                                  + (modelData.shot ? "" : "  ·  no screen")
                            color: root.inkDim; font.family: root.face; font.pixelSize: 12 * k
                            wrapMode: Text.WordWrap
                        }
                        TextEdit {
                            width: parent.width
                            readOnly: true; selectByMouse: true
                            text: modelData.a || modelData.error || ""
                            color: modelData.error && !modelData.a ? "#FCA5A5" : root.ink
                            selectionColor: root.accent
                            font.family: root.face; font.pixelSize: 14 * k
                            wrapMode: TextEdit.Wrap
                        }
                        Text {                    // a note from Show me ("not on screen")
                            visible: !!modelData.note
                            width: parent.width
                            text: modelData.note || ""
                            color: root.inkFaint; font.family: root.face; font.pixelSize: 12 * k; font.italic: true
                            wrapMode: Text.WordWrap
                        }
                        Row {
                            spacing: 14 * k
                            topPadding: 2 * k
                            visible: !!modelData.a
                            Repeater {
                                model: [
                                    { label: "Show me", on: !!modelData.show, act: 0 },
                                    { label: "Guide me", on: !!modelData.guide, act: 1 },
                                    { label: "Tell me more", on: !modelData.more, act: 2 }
                                ]
                                Text {
                                    visible: modelData.on
                                    text: modelData.label
                                    color: linkArea.containsMouse ? root.ink : root.accent
                                    font.family: root.face; font.pixelSize: 12.5 * k; font.weight: Font.DemiBold
                                    property int turn: index
                                    MouseArea {
                                        id: linkArea; anchors.fill: parent; anchors.margins: -4 * k
                                        hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            var i = parent.parent.parent.turnIndex
                                            if (modelData.act === 0) popup.showMe(i)
                                            else if (modelData.act === 1) popup.guideMe(i)
                                            else popup.more(i)
                                        }
                                    }
                                }
                            }
                        }
                        property int turnIndex: index
                    }
                }

                Column {                          // the answer streaming in now
                    visible: root.streaming
                    width: thread.width
                    spacing: 4 * k
                    Text {
                        width: parent.width
                        text: (root.live.more ? "More on: " : "") + (root.live.q || "")
                              + (root.live.shot ? "" : "  ·  no screen")
                        color: root.inkDim; font.family: root.face; font.pixelSize: 12 * k
                        wrapMode: Text.WordWrap
                    }
                    Text {
                        visible: !!root.live.a
                        width: parent.width
                        text: root.live.a || ""
                        color: root.ink; font.family: root.face; font.pixelSize: 14 * k
                        wrapMode: Text.WordWrap
                    }
                    Row {                         // soft dots until the first words arrive
                        visible: !root.live.a
                        spacing: 5 * k
                        topPadding: 4 * k
                        Repeater {
                            model: 3
                            Rectangle {
                                width: 6 * k; height: 6 * k; radius: 3 * k; color: root.accent; opacity: 0.3
                                SequentialAnimation on opacity {
                                    running: root.streaming && !root.live.a
                                    loops: Animation.Infinite
                                    PauseAnimation { duration: index * 150 }
                                    NumberAnimation { to: 1.0; duration: 300; easing.type: Easing.OutCubic }
                                    NumberAnimation { to: 0.3; duration: 450; easing.type: Easing.InCubic }
                                    PauseAnimation { duration: (2 - index) * 150 }
                                }
                            }
                        }
                    }
                }
            }
        }

        // ── input ──────────────────────────────────────────────────────────
        Rectangle {
            id: inputBox
            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
            anchors.margins: 10 * k
            height: 38 * k
            radius: 10 * k
            color: "#202026"
            border.width: 1
            border.color: input.activeFocus ? Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.55) : "#33FFFFFF"
            Item {                                // Screen (decision 104): a dim camera; hover shows the label and the info icon
                id: screenBtn
                anchors.left: parent.left; anchors.leftMargin: 6 * k
                anchors.verticalCenter: parent.verticalCenter
                property bool open: screenHover.hovered
                width: open ? screenRow.implicitWidth + 14 * k : 26 * k
                height: 26 * k
                clip: true
                Behavior on width { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
                HoverHandler { id: screenHover }
                Rectangle {
                    anchors.fill: parent; radius: 8 * k
                    color: screenBtn.open ? "#2E2E35" : "transparent"
                    Behavior on color { ColorAnimation { duration: 120 } }
                }
                Row {
                    id: screenRow
                    x: 6 * k; anchors.verticalCenter: parent.verticalCenter
                    spacing: 7 * k
                    Item {                        // camera: body and lens; a slash when off
                        width: 14 * k; height: 11 * k
                        anchors.verticalCenter: parent.verticalCenter
                        property color c: screenBtn.open ? root.ink : root.inkFaint
                        opacity: root.screen ? 1.0 : 0.7
                        Rectangle { x: 4 * k; y: 0; width: 5 * k; height: 3 * k; radius: 1 * k; color: parent.c }
                        Rectangle { y: 2 * k; width: parent.width; height: 9 * k; radius: 2 * k
                                    color: "transparent"; border.width: 1.3 * k; border.color: parent.c }
                        Rectangle { x: 4.5 * k; y: 4 * k; width: 5 * k; height: 5 * k; radius: 2.5 * k
                                    color: "transparent"; border.width: 1.3 * k; border.color: parent.c }
                        Rectangle { visible: !root.screen; anchors.centerIn: parent; width: 18 * k; height: 1.6 * k
                                    rotation: -35; color: "#FCA5A5" }
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.screen ? "Screen on" : "Screen off"
                        color: root.screen ? root.ink : root.inkDim
                        font.family: root.face; font.pixelSize: 12 * k; font.weight: Font.Medium
                    }
                    Rectangle {                   // the info icon: hover for what Screen does
                        width: 15 * k; height: 15 * k; radius: 7.5 * k
                        anchors.verticalCenter: parent.verticalCenter
                        color: "transparent"; border.width: 1.2 * k
                        border.color: infoHover.hovered ? root.ink : root.inkFaint
                        Text { anchors.centerIn: parent; text: "i"; font.family: root.face; font.pixelSize: 10 * k
                               font.weight: Font.DemiBold; color: infoHover.hovered ? root.ink : root.inkFaint }
                        HoverHandler { id: infoHover }
                    }
                }
                TapHandler { onTapped: (pt) => { if (!infoHover.hovered) { root.screen = !root.screen; input.forceActiveFocus() } } }
            }
            TextInput {
                id: input
                anchors.left: screenBtn.right; anchors.leftMargin: 10 * k
                anchors.right: hint.left; anchors.rightMargin: 8 * k
                anchors.verticalCenter: parent.verticalCenter
                color: root.ink; font.family: root.face; font.pixelSize: 14 * k
                selectionColor: root.accent
                clip: true
                cursorVisible: activeFocus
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
                onAccepted: if (text.trim().length > 0) { popup.send(text.trim(), root.screen); text = "" }
                Keys.onEscapePressed: text.length > 0 ? popup.focusApp() : popup.dismiss()
                Keys.onPressed: (event) => {
                    if (event.key === Qt.Key_S && (event.modifiers & Qt.ControlModifier)) {
                        root.screen = !root.screen; event.accepted = true
                    }
                }
                Text {
                    anchors.fill: parent; verticalAlignment: Text.AlignVCenter
                    z: -1                             // under the caret
                    text: "Ask a question..."
                    color: root.inkFaint; font: input.font
                    visible: input.text.length === 0
                }
            }
            Text {
                id: hint
                anchors.right: parent.right; anchors.rightMargin: 12 * k; anchors.verticalCenter: parent.verticalCenter
                text: input.activeFocus ? (input.text.length > 0 ? "Enter" : "Esc") : "Ctrl+Alt+W"
                color: root.inkFaint; font.family: root.face; font.pixelSize: 11 * k
            }
        }

        Rectangle {                               // what Screen does (shown while hovering the info icon)
            visible: infoHover.hovered
            anchors.left: parent.left; anchors.right: parent.right; anchors.margins: 10 * k
            anchors.bottom: inputBox.top; anchors.bottomMargin: 6 * k
            height: infoText.implicitHeight + 20 * k
            radius: 10 * k
            color: "#2A2A31"; border.width: 1; border.color: "#3F3F46"
            Text {
                id: infoText
                x: 12 * k; y: 10 * k; width: parent.width - 24 * k
                wrapMode: Text.WordWrap; lineHeight: 1.12
                color: root.inkDim; font.family: root.face; font.pixelSize: 12 * k
                textFormat: Text.StyledText
                text: "<b>Screen</b> sends a fresh screenshot of this app's window with each question, so the answer sees what you see. "
                    + "It shows only the app: Gnomon's own windows never appear in it. It goes to the AI model with your question, "
                    + "costs about a quarter of a cent, and Gnomon doesn't keep it.<br><br>"
                    + "Turn it off (click the camera, or Ctrl+S) to send only what Gnomon reads from the app: no image."
            }
        }

        // ── resize grip ────────────────────────────────────────────────────
        Item {
            width: 16 * k; height: 16 * k
            anchors.right: parent.right; anchors.bottom: parent.bottom
            Canvas {
                anchors.fill: parent
                onPaint: {
                    var c = getContext("2d"); c.strokeStyle = "#52525B"; c.lineWidth = 1
                    for (var i = 1; i <= 2; i++) {
                        c.beginPath(); c.moveTo(width - 4 * i * k - 2, height - 2); c.lineTo(width - 2, height - 4 * i * k - 2); c.stroke()
                    }
                }
            }
            MouseArea { anchors.fill: parent; anchors.margins: -4 * k; cursorShape: Qt.SizeFDiagCursor
                        onPressed: popup.startResize() }
        }
    }

    Connections {
        target: popup
        function onFocusInput() { input.forceActiveFocus() }
    }
}
