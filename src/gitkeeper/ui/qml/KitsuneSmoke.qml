import QtQuick
import QtQuick.Shapes

// A puff of smoke in Kitsune's own 96 px space, with a blue fox-fire at its heart: it bursts, clears, and leaves a wisp.
Item {
    id: root
    property real progress: 0
    readonly property real burst: 1 - Math.pow(1 - Math.min(1, progress / 0.16), 2)
    readonly property real cloud: Math.max(0, Math.min(1, (0.72 - progress) / 0.4))
    readonly property real wisp: Math.max(0, Math.min(1, (progress - 0.3) / 0.2, (1 - progress) / 0.35))
    width: 96; height: 86; visible: progress > 0 && progress < 1; Accessible.ignored: true

    component Ink: Shape {
        id: ink
        property string d; property color fill: "transparent"; property color stroke: "transparent"
        width: 96; height: 86; preferredRendererType: Shape.GeometryRenderer
        ShapePath {
            fillColor: ink.fill; strokeColor: ink.stroke; strokeWidth: 3; capStyle: ShapePath.RoundCap
            PathSvg { path: ink.d }
        }
    }
    Repeater {
        // x, y and radius of each ball; they drift apart while the smoke clears.
        model: [[19, 28, 16], [18, 56, 16], [76, 57, 16], [33, 38, 16], [63, 36, 17], [49, 21, 13], [48, 62, 18], [48, 43, 17]]
        Rectangle {
            required property var modelData
            required property int index
            readonly property real drift: 1 + 0.12 * root.progress
            readonly property real size: modelData[2] * (0.35 + 0.65 * root.burst) * (1 - 0.35 * root.progress)
            x: 48 + (modelData[0] - 48) * root.burst * drift - size; y: 48 + (modelData[1] - 48) * root.burst * drift - size
            width: 2 * size; height: 2 * size; radius: size
            color: ["#C9BBA9", "#C9BBA9", "#C9BBA9", "#DDD0BE", "#D3C6B4", "#E9DDCB", "#E9DDCB", "#F4EADA"][index]; opacity: root.cloud
        }
    }
    Ink {
        opacity: root.cloud * 0.9; fill: "#6EC6FF"; scale: root.burst; transformOrigin: Item.Center
        d: "M48 56C39 51 42 43 48 34 49 42 57 45 55 51 54 56 50 58 48 56Z"
    }
    Ink { opacity: root.wisp * 0.8; stroke: "#D3C6B4"; y: -10 * root.progress; d: "M46 58C36 52 58 46 49 39 42 33 54 30 51 24" }
}
