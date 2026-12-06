import QtQuick
import QtQuick.Shapes

Item {
    id: root

    // The mark is drawn in a 100x100 box and scaled to whatever size it is given,
    // so the same geometry serves the header and any larger placement.
    implicitWidth: 22
    implicitHeight: 22
    property color ink: theme.accent
    property color ground: theme.canvas

    Theme { id: theme }

    Shape {
        anchors.fill: parent
        // CPU triangulation only: the curve renderer needs tessellation shaders, which
        // the headless test runner cannot set up.
        preferredRendererType: Shape.GeometryRenderer
        transform: Scale { xScale: root.width / 100; yScale: root.height / 100 }

        ShapePath {
            fillColor: root.ink
            strokeColor: "transparent"
            fillRule: ShapePath.OddEvenFill
            PathSvg {
                path: "M 14 34 L 18 5 L 42 25 L 50 31 L 58 25 L 82 5 L 86 34 L 50 94 Z"
                    + " M 34 46 m -4.5 0 a 4.5 4.5 0 1 0 9 0 a 4.5 4.5 0 1 0 -9 0 Z"
                    + " M 66 46 m -4.5 0 a 4.5 4.5 0 1 0 9 0 a 4.5 4.5 0 1 0 -9 0 Z"
            }
        }
    }
}
