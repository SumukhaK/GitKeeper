import QtQuick
import QtQuick.Shapes

// The lights around Kitsune, drawn in her own 96 px space and behind her.
Item {
    id: root
    property int facing: 1
    property real flamePhase: 0
    property real fireLevel: 0
    // The flames keep inside the space that her walking body needs, so none reaches a text.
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
