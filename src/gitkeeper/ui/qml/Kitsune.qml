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
    property bool externalClock: false
    property bool puffing: true; property real puffProgress: 0.5; property real poseProgress: 0
    property real phase: 0
    property real travelTilt: 0; property real headTilt: 0; property real tailRootAngle: 0
    readonly property bool leaning: crouching || effectivePose === "trot"
    // Each of the six has a mark on her head as well, so that nobody has to know her by colour alone.
    property int colour: 0
    property real waking: 0 // 1 with her head up from her sleep and her eyes open
    readonly property var coats: [["#E8894A", "#CF7238"], ["#A9B7C6", "#718295"], ["#9DB98A", "#66835B"],
        ["#D99A9E", "#A9636C"], ["#D8B36A", "#9C773D"], ["#B3A3D7", "#796A9E"]]
    readonly property int coat: Math.max(0, colour) % coats.length
    readonly property color fur: coats[coat][0]
    readonly property color furDark: coats[coat][1]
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
        width: 96; height: 86
        preferredRendererType: Shape.GeometryRenderer
        ShapePath {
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
    component Mark: Ink {
        property int coat; objectName: "kitsuneIdentity" + coat; visible: root.coat === coat
    }
    component Leg: Item {
        id: leg
        property real phaseOffset: 0
        property real hipX: 0; property real hipY: 0
        property int bend: 1
        property color ink: root.fur
        property bool fixed: false
        property real fixedHip: 0; property real fixedKnee: 0; property real fixedPaw: 0
        readonly property var foot: Gait.paw(root.phase + phaseOffset,
            root.gait.stride, root.gait.lift, root.gait.duty)
        readonly property real pawX: foot.x
        readonly property real pawY: 77 - hipY - root.crouch + foot.y
        readonly property real pawDistance: Math.sqrt(pawX * pawX + pawY * pawY)
        readonly property var angles: Gait.joints(0, 0, pawX, pawY, bend)
        x: hipX; y: hipY; rotation: fixed ? fixedHip : angles.hip
        Oval { cx: 0; cy: -1; rx: leg.hipX === 27 ? 6.5 : 4.6; ry: 5; ink: leg.ink }
        Ink {
            ink: leg.ink
            d: leg.hipX === 27 ? "M-6.5-5C-8 4-3.6 9-2.4 13.0L2.6 13.0C5.4 8 7.4 1 5.5-5Z"
                : "M-4.6-5C-4.8 4-2.8 9-2.3 13.0L2.3 13.0C3.4 8 4.8 3 4.4-5Z"
        }
        Item {
            y: 12; rotation: leg.fixed ? leg.fixedKnee : leg.angles.knee
            Ink { ink: leg.ink; d: "M-2.5-1.5L-1.8 12.5L1.8 12.5L2.5-1.5Z" }
            Ink { ink: "#5A3B2C"; d: "M-2.1 5L-1.8 12.5L1.8 12.5L2.1 5Z" }
            Item {
                y: 12.5; rotation: leg.fixed ? leg.fixedPaw : -leg.angles.hip - leg.angles.knee
                Ink { ink: "#5A3B2C"; d: "M-2.6-1.4C-2.8 2.4-1 2.4 1.4 2.4L5 2.4C6.2 1 4.6-.8 2-1.6Z" }
            }
        }
    }
    component TailPart: Item {
        id: tail
        property int segment: 0
        property real cx: -5.5; property real rx: 8.5; property real ry: 8
        property bool tip: false
        property color fur: root.fur
        property real curl: 0
        rotation: (segment ? curl : 0) + (root.jumping ? -3 : root.stretching ? 9 : 0) + (root.gaitPose
            ? Math.sin((root.phase * 2 - segment * 0.12) * Math.PI * 2) * (root.pose === "run" ? 7 : 5)
            : root.celebrating || root.perching || root.teapot ? Math.sin((root.phase - segment * 0.08) * Math.PI * 2) * (root.teapot ? 7 : 3) : 0)
        Oval { visible: !tail.tip; cx: tail.cx; rx: tail.rx; ry: tail.ry; ink: tail.segment >= 4 ? "#F6E3C5" : tail.fur }
        Ink { visible: tail.tip; ink: "#F6E3C5"; d: "M2-5.6C-5-5.6-12-3-17 1-11 4-4 5.4 2 5.2Z" }
    }
    component FullTail: TailPart {
        id: full
        objectName: "kitsuneTail0"; cx: -5; rx: 8; ry: 4.2
        TailPart {
            objectName: "kitsuneTail1"; x: -7.4; y: 0.6; segment: 1; ry: 6.4; fur: full.fur; curl: full.curl
            TailPart {
                objectName: "kitsuneTail2"; x: -8.4; y: 0.6; segment: 2; fur: full.fur; curl: full.curl
                TailPart {
                    objectName: "kitsuneTail3"; x: -8.4; y: 0.6; segment: 3; ry: 8.4; fur: full.fur; curl: full.curl
                    TailPart {
                        objectName: "kitsuneTail4"; x: -8.4; y: -0.6; segment: 4; cx: -5.25; rx: 8.25; ry: 7; curl: full.curl
                        TailPart { objectName: "kitsuneTail5"; x: -7.9; y: -0.6; segment: 5; tip: true; curl: full.curl }
                    }
                }
            }
        }
    }
    // Her other tails, fanned out behind the one that every pose draws itself.
    component MoreTails: Item {
        id: more
        property real from: 0; property real spread: 0; property real most: 9; property real curl: 0
        readonly property real gap: Math.min(most, spread / Math.max(1, root.tailCount - 1))
        Repeater {
            model: more.visible ? root.tailCount - 1 : 0
            Item {
                required property int index
                objectName: "kitsuneMoreTail"; z: -index; rotation: more.from + more.gap * (index + 1)
                FullTail { fur: index % 2 ? root.fur : root.furDark; curl: more.curl }
            }
        }
    }
    component Head: Item {
        id: head
        property bool happy: false
        property bool yawning: false
        property bool sleeping: false
        Ink { ink: root.furDark; d: "M3-14L1-29Q8-27 12.5-17Z" }
        Ink {
            d: head.yawning ? "M-8 6C-9-9 2-18 13-16.5 19-15.6 22-11 24-7L36 1.4 18 3.4C18 7 17 9 15 10 10 12 0 13-8 6Z"
                : "M-8 6C-9-9 2-18 13-16.5 19-15.6 22-11 24-7L37-1.6Q39 .6 36.4 2.6C30 6 25 8 19 9.5 10 12 0 13-8 6Z"
        }
        Ink { visible: head.yawning; ink: "#7A2E2A"; d: "M15 3L35 1L31 13L17 9Z" }
        Item {
            visible: head.yawning
            transform: Rotation { origin.x: 12; origin.y: 4; angle: 25 }
            Ink { ink: "#F6E3C5"; d: "M11 3.4C18 5 25 4.4 32 3.4 33.6 5 32 6.6 29 7.2 22 10 10 12.4-1 10 5 9 9 7 11 3.4Z" }
        }
        Ink { visible: head.yawning; d: "M20-1.2L37-1.2Q38.4 .4 36.6 1.6L17 3.4Z" }
        Ink {
            visible: !head.yawning; ink: "#F6E3C5"
            d: "M22-.5L37-.8Q38.6 1 36.2 2.6C30 6 25 8 19 9.5 12 11.4 5 12.2-1 10 8 9 15 5 22-.5Z"
        }
        Oval { cx: 36.8; cy: -0.6; rx: 2.3; ry: 2.3; ink: "#3A2A22" }
        Item {
            transform: Rotation { origin.x: -4; origin.y: -12; angle: root.earAngle + root.poseEarAngle }
            Ink { d: "M-4-12L-7.5-30Q2-27 7-15.5Z" }
            Ink { ink: "#F6E3C5"; d: "M-2.6-14.5L-5-25.5Q1-23 4-15.5Z" }
            Mark { coat: 1; ink: "#4A3A34"; d: "M-6-23L-7.5-30Q-1.4-28 2.6-22.4Q-2-24.4-6-23Z" }
            Mark { coat: 5; ink: "#F6E3C5"; d: "M-6-23L-7.5-30Q-1.4-28 2.6-22.4Q-2-24.4-6-23Z" }
        }
        Mark { coat: 2; ink: root.furDark; d: "M8-8C10-13 18-13.6 22-9.6 25-6 21-1.6 16.4-1.8 11-2 7-4 8-8Z" }
        Mark { coat: 3; ink: "#F6E3C5"; d: "M8-16.6C15-17 20-14.6 22-11 24-7 30-4.4 35-2.2 28-1.8 22.6-3 20.5-7.5 18-12 13-13 8-16.6Z" }
        Mark { coat: 4; ink: root.furDark; d: "M0-4L10-1.6 10 .2-.4-1.2ZM-1 1.6L9 3 8.6 4.8-1.2 4.4Z" }
        Oval {
            visible: !head.yawning && !head.sleeping && !head.happy
            cx: 16.9; cy: -6.5; rx: 2.3; ry: 2.9; ink: "#3A2A22"
            transform: Scale { origin.x: 16.9; origin.y: -6.5; yScale: Math.min(root.eyelid, 1 - 0.92 * root.bow) }
        }
        Ink {
            objectName: "kitsuneMark"
            visible: root.kyuubi; ink: "#F2B544"; d: "M13-13L16-17L19-13L16-9Z"
            opacity: root.celebrating && root.growing ? Math.max(0, Math.min(1, (root.celebration - 3600) / 900)) : 1
        }
        Ink {
            visible: head.yawning || head.sleeping || head.happy; ink: "transparent"; stroke: "#3A2A22"; strokeWidth: 1.6
            d: head.happy ? "M13.4-4.6Q16.8-9.6 20.2-5" : "M13.6-6Q17-3.6 20-6.4"
        }
        Item {
            visible: head.yawning && root.puffing; x: -22; y: -40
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
        Ink { d: "M27 70C20 54 33 42 46 35 55 30 66 34 67 43 68 54 64.6 62 64 76.6L56.4 76.6C56 70 55 66 52.6 64 51 72 46 77 40 77L33 77C29 77 28 74 27 70Z" }
        Ink { ink: "#F6E3C5"; d: "M66 41C71.5 50 68 62 62.4 66 57 60 56 50 66 41Z" }
        Ink { ink: "transparent"; stroke: root.furDark; strokeWidth: 1.5; d: "M33 60C38 52 49 54 51 63" }
        Ink { ink: "#5A3B2C"; d: "M56.7 69.5L64.2 69.5 64 75C67 75 68.6 76 68.4 77.4L56.6 77.4Z" }
        Ink { ink: "#5A3B2C"; d: "M37 74C43 73 49 73.4 53 75.4 54.2 76.2 54 77.4 53 77.4L36 77.4C35 76 35.6 74.6 37 74Z" }
    }
    component HangingPart: Item {
        id: part
        property real radius: 8; property int segment: parent.segment !== undefined ? parent.segment + 1 : 0
        rotation: Math.sin((root.phase - segment * 0.08) * Math.PI * 2) * 7
        property color ink: root.fur
        readonly property real ry: Math.min(radius, 5)
        Ink {
            ink: part.ink
            d: "M0-1.5A" + part.radius + " " + part.ry + " 0 0 1 " + part.radius + " " + (-1.5 + part.ry)
                + "L" + part.radius + " " + (8.5 - part.ry)
                + "A" + part.radius + " " + part.ry + " 0 0 1 0 8.5"
                + "A" + part.radius + " " + part.ry + " 0 0 1 " + (-part.radius) + " " + (8.5 - part.ry)
                + "L" + (-part.radius) + " " + (-1.5 + part.ry)
                + "A" + part.radius + " " + part.ry + " 0 0 1 0-1.5Z"
        }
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
        Oval { visible: root.effectivePose !== "perch" && root.effectivePose !== "yawn"; cx: 46; cy: 79.5; rx: 32; ry: 2.2; ink: "#241A14" }
        Item {
            visible: root.standing || root.effectivePose === "sit" || root.teapot
            y: root.crouch + (root.jumping ? -3 : root.stretching ? -7 : 0)
            transform: Rotation { origin.x: root.leaning ? 27 : 0; origin.y: root.leaning ? 55 : 0
                angle: root.jumping ? -13 : root.stretching ? 11 : root.crouching ? 6 : root.travelTilt }
            Leg {
                objectName: "kitsuneLeg2"; visible: root.standing; hipX: 27; hipY: 54.5; phaseOffset: root.gait.phases[2]; ink: root.furDark
                fixed: root.jumping || root.stretching || root.crouching; fixedHip: root.jumping ? 48 : root.crouching ? 39 : 4; fixedKnee: root.jumping ? -18 : root.crouching ? -24 : -10; fixedPaw: root.jumping ? 10 : root.crouching ? 8 : 0
            }
            Leg {
                objectName: "kitsuneLeg3"; visible: root.standing; hipX: 61; hipY: 55; phaseOffset: root.gait.phases[3]; bend: -1; ink: root.furDark
                fixed: root.jumping || root.stretching || root.crouching; fixedHip: root.jumping ? -52 : root.crouching ? -61 : -58; fixedKnee: root.jumping ? 22 : root.crouching ? 21 : 12; fixedPaw: root.jumping ? 20 : root.crouching ? 12 : 44
            }
            Item {
                x: root.teapot ? 27 : root.effectivePose === "sit" ? 29 : 21; y: root.teapot ? 60 : root.effectivePose === "sit" ? 71 : 47
                rotation: (root.teapot ? 8 : root.effectivePose === "sit" ? 4 : root.crouching ? -12 : 9) + root.tailRootAngle
                MoreTails {
                    from: root.stretching ? -gap * root.tailCount : 0 // her rump is up: they open downwards
                    spread: root.effectivePose === "sit" ? 62 : 38; most: root.effectivePose === "sit" ? 16 : 9
                }
                FullTail {}
            }
            Ink { visible: root.standing; d: "M20 47C22 38 34 38.5 44 39.5 54 40 62 36 70 38 76 42 74 54 68 59.5 60 64 52 60.5 44 59 35 58.5 28 63 22 59 18 56 18.6 51 20 47Z" }
            Ink { visible: root.standing; ink: "#F6E3C5"; d: "M70 44C75 50 72 58 66.5 60.5 60 63.5 53 61 46 59.4 56 59 64 54 70 44Z" }
            Head {
                visible: root.standing; x: 55; y: 42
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
            Head { x: 56; y: 36; rotation: 12 * root.bow }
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
                    x: 29; y: 71 - 5 * open
                    rotation: 4 + open * (66 + 15 * (index - (root.tailCount - 1) / 2))
                    FullTail { fur: index % 2 ? root.furDark : root.fur }
                }
            }
            SittingBody {}
            Head { x: 56; y: 36; happy: true; rotation: root.celebration < 900 ? -8 * root.celebration / 900 : -8 }
        }
        Item {
            visible: root.perching
            // One tail hangs down; the others stand up behind her, clear of what the card says.
            MoreTails { x: 29; y: 66; from: 90 - gap * root.tailCount / 2; spread: 46; most: 16 }
            Item {
                x: 31; y: 72
                HangingPart {
                    objectName: "kitsuneHangingTail"; radius: 4.5
                    HangingPart { y: 6.6; radius: 6
                        HangingPart { y: 6.6; radius: 7.25
                            HangingPart { y: 6.6; radius: 8
                                HangingPart { y: 6.6; radius: 8
                                    HangingPart { y: 6.6; radius: 7.25
                                        HangingPart { y: 6.6; radius: 6; ink: "#F6E3C5"
                                            HangingPart { y: 6.6; radius: 3.75; ink: "#F6E3C5" }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            SittingBody {}
            Head { x: 56; y: 36; yawning: root.effectivePose === "yawn"; rotation: root.effectivePose === "yawn" ? -18 : 12 * root.bow }
        }
        Item {
            visible: root.effectivePose === "sleep"
            MoreTails { x: 24; y: 66; from: 40; spread: 62; most: 14; curl: 15 }
            Ink { d: "M18 70C16 56 32 49 50 50 68 51 80 59 78 70 77 77 66 78 48 78 30 78 19 77 18 70Z" }
            Ink { ink: "transparent"; stroke: root.furDark; strokeWidth: 1.5; d: "M26 60C34 53 48 52 58 55" }
            Head { x: 52; y: 64 - 6 * root.waking; rotation: 13 - 21 * root.waking; scale: 0.86; sleeping: root.waking < 0.5 }
            Ink { d: "M18 66C28 78 54 80 76 70C84 66 89 61 88 57C96 66 88 78 74 83C50 91 20 84 18 66Z" }
            Ink { ink: "#F6E3C5"; d: "M76 70C84 66 89 61 88 57C96 66 88 78 74 83C79 79 81 74 76 70Z" }
        }
    }
}
