import QtQuick

// The header is the black moon, and the sun burns behind its edge. Drawn from the clock alone.
ShaderEffect {
    property real clock: 0
    property color page: "#0E0E0D"
    readonly property real loopSeconds: 40
    readonly property real stillAt: 18
    readonly property size size: Qt.size(width, height)
    blending: false
    fragmentShader: "Eclipse.frag.qsb"
}
