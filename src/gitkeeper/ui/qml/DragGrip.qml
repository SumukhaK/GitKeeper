import QtQuick

// Six dots that a queue row or a repository is dragged by. The keyboard has its own keys.
Item {
    id: root
    signal dragged(point at)  // in the window
    signal dropped()
    signal canceled()

    implicitWidth: 20; implicitHeight: 40
    Accessible.ignored: true
    Theme { id: theme }
    HoverHandler { cursorShape: Qt.OpenHandCursor }
    DragHandler {
        target: null
        cursorShape: Qt.ClosedHandCursor
        grabPermissions: PointerHandler.CanTakeOverFromAnything  // the list would scroll instead
        onCentroidChanged: if (active) root.dragged(centroid.scenePosition)
        onCanceled: root.canceled()
        onActiveChanged: if (!active) root.dropped()
    }
    Grid {
        anchors.centerIn: parent
        columns: 2; spacing: 3
        Repeater {
            model: 6
            Rectangle { width: 2; height: 2; radius: 1; color: theme.ink3 }
        }
    }
}
