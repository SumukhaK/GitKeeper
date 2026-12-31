import QtQuick

// The art behind the title bar and the header: one style at a time, drawn from one clock.
Item {
    id: root
    property string style: ""
    property color page
    property bool motionEnabled: true
    property bool active: true
    property real clock: 0
    readonly property bool animating: motionEnabled && active && visible && art.item !== null
        && Window.visibility !== Window.Minimized && Window.visibility !== Window.Hidden
    Accessible.ignored: true

    Loader {
        id: art
        objectName: "titleArt"
        anchors.fill: parent
        source: root.style ? root.style + ".qml" : ""
    }
    Binding {
        target: art.item; when: art.item !== null; property: "clock"
        value: root.motionEnabled ? root.clock % (art.item?.loopSeconds ?? 1) : art.item?.stillAt ?? 0
    }
    Binding { target: art.item; when: art.item !== null; property: "page"; value: root.page }
    Timer {
        objectName: "titleClock"
        interval: 42; repeat: true; running: root.animating
        onTriggered: root.clock += interval / 1000
    }
}
