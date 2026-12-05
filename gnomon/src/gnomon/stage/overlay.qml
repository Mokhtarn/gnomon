// Gnomon's overlay: one transparent, click-through window over the whole desktop.
// Everything is drawn here: the soft region glow, the precise ring, the caption card,
// the amber "something changed" edge, and the task picker. Python flips click-through
// off only while the cursor is over the card (see stage.py).
import QtQuick

Item {
    id: root
    width: 800; height: 600

    // ── palette ────────────────────────────────────────────────────────────
    readonly property color accent: "#5B8CFF"
    readonly property color good: "#34D399"
    readonly property color amber: "#FFA62B"
    readonly property color cardBg: "#EE18181B"
    readonly property color cardLine: "#26FFFFFF"
    readonly property color ink: "#F4F4F5"
    readonly property color inkDim: "#A1A1AA"
    readonly property string face: "Segoe UI Variable Display, Segoe UI"
    readonly property real k: stage.scale            // DPI scale (1.0 at 96 dpi)

    property var v: stage.view
    property string mode: v.mode || "idle"
    property bool hasTask: mode === "step" || mode === "done" || mode === "notice" || mode === "thinking"
                           || mode === "question"
    property bool away: !!v.away
    // G (12-05): vision is looking for the current target ("searching") or gave up ("missed")
    property string looking: (mode === "step" && !v.ring) ? (v.looking || "") : ""
    property var ringR: (mode === "step" && v.ring) ? v.ring : null      // [l, t, r, b], window coords
    property var regionR: (mode === "step" && v.region) ? v.region : null
    property var anchorR: ringR || regionR
    // What the card sits beside. When a step changes, the old target is cleared before the
    // new one is located (~50-150 ms later); holding the last anchor meanwhile stops the
    // card from setting off toward its resting spot and turning back mid-flight.
    property var cardAnchor: null
    onAnchorRChanged: {
        if (anchorR) { cardAnchor = anchorR; anchorHold.stop() }
        else if (mode === "step" && !away && cardAnchor) anchorHold.restart()
        else cardAnchor = null
    }
    onModeChanged: if (mode !== "step") { cardAnchor = null; anchorHold.stop() }
    Timer { id: anchorHold; interval: 600; onTriggered: root.cardAnchor = null }

    // card geometry, read by Python for the click-through hit test
    property rect cardRect: Qt.rect(card.x, card.y, card.width, card.height)
    property bool cardShown: card.opacity > 0.05
    property bool cardDragging: card.dragging            // keep the card clickable mid-drag

    // ── region glow: "it's around here" ────────────────────────────────────
    Item {
        id: glow
        property var r: root.regionR
        visible: opacity > 0.01
        // no big panel glow while vision looks (the card's "Finding ..." line says so), nor behind
        // a precise ring (G, 12-05)
        opacity: (r && !root.away && !root.ringR && (root.looking !== "searching" || !!root.v.on_target)) ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        x: r ? r[0] - 8 * k : x
        y: r ? r[1] - 8 * k : y
        width: r ? r[2] - r[0] + 16 * k : width
        height: r ? r[3] - r[1] + 16 * k : height
        Behavior on x { SpringAnimation { spring: 4.5; damping: 0.42; epsilon: 0.3 } }
        Behavior on y { SpringAnimation { spring: 4.5; damping: 0.42; epsilon: 0.3 } }
        Behavior on width { SpringAnimation { spring: 4.5; damping: 0.42; epsilon: 0.3 } }
        Behavior on height { SpringAnimation { spring: 4.5; damping: 0.42; epsilon: 0.3 } }
        Rectangle {
            id: glowFill
            anchors.fill: parent
            radius: 14 * k
            // with no ring, a confirmed hover turns the glow itself green
            property bool on: !!root.v.on_target && root.ringR === null
            property color c: on ? root.good : root.accent
            color: Qt.rgba(c.r, c.g, c.b, on ? 0.10 : 0.07)
            border.width: (on ? 2.5 : 2) * k
            border.color: Qt.rgba(c.r, c.g, c.b, on ? 0.8 : 0.45)
            Behavior on c { ColorAnimation { duration: 140 } }
            onOnChanged: if (on) opacity = 1          // stop breathing at full strength
            // breathe while it's the only hint; settle once the precise ring is there
            SequentialAnimation on opacity {
                running: glow.visible && root.ringR === null && !glowFill.on
                loops: Animation.Infinite
                NumberAnimation { to: 0.5; duration: 1100; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1.0; duration: 1100; easing.type: Easing.InOutSine }
            }
        }
    }

    // ── the ring: "exactly here" ───────────────────────────────────────────
    Item {
        id: ring
        property var r: root.ringR
        property bool on: !!root.v.on_target
        property real pad: 6 * k
        property bool fly: false            // spring only once placed; first placement starts from the region
        visible: opacity > 0.01
        opacity: (r && !root.away) ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }

        Behavior on x { enabled: ring.fly; SpringAnimation { spring: 5.2; damping: 0.36; epsilon: 0.25 } }
        Behavior on y { enabled: ring.fly; SpringAnimation { spring: 5.2; damping: 0.36; epsilon: 0.25 } }
        Behavior on width { enabled: ring.fly; SpringAnimation { spring: 5.2; damping: 0.36; epsilon: 0.25 } }
        Behavior on height { enabled: ring.fly; SpringAnimation { spring: 5.2; damping: 0.36; epsilon: 0.25 } }

        function place() {
            if (!r) { fly = false; return }
            if (!fly) {
                // grow in from the target itself (G, 12-05): no flight from a big panel glow
                var cx = (r[0] + r[2]) / 2, cy = (r[1] + r[3]) / 2
                var w = (r[2] - r[0]) * 0.55 + 2 * pad, h = (r[3] - r[1]) * 0.55 + 2 * pad
                x = cx - w / 2; y = cy - h / 2; width = w; height = h
                fly = true
            }
            x = r[0] - pad; y = r[1] - pad
            width = r[2] - r[0] + 2 * pad; height = r[3] - r[1] + 2 * pad
        }
        onRChanged: place()

        // outer halo
        Rectangle {
            anchors.fill: parent
            anchors.margins: -6 * k
            radius: Math.min(height / 2, 16 * k)
            color: "transparent"
            border.width: 6 * k
            border.color: Qt.rgba(halo.c.r, halo.c.g, halo.c.b, 0.16)
            id: halo
            property color c: ring.on ? root.good : root.accent
        }
        // the ring itself
        Rectangle {
            id: band
            anchors.fill: parent
            radius: Math.min(height / 2, 11 * k)
            color: ring.on ? Qt.rgba(root.good.r, root.good.g, root.good.b, 0.08) : "transparent"
            border.width: (ring.on ? 3.5 : 2.5) * k
            border.color: ring.on ? root.good : root.accent
            Behavior on border.color { ColorAnimation { duration: 140 } }
            Behavior on color { ColorAnimation { duration: 140 } }
        }
        // breathing: alive while waiting, still once the pointer is on it
        SequentialAnimation on scale {
            running: ring.r !== null && !ring.on && !root.away
            loops: Animation.Infinite
            NumberAnimation { to: 1.045; duration: 900; easing.type: Easing.InOutSine }
            NumberAnimation { to: 1.0; duration: 900; easing.type: Easing.InOutSine }
        }
        transformOrigin: Item.Center
    }
    Connections {
        target: root
        function onRingRChanged() { if (!root.ringR) ring.fly = false }
    }

    // ── Show me: a temporary ring from the question popup, not tied to a step ─
    Item {
        id: peek
        objectName: "peek"
        property var r: stage.extras.peek || null
        property bool exact: stage.extras.peekExact !== false
        property bool on: false
        onRChanged: { if (r) { on = true; peekTimer.restart(); ping.restart() } else on = false }
        Timer { id: peekTimer; interval: 4500; onTriggered: peek.on = false }
        visible: opacity > 0.01
        opacity: (on && r) ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        x: r ? r[0] - 6 * k : 0
        y: r ? r[1] - 6 * k : 0
        width: r ? r[2] - r[0] + 12 * k : 0
        height: r ? r[3] - r[1] + 12 * k : 0
        Rectangle {
            anchors.fill: parent
            radius: peek.exact ? Math.min(height / 2, 11 * k) : 14 * k
            color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, peek.exact ? 0.06 : 0.08)
            border.width: 2.5 * k
            border.color: root.accent
        }
        Rectangle {                          // a ping outward, twice, so the eye finds it
            id: pingRing
            anchors.centerIn: parent
            width: parent.width; height: parent.height
            radius: Math.min(height / 2, 14 * k)
            color: "transparent"; border.width: 2 * k; border.color: root.accent
            opacity: 0
            SequentialAnimation {
                id: ping
                loops: 2
                ParallelAnimation {
                    NumberAnimation { target: pingRing; property: "scale"; from: 1.0; to: 1.6; duration: 650; easing.type: Easing.OutCubic }
                    NumberAnimation { target: pingRing; property: "opacity"; from: 0.7; to: 0; duration: 650 }
                }
            }
        }
    }

    // ── amber edge: something changed that the plan didn't expect ──────────
    Item {
        anchors.fill: parent
        visible: opacity > 0.01
        opacity: (!!root.v.amber && root.mode === "step") ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 600; easing.type: Easing.InOutSine } }
        Rectangle {
            anchors.fill: parent
            color: "transparent"
            border.width: 5 * k
            border.color: root.amber
            SequentialAnimation on opacity {
                running: parent.visible
                loops: Animation.Infinite
                NumberAnimation { to: 0.2; duration: 1400; easing.type: Easing.InOutSine }
                NumberAnimation { to: 0.6; duration: 1400; easing.type: Easing.InOutSine }
            }
        }
    }

    // ── the card: caption, why, steps, correction, controls ────────────────
    Rectangle {
        id: card
        property bool picker: root.mode === "picker"
        property real gap: 18 * k
        // F (12-05): the user can move the card (drag anywhere that isn't a button; remembered per
        // app, double-click to let it follow the target again) and shrink it to one line
        property var pin: stage.extras.pin || null           // [x, y] the user chose, overlay coords
        property bool mini: !!stage.extras.mini && !picker
        property bool dragging: false
        property real dragX: 0
        property real dragY: 0
        width: mini ? 320 * k : Math.max(300 * k, Math.min(440 * k, col.implicitWidth + 36 * k))
        height: col.implicitHeight + 30 * k
        radius: 16 * k
        color: root.cardBg
        border.width: 1
        border.color: root.v.amber ? Qt.rgba(root.amber.r, root.amber.g, root.amber.b, 0.55) : root.cardLine
        visible: opacity > 0.01
        opacity: (picker || root.hasTask) ? (root.away ? 0.0 : 1.0) : 0.0
        Behavior on opacity { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }

        // placement: where the user pinned it, unless the ring would be under it; else beside the
        // target if there's room, below or above; otherwise bottom centre
        property var place: {
            var W = root.width, H = root.height, w = width, h = height, a = root.cardAnchor, g = gap
            if (pin && !picker) {
                var px = Math.max(8 * k, Math.min(W - w - 8 * k, pin[0]))
                var py = Math.max(8 * k, Math.min(H - h - 8 * k, pin[1]))
                var t = root.ringR || root.cardAnchor
                var m = 14 * k
                var covers = t && (t[2] - t[0]) * (t[3] - t[1]) < W * H * 0.2
                             && px - m < t[2] && px + w + m > t[0] && py - m < t[3] && py + h + m > t[1]
                if (!covers) return [px, py]
            }
            if (picker || !a) return [(W - w) / 2, H - h - 96 * k]
            var right = a[2] + g, left = a[0] - g - w, below = a[3] + g, above = a[1] - g - h
            var midY = Math.max(16 * k, Math.min(H - h - 16 * k, (a[1] + a[3]) / 2 - h / 2))
            var midX = Math.max(16 * k, Math.min(W - w - 16 * k, (a[0] + a[2]) / 2 - w / 2))
            if (a[2] - a[0] < W * 0.45) {
                if (right + w < W - 16 * k) return [right, midY]
                if (left > 16 * k) return [left, midY]
            }
            if (below + h < H - 56 * k) return [midX, below]
            if (above > 16 * k) return [midX, above]
            return [(W - w) / 2, H - h - 96 * k]
        }
        x: dragging ? dragX : place[0]
        y: dragging ? dragY : place[1]
        Behavior on x { enabled: !card.dragging; SpringAnimation { spring: 3.6; damping: 0.42; epsilon: 0.3 } }
        Behavior on y { enabled: !card.dragging; SpringAnimation { spring: 3.6; damping: 0.42; epsilon: 0.3 } }

        // drag from anywhere on the card; buttons sit above this and keep their clicks
        MouseArea {
            id: dragArea
            anchors.fill: parent
            enabled: !card.picker
            cursorShape: card.dragging ? Qt.ClosedHandCursor : Qt.ArrowCursor
            property real ox: 0
            property real oy: 0
            property real sx: 0
            property real sy: 0
            onPressed: (m) => {
                var p = mapToItem(root, m.x, m.y)
                ox = p.x - card.x; oy = p.y - card.y; sx = p.x; sy = p.y
            }
            onPositionChanged: (m) => {
                var p = mapToItem(root, m.x, m.y)
                if (!card.dragging && Math.abs(p.x - sx) + Math.abs(p.y - sy) < 4 * k) return
                if (!card.dragging) { card.dragX = card.x; card.dragY = card.y; card.dragging = true }
                card.dragX = Math.max(0, Math.min(root.width - card.width, p.x - ox))
                card.dragY = Math.max(0, Math.min(root.height - card.height, p.y - oy))
            }
            onReleased: {
                if (!card.dragging) return
                stage.pinCard(card.dragX, card.dragY)
                card.dragging = false
            }
            onDoubleClicked: stage.unpinCard()            // follow the target again
        }

        // a soft slide each time the step changes
        property int stepNo: root.v.step === undefined ? -1 : root.v.step
        onStepNoChanged: bump.restart()
        transform: Translate { id: nudge; y: 0 }
        SequentialAnimation {
            id: bump
            NumberAnimation { target: nudge; property: "y"; to: 6 * k; duration: 1 }
            NumberAnimation { target: nudge; property: "y"; to: 0; duration: 260; easing.type: Easing.OutBack }
        }

        Column {
            id: col
            x: 18 * k; y: 15 * k
            spacing: 6 * k
            width: card.width - 36 * k

            // header: step dots + title + close
            Item {
                width: parent.width; height: 22 * k
                Row {
                    id: dots
                    visible: root.mode === "step" || root.mode === "done"
                    spacing: 5 * k
                    anchors.verticalCenter: parent.verticalCenter
                    Repeater {
                        model: root.v.total || 0
                        Rectangle {
                            width: (index === root.v.step ? 16 : 6) * k; height: 6 * k; radius: 3 * k
                            color: root.mode === "done" || index < root.v.step ? root.inkDim
                                 : index === root.v.step ? (root.v.amber ? root.amber : root.accent) : "#3F3F46"
                            Behavior on width { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
                            Behavior on color { ColorAnimation { duration: 200 } }
                        }
                    }
                }
                Text {
                    anchors.left: dots.visible ? dots.right : parent.left
                    anchors.leftMargin: dots.visible ? 10 * k : 0
                    anchors.right: miniBtn.visible ? miniBtn.left : (askBtn.visible ? askBtn.left : closeBtn.left)
                    anchors.rightMargin: 8 * k
                    anchors.verticalCenter: parent.verticalCenter
                    text: card.picker ? "Gnomon" : (root.v.title || "")
                    color: root.inkDim; font.family: root.face; font.pixelSize: 12 * k
                    elide: Text.ElideRight
                }
                // shrink to one line / grow back (F, 12-05)
                Rectangle {
                    id: miniBtn
                    visible: !card.picker && root.mode !== "notice"
                    anchors.right: askBtn.visible ? askBtn.left : closeBtn.left; anchors.rightMargin: 6 * k
                    anchors.verticalCenter: parent.verticalCenter
                    width: 22 * k; height: 22 * k; radius: 11 * k
                    color: miniArea.containsMouse ? "#34343C" : "transparent"
                    Behavior on color { ColorAnimation { duration: 120 } }
                    Rectangle {                    // – when full, a small square when shrunk
                        anchors.centerIn: parent
                        width: (card.mini ? 9 : 10) * k; height: card.mini ? 9 * k : 1.6 * k
                        radius: card.mini ? 2 * k : 1 * k
                        color: card.mini ? "transparent" : (miniArea.containsMouse ? root.ink : root.inkDim)
                        border.width: card.mini ? 1.4 * k : 0
                        border.color: miniArea.containsMouse ? root.ink : root.inkDim
                    }
                    MouseArea { id: miniArea; anchors.fill: parent; anchors.margins: -3 * k; hoverEnabled: true
                                onClicked: stage.setMini(!card.mini) }
                }
                // Ask a side question (the question popup, decision 99); "Answers (n)" reopens a
                // closed popup that has answers in it
                Rectangle {
                    id: askBtn
                    property int n: stage.extras.asks || 0
                    property bool reopen: n > 0 && !stage.extras.asksOpen
                    visible: root.mode === "step" || root.mode === "done" || root.mode === "thinking"
                             || root.mode === "question"
                    anchors.right: closeBtn.left; anchors.rightMargin: 6 * k
                    anchors.verticalCenter: parent.verticalCenter
                    width: reopen ? askText.implicitWidth + 16 * k : 22 * k
                    height: 22 * k; radius: 11 * k
                    color: askArea.containsMouse ? "#34343C" : "#2A2A31"
                    border.width: 1; border.color: root.cardLine
                    Behavior on color { ColorAnimation { duration: 120 } }
                    Text {
                        id: askText
                        anchors.centerIn: parent
                        text: askBtn.reopen ? "Answers (" + askBtn.n + ")" : "?"
                        color: askArea.containsMouse ? root.ink : root.inkDim
                        font.family: root.face; font.pixelSize: 12 * k; font.weight: Font.DemiBold
                    }
                    MouseArea { id: askArea; anchors.fill: parent; anchors.margins: -3 * k; hoverEnabled: true
                                onClicked: stage.openQuestions() }
                }
                // Stop while something is running (a task, or the planner thinking or asking);
                // a plain ✕ on cards that are only shown (done, notice, answer, picker).
                // Ctrl+Alt+X stops from anywhere; hovering the pill says so.
                Rectangle {
                    id: closeBtn
                    property bool stops: root.mode === "step" || root.mode === "thinking" || root.mode === "question"
                    property bool hot: closeArea.containsMouse
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    width: stops ? stopRow.implicitWidth + 16 * k : 22 * k
                    height: 22 * k; radius: 11 * k
                    color: stops ? (hot ? "#4D2A2E" : "#2A2A31") : (hot ? "#3F3F46" : "transparent")
                    border.width: stops ? 1 : 0
                    border.color: hot ? "#7F3B42" : root.cardLine
                    Behavior on color { ColorAnimation { duration: 120 } }
                    Behavior on width { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
                    clip: true
                    Row {
                        id: stopRow
                        visible: closeBtn.stops
                        anchors.centerIn: parent
                        spacing: 6 * k
                        Rectangle {                    // a small stop square
                            width: 7 * k; height: 7 * k; radius: 1.5 * k
                            anchors.verticalCenter: parent.verticalCenter
                            color: closeBtn.hot ? "#FCA5A5" : root.inkDim
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: closeBtn.hot ? "Stop  ·  Ctrl+Alt+X" : "Stop"
                            color: closeBtn.hot ? root.ink : root.inkDim
                            font.family: root.face; font.pixelSize: 12 * k; font.weight: Font.Medium
                        }
                    }
                    Text {
                        visible: !closeBtn.stops
                        anchors.centerIn: parent
                        text: "✕"; color: closeBtn.hot ? root.ink : root.inkDim
                        font.pixelSize: 12 * k
                    }
                    MouseArea {
                        id: closeArea; anchors.fill: parent; anchors.margins: -4 * k
                        hoverEnabled: true
                        onClicked: (card.picker || root.mode === "notice") ? stage.closePicker() : stage.stop()
                        // thinking and question also stop: the planner's answer is dropped
                    }
                }
            }

            // caption
            Text {
                visible: !card.picker
                width: parent.width
                text: root.v.caption || ""
                color: root.ink; font.family: root.face; font.pixelSize: (card.mini ? 15 : 19) * k; font.weight: Font.DemiBold
                wrapMode: card.mini ? Text.NoWrap : Text.WordWrap
                elide: card.mini ? Text.ElideRight : Text.ElideNone
            }
            // locating (G, 12-05): a quiet shimmer while vision looks; a plain note if it can't find it
            Item {
                id: locating
                property bool on: !card.picker && root.looking !== ""
                property bool missed: root.looking === "missed"
                property string what: root.v.looking_for ? "“" + root.v.looking_for + "”" : "it"
                property string where: root.v.looking_in || ""
                property string line: missed
                    ? "Couldn't spot " + what + (where ? " in " + where : "") + ". Scroll if it's further down; I'll look again."
                    : "Finding " + what + (where ? " in " + where : "") + "…"
                visible: opacity > 0.01
                opacity: on ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
                width: parent.width
                height: on ? 20 * k : 0
                Behavior on height { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                Row {
                    spacing: 7 * k
                    anchors.verticalCenter: parent.verticalCenter
                    // a small radar: a dot with a ring opening out of it
                    Item {
                        width: 12 * k; height: 12 * k
                        anchors.verticalCenter: parent.verticalCenter
                        Rectangle {
                            anchors.centerIn: parent
                            width: 5 * k; height: 5 * k; radius: 2.5 * k
                            color: locating.missed ? root.inkDim : root.accent
                        }
                        Rectangle {
                            id: sweep
                            anchors.centerIn: parent
                            width: 12 * k; height: 12 * k; radius: 6 * k
                            color: "transparent"; border.width: 1.4 * k; border.color: root.accent
                            visible: !locating.missed
                            SequentialAnimation {
                                running: locating.on && !locating.missed
                                loops: Animation.Infinite
                                ParallelAnimation {
                                    NumberAnimation { target: sweep; property: "scale"; from: 0.3; to: 1.25; duration: 1100; easing.type: Easing.OutCubic }
                                    NumberAnimation { target: sweep; property: "opacity"; from: 0.9; to: 0; duration: 1100; easing.type: Easing.InQuad }
                                }
                            }
                        }
                    }
                    // the text, with a soft band of light passing over it while searching
                    Item {
                        width: Math.min(baseText.implicitWidth, locating.width - 20 * k)
                        height: baseText.implicitHeight
                        anchors.verticalCenter: parent.verticalCenter
                        clip: true
                        Text {
                            id: baseText
                            width: parent.width
                            text: locating.line
                            color: locating.missed ? root.amber : root.inkDim
                            font.family: root.face; font.pixelSize: 12.5 * k
                            elide: Text.ElideRight
                        }
                        Item {
                            id: shimmer
                            visible: !locating.missed
                            width: 46 * k; height: parent.height
                            clip: true
                            x: -width
                            NumberAnimation on x {
                                running: locating.on && !locating.missed
                                loops: Animation.Infinite
                                from: -46 * k; to: baseText.width + 46 * k
                                duration: 1500; easing.type: Easing.InOutSine
                            }
                            Text {
                                x: -shimmer.x
                                width: baseText.width
                                text: locating.line
                                color: root.ink
                                font.family: root.face; font.pixelSize: 12.5 * k
                                elide: Text.ElideRight
                            }
                        }
                    }
                }
            }
            // why
            Text {
                visible: !card.picker && !card.mini && text !== ""
                width: parent.width
                text: root.v.why || ""
                color: root.inkDim; font.family: root.face; font.pixelSize: 13 * k
                wrapMode: Text.WordWrap
            }
            // known-mistake correction
            Text {
                visible: !card.picker && !!root.v.message
                width: parent.width
                text: root.v.message || ""
                color: root.amber; font.family: root.face; font.pixelSize: 13.5 * k; font.weight: Font.Medium
                wrapMode: Text.WordWrap
            }
            // explore (decision 106): a choice of taste. Try things as long as you like; the
            // card moves on only when you keep one
            Column {
                id: explore
                visible: !card.picker && root.mode === "step" && !!root.v.explore && !root.v.amber
                width: parent.width
                spacing: 8 * k
                topPadding: 2 * k
                Text {
                    visible: !card.mini && (root.v.options || []).length > 0
                    width: parent.width
                    text: "Try: " + (root.v.options || []).join("  ·  ")
                    color: root.ink; opacity: 0.88
                    font.family: root.face; font.pixelSize: 13 * k
                    wrapMode: Text.WordWrap
                }
                Text {
                    visible: !!root.v.now
                    width: parent.width
                    text: "Now: " + (root.v.now || "")
                    color: root.inkDim; font.family: root.face; font.pixelSize: 13 * k
                    elide: Text.ElideRight
                }
                // the step waits for the user: say so once they've paused (live 12-05: it looked stalled)
                Text {
                    visible: !!root.v.nudge
                    width: parent.width
                    text: (root.v.keep === "Done" ? "Press Done when you're happy with it."
                                                  : "Press Use this one to keep it, or keep trying.")
                    color: root.accent; font.family: root.face; font.pixelSize: 13 * k; font.weight: Font.Medium
                    wrapMode: Text.WordWrap
                }
                Flow {                           // wraps when the card is narrow
                    width: parent.width
                    spacing: 10 * k
                    // Hear it (decision 109): plays the current pick; after one press, each new pick
                    Rectangle {
                        id: hearBtn
                        visible: !!root.v.hear
                        width: hearText.implicitWidth + 26 * k; height: 30 * k; radius: 15 * k
                        color: hearArea.containsMouse ? "#34343C" : "#2A2A31"
                        border.width: 1
                        border.color: root.v.hearing ? Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.55) : root.cardLine
                        Behavior on color { ColorAnimation { duration: 120 } }
                        Text {
                            id: hearText; anchors.centerIn: parent
                            text: root.v.hearing ? "♪  Plays each pick" : "▶  Hear it"
                            color: root.ink
                            font.family: root.face; font.pixelSize: 13 * k; font.weight: Font.Medium
                        }
                        MouseArea { id: hearArea; anchors.fill: parent; hoverEnabled: true; onClicked: stage.hear() }
                    }
                    Rectangle {
                        id: keepBtn
                        width: keepText.implicitWidth + 26 * k; height: 30 * k; radius: 15 * k
                        color: keepArea.containsMouse ? Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.32)
                                                      : Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.18)
                        border.width: 1
                        border.color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.55)
                        Behavior on color { ColorAnimation { duration: 120 } }
                        Text {
                            id: keepText; anchors.centerIn: parent
                            text: root.v.keep || "Use this one"; color: root.ink
                            font.family: root.face; font.pixelSize: 13 * k; font.weight: Font.DemiBold
                        }
                        MouseArea { id: keepArea; anchors.fill: parent; hoverEnabled: true; onClicked: stage.done() }
                        // a slow pulse while the card waits on this button
                        SequentialAnimation on scale {
                            running: !!root.v.nudge
                            loops: Animation.Infinite
                            onRunningChanged: if (!running) keepBtn.scale = 1
                            NumberAnimation { to: 1.07; duration: 520; easing.type: Easing.OutCubic }
                            NumberAnimation { to: 1.0; duration: 700; easing.type: Easing.InOutSine }
                            PauseAnimation { duration: 500 }
                        }
                    }
                }
            }

            // detour: quiet, never pushy. Resume = back to this plan (you'll undo it yourself);
            // Reroute = a new plan for the same request from the app as it is now (decision 77)
            Row {
                visible: !card.picker && !!root.v.amber && root.mode === "step"
                spacing: 10 * k
                topPadding: 4 * k
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Something changed."
                    color: root.inkDim; font.family: root.face; font.pixelSize: 13 * k
                }
                Rectangle {
                    width: resumeText.implicitWidth + 24 * k; height: 28 * k; radius: 14 * k
                    color: resumeArea.containsMouse ? Qt.lighter(root.amber, 1.08) : root.amber
                    Text {
                        id: resumeText; anchors.centerIn: parent
                        text: "Resume"; color: "#1A1205"
                        font.family: root.face; font.pixelSize: 13 * k; font.weight: Font.DemiBold
                    }
                    MouseArea { id: resumeArea; anchors.fill: parent; hoverEnabled: true; onClicked: stage.resume() }
                }
                Rectangle {
                    width: rerouteText.implicitWidth + 24 * k; height: 28 * k; radius: 14 * k
                    color: rerouteArea.containsMouse ? "#34343C" : "#2A2A31"
                    border.width: 1; border.color: root.cardLine
                    Text {
                        id: rerouteText; anchors.centerIn: parent
                        text: "Reroute"; color: root.ink
                        font.family: root.face; font.pixelSize: 13 * k; font.weight: Font.Medium
                    }
                    MouseArea { id: rerouteArea; anchors.fill: parent; hoverEnabled: true; onClicked: stage.reroute() }
                }
            }

            // planning: three soft dots while the first step is on its way
            Row {
                visible: root.mode === "thinking"
                spacing: 6 * k
                topPadding: 2 * k
                Repeater {
                    model: 3
                    Rectangle {
                        width: 7 * k; height: 7 * k; radius: 3.5 * k
                        color: root.accent
                        opacity: 0.3
                        SequentialAnimation on opacity {
                            running: root.mode === "thinking"
                            loops: Animation.Infinite
                            PauseAnimation { duration: index * 160 }
                            NumberAnimation { to: 1.0; duration: 320; easing.type: Easing.OutCubic }
                            NumberAnimation { to: 0.3; duration: 480; easing.type: Easing.InCubic }
                            PauseAnimation { duration: (2 - index) * 160 }
                        }
                    }
                }
            }

            // the planner's question: one chip per choice
            Flow {
                visible: root.mode === "question"
                width: parent.width
                spacing: 8 * k
                topPadding: 4 * k
                Repeater {
                    model: root.mode === "question" ? (root.v.choices || []) : []
                    Rectangle {
                        width: chipText.implicitWidth + 26 * k; height: 32 * k; radius: 16 * k
                        color: chipArea.containsMouse ? Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.28)
                                                      : Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.16)
                        border.width: 1
                        border.color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.5)
                        Behavior on color { ColorAnimation { duration: 120 } }
                        Text {
                            id: chipText; anchors.centerIn: parent
                            text: modelData; color: root.ink
                            font.family: root.face; font.pixelSize: 13.5 * k; font.weight: Font.Medium
                        }
                        MouseArea { id: chipArea; anchors.fill: parent; hoverEnabled: true; onClicked: stage.choose(index) }
                    }
                }
            }

            // a step no fact can confirm: Gnomon moves on when you pause, or when you say so
            Rectangle {
                visible: root.mode === "step" && root.v.check === "model" && !root.v.amber
                width: doneText.implicitWidth + 24 * k; height: 28 * k; radius: 14 * k
                color: doneArea.containsMouse ? "#34343C" : "#2A2A31"
                border.width: 1; border.color: root.cardLine
                Text {
                    id: doneText; anchors.centerIn: parent
                    text: "Done"; color: root.ink
                    font.family: root.face; font.pixelSize: 13 * k; font.weight: Font.Medium
                }
                MouseArea { id: doneArea; anchors.fill: parent; hoverEnabled: true; onClicked: stage.done() }
            }

            // picker
            Repeater {
                model: card.picker ? stage.tasks : []
                Rectangle {
                    width: col.width; height: 52 * k; radius: 11 * k
                    property bool ok: modelData.ready
                    color: taskArea.containsMouse && ok ? "#2A2A31" : "#202026"
                    border.width: 1; border.color: root.cardLine
                    opacity: ok ? 1 : 0.5
                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        x: 14 * k; spacing: 2 * k
                        Text { text: modelData.title; color: root.ink; font.family: root.face; font.pixelSize: 15 * k; font.weight: Font.DemiBold }
                        Text { text: modelData.note; color: root.inkDim; font.family: root.face; font.pixelSize: 12 * k }
                    }
                    MouseArea { id: taskArea; anchors.fill: parent; hoverEnabled: true; enabled: parent.ok; onClicked: stage.pick(modelData.id) }
                }
            }
        }
    }
}
