import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    objectName: "homePage"
    signal problemWanted(int id)
    signal diagnosticsWanted()
    property var homeViewModel: null
    property bool active: true
    property string motionPreference: ""
    readonly property bool motionEnabled: motionPreference !== "reduced" && motionPreference !== "disabled"
    // Settings' repositories in their order, which gives each seal its colour.
    property var repositories: []
    readonly property bool building: ["starting", "running"].includes(homeViewModel?.builderState)
    readonly property bool quotaStacked: width < 760
    readonly property var t: i18n.strings
    Component.onCompleted: if (homeViewModel) homeViewModel.refreshNextTask()
    onActiveChanged: if (active && homeViewModel) homeViewModel.refreshNextTask()

    Theme { id: theme }

    function tone(value) {
        var colors = { working: theme.pass, OK: theme.pass, WARN: theme.accent,
            auth_needed: theme.fail, error: theme.fail, ERROR: theme.fail }
        return colors[value] || theme.muted
    }

    BuilderDialog {
        id: builderDialog
        homeViewModel: root.homeViewModel
        onStartRequested: function(repository, number) {
            root.homeViewModel.startBuilder(repository, number)
        }
    }

    TextEdit { id: copyBuffer; visible: false; textFormat: TextEdit.PlainText }
    Timer { id: copied; interval: 2000 }
    function copyWorkerPrompt() {
        copyBuffer.text = homeViewModel.nextTaskPrompt
        copyBuffer.selectAll(); copyBuffer.copy()
        copied.restart()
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

    // Ticks faster than the lookup interval, which the view model enforces: a timer of
    // the same length can fire just early and skip every other lookup.
    Timer {
        objectName: "nextTaskTimer"; interval: 1000; repeat: true
        running: root.active && root.homeViewModel !== null && !building
        onTriggered: root.homeViewModel?.refreshNextTask()
    }

    ColumnLayout {
        anchors.fill: parent
        RowLayout {
            Layout.fillWidth: true
            Item {
                id: statusStage
                objectName: "homeStatusStage"
                Layout.fillWidth: true
                Layout.preferredHeight: 84
                readonly property var roamPoses: ["stretch", "scroll", "wrench", "gear", "clock", "leap"]
                readonly property string pose: root.homeViewModel ? root.homeViewModel.mascotPose : "sleep"
                readonly property bool roaming: root.motionEnabled && root.active
                    && roamPoses.indexOf(pose) >= 0
                readonly property real foxMax: Math.max(0, width - homeFox.width - 4)
                property string gait: "sit"

                onRoamingChanged: {
                    if (roaming) {
                        gait = "walk"
                    } else {
                        roam.stop()
                        homeFox.x = 0
                        gait = "sit"
                    }
                }
                onWidthChanged: homeFox.x = Math.min(homeFox.x, foxMax)

                KitsuneChibi {
                    id: homeFox
                    objectName: "homeKitsune"
                    width: 84; height: 84
                    x: 0; y: 0
                    z: 0
                    pose: statusStage.pose
                    gait: statusStage.gait
                    motionEnabled: root.motionEnabled
                    active: root.active
                }

                Rectangle {
                    objectName: "homeKitsunePrey"
                    z: 1
                    width: 5; height: 5; radius: 2.5
                    x: Math.min(statusStage.foxMax + 48, homeFox.x + 42)
                    y: 20
                    color: theme.accent
                    opacity: statusStage.roaming && homeFox.x < statusStage.foxMax - 36 ? 0.85 : 0
                    Behavior on opacity {
                        enabled: root.motionEnabled
                        NumberAnimation { duration: 220 }
                    }
                }

                Rectangle {
                    objectName: "homeStatusPlate"
                    z: 2
                    x: 100
                    width: Math.min(statusStage.width - x, homeStatus.width + 33)
                    height: 48
                    anchors.verticalCenter: parent.verticalCenter
                    color: theme.canvas
                    radius: theme.radiusSmall
                }

                Row {
                    id: statusContent
                    objectName: "homeStatusContent"
                    z: 3
                    x: 108
                    width: Math.max(0, statusStage.width - x - 8)
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 8

                    Rectangle {
                        width: 9; height: 9; radius: 4.5
                        anchors.verticalCenter: parent.verticalCenter
                        color: root.homeViewModel ? root.tone(root.homeViewModel.state) : theme.muted
                    }
                    Label {
                        id: homeStatus
                        objectName: "homeStatus"; color: theme.textStrong; font.pixelSize: 18
                        font.weight: Font.DemiBold
                        width: Math.min(implicitWidth, Math.max(0, statusContent.width - 17))
                        elide: Text.ElideRight
                        text: root.homeViewModel ? root.homeViewModel.headline : "Idle"
                    }
                }

                SequentialAnimation {
                    id: roam
                    objectName: "homeKitsuneRoam"
                    running: statusStage.roaming
                    loops: Animation.Infinite
                    PropertyAction { target: statusStage; property: "gait"; value: "walk" }
                    NumberAnimation {
                        target: homeFox; property: "x"
                        from: 0; to: statusStage.foxMax * 0.34
                        duration: 2400; easing.type: Easing.InOutSine
                    }
                    PropertyAction { target: statusStage; property: "gait"; value: "sniff" }
                    PauseAnimation { duration: 600 }
                    PropertyAction { target: statusStage; property: "gait"; value: "trot" }
                    NumberAnimation {
                        target: homeFox; property: "x"
                        to: statusStage.foxMax * 0.68
                        duration: 2000; easing.type: Easing.InOutSine
                    }
                    PropertyAction { target: statusStage; property: "gait"; value: "sniff" }
                    PauseAnimation { duration: 600 }
                    PropertyAction { target: statusStage; property: "gait"; value: "run" }
                    NumberAnimation {
                        target: homeFox; property: "x"
                        to: statusStage.foxMax
                        duration: 1400; easing.type: Easing.InOutSine
                    }
                    PropertyAction { target: statusStage; property: "gait"; value: "sit" }
                    PauseAnimation { duration: 900 }
                    PropertyAction { target: statusStage; property: "gait"; value: "walk" }
                    NumberAnimation {
                        target: homeFox; property: "x"
                        from: statusStage.foxMax; to: statusStage.foxMax * 0.4
                        duration: 2600; easing.type: Easing.InOutSine
                    }
                    PropertyAction { target: statusStage; property: "gait"; value: "sniff" }
                    PauseAnimation { duration: 500 }
                    PropertyAction { target: statusStage; property: "gait"; value: "trot" }
                    NumberAnimation {
                        target: homeFox; property: "x"
                        to: 0
                        duration: 2600; easing.type: Easing.InOutSine
                    }
                    PropertyAction { target: statusStage; property: "gait"; value: "sit" }
                    PauseAnimation { duration: 1200 }
                }
            }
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
                    compact: true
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
                objectName: "homeDiagnostics"; tone: "ghost"; compact: true
                text: t["diagnostics.all"]
                onClicked: root.diagnosticsWanted()
            }
            GkButton {
                objectName: "homeAutoFollow"; tone: "ghost"; compact: true
                text: root.homeViewModel?.autoFollow ? t["home.autoFollowOn"] : t["home.autoFollowOff"]
                onClicked: root.homeViewModel.setAutoFollow(!root.homeViewModel.autoFollow)
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            visible: root.homeViewModel?.authFallback ?? false
            Label { text: t["home.signInCommands"]; color: theme.text; font.pixelSize: 12 }
            TextArea {
                objectName: "homeAuthCommands"
                property string accessibleLabel: t["home.signInCommands"]
                Accessible.name: accessibleLabel
                readOnly: true; text: root.homeViewModel ? root.homeViewModel.authCommands : ""
                Layout.fillWidth: true; Layout.preferredHeight: 64
                color: theme.text; font.family: theme.mono; font.pixelSize: 11
                background: Rectangle { color: theme.inset; radius: theme.radiusSmall }
            }
            GkButton {
                objectName: "homeOpenTerminal"; text: t["home.openTerminal"]; tone: "secondary"
                compact: true
                onClicked: root.homeViewModel.openTerminal()
            }
            Label { text: t["home.thirdRetry"]; color: theme.muted; font.pixelSize: 11 }
            TextField {
                id: retryCommand
                objectName: "homeRetryCommandInput"
                property string accessibleLabel: t["home.thirdRetry"]
                Accessible.name: accessibleLabel
                Layout.fillWidth: true; placeholderText: "gh auth login"
                color: theme.text; placeholderTextColor: theme.dim
                font.family: theme.mono; font.pixelSize: 11
            }
            GkButton {
                objectName: "homeRetryAuth"; text: t["home.runRetry"]; tone: "primary"
                compact: true
                onClicked: root.homeViewModel.retryAuth(retryCommand.text)
            }
        }

        GridLayout {
            objectName: "homeCards"
            Layout.fillWidth: true
            columns: root.Window.width < 760 ? 1 : 2
            columnSpacing: 14; rowSpacing: 14
            uniformCellWidths: true

            RoleCard {
                objectName: "builderCard"
                Layout.fillWidth: true
                roleName: t["home.builder"]
                card: Object.assign({}, root.homeViewModel?.builderCard,
                    copied.running ? { secondary: t["reviews.copied"] } : {})
                repositories: root.repositories
                motionEnabled: root.motionEnabled
                onPrimaryClicked: builderDialog.open()
                onSecondaryClicked: card.problem ? root.problemWanted(card.problem)
                    : root.copyWorkerPrompt()
            }
            RoleCard {
                objectName: "reviewerCard"
                Layout.fillWidth: true
                roleName: t["home.reviewer"]
                card: root.homeViewModel?.reviewerCard ?? ({})
                repositories: root.repositories
                motionEnabled: root.motionEnabled
                onPrimaryClicked: card.state === "stoppedByYou" ? root.homeViewModel.start()
                    : root.homeViewModel.openReviewsFor(card.repository, card.number)
                onSecondaryClicked: card.problem ? root.problemWanted(card.problem)
                    : root.diagnosticsWanted()
            }
        }

        GridLayout {
            Layout.fillWidth: true; Layout.fillHeight: true
            columns: root.quotaStacked ? 1 : 2
            columnSpacing: 12; rowSpacing: 12

            ListView {
                id: activity
                objectName: "homeActivity"
                property string accessibleLabel: t["home.activityLog"]
                Accessible.name: accessibleLabel
                Layout.row: root.quotaStacked ? 1 : 0
                Layout.column: 0
                Layout.fillWidth: true; Layout.fillHeight: true
                Layout.preferredWidth: 3
                Layout.minimumHeight: 44
                clip: true
                model: root.homeViewModel ? root.homeViewModel.activity : []
                onCountChanged: if (root.homeViewModel?.autoFollow) positionViewAtEnd()
                delegate: RowLayout {
                    width: activity.width
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: modelData.time + "  " + modelData.level + "  " + modelData.message
                        color: root.tone(modelData.level); font.family: theme.mono; font.pixelSize: 12
                    }
                    GkButton {
                        objectName: "homeActivityDetails"
                        visible: modelData.problem > 0
                        text: t["details.show"]; tone: "ghost"; compact: true
                        Accessible.name: t["details.about"].replace("{what}", modelData.message)
                        onClicked: root.problemWanted(modelData.problem)
                    }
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
                Layout.fillHeight: true
                Layout.preferredWidth: root.quotaStacked ? -1 : 2
                Layout.preferredHeight: root.quotaStacked ? 250 : -1
                Layout.maximumHeight: root.quotaStacked ? 250 : Infinity
                Layout.minimumHeight: root.quotaStacked ? 130 : 0
            }
        }
    }
}
