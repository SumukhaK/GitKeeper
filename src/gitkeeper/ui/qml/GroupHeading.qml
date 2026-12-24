import QtQuick
import QtQuick.Controls

// The name of a group in Reviews and how many rows it has.
Row {
    id: root
    property string title: ""
    property int count: 0
    spacing: 9
    Accessible.role: Accessible.Heading
    Accessible.name: title + ", " + count
    Theme { id: theme }

    Label {
        text: root.title
        Accessible.ignored: true
        color: theme.textStrong; font.pixelSize: 13; font.weight: Font.DemiBold
    }
    Label {
        objectName: root.objectName + "Count"
        text: root.count
        Accessible.ignored: true
        color: theme.muted; font.pixelSize: 13
    }
}
