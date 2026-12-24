import QtQuick

Item {
    id: root
    property string pose: "sit"
    property string gait: "idle"
    property bool motionEnabled: true
    property bool active: true
    readonly property bool animating: motionEnabled && active && visible
    readonly property bool walking: gait === "walk" || gait === "trot" || gait === "run"
    readonly property bool trotting: gait === "trot"
    readonly property bool running: gait === "run"
    readonly property bool sniffing: gait === "sniff"
    readonly property bool sleeping: pose === "sleep" || pose === "sleepy"
    readonly property bool drooping: pose === "droop"
    readonly property bool alert: pose === "tilt" || pose === "stretch" || pose === "leap"
    readonly property int headTilt: sniffing ? 16 : pose === "tilt" ? -14
        : drooping ? 12 : walking ? (running ? 4 : 2) : 0
    readonly property real lift: pose === "leap" ? -12 : drooping ? 6 : 0
    readonly property int stepMs: running ? 190 : trotting ? 270 : 380
    readonly property real stepLift: running ? 5 : trotting ? 4 : 3
    readonly property string bubble: ({
        tilt: "?", stretch: "!", scroll: "review", wrench: "fix", gear: "CI",
        clock: "wait", leap: "merge", droop: "!", sleep: "z z", sleepy: "z", sit: ""
    })[pose] || ""
    property real bob: 0
    property real tailWave: 0
    property real sniffPulse: 0
    implicitWidth: 92
    implicitHeight: 86
    Accessible.ignored: true
    transform: Translate { y: root.lift + root.bob }

    SequentialAnimation on bob {
        running: root.animating
        loops: Animation.Infinite
        NumberAnimation {
            to: root.walking ? -root.stepLift / 3 : root.sleeping ? -1 : -1.2
            duration: root.walking ? root.stepMs / 2 : root.sleeping ? 1800 : 1200
            easing.type: Easing.InOutSine
        }
        NumberAnimation {
            to: 0
            duration: root.walking ? root.stepMs / 2 : root.sleeping ? 1800 : 1200
            easing.type: Easing.InOutSine
        }
    }

    SequentialAnimation on tailWave {
        running: root.animating && root.walking
        loops: Animation.Infinite
        NumberAnimation { to: 4; duration: root.stepMs; easing.type: Easing.InOutSine }
        NumberAnimation { to: -4; duration: root.stepMs; easing.type: Easing.InOutSine }
    }

    SequentialAnimation on sniffPulse {
        running: root.animating && root.sniffing
        loops: Animation.Infinite
        NumberAnimation { from: 0; to: 1; duration: 130; easing.type: Easing.InOutQuad }
        NumberAnimation { from: 1; to: 0; duration: 130; easing.type: Easing.InOutQuad }
    }

    Rectangle {
        x: 8; y: root.height - 6; width: root.width - 16; height: 4; radius: 2
        color: "#241A14"
    }

    Repeater {
        model: 9
        delegate: Rectangle {
            x: 10 + index * 2; y: 40 + index
            width: 30 - index * 2; height: 7; radius: 3.5
            color: index % 2 ? "#F4B183" : "#E8894A"
            transformOrigin: Item.Right
            readonly property real base: root.drooping ? 20 + index * 4
                : root.sleeping ? -40 + index * 9 : -68 + index * 12
            rotation: base + root.tailWave * (1 - index * 0.08)
            Behavior on rotation { NumberAnimation { duration: root.animating ? 160 : 0 } }
        }
    }

    Repeater {
        model: 4
        delegate: Rectangle {
            id: leg
            objectName: "homeKitsuneLeg" + index
            readonly property int baseX: [38, 45, 53, 60][index]
            readonly property int baseY: 58
            x: baseX; y: baseY
            width: 5; height: 9; radius: 2.5
            color: index < 2 ? "#D9773A" : "#E8894A"
            SequentialAnimation {
                running: root.animating && root.walking
                loops: Animation.Infinite
                PauseAnimation {
                    duration: index === 0 || index === 3 ? 0 : root.stepMs / 2
                }
                NumberAnimation {
                    target: leg; property: "y"; to: leg.baseY - root.stepLift
                    duration: root.stepMs / 2; easing.type: Easing.OutQuad
                }
                NumberAnimation {
                    target: leg; property: "y"; to: leg.baseY
                    duration: root.stepMs / 2; easing.type: Easing.InQuad
                }
            }
            Behavior on y {
                enabled: !root.walking
                NumberAnimation { duration: 160 }
            }
        }
    }

    Rectangle {
        id: body
        x: root.running ? 41 : 40; y: 48; width: 22; height: 20; radius: 10
        color: "#E8894A"
        rotation: root.running ? 4 : 0
        transformOrigin: Item.Bottom
        scale: root.pose === "stretch" ? 1.15 : 1
        Behavior on scale { NumberAnimation { duration: root.animating ? 200 : 0 } }
        Behavior on rotation { NumberAnimation { duration: root.animating ? 160 : 0 } }
    }
    Rectangle { x: 45; y: 53; width: 12; height: 12; radius: 6; color: "#F6E3C5" }

    Item {
        id: headGroup
        objectName: "homeKitsuneHead"
        x: 34
        y: 12 + (root.sniffing ? 3 + root.sniffPulse * 0.5 : root.running ? 2 : 0)
        width: 48; height: 42
        rotation: root.headTilt
        transformOrigin: Item.Bottom
        Behavior on rotation { NumberAnimation { duration: root.animating ? 180 : 0 } }
        Behavior on y { NumberAnimation { duration: root.animating ? 160 : 0 } }
        Rectangle { x: 0; y: 8; width: 34; height: 30; radius: 15; color: "#E8894A" }
        Rectangle {
            x: 0; y: 0; width: 14; height: 15; radius: 4; color: "#E8894A"
            rotation: -22 + (root.alert ? -6 : 0) + (root.sniffing ? 4 : 0)
        }
        Rectangle {
            x: 20; y: 0; width: 14; height: 15; radius: 4; color: "#E8894A"
            rotation: 22 + (root.alert ? 6 : 0) - (root.sniffing ? 4 : 0)
        }
        Rectangle {
            x: 2; y: 3; width: 7; height: 8; radius: 3; color: "#F6E3C5"; rotation: -22
        }
        Rectangle {
            x: 25; y: 3; width: 7; height: 8; radius: 3; color: "#F6E3C5"; rotation: 22
        }
        Rectangle {
            x: 6; y: 18; width: 5; height: 5; radius: 2.5; color: "#3A2A22"
            visible: !root.sleeping
        }
        Rectangle {
            x: 23; y: 18; width: 5; height: 5; radius: 2.5; color: "#3A2A22"
            visible: !root.sleeping
        }
        Rectangle {
            x: 6; y: 20; width: 6; height: 1.5; radius: 1; color: "#3A2A22"
            visible: root.sleeping
        }
        Rectangle {
            x: 22; y: 20; width: 6; height: 1.5; radius: 1; color: "#3A2A22"
            visible: root.sleeping
        }
        Rectangle { x: 14; y: 26; width: 10; height: 7; radius: 3; color: "#F6E3C5" }
        Rectangle {
            id: nose
            x: 17 + root.sniffPulse * 1.5; y: 26; width: 4; height: 3; radius: 1.5
            color: "#3A2A22"
            scale: 1 + root.sniffPulse * 0.15
        }
    }

    Rectangle {
        visible: root.bubble !== ""
        x: 68; y: 0
        width: bubbleText.implicitWidth + 12; height: 18; radius: 9
        color: "#17171A"; border.color: "#FF6B2C"; border.width: 1
        Text {
            id: bubbleText
            anchors.centerIn: parent
            text: root.bubble
            color: "#FF6B2C"
            font.family: "Consolas"; font.pixelSize: 12
        }
    }

    Repeater {
        model: 4
        delegate: Rectangle {
            visible: root.pose === "leap"
            x: 30 + index * 14; y: 6 + (index % 2) * 8
            width: 4; height: 4; radius: 1
            color: ["#FF6B2C", "#3FB950", "#F4B183", "#9C9CA3"][index]
        }
    }
}
