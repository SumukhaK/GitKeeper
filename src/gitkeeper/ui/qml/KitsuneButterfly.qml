import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property real phase: 0
    readonly property real flap: 0.25 + 0.75 * Math.abs(Math.sin(phase * Math.PI * 2))
    width: 22; height: 18; Accessible.ignored: true

    component Wing: Shape {
        id: wing
        property string d
        property color ink
        width: 22; height: 18; scale: root.flap; transformOrigin: Item.Center
        preferredRendererType: Shape.GeometryRenderer
        ShapePath {
            fillColor: wing.ink; strokeColor: "transparent"
            PathSvg { path: wing.d }
        }
    }
    Wing { objectName: "butterflyWing0"; ink: "#B3A5DC"; d: "M11 9C8 1 1 0 1 5s5 5 10 4z" }
    Wing { objectName: "butterflyWing1"; ink: "#B3A5DC"; d: "M11 9c-4 0-8 3-6 6s6-1 6-6z" }
    Wing { objectName: "butterflyWing2"; ink: "#8DA6DB"; d: "M11 9c3-8 10-9 10-4s-5 5-10 4z" }
    Wing { objectName: "butterflyWing3"; ink: "#8DA6DB"; d: "M11 9c4 0 8 3 6 6s-6-1-6-6z" }
    Rectangle {
        objectName: "butterflyBody"
        x: 10.3; y: 4; width: 1.4; height: 10; radius: 0.7; color: "#ECE7DC"
    }
}
