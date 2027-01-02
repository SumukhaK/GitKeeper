import QtQuick
import QtQuick.Shapes

Item {
    id: root

    // Kitsune's face from the front: small in the title bar, large on the launch screen.
    // It is drawn in a 100x100 box and scaled to whatever size it is given.
    implicitWidth: 24
    implicitHeight: 24
    property bool detailed: false // fur, light and a livelier look, which only a large face has room for
    // Without this the edges show every step.
    layer.enabled: true
    layer.samples: 8

    // The paths are scaled, not the finished shape, so that curves stay round in any size.
    readonly property size unit: Qt.size(width / 100, height / 100)

    component Patch: ShapePath {
        scale: root.unit
        property alias d: outline.path
        strokeColor: "transparent"
        PathSvg { id: outline }
    }

    Shape {
        visible: !root.detailed
        anchors.fill: parent
        // CPU triangulation only: the curve renderer needs tessellation shaders, which
        // the headless test runner cannot set up.
        preferredRendererType: Shape.GeometryRenderer

        Patch { // ears and head
            fillGradient: LinearGradient {
                x1: 0; x2: 0; y1: 4 * root.unit.height; y2: 90 * root.unit.height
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

    component Fade: LinearGradient {
        property color from; property color to
        x1: 0; x2: 0; y1: 4 * root.unit.height; y2: 90 * root.unit.height
        GradientStop { position: 0; color: from }
        GradientStop { position: 1; color: to }
    }
    component Hair: ShapePath {
        property alias d: way.path
        fillColor: "transparent"; strokeColor: "#2E201A"; strokeWidth: 1.2 * root.unit.width; scale: root.unit
        capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
        PathSvg { id: way }
    }

    Shape {
        visible: root.detailed
        anchors.fill: parent
        preferredRendererType: Shape.GeometryRenderer

        Patch { // ears
            fillColor: "#D9702F"; fillGradient: Fade { from: "#EE9255"; to: "#8A431C" }
            d: "M10 43C5 28 7 13 13 2C26 8 37 18 43 30L30 46ZM90 43C95 28 93 13 87 2C74 8 63 18 57 30L70 46Z"
        }
        Patch { fillColor: "#5A3B2C"; d: "M8.4 18C9.2 12 10.8 6.4 13 2C18.6 4.6 23.8 8 28.4 12C24 11.4 21.4 12.4 19 14.6 17.6 13.6 16.6 14 15 16.4 12.6 15.6 10.4 16.2 8.4 18ZM91.6 18C90.8 12 89.2 6.4 87 2C81.4 4.6 76.2 8 71.6 12C76 11.4 78.6 12.4 81 14.6 82.4 13.6 83.4 14 85 16.4 87.4 15.6 89.6 16.2 91.6 18Z" }
        Patch { fillColor: "#6B3820"; d: "M14.6 40C12 31 12.6 23 16 16C24.6 19.6 32 25 37 32L27 42ZM85.4 40C88 31 87.4 23 84 16C75.4 19.6 68 25 63 32L73 42Z" }
        Patch { // the fur inside them
            fillColor: "#F6E3C5"
            d: "M14.8 41C14.6 34 16.4 28 20 23.6C20.2 27 21 29 22.4 30.6 23.4 28.6 25 27.4 27 27C27 30 28 32 30 33.4L26 43ZM85.2 41C85.4 34 83.6 28 80 23.6C79.8 27 79 29 77.6 30.6 76.6 28.6 75 27.4 73 27C73 30 72 32 70 33.4L74 43Z"
        }
        Patch { // head, with the tufts of its cheeks
            fillColor: "#E8894A"; fillGradient: Fade { from: "#F5A566"; to: "#CC6328" }
            d: "M10 42C17 33.6 27 27.6 38 26.4C41 26 44 24.6 46 22.4C47 24 48 24.8 49 25L51.6 21.6C52.4 23.6 54 25.4 62 26.4C73 27.6 83 33.6 90 42C92.6 48.6 96 55.4 100 61C97 62 95 62.4 92.4 62.4L96 67.4C91.6 67.8 88.4 68.2 85.4 69.4L87 73.6C81.4 74.6 77.6 77 74 81C66 90 58 96 50 98C42 96 34 90 26 81C22.4 77 18.6 74.6 13 73.6L14.6 69.4C11.6 68.2 8.4 67.8 4 67.4L7.6 62.4C5 62.4 3 62 0 61C4 55.4 7.4 48.6 10 42Z"
        }
        Patch { // warm light along the top of her head
            fillColor: "#FFC98A"
            d: "M12 40.4C19 33.4 28 28.2 41 26.2C30 29.6 20 34.6 12 40.4ZM88 40.4C81 33.4 72 28.2 59 26.2C70 29.6 80 34.6 88 40.4Z"
        }
        Patch { // shade along the nose and under the brows
            fillColor: "#38702F0C"
            d: "M50 79C47 71 42.6 66 37 62C42 60.6 44 54 43 46C45.6 51 47 58 50 70C53 58 54.4 51 57 46C56 54 58 60.6 63 62C57.4 66 53 71 50 79Z"
        }
        Patch { // white cheeks and chin
            fillColor: "#F6E3C5"; fillGradient: Fade { from: "#FFF3DC"; to: "#F1D9B4" }
            d: "M0 61C5 58.6 10 57.4 15 57.2L14 54.6C22 54.8 29.6 57 35.6 61.4C42.6 66 47 72 50 79C53 72 57.4 66 64.4 61.4C70.4 57 78 54.8 86 54.6L85 57.2C90 57.4 95 58.6 100 61C97 62 95 62.4 92.4 62.4L96 67.4C91.6 67.8 88.4 68.2 85.4 69.4L87 73.6C81.4 74.6 77.6 77 74 81C66 90 58 96 50 98C42 96 34 90 26 81C22.4 77 18.6 74.6 13 73.6L14.6 69.4C11.6 68.2 8.4 67.8 4 67.4L7.6 62.4C5 62.4 3 62 0 61Z"
        }
        Patch { fillColor: "#50B98A5C"; d: "M26 81C34 88 42 90.6 50 90.8C58 90.6 66 88 74 81C66 90 58 96 50 98C42 96 34 90 26 81Z" }
        Patch { // light brows
            fillColor: "#FFD9A6"
            d: "M27 40.4C29.6 37 34 36.4 37.4 39.4C34 39 30.4 39.2 27 40.4ZM73 40.4C70.4 37 66 36.4 62.6 39.4C66 39 69.6 39.2 73 40.4Z"
        }
        Patch { // eyes
            fillColor: "#2E201A"
            d: "M20.6 45.4C25 41.4 36 41 41.6 53.6C39.6 54.8 36.6 55.4 33.4 55C27.4 54.4 23.8 50.6 20.6 45.4ZM79.4 45.4C75 41.4 64 41 58.4 53.6C60.4 54.8 63.4 55.4 66.6 55C72.6 54.4 76.2 50.6 79.4 45.4Z"
        }
        Patch { fillColor: "#C8742C"; d: "M27 48.6a5 4.9 0 1 0 10 0a5 4.9 0 1 0 -10 0ZM63 48.6a5 4.9 0 1 0 10 0a5 4.9 0 1 0 -10 0Z" }
        Patch { fillColor: "#1E1410"; d: "M29.2 48.6a2.8 3.9 0 1 0 5.6 0a2.8 3.9 0 1 0 -5.6 0ZM65.2 48.6a2.8 3.9 0 1 0 5.6 0a2.8 3.9 0 1 0 -5.6 0Z" }
        Patch { fillColor: "#FFF6E6"; d: "M32.4 46.6a1.4 1.4 0 1 0 2.8 0a1.4 1.4 0 1 0 -2.8 0ZM68.4 46.6a1.4 1.4 0 1 0 2.8 0a1.4 1.4 0 1 0 -2.8 0Z" }
        Patch { fillColor: "#2E201A"; d: "M42.6 78.6C45 75.4 55 75.4 57.4 78.6C57 83.4 53.6 86.4 50 86.4C46.4 86.4 43 83.4 42.6 78.6Z" }
        Patch { fillColor: "#8A7468"; d: "M45.6 78.6C47.4 77.2 51 77 52.6 77.8C51 79 47.6 79.4 45.6 78.6Z" }
        Hair { d: "M50 86.4L50 89.4M42.4 89.2C45 91.8 48.4 91.6 50 89.4C51.6 91.6 55 91.8 57.6 89.2" }
    }
}
