import QtQuick

// A stand-in for GitKeeper's real header, so that a style can be judged under the real text.
// Don't change it, and don't copy it into a style.
Rectangle {
    id: root
    width: 900; height: 200
    color: "#0E0E0D"
    property url style
    property real clock: 0
    property real strip: 25
    property bool bare: false
    property alias band: loader.item

    Loader {
        id: loader
        width: root.width; height: root.strip + 48
        clip: true
        source: root.style
        onLoaded: {
            item.width = Qt.binding(() => loader.width)
            item.height = Qt.binding(() => loader.height)
            item.clock = Qt.binding(() => root.clock)
        }
    }
    Item {
        visible: !root.bare
        anchors.fill: parent
        Row {
            anchors.right: parent.right
            Repeater {
                model: ["\u2013", "\u25A1", "\u2715"]
                Text {
                    width: 46; height: root.strip; text: modelData; color: "#FFFFFD"; font.pixelSize: 12
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                }
            }
        }
        component Word: Text {
            property bool current: false
            y: root.strip; height: 48; verticalAlignment: Text.AlignVCenter
            font.family: "Segoe UI"; font.pixelSize: 14; color: current ? "#ECE7DC" : "#A9A398"
            Rectangle { visible: parent.current; width: parent.width; height: 2; y: 46; color: "#ECE7DC" }
        }
        Text { x: 20; y: root.strip; height: 48; verticalAlignment: Text.AlignVCenter; text: "\u25BC"; color: "#FF6B2C"; font.pixelSize: 18 }
        Word { x: 52; text: "GitKeeper"; color: "#ECE7DC"; font.weight: Font.DemiBold }
        Word { x: 152; text: "Home"; current: true }
        Word { x: 226; text: "Reviews  1" }
        Word { x: 324; text: "Settings" }
        Word { x: root.width - 305; text: "\u25CF  SumukhaK" }
        Word { x: root.width - 200; text: "Autopilot" }
        Rectangle { x: root.width - 130; y: root.strip + 16; width: 40; height: 16; radius: 8; color: "#C9C4B8" }
        Word { x: root.width - 60; text: "Close" }
        Rectangle { y: root.strip + 48; width: root.width; height: 1; color: "#2A2927" }
        Text { x: 128; y: 118; text: "Working \u00B7 reviewing #606"; color: "#ECE7DC"; font.family: "Segoe UI"; font.pixelSize: 20; font.weight: Font.DemiBold }
    }
}
