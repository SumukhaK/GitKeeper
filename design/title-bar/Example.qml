import QtQuick

// Shows the contract only: a slow pulse. It is not a design.
Item {
    id: root
    property real clock: 0
    readonly property real loopSeconds: 8
    readonly property real stillAt: 2
    function moving(t) { return true }

    Rectangle {
        anchors.fill: parent
        opacity: 0.25 + 0.15 * Math.sin(root.clock / root.loopSeconds * 2 * Math.PI)
        gradient: Gradient {
            GradientStop { position: 0; color: "#5A2A1A" }
            GradientStop { position: 1; color: "#0E0E0D" }
        }
    }
}
