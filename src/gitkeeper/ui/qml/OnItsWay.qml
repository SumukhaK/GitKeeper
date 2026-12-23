import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The build that runs now, below the pull requests in Reviews.
ColumnLayout {
    id: root
    property var build: ({})
    property var repositories: []
    readonly property var t: i18n.strings
    visible: (build.number || 0) > 0
    spacing: 8
    Theme { id: theme }

    RowLayout {
        spacing: 9
        Label {
            text: t["onItsWay.title"]
            color: theme.textStrong; font.pixelSize: 13; font.weight: Font.DemiBold
        }
        Label { objectName: "onItsWayCount"; text: "1"; color: theme.muted; font.pixelSize: 13 }
    }
    Rectangle {
        objectName: "onItsWayRow"
        readonly property string accessibleLabel: root.build.accessible || ""
        Layout.fillWidth: true
        implicitHeight: row.implicitHeight + 24
        radius: 12
        color: theme.surface
        border.width: 1
        border.color: Qt.alpha(theme.pass, 0.45)
        Accessible.role: Accessible.Grouping
        Accessible.name: accessibleLabel

        RowLayout {
            id: row
            anchors.fill: parent
            anchors.leftMargin: 16; anchors.rightMargin: 16
            spacing: 12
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
            Repeater {
                model: [t["onItsWay.build"], "CI", t["onItsWay.review"], t["reviews.action.merge"]]
                delegate: Row {
                    id: step
                    readonly property bool current: index === 0
                    spacing: 5
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 7; height: 7; radius: 3.5
                        color: step.current ? theme.pass : "transparent"
                        border.width: step.current ? 0 : 1
                        border.color: theme.muted
                    }
                    Label {
                        objectName: "onItsWayStep" + index
                        text: modelData
                        color: step.current ? theme.textStrong : theme.muted
                        font.pixelSize: 12; font.bold: step.current
                    }
                }
            }
            Label {
                objectName: "onItsWayTimer"
                text: root.build.timer || ""
                color: theme.text; font.family: theme.mono; font.pixelSize: 13
            }
        }
    }
}
