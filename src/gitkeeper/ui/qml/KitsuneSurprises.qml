import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property string kind: ""; property real progress: 0
    property int elapsed: 0; property real footerTop: 0
    property real foxX: 0; property real foxY: 0
    property int facing: 1; property bool active: false
    property bool motionEnabled: true
    readonly property real foxScale: 0.8; readonly property bool teapot: kind === "teapot"
    readonly property rect visibleBox: Qt.rect(foxX, foxY, 96 * foxScale, Math.max(0, footerTop - foxY))
    readonly property real leafY: elapsed < 700 ? -40 + 40 * Math.pow(elapsed / 700, 2) : 0; readonly property real leafAngle: elapsed < 700 ? 25 - 33 * Math.pow(elapsed / 700, 2) : -8
    readonly property real leafOpacity: !teapot ? 0 : elapsed >= 4050 ? Math.max(0, 1 - (elapsed - 4050) / 400) : 1
    readonly property real smokeOpacity: !teapot ? 0
        : elapsed >= 700 && elapsed < 1050 ? 1
        : elapsed >= 1050 && elapsed < 1650 ? 1 - (elapsed - 1050) / 600
        : elapsed >= 4050 && elapsed < 4250 ? 1
        : elapsed >= 4250 && elapsed < 4450 ? 1 - (elapsed - 4250) / 200 : 0
    readonly property real smokeScale: {
        if (elapsed >= 700 && elapsed < 1050) return 0.4 + 0.75 * (1 - Math.pow(1 - (elapsed - 700) / 350, 3))
        if (elapsed >= 1050 && elapsed < 1650) return 1.15 + 0.35 * (elapsed - 1050) / 600
        if (elapsed >= 4050 && elapsed < 4250) return 0.4 + 0.75 * (1 - Math.pow(1 - (elapsed - 4050) / 200, 3))
        if (elapsed >= 4250 && elapsed < 4450) return 1.15 + 0.35 * (elapsed - 4250) / 200
        return 0.4
    }
    visible: active && motionEnabled && kind !== ""
    Accessible.ignored: true
    Item {
        x: root.foxX; y: root.foxY; width: 96; height: 86; scale: root.foxScale; transformOrigin: Item.TopLeft
        Item {
            objectName: "kitsuneLeaf"; x: 48; y: 20 + root.leafY; rotation: root.leafAngle
            visible: root.teapot && root.leafOpacity > 0; opacity: root.leafOpacity
            Shape {
                x: -48; y: -20; width: 96; height: 86; preferredRendererType: Shape.GeometryRenderer
                ShapePath { fillColor: "#9DBB86"; strokeColor: "transparent"; PathSvg { path: "M48 20C39 17 38 9 40 5C48 7 54 12 48 20Z" } }
                ShapePath { fillColor: "transparent"; strokeColor: "#5F7A4C"; strokeWidth: 1.2; PathSvg { path: "M42 17C45 12 48 9 51 7" } }
            }
        }
        Item {
            objectName: "kitsuneSmoke"; width: 96; height: 86; scale: root.smokeScale; transformOrigin: Item.Center
            visible: root.teapot && root.smokeOpacity > 0; opacity: root.smokeOpacity
            Shape {
                width: 96; height: 86; preferredRendererType: Shape.GeometryRenderer
                ShapePath { fillColor: "#ECE7DC"; strokeColor: "transparent"; PathSvg { path: "M36 48a 12 12 0 1 0 24 0a 12 12 0 1 0 -24 0ZM26 45a 9 9 0 1 0 18 0a 9 9 0 1 0 -18 0ZM50 41a 10 10 0 1 0 20 0a 10 10 0 1 0 -20 0ZM35 32a 8 8 0 1 0 16 0a 8 8 0 1 0 -16 0ZM51 27a 6 6 0 1 0 12 0a 6 6 0 1 0 -12 0Z" } }
                ShapePath { fillColor: "#7FB4F0"; strokeColor: "transparent"; PathSvg { path: "M45 43a 3 3 0 1 0 6 0a 3 3 0 1 0 -6 0Z" } }
            }
        }
    }
}
