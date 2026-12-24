import QtQuick

// The dot before a card's name. It is a turning ring while a model works.
Item {
    id: root
    property string name: ""
    property bool working: false
    property color dotColor: theme.muted
    property bool motionEnabled: true
    implicitWidth: 18; implicitHeight: 18
    Theme { id: theme }

    Rectangle {
        objectName: root.name + "Dot"
        anchors.fill: parent
        visible: !root.working
        radius: width / 2
        color: root.dotColor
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
