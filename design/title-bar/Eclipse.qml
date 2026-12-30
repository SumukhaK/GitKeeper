import QtQuick

ShaderEffect {
    property real clock: 0
    property vector2d size: Qt.vector2d(width, height)
    property color page: "#0E0E0D"
    property real loopSeconds: 40
    property real stillAt: 11
    fragmentShader: "Eclipse.frag.qsb"
}
