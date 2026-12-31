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

    component Drop: Shape {
        id: drop
        property string d; property color ink
        width: 1; height: 1; preferredRendererType: Shape.GeometryRenderer
        ShapePath { fillColor: drop.ink; strokeColor: "transparent"; PathSvg { path: drop.d } }
    }
    Item {
        width: 96; height: 86
        transform: Scale { origin.x: 48; xScale: root.facing }
        Shape {
            objectName: "kitsuneGlow"
            width: 132; height: 132; x: -32; y: -28; visible: root.glow > 0; opacity: root.glow
            transform: Scale { origin.y: 66; yScale: 38 / 66 }
            preferredRendererType: Shape.GeometryRenderer
            ShapePath {
                strokeColor: "transparent"
                fillGradient: RadialGradient {
                    centerX: 66; centerY: 66; centerRadius: 66; focalX: centerX; focalY: centerY
                    GradientStop { position: 0; color: Qt.alpha("#F2B544", 0.32 + 0.03 * root.tails) }
                    GradientStop { position: 0.55; color: Qt.alpha("#F2B544", 0.12 + 0.01 * root.tails) }
                    GradientStop { position: 1; color: Qt.alpha("#F2B544", 0) }
                }
                PathSvg { path: "M0 66A66 66 0 1 0 132 66A66 66 0 1 0 0 66Z" }
            }
        }
        Repeater {
            model: root.glow > 0 ? (root.tails > 8 ? 12 : root.tails > 1 && !root.growing ? 6 : 3) : 0
            Drop {
                required property int index
                objectName: "kitsuneSpark"
                readonly property real twinkle: Math.sin((root.celebration / 1400 + index * 0.37) * Math.PI * 2)
                x: root.sparks[index][0]; y: root.sparks[index][1]
                ink: index % 2 ? "#FBE9B0" : "#F2B544"; d: "M0-5L1.4-1.2 3 0 1.4 1.2 0 5-1.4 1.2-3 0-1.4-1.2Z"
                opacity: root.glow * (0.55 + 0.45 * twinkle); scale: 0.8 + 0.2 * twinkle
                transformOrigin: Item.TopLeft
            }
        }
        Repeater {
            model: root.fireLevel > 0 ? [[-4, 19], [32, 18], [112, 26]] : []
            Item {
                id: flame
                required property int index
                required property var modelData
                readonly property real angle: (root.flamePhase + index / 3) * Math.PI * 2
                objectName: "kitsuneFlame"
                x: modelData[0] + 4 * Math.cos(angle); y: modelData[1] + 6 * Math.sin(angle)
                opacity: root.fireLevel; rotation: 6 * Math.cos(angle)
                Drop { ink: "#6EC6FF"; d: "M0 8C-7 3-5-4 0-12C1-5 8-3 6 4C5 9 1 11 0 8Z"; opacity: 0.9 }
                Drop { ink: "#D6F4FF"; d: "M0 8C-7 3-5-4 0-12C1-5 8-3 6 4C5 9 1 11 0 8Z"; y: 3; scale: 0.45; transformOrigin: Item.TopLeft }
            }
        }
    }
}
