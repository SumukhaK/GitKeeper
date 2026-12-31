import QtQuick

// Black lacquer, broken and mended with gold. Drawn from the clock alone.
ShaderEffect {
    property real clock: 0
    property color page: "#0E0E0D"
    readonly property real loopSeconds: 36
    readonly property real stillAt: 9
    readonly property size size: Qt.size(width, height)
    blending: false
    fragmentShader: "Kintsugi.frag.qsb"
}
