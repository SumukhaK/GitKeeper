import QtQuick
import QtQuick.Shapes

Item {
    id: root

    // Kitsune's face from the front, for places too small for the whole fox.
    // It is drawn in a 100x100 box and scaled to whatever size it is given.
    implicitWidth: 24
    implicitHeight: 24
    // At this size the edges show every step, so they are smoothed here.
    layer.enabled: true
    layer.samples: 8

    component Patch: ShapePath {
        property alias d: outline.path
        strokeColor: "transparent"
        PathSvg { id: outline }
    }

    Shape {
        anchors.fill: parent
        // CPU triangulation only: the curve renderer needs tessellation shaders, which
        // the headless test runner cannot set up.
        preferredRendererType: Shape.GeometryRenderer
        transform: Scale { xScale: root.width / 100; yScale: root.height / 100 }

        Patch { // ears and head
            fillGradient: LinearGradient {
                x1: 0; x2: 0; y1: 4; y2: 90
                GradientStop { position: 0; color: "#F0985A" }
                GradientStop { position: 1; color: "#D9702F" }
            }
            fillColor: "#E8894A" // without a colour of its own the gradient is left out
            d: "M9 44C5 28 7 13 13 2C26 8 36 17 42 27C47 25.5 53 25.5 58 27C64 17 74 8 87 2C93 13 95 28 91 44C94 51 97 57 100 62C90 66 81 72 74 80C66 89 58 96 50 98C42 96 34 89 26 80C19 72 10 66 0 62C3 57 6 51 9 44Z"
        }
        Patch { fillColor: "#5A3B2C"; d: "M17 13C25 18 31 24 35 31C27 32 20 35 15 40C13 30 14 21 17 13ZM83 13C75 18 69 24 65 31C73 32 80 35 85 40C87 30 86 21 83 13Z" }
        Patch { fillColor: "#F6E3C5"; d: "M0 62C12 56 25 56 34 61C42 65 47 72 50 79C53 72 58 65 66 61C75 56 88 56 100 62C90 66 81 72 74 80C66 89 58 96 50 98C42 96 34 89 26 80C19 72 10 66 0 62Z" }
        Patch { fillColor: "#2E201A"; d: "M23 47C28 41 38 42 42 53C35 56 27 54 23 47ZM77 47C72 41 62 42 58 53C65 56 73 54 77 47ZM41 80C44 76 56 76 59 80C58 86 54 90 50 90C46 90 42 86 41 80Z" }
    }
}
