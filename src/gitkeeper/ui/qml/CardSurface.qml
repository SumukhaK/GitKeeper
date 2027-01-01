import QtQuick

// The ground of a Home card: slate, with light caught along its top edge, and a warm glow while `lit`.
Rectangle {
    id: root
    property color edge: "transparent" // a colour with a meaning; without one the soft rim is the edge
    property int edgeWidth: 0
    property bool lit: false
    property bool motionEnabled: true
    readonly property color rim: Qt.tint(color, theme.cardRim)
    color: theme.card; radius: theme.radiusCard

    Theme { id: theme }
    component Ring: Rectangle {
        property real inset: 0
        anchors.fill: parent; anchors.margins: inset; radius: root.radius - inset
    }
    Ring {
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.tint(root.rim, theme.cardLight) }
            GradientStop { position: root.radius / Math.max(root.radius, root.height); color: root.rim }
        }
    }
    Ring { inset: Math.max(1, root.edgeWidth); color: root.color }
    // Only near the edges and above the first small print, so that every text stays as readable as before.
    Item {
        objectName: "cardGlow"
        anchors.fill: parent; visible: opacity > 0
        opacity: root.lit ? 1 : 0
        Behavior on opacity {
            enabled: root.motionEnabled
            NumberAnimation { duration: 600; easing.type: Easing.InOutQuad }
        }
        Ring {
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.alpha(theme.saffron, 0.1) }
                GradientStop { position: 44 / Math.max(44, root.height); color: Qt.alpha(theme.saffron, 0) }
            }
        }
        Repeater {
            model: 5
            Ring {
                required property int index
                inset: index; color: "transparent"
                border { width: 1; color: Qt.alpha(theme.saffron, 0.1 - 0.018 * index) }
            }
        }
    }
    Ring {
        objectName: "cardEdge"
        visible: root.edgeWidth > 0; color: "transparent"
        border { width: root.edgeWidth; color: root.edge }
    }
}
