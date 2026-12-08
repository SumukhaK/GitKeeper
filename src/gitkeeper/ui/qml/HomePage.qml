import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    objectName: "homePage"
    property var homeViewModel: null
    property bool active: true
    property string motionPreference: ""
    readonly property bool motionEnabled: motionPreference !== "reduced" && motionPreference !== "disabled"
    readonly property bool quotaStacked: width < 760
    readonly property var t: i18n.strings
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

    Timer {
        objectName: "quotaRefreshTimer"; interval: 180000; repeat: true
        running: root.active && root.homeViewModel !== null
        triggeredOnStart: true
        onTriggered: root.homeViewModel?.pollQuota()
    }

    ColumnLayout {
        anchors.fill: parent
        RowLayout {
            Layout.fillWidth: true
            KitsuneChibi {
                objectName: "homeKitsune"
                width: 84; height: 84
                pose: root.homeViewModel ? root.homeViewModel.mascotPose : "sleep"
                motionEnabled: root.motionEnabled
                active: root.active
            }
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
            Rectangle {
                id: reviewChip
                objectName: "homeReviewChip"
                readonly property int roundNumber: root.homeViewModel
                    ? Math.min(root.homeViewModel.currentReviewRounds + 1,
                        root.homeViewModel.maxReviewRounds) : 0
                readonly property bool reReview: root.homeViewModel
                    ? root.homeViewModel.currentReviewRounds > 0 : false
                property string accessibleLabel: {
                    var pattern = reReview ? t["home.reReviewRoundAccessible"]
                        : t["home.reviewRoundAccessible"]
                    return pattern.replace("{n}", roundNumber)
                        .replace("{max}", root.homeViewModel ? root.homeViewModel.maxReviewRounds : 0)
                        .replace("{pr}", root.homeViewModel ? root.homeViewModel.currentPrNumber : 0)
                }
                visible: root.homeViewModel?.hasCurrentReview ?? false
                implicitWidth: reviewChipText.implicitWidth + 16
                implicitHeight: 18
                radius: 4
                color: root.homeViewModel?.currentPhase === "blocked"
                    ? theme.chipFailFill : theme.chipAccentFill
                border.color: root.homeViewModel?.currentPhase === "blocked"
                    ? theme.chipFailStroke : theme.chipAccentStroke
                Accessible.name: accessibleLabel
                Text {
                    id: reviewChipText
                    objectName: "homeReviewChipText"
                    anchors.centerIn: parent
                    property string accessibleLabel: reviewChip.accessibleLabel
                    text: {
                        var pattern = reviewChip.reReview ? t["home.reReviewRound"]
                            : t["home.reviewRound"]
                        return pattern.replace("{n}", reviewChip.roundNumber)
                            .replace("{max}", root.homeViewModel.maxReviewRounds)
                    }
                    color: root.homeViewModel?.currentPhase === "blocked"
                        ? theme.fail : theme.accent
                    font.family: theme.mono; font.pixelSize: 9; font.letterSpacing: 1.2
                    font.capitalization: Font.AllUppercase
                    Accessible.name: accessibleLabel
                }
            }
            Item { Layout.fillWidth: true }
        }
        RowLayout {
            Layout.fillWidth: true
            Repeater {
                model: [
                    { name: "homeStart", label: t["home.start"], action: "start",
                        tone: "primary" },
                    { name: "homeStop", label: t["home.stop"], action: "stop",
                        tone: "secondary" },
                    { name: "homeAuth", label: t["home.auth"], action: "checkAuth",
                        tone: "ghost" }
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
                text: root.homeViewModel ? [
                    root.homeViewModel.authStatus === "signed_in" ? t["home.signedIn"]
                        : root.homeViewModel.authStatus === "signed_out" ? t["home.signedOut"]
                        : t["home.authUnchecked"],
                    root.homeViewModel.currentPr,
                    t["home.queue"].replace("{n}", root.homeViewModel.queue),
                    root.homeViewModel.elapsed
                ].filter(function(part) { return part !== "" }).join(" · ") : ""
                color: root.homeViewModel?.authStatus === "signed_out" ? theme.fail : theme.muted
                font.family: theme.mono; font.pixelSize: 10
            }
            GkButton {
                objectName: "homeAutoFollow"; tone: "ghost"; compact: true
                text: root.homeViewModel?.autoFollow ? t["home.autoFollowOn"] : t["home.autoFollowOff"]
                Accessible.name: "Toggle auto-follow"; onClicked: root.homeViewModel.setAutoFollow(!root.homeViewModel.autoFollow)
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            visible: root.homeViewModel?.authFallback ?? false
            Label { text: t["home.signInCommands"]; color: theme.text; font.pixelSize: 12 }
            TextArea {
                objectName: "homeAuthCommands"
                property string accessibleLabel: "Sign-in commands"
                Accessible.name: accessibleLabel
                readOnly: true; text: root.homeViewModel ? root.homeViewModel.authCommands : ""
                Layout.fillWidth: true; Layout.preferredHeight: 64
                color: theme.text; font.family: theme.mono; font.pixelSize: 11
                background: Rectangle { color: theme.inset; radius: theme.radiusSmall }
            }
            GkButton {
                objectName: "homeOpenTerminal"; text: t["home.openTerminal"]; tone: "secondary"
                property string accessibleLabel: "Open a terminal for sign-in"
                Accessible.name: accessibleLabel; compact: true
                onClicked: root.homeViewModel.openTerminal()
            }
            Label { text: t["home.thirdRetry"]; color: theme.muted; font.pixelSize: 11 }
            TextField {
                id: retryCommand
                objectName: "homeRetryCommandInput"
                property string accessibleLabel: "Command for the third retry"
                Accessible.name: accessibleLabel
                Layout.fillWidth: true; placeholderText: "gh auth login"
                color: theme.text; placeholderTextColor: theme.dim
                font.family: theme.mono; font.pixelSize: 11
            }
            GkButton {
                objectName: "homeRetryAuth"; text: t["home.runRetry"]; tone: "primary"
                property string accessibleLabel: "Run the third auth retry"
                Accessible.name: accessibleLabel; compact: true
                onClicked: root.homeViewModel.retryAuth(retryCommand.text)
            }
        }

        GridLayout {
            Layout.fillWidth: true; Layout.fillHeight: true
            columns: root.quotaStacked ? 1 : 2
            columnSpacing: 12; rowSpacing: 12

            ListView {
                id: activity
                objectName: "homeActivity"
                property string accessibleLabel: "Activity log"
                Accessible.name: accessibleLabel
                Layout.row: root.quotaStacked ? 1 : 0
                Layout.column: 0
                Layout.fillWidth: true; Layout.fillHeight: true
                Layout.preferredWidth: 3
                clip: true
                model: root.homeViewModel ? root.homeViewModel.activity : []
                onCountChanged: if (root.homeViewModel?.autoFollow) positionViewAtEnd()
                delegate: Text {
                    width: activity.width; wrapMode: Text.Wrap
                    text: modelData.time + "  " + modelData.level + "  " + modelData.message
                    color: root.tone(modelData.level); font.family: theme.mono; font.pixelSize: 11
                }
                Text {
                    objectName: "homeActivityEmpty"; anchors.centerIn: parent; color: theme.dim
                    visible: activity.count === 0; text: t["home.noActivity"]; font.pixelSize: 11
                }
            }

            QuotaPanel {
                objectName: "quotaPanel"
                homeViewModel: root.homeViewModel
                motionEnabled: root.motionEnabled
                stacked: root.quotaStacked
                Layout.row: 0
                Layout.column: root.quotaStacked ? 0 : 1
                Layout.fillWidth: true
                Layout.fillHeight: !root.quotaStacked
                Layout.preferredWidth: root.quotaStacked ? -1 : 2
                Layout.preferredHeight: root.quotaStacked ? 250 : -1
                Layout.minimumHeight: root.quotaStacked ? 250 : 0
            }
        }
    }
}
