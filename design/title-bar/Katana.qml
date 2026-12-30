import QtQuick

// Katana, after Kimi's idea.
ShaderEffect {
    property real clock: 0
    readonly property real loopSeconds: 32
    readonly property real stillAt: 6
    readonly property size size: Qt.size(width, height)
    function moving(t) { return true }
    blending: false
    fragmentShader: "Katana.frag.qsb"
}
