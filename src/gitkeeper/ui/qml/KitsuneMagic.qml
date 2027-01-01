import QtQuick
import QtQuick.Shapes

// The lights around Kitsune, drawn in her own 96 px space and behind her.
Item {
    id: root
    property int facing: 1
    property real flamePhase: 0
    property real fireLevel: 0
    property bool celebrating: false
    property int celebration: 0
    property int showLength: 8000
    property bool growing: false
    property int tails: 1
    // Comes with the first tail, or with the new one, and goes while the fan closes.
    readonly property int glowAt: !growing ? 900 : tails > 8 ? 2400 : 1200
    readonly property real glow: celebrating
        ? Math.max(0, Math.min(1, (celebration - glowAt) / 450)) * Math.max(0, Math.min(1, (showLength - celebration) / (growing ? 900 : 1500))) : 0
    // Every spark and flame keeps inside the space that her walking body needs, so none reaches a text.
    readonly property var sparks: [[-22, 24], [24, 5], [104, 20], [-30, 46], [84, 9], [2, 10],
        [118, 40], [50, 6], [-12, 14], [98, 52], [-28, 66], [112, 64]]
    width: 96; height: 86; Accessible.ignored: true

    component Halo: ShapePath {
        id: halo
        property var look: ["black", 0, 1]
        strokeColor: "transparent"
        fillGradient: RadialGradient {
            centerRadius: halo.look[2]
            GradientStop { position: 0; color: Qt.alpha(halo.look[0], halo.look[1]) }
            GradientStop { position: 0.45; color: Qt.alpha(halo.look[0], halo.look[1] * 0.45) }
            GradientStop { position: 1; color: Qt.alpha(halo.look[0], 0) }
        }
        PathAngleArc { radiusX: halo.look[2]; radiusY: halo.look[2]; sweepAngle: 360 }
    }
    // A soft round light, from its wide halo to its core: [colour, strength in the middle, radius] of each.
    component Light: Shape {
        property alias halo: outer.look; property alias glow: middle.look; property alias core: inner.look
        width: 1; height: 1; preferredRendererType: Shape.GeometryRenderer
        Halo { id: outer }
        Halo { id: middle }
        Halo { id: inner }
    }
    Item {
        width: 96; height: 86
        transform: Scale { origin.x: 48; xScale: root.facing }
        Light { // a small dawn behind her, wider and whiter in the middle with every tail
            objectName: "kitsuneGlow"
            x: 34; y: 38; visible: root.glow > 0; opacity: root.glow
            transform: Scale { yScale: 38 / 66 }
            halo: ["#E8894A", 0.3 + 0.045 * root.tails, 66]; glow: ["#F2B544", 0.2 + 0.03 * root.tails, 50]
            core: ["#FBE9B0", 0.05 * root.tails, 28]
        }
        Repeater {
            model: root.glow > 0 ? (root.tails > 8 ? 12 : root.tails > 1 && !root.growing ? 6 : 3) : 0
            Light {
                required property int index
                objectName: "kitsuneSpark"
                readonly property real twinkle: Math.sin((root.celebration / 1400 + index * 0.37) * Math.PI * 2)
                x: root.sparks[index][0]; y: root.sparks[index][1]
                glow: ["#F2B544", 0.45, 4.5]; core: ["#FBE9B0", 1, 1.8]
                opacity: root.glow * (0.55 + 0.45 * twinkle); scale: 0.8 + 0.2 * twinkle
                transformOrigin: Item.TopLeft
            }
        }
        Repeater {
            model: root.fireLevel > 0 ? [[-4, 23], [32, 22], [112, 28]] : []
            Light {
                required property int index
                required property var modelData
                readonly property real turn: (root.flamePhase + index / 3) * Math.PI * 2
                objectName: "kitsuneFlame"
                x: modelData[0] + 4 * Math.cos(turn); y: modelData[1] + 6 * Math.sin(turn)
                opacity: root.fireLevel
                transform: [Scale { yScale: 1.25 + 0.1 * Math.sin(3 * turn) }, Rotation { angle: 8 * Math.cos(turn) }]
                halo: ["#6EE4FF", 0.2, 11]; glow: ["#6EC6FF", 1, 6.5]; core: ["#D6F4FF", 1, 2.4]
            }
        }
    }
}
