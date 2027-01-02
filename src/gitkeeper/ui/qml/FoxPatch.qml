import QtQuick
import QtQuick.Shapes

// One filled piece of Kitsune seen from the front, from `from` above to `to` below.
// The path itself is scaled, not the finished shape, so that curves stay round in any size.
ShapePath {
    id: root
    property alias d: outline.path
    property real unit: 1
    property color from: "black"
    property color to: from
    property real lit: 0
    property real dim: 1024
    strokeColor: "transparent"
    capStyle: ShapePath.RoundCap
    joinStyle: ShapePath.RoundJoin
    scale: Qt.size(unit, unit)
    // Without a solid colour of its own the whole piece is left out.
    fillColor: Qt.rgba(from.r, from.g, from.b, 1)
    fillGradient: LinearGradient {
        x1: 0; x2: 0; y1: root.lit * root.unit; y2: root.dim * root.unit
        GradientStop { position: 0; color: root.from }
        GradientStop { position: 1; color: root.to }
    }
    PathSvg { id: outline }
}
