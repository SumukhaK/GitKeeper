import QtQuick

// Breath, after Kimi's idea.
ShaderEffect {
    property real clock: 0
    readonly property real loopSeconds: 28
    readonly property real stillAt: 5
    readonly property size size: Qt.size(width, height)
    function moving(t) { return true }
    blending: false
    fragmentShader: "Breath.frag.qsb"
}
