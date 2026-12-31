import QtQuick
import QtQuick.Shapes

// What turns Kitsune into a teapot and back, in her own 96 px space: the leaf on her head and two puffs of smoke.
Item {
    id: root
    property int elapsed: 0
    readonly property real fallen: Math.pow(Math.min(1, elapsed / 700), 2)
    width: 96; height: 86; Accessible.ignored: true

    component Ink: ShapePath {
        property alias d: outline.path
        fillColor: "transparent"; strokeColor: "transparent"; strokeWidth: 1.2
        PathSvg { id: outline }
    }
    Shape {
        objectName: "kitsuneLeaf"
        width: 96; height: 86; preferredRendererType: Shape.GeometryRenderer
        visible: root.elapsed < 3850
        y: root.elapsed < 850 ? 40 * (root.fallen - 1) : 6 // the lid is lower than her head
        opacity: Math.min(1, root.elapsed / 150)
        transform: Rotation { origin.x: 48; origin.y: 20; angle: 25 - 33 * root.fallen }
        Ink { fillColor: "#9DBB86"; d: "M48 20C39 17 38 9 40 5C48 7 54 12 48 20Z" }
        Ink { strokeColor: "#5F7A4C"; d: "M42 8C45 11 47 15 48 20" }
    }
    KitsuneSmoke {
        objectName: "kitsunePuff"
        progress: (root.elapsed - (root.elapsed < 3700 ? 700 : 3700)) / 700
    }
}
