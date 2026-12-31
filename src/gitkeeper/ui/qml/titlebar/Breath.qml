import QtQuick

// A slow breath of fire. Drawn from the clock alone.
ShaderEffect {
    property real clock: 0
    property color page: "#0E0E0D"
    readonly property real loopSeconds: 28
    readonly property real stillAt: 5
    readonly property size size: Qt.size(width, height)
    blending: false
    fragmentShader: "Breath.frag.qsb"
}
