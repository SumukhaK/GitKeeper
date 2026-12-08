import QtQuick

Item {
    id: root
    property string pose: "sit"
    property bool motionEnabled: true
    property bool active: true
    property bool walking: false
    property bool sniffing: false
    readonly property bool animating: motionEnabled && active && visible
    readonly property bool sleeping: pose === "sleep" || pose === "sleepy"
    readonly property bool drooping: pose === "droop"
    readonly property bool alert: pose === "tilt" || pose === "stretch" || pose === "leap"
    readonly property int headTilt: sniffing ? 10 : pose === "tilt" ? -14 : drooping ? 12 : 0
    readonly property real lift: pose === "leap" ? -12 : drooping ? 6 : 0
    readonly property string bubble: ({
        tilt: "?", stretch: "!", scroll: "review", wrench: "fix", gear: "CI",
        clock: "wait", leap: "merge", droop: "!", sleep: "z z", sleepy: "z", sit: ""
    })[pose] || ""
    implicitWidth: 92
    implicitHeight: 86
    Accessible.ignored: true
    property real bob: 0
    transform: Translate { y: root.lift + root.bob }

    SequentialAnimation on bob {
        running: root.animating
        loops: Animation.Infinite
        NumberAnimation {
            to: -3; duration: root.sleeping ? 1800 : root.walking ? 420 : 1100; easing.type: Easing.InOutSine
        }
        NumberAnimation {
            to: 0; duration: root.sleeping ? 1800 : root.walking ? 420 : 1100; easing.type: Easing.InOutSine
        }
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
            rotation: root.drooping ? 20 + index * 4
                : root.sleeping ? -40 + index * 9 : -68 + index * 12
            Behavior on rotation { NumberAnimation { duration: root.animating ? 200 : 0 } }
        }
    }

    Rectangle {
        id: body
        x: 40; y: 48; width: 22; height: 20; radius: 10; color: "#E8894A"
        scale: root.pose === "stretch" ? 1.15 : 1
        Behavior on scale { NumberAnimation { duration: root.animating ? 200 : 0 } }
    }
    Rectangle { x: 45; y: 53; width: 12; height: 12; radius: 6; color: "#F6E3C5" }
    Rectangle { x: 38; y: 62; width: 9; height: 6; radius: 3; color: "#3A2A22" }
    Rectangle { x: 55; y: 62; width: 9; height: 6; radius: 3; color: "#3A2A22" }

    Rectangle {
        id: head
        x: 34; y: 20; width: 34; height: 30; radius: 15; color: "#E8894A"
        rotation: root.headTilt
        transformOrigin: Item.Bottom
        Behavior on rotation { NumberAnimation { duration: root.animating ? 200 : 0 } }
    }
    Rectangle {
        x: 34; y: 12; width: 14; height: 15; radius: 4; color: "#E8894A"
        rotation: -22 + (root.alert ? -6 : 0)
    }
    Rectangle {
        x: 54; y: 12; width: 14; height: 15; radius: 4; color: "#E8894A"
        rotation: 22 + (root.alert ? 6 : 0)
    }
    Rectangle { x: 36; y: 15; width: 7; height: 8; radius: 3; color: "#F6E3C5"; rotation: -22 }
    Rectangle { x: 59; y: 15; width: 7; height: 8; radius: 3; color: "#F6E3C5"; rotation: 22 }

    Rectangle {
        x: 40; y: 30; width: 5; height: 5; radius: 2.5; color: "#3A2A22"
        visible: !root.sleeping
    }
    Rectangle {
        x: 57; y: 30; width: 5; height: 5; radius: 2.5; color: "#3A2A22"
        visible: !root.sleeping
    }
    Rectangle {
        x: 40; y: 32; width: 6; height: 1.5; radius: 1; color: "#3A2A22"
        visible: root.sleeping
    }
    Rectangle {
        x: 56; y: 32; width: 6; height: 1.5; radius: 1; color: "#3A2A22"
        visible: root.sleeping
    }
    Rectangle { x: 48; y: 38; width: 10; height: 7; radius: 3; color: "#F6E3C5" }
    Rectangle { x: 51; y: 38; width: 4; height: 3; radius: 1.5; color: "#3A2A22" }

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
            font.family: "Consolas"; font.pixelSize: 9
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
