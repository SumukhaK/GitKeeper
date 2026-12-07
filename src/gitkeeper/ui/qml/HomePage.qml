import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    objectName: "homePage"
    property var homeViewModel: null
    property string motionPreference: ""
    readonly property bool motionEnabled: motionPreference !== "reduced" && motionPreference !== "disabled"
    Theme { id: theme }

    function tone(value) {
        var colors = { working: theme.pass, OK: theme.pass, WARN: theme.accent,
            auth_needed: theme.fail, error: theme.fail, ERROR: theme.fail }
        return colors[value] || theme.muted
    }

    Timer {
        objectName: "homeClock"; interval: 1000; repeat: true; running: root.visible
        onTriggered: root.homeViewModel?.tick()
    }

    ColumnLayout {
        anchors.fill: parent
        RowLayout {
            Layout.fillWidth: true
            Rectangle {
                width: 9; height: 9; radius: 4.5
                color: root.homeViewModel ? root.tone(root.homeViewModel.state) : theme.muted
            }
            Label {
                objectName: "homeStatus"; color: theme.textStrong; font.pixelSize: 18
                font.weight: Font.DemiBold
                text: (root.homeViewModel ? root.homeViewModel.status : "Idle") + (root.homeViewModel?.stage ? " · " + root.homeViewModel.stage : "")
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Repeater {
                model: [
                    { name: "homeStart", label: "Start", action: "start", tone: "primary" },
                    { name: "homeStop", label: "Stop", action: "stop", tone: "secondary" },
                    { name: "homeAuth", label: "Auth", action: "checkAuth", tone: "ghost" }
                ]
                delegate: GkButton {
                    objectName: modelData.name; text: modelData.label; tone: modelData.tone
                    property string accessibleLabel: modelData.label + " GitKeeper"
                    Accessible.name: accessibleLabel; compact: true
                    onClicked: root.homeViewModel[modelData.action]()
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Label {
                Layout.fillWidth: true; elide: Text.ElideRight
                text: root.homeViewModel ? [(root.homeViewModel.authStatus === "signed_in" ? "Signed in" : root.homeViewModel.authStatus === "signed_out" ? "Not signed in" : "Auth not checked yet."), root.homeViewModel.currentPr, "queue " + root.homeViewModel.queue, root.homeViewModel.elapsed].filter(function(part) { return part !== "" }).join(" · ") : ""
                color: root.homeViewModel?.authStatus === "signed_out" ? theme.fail : theme.muted
                font.family: theme.mono; font.pixelSize: 10
            }
            GkButton {
                objectName: "homeAutoFollow"; tone: "ghost"; compact: true
                text: root.homeViewModel?.autoFollow ? "Auto-follow on" : "Auto-follow off"
                Accessible.name: "Toggle auto-follow"; onClicked: root.homeViewModel.setAutoFollow(!root.homeViewModel.autoFollow)
            }
        }
        ListView {
            id: activity
            objectName: "homeActivity"
            property string accessibleLabel: "Activity log"
            Accessible.name: accessibleLabel
            Layout.fillWidth: true; Layout.fillHeight: true; clip: true
            model: root.homeViewModel ? root.homeViewModel.activity : []
            onCountChanged: if (root.homeViewModel?.autoFollow) positionViewAtEnd()
            delegate: Text {
                width: activity.width; wrapMode: Text.Wrap
                text: modelData.time + "  " + modelData.level + "  " + modelData.message
                color: root.tone(modelData.level); font.family: theme.mono; font.pixelSize: 11
            }
            Text {
                objectName: "homeActivityEmpty"; anchors.centerIn: parent; color: theme.dim
                visible: activity.count === 0; text: "No activity yet."; font.pixelSize: 11
            }
        }
    }
}
