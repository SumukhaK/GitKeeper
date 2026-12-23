import QtQuick
import QtQuick.Controls

// Two letters on the repository's own colour.
Rectangle {
    required property var task
    implicitWidth: 24; implicitHeight: 24
    radius: theme.radiusChip
    color: theme.repoHues[task.hue]
    Accessible.ignored: true
    Theme { id: theme }
    Label {
        anchors.centerIn: parent
        text: parent.task.seal
        color: theme.canvas
        font.family: theme.sans; font.pixelSize: theme.fontCaption; font.weight: Font.DemiBold
    }
}
