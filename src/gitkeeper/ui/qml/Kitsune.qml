import QtQuick
import QtQuick.Shapes
import "KitsuneGait.js" as Gait

Item {
    id: root

    property string pose: "walk"
    property int facing: 1
    property bool moving: true
    property bool motionEnabled: true
    property bool active: true
    property real phase: 0
    property real eyelid: 1
    property real earAngle: 0
    readonly property var gait: Gait.gaits[pose]
    readonly property real crouch: pose === "run" ? 4 : 0
    readonly property bool animating: motionEnabled && active && visible
        && root.Window.visibility !== Window.Minimized && root.Window.visibility !== Window.Hidden
    implicitWidth: 96; implicitHeight: 86
    Accessible.ignored: true

    component Ink: Shape {
        id: ink
        property string d
        property color ink: "#E8894A"
        width: 96; height: 86
        preferredRendererType: Shape.GeometryRenderer
        ShapePath {
            fillColor: ink.ink; strokeColor: "transparent"
            PathSvg { path: ink.d }
        }
    }
    component Oval: Shape {
        id: oval
        property real cx; property real cy; property real rx; property real ry
        property color ink: "#E8894A"
        width: 96; height: 86
        preferredRendererType: Shape.GeometryRenderer
        ShapePath {
            fillColor: oval.ink; strokeColor: "transparent"
            PathSvg {
                path: "M " + (oval.cx - oval.rx) + " " + oval.cy
                    + " a " + oval.rx + " " + oval.ry + " 0 1 0 " + (2 * oval.rx) + " 0"
                    + " a " + oval.rx + " " + oval.ry + " 0 1 0 " + (-2 * oval.rx) + " 0 Z"
            }
        }
    }
    component Leg: Item {
        id: leg
        property real phaseOffset: 0
        property real hipX: 0; property real hipY: 0
        property int bend: 1
        property color ink: "#E8894A"
        readonly property var foot: Gait.paw(root.phase + phaseOffset,
            root.gait.stride, root.gait.lift, root.gait.duty)
        readonly property real pawX: foot.x
        readonly property real pawY: 77 - hipY - root.crouch + foot.y
        readonly property real pawDistance: Math.sqrt(pawX * pawX + pawY * pawY)
        readonly property var angles: Gait.joints(0, 0, pawX, pawY, bend)
        x: hipX; y: hipY + root.crouch; rotation: angles.hip
        Ink {
            ink: leg.ink
            d: leg.hipX === 27 ? "M-6.5-5C-8 4-3.6 9-2.4 13.0L2.6 13.0C5.4 8 7.4 1 5.5-5Z"
                : "M-4.6-5C-4.8 4-2.8 9-2.3 13.0L2.3 13.0C3.4 8 4.8 3 4.4-5Z"
        }
        Item {
            y: 12; rotation: leg.angles.knee
            Ink { ink: leg.ink; d: "M-2.5-1.5L-1.8 12.5L1.8 12.5L2.5-1.5Z" }
            Ink { ink: "#5A3B2C"; d: "M-2.1 5L-1.8 12.5L1.8 12.5L2.1 5Z" }
            Item {
                y: 12.5; rotation: -leg.angles.hip - leg.angles.knee
                Ink { ink: "#5A3B2C"; d: "M-2.6-1.4C-2.8 2.4-1 2.4 1.4 2.4L5 2.4C6.2 1 4.6-.8 2-1.6Z" }
            }
        }
    }
    component TailPart: Item {
        id: tail
        property int segment: 0
        property real cx: -5.5; property real rx: 8.5; property real ry: 8
        property bool tip: false
        rotation: Math.sin((root.phase * 2 - segment * 0.12) * Math.PI * 2)
            * (root.pose === "run" ? 7 : 5)
        Oval { visible: !tail.tip; cx: tail.cx; rx: tail.rx; ry: tail.ry; ink: tail.segment >= 4 ? "#F6E3C5" : "#E8894A" }
        Ink { visible: tail.tip; ink: "#F6E3C5"; d: "M2-5.6C-5-5.6-12-3-17 1-11 4-4 5.4 2 5.2Z" }
    }

    NumberAnimation on phase {
        running: root.animating && root.moving
        loops: Animation.Infinite; from: 0; to: 1
        duration: root.gait.duration * 1000; easing.type: Easing.Linear
    }
    SequentialAnimation on eyelid {
        id: blink
        objectName: "kitsuneBlink"
        running: root.animating; loops: Animation.Infinite
        PauseAnimation { duration: 4700 }
        NumberAnimation { to: 0.08; duration: 90 }
        NumberAnimation { to: 1; duration: 130 }
    }
    SequentialAnimation on earAngle {
        id: earFlick
        objectName: "kitsuneEarFlick"
        running: root.animating; loops: Animation.Infinite
        PauseAnimation { duration: 5500 }
        NumberAnimation { to: -16; duration: 120 }
        PauseAnimation { duration: 80 }
        NumberAnimation { to: 0; duration: 200 }
    }

    Item {
        width: 96; height: 86
        transform: Scale { objectName: "kitsuneMirror"; origin.x: 48; xScale: root.facing }
        Oval { cx: 46; cy: 79.5; rx: 32; ry: 2.2; ink: "#241A14" }
        Leg { objectName: "kitsuneLeg2"; hipX: 27; hipY: 54.5; phaseOffset: root.gait.phases[2]; ink: "#CF7238" }
        Leg { objectName: "kitsuneLeg3"; hipX: 61; hipY: 55; phaseOffset: root.gait.phases[3]; bend: -1; ink: "#CF7238" }
        Item {
            y: root.crouch
            TailPart {
                objectName: "kitsuneTail0"; x: 27; y: 47; cx: -5; rx: 8; ry: 4.2
                transform: Scale { xScale: 0.42 }
                TailPart {
                    objectName: "kitsuneTail1"; x: -7.4; y: 0.6; segment: 1; ry: 6.4
                    TailPart {
                        objectName: "kitsuneTail2"; x: -8.4; y: 0.6; segment: 2
                        TailPart {
                            objectName: "kitsuneTail3"; x: -8.4; y: 0.6; segment: 3; ry: 8.4
                            TailPart {
                                objectName: "kitsuneTail4"; x: -8.4; y: -0.6; segment: 4; cx: -5.25; rx: 8.25; ry: 7
                                TailPart { objectName: "kitsuneTail5"; x: -7.9; y: -0.6; segment: 5; tip: true }
                            }
                        }
                    }
                }
            }
            Ink { d: "M20 47C22 38 34 38.5 44 39.5 54 40 62 36 70 38 76 42 74 54 68 59.5 60 64 52 60.5 44 59 35 58.5 28 63 22 59 18 56 18.6 51 20 47Z" }
            Ink { ink: "#F6E3C5"; d: "M70 44C75 50 72 58 66.5 60.5 60 63.5 53 61 46 59.4 56 59 64 54 70 44Z" }
            Item {
                x: 55; y: 42
                Ink { ink: "#CF7238"; d: "M3-14L1-29Q8-27 12.5-17Z" }
                Ink { d: "M-8 6C-9-9 2-18 13-16.5 19-15.6 22-11 24-7L37-1.6Q39 .6 36.4 2.6C30 6 25 8 19 9.5 10 12 0 13-8 6Z" }
                Ink { ink: "#F6E3C5"; d: "M22-.5L37-.8Q38.6 1 36.2 2.6C30 6 25 8 19 9.5 12 11.4 5 12.2-1 10 8 9 15 5 22-.5Z" }
                Oval { cx: 36.8; cy: -0.6; rx: 2.3; ry: 2.3; ink: "#3A2A22" }
                Item {
                    transform: Rotation { origin.x: -4; origin.y: -12; angle: root.earAngle }
                    Ink { d: "M-4-12L-7.5-30Q2-27 7-15.5Z" }
                    Ink { ink: "#F6E3C5"; d: "M-2.6-14.5L-5-25.5Q1-23 4-15.5Z" }
                }
                Oval {
                    cx: 16.9; cy: -6.5; rx: 2.3; ry: 2.9; ink: "#3A2A22"
                    transform: Scale { origin.x: 16.9; origin.y: -6.5; yScale: root.eyelid }
                }
            }
        }
        Leg { objectName: "kitsuneLeg0"; hipX: 27; hipY: 54.5; phaseOffset: root.gait.phases[0] }
        Leg { objectName: "kitsuneLeg1"; hipX: 61; hipY: 55; phaseOffset: root.gait.phases[1]; bend: -1 }
    }
}
