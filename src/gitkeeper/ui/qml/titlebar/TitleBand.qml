import QtQuick

// The art behind the title bar and the header: one style at a time, drawn from one clock.
Item {
    id: root
    // A style by its name, "turns" for all of them one after the other, or nothing.
    property string style: ""
    property var styles: []
    property color page
    property bool motionEnabled: true
    property bool active: true
    property real clock: 0  // The seconds that the band has moved.
    readonly property bool animating: motionEnabled && active && visible && front.item !== null
        && Window.visibility !== Window.Minimized && Window.visibility !== Window.Hidden
    Accessible.ignored: true

    readonly property real stay: 240
    // Between these two the change is part of the story: its kind in Change.frag, and its seconds.
    readonly property var story: ({ BreathKatana: [1, 8], KatanaWater: [2, 8], WaterKintsugi: [3, 4] })

    property Slot front: slot0
    readonly property Slot back: front === slot0 ? slot1 : slot0
    readonly property string shown: front.style
    readonly property string next: back.style
    property real since: 0  // When the picture came, or began to change.
    property int kind: 0
    property real seconds: 2

    onStyleChanged: follow()
    onStylesChanged: follow()
    onMotionEnabledChanged: follow()
    onClockChanged: {
        if (next) {
            if (clock - since >= seconds - 0.0001) settle(back)
        } else if (style === "turns" && motionEnabled && styles.length > 1 && clock - since >= stay) {
            const coming = styles[(styles.indexOf(shown) + 1) % styles.length]
            const change = story[shown + coming] ?? [0, 2]
            // The glow runs along the katana right after the forge.
            begin(coming, change[0], change[1], coming === "Katana" ? change[1] - 7.5 : 0)
        }
    }

    // Show what the owner wants: at once if nothing moves, otherwise through a plain melt.
    function follow() {
        const wanted = style === "turns" ? styles[0] ?? "" : style
        if (!motionEnabled || !wanted || !shown) {
            front.style = wanted; front.from = 0
            settle(front)
        } else if (style !== "turns" && (wanted !== (next || shown) || next && kind)) {
            melt(wanted)
        }
    }
    function melt(wanted) {
        const done = next ? Math.min(1, (clock - since) / seconds) : 0
        const already = wanted === next ? done : next && wanted === shown ? 1 - done : 0
        // The picture that is not wanted goes. Of two such, the one that is seen less goes at once.
        if (next && (wanted === shown || wanted !== next && done > 0.5)) front = back
        if (wanted !== next) begin(wanted, 0, 2, 0)
        kind = 0; seconds = 2; since = clock - 2 * already
    }
    function begin(coming, how, time, start) {
        kind = how; seconds = time; since = clock
        back.style = coming; back.from = clock + start
    }
    function settle(slot) {
        front = slot
        back.style = ""
        since = clock
    }

    component Slot: Loader {
        id: slot
        property string style: ""
        property real from: 0
        anchors.fill: parent
        source: style ? style + ".qml" : ""
        readonly property real loop: item?.loopSeconds ?? 1
        Binding {
            target: slot.item; when: slot.item !== null; property: "clock"
            value: root.motionEnabled ? ((root.clock - slot.from) % slot.loop + slot.loop) % slot.loop
                : slot.item?.stillAt ?? 0
        }
        Binding { target: slot.item; when: slot.item !== null; property: "page"; value: root.page }
    }
    Slot { id: slot0; objectName: "titleArt0" }
    Slot { id: slot1; objectName: "titleArt1" }

    // They hide what they copy, so they must let go of it as soon as a change ends.
    component Copy: ShaderEffectSource { hideSource: true; visible: false }
    Copy { id: oldPicture; sourceItem: root.next ? root.front : null }
    Copy { id: newPicture; sourceItem: root.next ? root.back : null }

    // Both pictures are drawn into this one, only while one becomes the other.
    Loader {
        objectName: "titleChange"
        anchors.fill: parent
        active: root.next !== ""
        sourceComponent: ShaderEffect {
            readonly property var before: oldPicture
            readonly property var after: newPicture
            property real progress: Math.min(1, (root.clock - root.since) / root.seconds)
            property real kind: root.kind
            property real seconds: root.seconds
            readonly property size size: Qt.size(width, height)
            blending: false
            fragmentShader: "Change.frag.qsb"
        }
    }

    Timer {
        objectName: "titleClock"
        interval: 42; repeat: true; running: root.animating
        onTriggered: root.clock += interval / 1000
    }
}
