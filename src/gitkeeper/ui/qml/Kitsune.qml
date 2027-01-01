import QtQuick
import QtQuick.Shapes
import "KitsuneGait.js" as Gait
import "KitsuneTail.js" as Tail

Item {
    id: root

    property string pose: "walk"
    property int facing: 1
    property bool moving: true
    property bool motionEnabled: true
    property bool active: true
    property bool externalClock: false
    property bool puffing: true; property real puffProgress: 0.5; property real poseProgress: 0
    property real phase: 0
    property real travelTilt: 0; property real headTilt: 0; property real tailRootAngle: 0
    readonly property bool leaning: crouching || effectivePose === "trot"
    // Each of the six has a mark on her head as well, so that nobody has to know her by colour alone.
    property int colour: 0
    property real waking: 0 // 1 with her head up from her sleep and her eyes open
    // Her fur, and the marks on it. Every other tone comes from these two.
    readonly property var coats: [["#E8894A", "#CF7238"], ["#A9B7C6", "#718295"], ["#9DB98A", "#66835B"],
        ["#D99A9E", "#A9636C"], ["#D8B36A", "#9C773D"], ["#B3A3D7", "#796A9E"]]
    readonly property int coat: Math.max(0, colour) % coats.length
    readonly property color fur: coats[coat][0]
    readonly property color furDark: coats[coat][1]
    readonly property color furShade: shaded(0.8) // below, away from the light
    readonly property color farFur: shaded(0.72) // on her other side
    readonly property color farShade: shaded(0.5) // that side from below, and the lines within her
    readonly property color furRim: Qt.tint(Qt.lighter(fur, 1.25), "#73FFD27A") // warm light along her upper edge
    readonly property color cream: "#F6E3C5"
    readonly property color sock: "#5A3B2C"
    readonly property color ink: "#3A2A22"
    function shaded(light) { return Qt.hsva(fur.hsvHue, Math.min(1, fur.hsvSaturation * (1.5 - light / 2)), fur.hsvValue * light, 1) }
    // All her tails move alike, so they share one outline.
    readonly property var tailShape: Tail.shape(standing ? Tail.full : Tail.raised, jumping ? 2 : stretching ? 5 : 0,
        gaitPose ? (pose === "run" ? 7 : 5) : teapot ? 7 : celebrating || perching ? 3 : 0, gaitPose ? 0.12 : 0.08,
        gaitPose ? phase * 2 % 1 : celebrating || perching || teapot ? phase : 0)
    readonly property var hangingShape: perching ? Tail.shape(Tail.hanging, 0, 4, 0.08, phase) : null
    readonly property var curledShape: effectivePose === "sleep" ? Tail.shape(Tail.curled, 0, 0, 0, 0) : null
    property int tails: 1
    readonly property int tailCount: Math.max(1, Math.min(9, tails))
    // Milliseconds into the eight seconds in which she opens her tails and folds them again.
    property int celebration: 5000
    property bool growing: false // the show is for her newest tail, and only that one is new
    readonly property bool kyuubi: tailCount === 9
    property real bow: 0 // 1 with her head down and her eyes closed
    property real eyelid: 1
    property real earAngle: 0
    readonly property var poses: ["walk", "run", "trot", "jump", "crouch", "stretch", "sit", "perch", "yawn", "sleep", "celebrate", "teapot"]
    readonly property string effectivePose: poses.indexOf(pose) < 0 ? "sit" : pose
    readonly property bool gaitPose: effectivePose === "walk" || effectivePose === "run" || effectivePose === "trot"
    readonly property bool teapot: effectivePose === "teapot"
    readonly property bool jumping: effectivePose === "jump"
    readonly property bool stretching: effectivePose === "stretch"
    readonly property bool crouching: effectivePose === "crouch"
    readonly property bool perching: effectivePose === "perch" || effectivePose === "yawn"
    readonly property bool celebrating: effectivePose === "celebrate"
    readonly property bool standing: gaitPose || jumping || stretching || crouching
    readonly property var gait: Gait.gaits[effectivePose] || Gait.gaits.walk
    readonly property real crouch: effectivePose === "run" ? 4 : effectivePose === "trot" ? 1 : 0
    readonly property real poseEarAngle: crouching ? 12 : celebrating ? 8 : effectivePose === "yawn" ? -8
        : stretching && poseProgress < 0.5 ? -12 : 0
    readonly property bool animating: motionEnabled && active && visible
        && root.Window.visibility !== Window.Minimized && root.Window.visibility !== Window.Hidden
    implicitWidth: 96; implicitHeight: 86
    Accessible.ignored: true

    component Ink: Shape {
        id: ink
        property string d
        property color ink: root.fur
        property color stroke: "transparent"
        property real strokeWidth: 1
        property alias gradient: outline.fillGradient
        width: 96; height: 86
        preferredRendererType: Shape.GeometryRenderer
        ShapePath {
            id: outline
            fillColor: ink.ink; strokeColor: ink.stroke; strokeWidth: ink.strokeWidth
            capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
            PathSvg { path: ink.d }
        }
    }
    component Oval: Shape {
        id: oval
        property real cx; property real cy; property real rx; property real ry
        property color ink: root.fur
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
    // Fur with the light above it, from `lit` to `dim`.
    component Fur: Ink {
        id: hair
        property bool far: false // on her other side, away from the light
        property color light: far ? root.farFur : root.fur; property color shade: far ? root.farShade : root.furShade
        property real lit: 30; property real dim: 68
        gradient: LinearGradient {
            x1: 0; x2: 0; y1: hair.lit; y2: hair.dim
            GradientStop { position: 0; color: hair.light }
            GradientStop { position: 1; color: hair.shade }
        }
    }
    component Rim: Shape { // a thin line of light, and its glow on the fur below it
        property string d
        width: 96; height: 86
        preferredRendererType: Shape.GeometryRenderer
        ShapePath {
            fillColor: "transparent"; strokeColor: Qt.alpha(root.furRim, 0.17); strokeWidth: 3.4; capStyle: ShapePath.FlatCap
            PathSvg { path: d }
        }
        ShapePath {
            fillColor: "transparent"; strokeColor: root.furRim; strokeWidth: 1.25; capStyle: ShapePath.RoundCap
            PathSvg { path: d }
        }
    }
    component Mark: Ink {
        property int coat; objectName: "kitsuneIdentity" + coat; visible: root.coat === coat
    }
    component Leg: Item {
        id: leg
        property real phaseOffset: 0
        property real hipX: 0; property real hipY: 0
        property int bend: 1
        property bool far: false
        property bool fixed: false
        property real fixedHip: 0; property real fixedKnee: 0; property real fixedPaw: 0
        readonly property var foot: Gait.paw(root.phase + phaseOffset,
            root.gait.stride, root.gait.lift, root.gait.duty)
        readonly property real pawX: foot.x
        readonly property real pawY: 77 - hipY - root.crouch + foot.y
        readonly property real pawDistance: Math.sqrt(pawX * pawX + pawY * pawY)
        readonly property var angles: Gait.joints(0, 0, pawX, pawY, bend)
        x: hipX; y: hipY; rotation: fixed ? fixedHip : angles.hip
        readonly property bool hind: hipX === 27
        Fur {
            far: leg.far; lit: -25; dim: 14
            d: leg.hind ? "M-6.4-6C-6-13.5 7-13.5 7.6-5C8 2 5 7.6 2.9 13L-2.7 13C-3.2 8.4-6.8 3-6.4-6Z"
                : "M-5-6C-4.6-10.5 3.6-10.5 4-5C4.2 2 3.2 7.6 2.5 13L-2.3 13C-2.5 8-4.8 2.4-5-6Z"
        }
        Item {
            y: 12; rotation: leg.fixed ? leg.fixedKnee : leg.angles.knee
            Ink { // her dark socks; the hind ones bend back at the hock
                ink: root.sock
                d: leg.hind ? "M-2.9 .6L-1.9-3.4-.7-.6.6-4.2 1.5-1 2.5-2.6 2.8 .6C2.4 3.4 .7 5 .9 6.6 1.2 8.6 1.8 10.4 1.8 12.6L-2 12.6C-2.2 10-3.9 7.6-3.9 5.6-3.8 4-2.9 2.6-2.9 .6Z"
                    : "M-2.4 .4L-1.6-3.2-.5-.6.6-4.2 1.4-1 2.2-2.6 2.5 .4C2.3 5 1.7 8.6 1.7 12.6L-1.8 12.6C-1.9 8.6-2.3 5-2.4 .4Z"
            }
            Item {
                y: 12.5; rotation: leg.fixed ? leg.fixedPaw : -leg.angles.hip - leg.angles.knee
                Ink { ink: root.sock; d: "M-2.3-1.4C-2.6 2.4-1 2.4 1.2 2.4L4.2 2.4C5.5 1 4.1-1 1.8-1.6Z" }
            }
        }
    }
    component Line: ShapePath { property alias d: way.path; fillColor: "transparent"; strokeColor: "transparent"; PathSvg { id: way } }
    component FullTail: Shape {
        id: full
        property var shape: root.tailShape
        property bool far: false
        property real lit: -9; property real dim: 16
        readonly property point tip: shape ? shape.tip : Qt.point(0, 0)
        readonly property var drawn: shape && visible ? shape : { fur: "", cream: "", shade: "", rim: "" }
        objectName: "kitsuneTail"
        width: 96; height: 86
        preferredRendererType: Shape.GeometryRenderer
        Line {
            d: full.drawn.fur; fillColor: root.fur // without a colour of its own the gradient is left out
            fillGradient: LinearGradient {
                x1: 0; x2: 0; y1: full.lit; y2: full.dim
                GradientStop { position: 0; color: full.far ? root.farFur : root.fur }
                GradientStop { position: 1; color: full.far ? root.farShade : root.furShade }
            }
        }
        Line { d: full.drawn.cream; fillColor: full.far ? "#DCC3A2" : root.cream }
        Line { d: full.drawn.shade; fillColor: Qt.alpha(root.farShade, 0.34) }
        Line { d: full.far ? "" : full.drawn.rim; strokeColor: root.furRim; strokeWidth: 1.25 }
    }
    // Her other tails, fanned out behind the one that every pose draws itself.
    component MoreTails: Item {
        id: more
        property real from: 0; property real spread: 0; property real most: 9; property var shape: root.tailShape
        readonly property real gap: Math.min(most, spread / Math.max(1, root.tailCount - 1))
        Repeater {
            model: more.visible ? root.tailCount - 1 : 0
            Item {
                required property int index
                objectName: "kitsuneMoreTail"; z: -index; rotation: more.from + more.gap * (index + 1)
                FullTail { far: index % 2 === 0; shape: more.shape }
            }
        }
    }
    component Head: Item {
        id: head
        property bool happy: false
        property bool yawning: false
        property bool sleeping: false
        Fur { far: true; lit: -24; dim: -12; d: "M7.6-14.6C9-19 11.4-22 14.2-24.2 15.4-20.6 15.6-16 14.8-11.6Z" }
        Ink { ink: "#C9AE8C"; d: "M14-21.6C14.8-18.6 14.8-15.6 14.2-12.4L11.8-13.8C12-16.6 12.6-19.2 14-21.6Z" }
        Fur { // skull and muzzle
            lit: -16; dim: 12
            d: "M-4.4 4C-5-4-3-10 2-13.4 5-15.6 9.4-16 12.8-14 16.6-11.8 17.4-8.2 19.2-5.4L24-1.6C25.4-.4 24.8 1.4 22.8 2.4 17 4.4 10 7 4 8 0 8.4-4 7.4-4.4 4Z"
        }
        Item {
            visible: head.yawning
            Ink { ink: "#7A2E2A"; d: "M8 1L23 .8L18.4 10.4L8 5.6Z" }
            Ink {
                ink: root.cream; d: "M4 2.4C10 3.6 16 3.2 21.4 2.4 22.4 3.8 21 5 19 5.4 13 7 7 7.6 2 6Z"
                transform: Rotation { origin.x: 6; origin.y: 3; angle: 25 }
            }
        }
        Ink { // cheek, with its tufts, and lip
            ink: root.cream
            d: head.yawning ? "M23.4-.2C17-.6 14-3.4 8.4-3.6 4-3.8 1-1.8-2.4 1.6L1.4 1.2-.4 4 3.4 3C9 3.4 17 2.6 23.6 1.6Z"
                : "M23.4-.2C17-.6 14-3.4 8.4-3.6 4-3.8 1-1.8-2.4 1.6L1.4 1.4-.6 4.4 3.6 3.8 3.4 6.4 7.4 5.2C13 6 20 4.8 22.8 2.6 24.2 1.6 24.4 .6 23.4-.2Z"
        }
        Ink { ink: root.ink; d: "M22.2-2C24-3 26-1.4 25.7 .2 25.4 1.8 23.6 1.8 22.9 .4Z" } // nose
        Item {
            transform: Rotation { origin.x: 2; origin.y: -10; angle: root.earAngle + root.poseEarAngle }
            Fur { lit: -14; dim: -25; shade: root.farShade; d: "M-2.6-7C-2.4-14 .2-20.6 3.8-25.2 7-21.8 8.8-17.4 9-12.4 5-10 1-7.4-2.6-7Z" }
            Ink { ink: root.cream; d: "M4-22.4C6.4-19.4 7.6-16.4 7.6-13 5.6-12 4-10.8 2.6-9.2 1.2-13.4 2-18.4 4-22.4Z" }
            Mark { coat: 1; ink: "#4A3A34"; d: "M-.2-18.6C.8-21 2.2-23.2 3.8-25.2 5.8-23 7.2-20.6 8-18 5.4-20 2.6-20-.2-18.6Z" }
            Mark { coat: 5; ink: root.cream; d: "M-.2-18.6C.8-21 2.2-23.2 3.8-25.2 5.8-23 7.2-20.6 8-18 5.4-20 2.6-20-.2-18.6Z" }
        }
        Mark { coat: 2; ink: root.furDark; d: "M7.4-6.4C8-10.4 14-11.8 16.8-8.8 18.6-6.4 17-3 13.8-2.6 10-2.2 7-3.4 7.4-6.4Z" }
        Mark { coat: 3; ink: root.cream; d: "M7.6-15C12-15.8 16-12.6 17.6-8.6 18.6-6.2 21-3.8 23-2.4 18.6-2.4 15.6-4.8 14.4-8.4 13.2-11.6 11-13.6 7.6-15Z" }
        Mark { coat: 4; ink: root.furDark; d: "M-3.4-5.4L5.4-4.9 5.2-3.3-3.8-3.6ZM-3.8-1.4L3.4-1.5 3 .2-4 .6Z" }
        Rim { d: "M8.6-15.2C13.6-15 16.4-11.6 18-7.6 18.8-5.8 20.4-4.4 22-3.2" }
        Item {
            visible: !head.yawning && !head.sleeping && !head.happy
            transform: Scale { origin.y: -6; yScale: Math.min(root.eyelid, 1 - 0.92 * root.bow) }
            Ink { ink: root.ink; d: "M10.2-6.8C11.4-8.8 14-8.8 15-6.4L15.6-4.6C13.8-3.4 11.2-4 10.2-6.8Z" }
            Oval { cx: 13.4; cy: -6.9; rx: 0.6; ry: 0.6; ink: root.cream }
        }
        Ink {
            objectName: "kitsuneMark"
            visible: root.kyuubi; ink: "#F2B544"; d: "M10.2-11.6L12.6-15L15-11.6L12.6-8.4Z"
            opacity: root.celebrating && root.growing ? Math.max(0, Math.min(1, (root.celebration - 3600) / 900)) : 1
        }
        Ink { // closed eyes, and her smile
            ink: "transparent"; stroke: root.ink; strokeWidth: head.yawning || head.sleeping || head.happy ? 1.4 : 1.1
            d: head.yawning ? "M10.4-5.4Q12.8-3.6 15.2-5.8" : head.happy ? "M10.2-4.8Q12.8-8.6 15.4-5.2M15 1.2Q18.4 4.2 22.6 2"
                : head.sleeping ? "M10.4-5.8Q12.8-3.8 15.2-6M17 1.6Q19.6 3.2 22.4 2.4" : "M16.4 1.4Q19.4 3.4 22.6 2.2"
        }
        Item {
            visible: head.yawning && root.puffing; x: -34; y: -41
            opacity: 1 - root.puffProgress
            transform: [
                Rotation { origin.x: 56; origin.y: 45; angle: 6 },
                Scale { origin.x: 56; origin.y: 45; xScale: 0.35 + root.puffProgress * 0.65; yScale: 0.35 + root.puffProgress * 0.65 }
            ]
            Ink { ink: "#E4633F"; d: "M56 45c7-9 16-9 21-14-1 6 4 7 10 5-4 4-3 7 4 9-8 1-8 4-5 9-6-3-10-1-11 4-4-6-12-6-19-13z" }
            Ink { ink: "#F2B544"; d: "M58 45c6-5 11-5 16-8 0 4 3 5 6 4-2 3-1 4 2 5-5 1-5 3-4 5-4-2-6-1-7 2-3-4-8-4-13-8z" }
            Ink { ink: "#FBE9B0"; d: "M59 45c4-2 7-3 10-4 0 3 2 3 4 3-2 2-2 3-1 4-4-1-9 0-13-3z" }
        }
    }
    component SittingBody: Item {
        Fur { far: true; lit: 50; dim: 70; d: "M55 50L63.4 50C63 58 62 66 62 74L57.6 74Z" }
        Ink { ink: root.sock; d: "M57.2 64L58.4 61 59.6 63.4 61 60.4 62.6 63.4C62 67 61.8 70 62 73.2 64.4 73.2 65.8 74.6 65.4 76.4L57.6 76.4Z" }
        Ink { ink: root.cream; d: "M44 56L52 56L54 75.6L40 75.6Z" }
        Fur { // neck, back and haunch, down to her near foreleg
            d: "M27.4 66C27.4 55 31 46.4 37.4 41.4 42.6 37.6 46 36 47.6 31.6L45.6 31.4C48.6 28 48.6 24 50 20L65 29C64.4 34 68 42 65.6 48 64 52 60 54 57.4 57.4 56.4 62 57 66 57.2 70L52.4 70C51.4 65.4 49.6 61 47.6 57.4 49 65 47 71 42.4 76.4L33 76.4C29.4 75.4 27.4 71.4 27.4 66Z"
        }
        Ink { ink: root.cream; d: "M55.4 32C54 36 55 38.6 56.4 41.4 58.4 46 58.6 51 56 57.4 60 55.6 62.8 54 64.4 50.4L65 51.4C66.4 49 67.2 46.6 67 44L68.8 44.6C67.6 40.6 65.6 37 66 31Z" }
        Ink { ink: Qt.alpha(root.farShade, 0.25); d: "M56 33C59 35.6 63 35.6 66 32.4L66 37C62 38.6 58 37.4 55.2 36Z" }
        Rim { d: "M28.2 61C28.8 53 32 46.4 38 42 42.6 38.8 46.4 36.8 48.2 32.2M48 29.6C49 27 49.4 25 49.8 23" }
        Ink { ink: "transparent"; stroke: root.farShade; strokeWidth: 1.2; d: "M33.6 58C38 52.4 46 55 46.8 62.4 47.2 67.4 44.6 71.4 41 73.4M49.6 50C49.4 53 48.6 55 47.4 56.8" }
        Ink { ink: root.sock; d: "M52 68L53 63.4 54.2 66 55.6 62 57 66.4C57 69.6 57.2 72 57.6 74 60 74 61.6 75.4 61.2 77.4L53.8 77.4C53.4 74 52.8 71 52 68Z" }
        Ink { ink: root.sock; d: "M38.4 73.6L41.4 74.2 40.4 72.8C44 72.8 47.4 73 48.8 74.6 49.8 75.8 49.6 77.4 48.4 77.4L33.6 77.4C34.4 75.4 36 74.2 38.4 73.6Z" }
    }

    NumberAnimation on phase {
        running: root.animating && !root.externalClock
            && ((root.moving && root.gaitPose) || root.effectivePose === "perch" || root.effectivePose === "yawn")
        loops: Animation.Infinite; from: 0; to: 1
        duration: root.gaitPose ? root.gait.duration * 1000 : 3600; easing.type: Easing.Linear
    }
    SequentialAnimation on eyelid {
        id: blink
        objectName: "kitsuneBlink"
        running: root.animating && !root.externalClock; loops: Animation.Infinite
        PauseAnimation { duration: 4700 }
        NumberAnimation { to: 0.08; duration: 90 }
        NumberAnimation { to: 1; duration: 130 }
    }
    SequentialAnimation on earAngle {
        id: earFlick
        objectName: "kitsuneEarFlick"
        running: root.animating && !root.externalClock && !root.leaning && !root.stretching && root.effectivePose !== "yawn"
        loops: Animation.Infinite
        PauseAnimation { duration: 5500 }
        NumberAnimation { to: -16; duration: 120 }
        PauseAnimation { duration: 80 }
        NumberAnimation { to: 0; duration: 200 }
    }

    Item {
        width: 96; height: 86
        transform: Scale { objectName: "kitsuneMirror"; origin.x: 48; xScale: root.facing }
        Ink { // while she climbs, a dark haze keeps the letters away from her paws
            objectName: "kitsuneHaze"
            visible: root.effectivePose === "trot"
            transform: Scale { origin.y: 72; yScale: 0.5 }
            d: "M4 72A42 42 0 1 0 88 72A42 42 0 1 0 4 72Z"
            gradient: RadialGradient {
                centerX: 46; centerY: 72; centerRadius: 42; focalX: 46; focalY: 72
                GradientStop { position: 0; color: "#E60E0E0D" }
                GradientStop { position: 0.55; color: "#B30E0E0D" }
                GradientStop { position: 1; color: "#000E0E0D" }
            }
        }
        Oval { visible: !["perch", "yawn", "trot"].includes(root.effectivePose); cx: 46; cy: 79.5; rx: 32; ry: 2.2; ink: "#241A14" }
        Item {
            visible: root.standing || root.effectivePose === "sit" || root.teapot
            y: root.crouch + (root.jumping ? -3 : root.stretching ? -7 : 0)
            transform: Rotation { origin.x: root.leaning ? 27 : 0; origin.y: root.leaning ? 55 : 0
                angle: root.jumping ? -13 : root.stretching ? 11 : root.crouching ? 6 : root.travelTilt }
            Leg {
                objectName: "kitsuneLeg2"; visible: root.standing; hipX: 27; hipY: 54.5; phaseOffset: root.gait.phases[2]; far: true
                fixed: root.jumping || root.stretching || root.crouching; fixedHip: root.jumping ? 48 : root.crouching ? 39 : 4; fixedKnee: root.jumping ? -18 : root.crouching ? -24 : -10; fixedPaw: root.jumping ? 10 : root.crouching ? 8 : 0
            }
            Leg {
                objectName: "kitsuneLeg3"; visible: root.standing; hipX: 61; hipY: 55; phaseOffset: root.gait.phases[3]; bend: -1; far: true
                fixed: root.jumping || root.stretching || root.crouching; fixedHip: root.jumping ? -52 : root.crouching ? -61 : -58; fixedKnee: root.jumping ? 22 : root.crouching ? 21 : 12; fixedPaw: root.jumping ? 20 : root.crouching ? 12 : 44
            }
            Item {
                x: root.teapot ? 27 : root.effectivePose === "sit" ? 30 : 24; y: root.teapot ? 60 : root.effectivePose === "sit" ? 69 : 39
                rotation: (root.teapot ? 8 : root.effectivePose === "sit" ? 4 : root.crouching ? -12 : 9) + root.tailRootAngle
                MoreTails {
                    from: root.stretching ? -gap * root.tailCount : 0 // her rump is up: they open downwards
                    spread: root.effectivePose === "sit" ? 62 : 38; most: root.effectivePose === "sit" ? 16 : 9
                }
                FullTail {}
            }
            Fur {
                visible: root.standing
                d: "M18.6 46C19 37 26 32 33.6 31.2 40 30.6 46 32 51.6 31.2 54 30.8 56 30 57.4 28.8L56 28.6C60.6 27 63 23 64 18L78 31C77 36 77.4 41 75.4 46 72.4 52.6 67 56.4 60.4 56.6 54 56.6 48 53.4 41 52.6 37.6 52.8 35 55 32.6 58 28 62 22 60.6 20.4 57 18.4 53.4 18.4 50 18.6 46Z"
            }
            Ink { visible: root.standing; ink: root.cream; d: "M34.6 49.4C41 48 48 52.4 54 52.4L56 56C50 55.6 46 53.4 41 52.9 38 53 36 54 34 56Z" }
            Ink { visible: root.standing; ink: root.cream; d: "M68.4 35.6C66.6 40 68.6 43 67.4 46.4 66 50.4 63 54 60 56.6 66 56.6 70 54.6 72.2 51.2L73 52C74.8 49.4 76 46.8 76 44L77.6 44.6C77 40.6 77 37 78.4 34Z" }
            Rim { visible: root.standing; d: "M20.6 41.4C23 35.4 28.4 32.4 34 31.8 40 31.2 46 32.6 51.8 31.8 55 31.4 57.4 30.2 59 28.4M60.4 26.6C62.4 24.6 63.4 22.4 63.8 20" }
            Ink { visible: root.standing; ink: "transparent"; stroke: root.farShade; strokeWidth: 1.2; d: "M65.6 41C67 43.6 66.6 46.6 64.8 49" }
            Head {
                visible: root.standing; x: 68; y: 32
                sleeping: root.stretching && root.poseProgress < 0.5
                transform: Rotation { origin.x: 0; origin.y: 0
                    angle: (root.jumping ? 9 : root.stretching ? -16 : root.crouching ? 12 : 0) + root.headTilt + 12 * root.bow }
            }
            Leg {
                objectName: "kitsuneLeg0"; visible: root.standing; hipX: 27; hipY: 54.5; phaseOffset: root.gait.phases[0]
                fixed: root.jumping || root.stretching || root.crouching; fixedHip: root.jumping ? 58 : root.crouching ? 38 : 12; fixedKnee: root.jumping ? -22 : root.crouching ? -24 : -14; fixedPaw: root.jumping ? 10 : root.crouching ? -4 : -6
            }
            Leg {
                objectName: "kitsuneLeg1"; visible: root.standing; hipX: 61; hipY: 55; phaseOffset: root.gait.phases[1]; bend: -1
                fixed: root.jumping || root.stretching || root.crouching; fixedHip: root.jumping ? -64 : root.crouching ? -63 : -66; fixedKnee: root.jumping ? 20 : root.crouching ? 23 : 14; fixedPaw: root.jumping ? 20 : root.crouching ? 18 : 50
            }
        }
        Item {
            visible: root.effectivePose === "sit"
            SittingBody {}
            Head { x: 53.4; y: 27.8; rotation: 12 * root.bow }
        }
        Item {
            objectName: "kitsuneTeapot"
            visible: root.teapot
            Ink { ink: "transparent"; stroke: "#6A665E"; strokeWidth: 6; d: "M31 44C13 38 12 62 31 61" }
            Ink { ink: "#4B4944"; d: "M66 43C77 42 79 32 88 31L91 37C82 39 82 53 69 55Z" }
            Ink { ink: "#4B4944"; d: "M29 39C25 48 27 67 39 72C49 77 65 74 69 63C73 52 68 39 58 35L40 35C35 35 31 36 29 39Z" }
            Ink { ink: "#6F6B63"; d: "M35 47C38 41 44 39 50 39 43 41 39 44 37 50Z" }
            Ink { ink: "#5C5952"; d: "M36 34Q48 28 62 34L60 38L37 38Z" }
            Oval { cx: 49; cy: 29; rx: 4; ry: 3; ink: root.fur }
            Ink { ink: root.fur; d: "M35 35L31 17Q41 20 44 34ZM55 34L59 16Q67 23 64 38Z" }
            Ink { ink: "#F6E3C5"; d: "M36.8 32.2L34.4 22.8Q39.4 24.8 41.4 32.4ZM58.6 32.6L60.8 22.4Q65 26.8 62.6 35.2Z" }
            Ink { ink: "transparent"; stroke: "#F6E3C5"; strokeWidth: 1.6; d: "M38 50Q41 53 44 50M53 50Q56 53 59 50" }
            Oval { cx: 49; cy: 57; rx: 2; ry: 1.6; ink: "#F6E3C5" }
        }
        Item {
            visible: root.celebrating
            Repeater {
                model: root.celebrating ? root.tailCount : 0
                Item {
                    required property int index
                    // One by one they rise from the tail she sits with, and fold together again.
                    readonly property bool newest: index === root.tailCount - 1
                    readonly property real slow: root.kyuubi ? 2 : 1
                    readonly property real opening: Math.max(0, Math.min(1, !root.growing
                        ? (root.celebration - 900 - 300 * index) / 450
                        : (root.celebration - (newest ? 1200 * slow : 200)) / (newest ? 1000 * slow : 800)))
                    readonly property real closing: Math.max(0, Math.min(1, !root.growing
                        ? (root.celebration - 6500) / 1400 : (root.celebration - (root.kyuubi ? 5000 : 2600)) / (500 * slow)))
                    readonly property real open: (1 - Math.pow(1 - opening, 3)) * (1 + Math.cos(Math.PI * closing)) / 2
                    objectName: "kitsuneFanTail"
                    x: 30; y: 69 - 4 * open
                    rotation: 4 + open * (66 + 15 * (index - (root.tailCount - 1) / 2))
                    FullTail { far: index % 2 === 1 }
                }
            }
            SittingBody {}
            Head { x: 53.4; y: 27.8; happy: true; rotation: root.celebration < 900 ? -8 * root.celebration / 900 : -8 }
        }
        Item {
            visible: root.perching
            // One tail hangs down; the others stand up behind her, clear of what the card says.
            MoreTails { x: 29; y: 66; from: 90 - gap * root.tailCount / 2; spread: 46; most: 16 }
            Item {
                x: 28; y: 69
                FullTail { objectName: "kitsuneHangingTail"; shape: root.hangingShape; lit: -30; dim: 60 }
            }
            SittingBody {}
            Head { x: 53.4; y: 27.8; yawning: root.effectivePose === "yawn"; rotation: root.effectivePose === "yawn" ? -18 : 12 * root.bow }
        }
        Item {
            visible: root.effectivePose === "sleep"
            MoreTails { x: 28; y: 64; from: 52; spread: 56; most: 14 }
            Fur { lit: 34; dim: 78; d: "M17.6 62C17 49 25 38.4 37 36.4 41 35.8 44 36 46.6 36.8L45.4 35.4C58 35 72 41 77 51 80 58 79 68 72 74L30 78C22 76 18 70 17.6 62Z" }
            Rim { d: "M18.4 58C19.6 47 27 38.6 37.4 37 42 36.4 48 36.8 53 38" }
            Ink { ink: "transparent"; stroke: root.farShade; strokeWidth: 1.2; d: "M32 47C40 41.6 49 46 49.4 54.6 49.6 60 46 64.6 40 65.6M25 60C27.4 64.6 33 67 40 65.6" }
            Ink { ink: root.sock; d: "M76 66C81 64.4 87 65 87.4 69 87.4 72 83 73 77 72.6Z" }
            Head { x: 58; y: 56 - 6 * root.waking; rotation: 13 - 21 * root.waking; sleeping: root.waking < 0.5 }
            Item {
                x: 23; y: 53
                FullTail { shape: root.curledShape; lit: 4; dim: 30 }
            }
        }
    }
}
