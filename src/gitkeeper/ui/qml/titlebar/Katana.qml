import QtQuick

// A katana, edge up, with the back of a dragon. Drawn from the clock alone.
ShaderEffect {
    property real clock: 0
    property color page: "#0E0E0D"
    readonly property real loopSeconds: 32
    readonly property real stillAt: 6
    readonly property size size: Qt.size(width, height)
    blending: false
    fragmentShader: "Katana.frag.qsb"
}
