import QtQuick
import QtQuick.Controls

// A repository's two letters. Its colour is the repository's place in Settings.
Rectangle {
    id: root
    property string letters: ""
    property string repository: ""
    property var repositories: []
    implicitWidth: 20; implicitHeight: 20; radius: 6
    color: ["#78BFC0", "#8DA6DB", "#B3A5DC", "#E0A7B0"][
        Math.max(0, repositories.indexOf(repository)) % 4]
    Theme { id: theme }
    Label {
        anchors.centerIn: parent
        text: root.letters
        color: theme.canvas; font.pixelSize: 11; font.weight: Font.Bold
    }
}
