import QtQuick

// The mark before a card's name: filled when the owner should act, hollow at rest, and a
// turning ring while a model works.
Item {
    id: root
    property string name: ""
    property string mood: "none"  // working, needsYou, problem, ready, waiting or none
    readonly property bool working: mood === "working"
    readonly property bool filled: mood === "needsYou" || mood === "problem" || mood === "ready"
    readonly property color tint: mood === "needsYou" ? theme.needsYou
        : mood === "problem" ? theme.problem : mood === "ready" ? theme.ready
        : mood === "waiting" ? theme.waiting : theme.controlLine
    property bool motionEnabled: true
    implicitWidth: 18; implicitHeight: 18
    Theme { id: theme }

    Rectangle {
        objectName: root.name + "Dot"
        anchors.fill: parent
        visible: !root.working
        radius: width / 2
        color: root.filled ? root.tint : "transparent"
        border.width: 2; border.color: root.tint
        Text {
            objectName: root.name + "Alert"
            anchors.centerIn: parent
            visible: root.mood === "problem"
            text: "!"; color: theme.canvas
            font.family: theme.sans; font.weight: Font.Bold
            font.pixelSize: Math.round(root.height * 0.72)
        }
    }
    Canvas {
        objectName: root.name + "Ring"
        anchors.fill: parent
        visible: root.working
        onPaint: {
            var ctx = getContext("2d"), half = width / 2
            ctx.reset()
            ctx.lineWidth = 2
            ctx.strokeStyle = theme.buttonLine
            ctx.beginPath(); ctx.arc(half, half, half - 1, 0, 2 * Math.PI); ctx.stroke()
            ctx.strokeStyle = theme.pass
            ctx.beginPath(); ctx.arc(half, half, half - 1, -Math.PI / 2, 0); ctx.stroke()
        }
        RotationAnimation on rotation {
            objectName: root.name + "Spin"
            running: root.working && root.motionEnabled && root.visible
            from: 0; to: 360; duration: 1100; loops: Animation.Infinite
        }
    }
}
