import QtQuick

// Shows how a style is built from a shader and one clock. It is not a design.
ShaderEffect {
    property real clock: 0
    readonly property real loopSeconds: 24
    readonly property real stillAt: 5
    readonly property size size: Qt.size(width, height)
    function moving(t) { return true }
    blending: false
    fragmentShader: "Surface.frag.qsb"
}
