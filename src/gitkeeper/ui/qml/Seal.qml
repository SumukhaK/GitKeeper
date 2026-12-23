import QtQuick
import QtQuick.Controls

// A repository's two letters. Its colour is the repository's place in Settings.
Rectangle {
    id: root
    property string letters: ""
    property string repository: ""
    property var repositories: []
    property int place: Math.max(0, repositories.indexOf(repository))
    property int size: 20
    implicitWidth: size; implicitHeight: size; radius: 6
    Accessible.ignored: true
    color: theme.repoHues[place % 4]
    Theme { id: theme }
    Label {
        anchors.centerIn: parent
        text: root.letters
        color: theme.canvas; font.pixelSize: 11; font.weight: Font.Bold
    }
}
