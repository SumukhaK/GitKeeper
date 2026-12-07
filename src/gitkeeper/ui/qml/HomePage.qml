import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    objectName: "homePage"
    property var homeViewModel: null
    property string motionPreference: ""
    readonly property bool motionEnabled: motionPreference !== "reduced"
        && motionPreference !== "disabled"

    Theme { id: theme }

    function tone(value) {
        if (value === "working" || value === "OK") return theme.pass
        if (value === "auth_needed" || value === "error" || value === "ERROR") return theme.fail
        return value === "WARN" ? theme.accent : theme.muted
    }

    Timer {
        interval: 1000; repeat: true
        running: root.motionEnabled && root.homeViewModel?.state === "working"
        onTriggered: root.homeViewModel.tick()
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
                objectName: "homeStatus"
                text: (root.homeViewModel ? root.homeViewModel.status : "Idle")
                    + (root.homeViewModel?.stage ? " · " + root.homeViewModel.stage : "")
                color: theme.textStrong; font.pixelSize: 18; font.weight: Font.DemiBold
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
                text: root.homeViewModel
                    ? [root.homeViewModel.authMessage, root.homeViewModel.currentPr,
                        "queue " + root.homeViewModel.queue, root.homeViewModel.elapsed]
                        .filter(function(part) { return part !== "" }).join(" · ") : ""
                color: root.homeViewModel?.authStatus === "signed_out" ? theme.fail : theme.muted
                font.family: theme.mono; font.pixelSize: 10
            }
            GkButton {
                objectName: "homeAutoFollow"
                text: (root.homeViewModel ? root.homeViewModel.autoFollow : true)
                    ? "Auto-follow on" : "Auto-follow off"
                property string accessibleLabel: "Toggle auto-follow"
                Accessible.name: accessibleLabel; tone: "ghost"; compact: true
                onClicked: root.homeViewModel.setAutoFollow(!root.homeViewModel.autoFollow)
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
                objectName: "homeActivityEmpty"; anchors.centerIn: parent
                visible: activity.count === 0; text: "No activity yet."
                color: theme.dim; font.pixelSize: 11
            }
        }
    }
}
