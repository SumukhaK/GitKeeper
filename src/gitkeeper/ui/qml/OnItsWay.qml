import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The build that runs now, below the pull requests in Reviews.
ColumnLayout {
    id: root
    property var build: ({})
    property var repositories: []
    property bool motionEnabled: true
    readonly property var t: i18n.strings
    visible: (build.number || 0) > 0
    spacing: 8
    Theme { id: theme }

    GroupHeading { objectName: "onItsWayHeading"; title: t["onItsWay.title"]; count: 1 }
    Rectangle {
        objectName: "onItsWayRow"
        readonly property string accessibleLabel: root.build.accessible || ""
        Layout.fillWidth: true
        implicitHeight: row.implicitHeight + 24
        radius: 12
        color: theme.surface
        border.width: 1
        border.color: theme.workingEdge
        Accessible.role: Accessible.Grouping
        Accessible.name: accessibleLabel

        RowLayout {
            id: row
            anchors.fill: parent
            anchors.leftMargin: 18; anchors.rightMargin: 18
            spacing: 12
            StateMark { name: "onItsWay"; mood: "working"; motionEnabled: root.motionEnabled }
            Seal {
                letters: root.build.seal || ""
                repository: root.build.repository || ""
                repositories: root.repositories
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                Label {
                    objectName: "onItsWayTitle"
                    Layout.fillWidth: true
                    text: "#" + root.build.number + " · " + root.build.title
                    textFormat: Text.PlainText; elide: Text.ElideRight
                    color: theme.textStrong; font.pixelSize: 14; font.weight: Font.DemiBold
                }
                Label {
                    objectName: "onItsWayLine"
                    Layout.fillWidth: true
                    text: root.build.line || ""
                    textFormat: Text.PlainText; wrapMode: Text.Wrap
                    color: theme.muted; font.pixelSize: 13
                }
            }
            StepStrip { name: "onItsWay" }
            Label {
                objectName: "onItsWayTimer"
                text: root.build.timer || ""
                color: theme.text; font.family: theme.mono; font.pixelSize: 13
            }
        }
    }
}
