import QtQuick
import QtQuick.Controls

// Build, CI, Review, Merge: where a pull request is. Fix takes Review's place while it is fixed.
Row {
    id: root
    property string name: ""
    property string step: "build"
    property color mark: theme.working
    readonly property var t: i18n.strings
    readonly property int at: ["build", "ci", step === "fix" ? "fix" : "review", "merge"].indexOf(step)
    spacing: 7
    Theme { id: theme }

    Repeater {
        model: [t["onItsWay.build"], "CI", root.step === "fix" ? t["reviews.step.fix"]
            : t["onItsWay.review"], t["reviews.action.merge"]]
        delegate: Row {
            id: place
            readonly property bool current: index === root.at
            readonly property bool done: index < root.at
            spacing: 5
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                visible: index > 0
                width: 16; height: 2
                color: index <= root.at ? theme.working : theme.hairline
            }
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 7; height: 7; radius: 3.5
                color: place.done ? theme.working : place.current ? root.mark : "transparent"
                border.width: place.done || place.current ? 0 : 1
                border.color: theme.muted
            }
            Label {
                objectName: root.name + "Step" + index
                text: modelData
                color: place.current ? theme.textStrong : theme.muted
                font.pixelSize: 12; font.bold: place.current
            }
        }
    }
}
