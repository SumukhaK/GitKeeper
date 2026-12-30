import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "settings"

Flickable {
    id: root
    objectName: "homePage"
    contentHeight: page.height; clip: true; boundsBehavior: Flickable.StopAtBounds
    interactive: contentHeight > height
    ScrollBar.vertical: ScrollBar {}
    signal problemWanted(int id)
    signal diagnosticsWanted()
    signal queueRequested()
    property var homeViewModel: null
    property bool active: true
    property string motionPreference: ""
    readonly property bool motionEnabled: motionPreference !== "reduced" && motionPreference !== "disabled"
    // Settings' repositories in their order, which gives each seal its colour.
    property var repositories: []
    readonly property bool building: ["starting", "running"].includes(homeViewModel?.builderState)
    readonly property string mood: {
        var moods = [builder.mood, reviewer.mood, homeViewModel?.headlineMood]
        if (["auth_needed", "error"].includes(homeViewModel?.state)) moods.push("problem")
        return ["working", "problem", "needsYou", "ready", "waiting"].find(mood => moods.includes(mood)) ?? "none"
    }
    readonly property var t: i18n.strings
    Component.onCompleted: if (homeViewModel) homeViewModel.refreshNextTask()
    onActiveChanged: if (active && homeViewModel) homeViewModel.refreshNextTask()

    Theme { id: theme }

    BuilderDialog {
        id: builderDialog
        motionEnabled: root.motionEnabled
        homeViewModel: root.homeViewModel
        onStartRequested: function(repository, number) {
            root.homeViewModel.startBuilder(repository, number)
        }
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
        id: page
        width: root.width; height: Math.max(root.height, implicitHeight)
        spacing: 14
        RowLayout {
            Layout.fillWidth: true
            Item {
                id: statusStage
                objectName: "homeStatusStage"
                Layout.fillWidth: true
                Layout.preferredHeight: 84
                readonly property bool canAnimate: root.motionEnabled && root.active
                    && root.Window.visibility !== Window.Minimized && root.Window.visibility !== Window.Hidden
                readonly property string pose: canAnimate
                    ? (root.homeViewModel ? root.homeViewModel.mascotPose : "sleep") : "sit"
                readonly property bool roaming: canAnimate && pose === "walk"
                readonly property real foxMin: Math.min(40, Math.max(0, width - homeFox.width))
                readonly property real foxMax: Math.max(foxMin, width - homeFox.width - 44)
                property bool moving: false

                onRoamingChanged: {
                    moving = roaming
                    if (!roaming) {
                        roam.stop()
                        homeFox.x = foxMin
                        homeFox.facing = 1
                    }
                }
                onWidthChanged: homeFox.x = Math.max(foxMin, Math.min(homeFox.x, foxMax))

                Kitsune {
                    id: homeFox
                    objectName: "homeKitsune"
                    width: 96; height: 86
                    x: statusStage.foxMin; y: 0
                    z: 1
                    pose: statusStage.pose
                    moving: statusStage.moving
                    motionEnabled: root.motionEnabled
                    active: root.active
                }

                Rectangle {
                    objectName: "homeStatusPlate"
                    z: 0
                    x: 100
                    width: Math.min(statusStage.width - x, homeStatus.width + 36)
                    height: statusStage.height
                    anchors.verticalCenter: parent.verticalCenter
                    color: theme.canvas
                }

                Row {
                    id: statusContent
                    objectName: "homeStatusContent"
                    z: 2
                    x: 108
                    width: Math.max(0, statusStage.width - x - 8)
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 8

                    StateMark {
                        name: "homeStatus"
                        width: 12; height: 12
                        anchors.verticalCenter: parent.verticalCenter
                        mood: root.mood
                        motionEnabled: root.motionEnabled
                    }
                    Label {
                        id: homeStatus
                        objectName: "homeStatus"; color: theme.ink; font.pixelSize: theme.fontTitle
                        font.weight: Font.DemiBold
                        width: Math.min(implicitWidth, Math.max(0, statusContent.width - 20))
                        elide: Text.ElideRight
                        text: root.homeViewModel ? root.homeViewModel.headline : "Idle"
                    }
                }

                SequentialAnimation {
                    id: roam
                    objectName: "homeKitsuneRoam"
                    running: statusStage.roaming
                    loops: Animation.Infinite
                    PropertyAction { target: statusStage; property: "moving"; value: true }
                    PropertyAction { target: homeFox; property: "facing"; value: 1 }
                    NumberAnimation {
                        target: homeFox; property: "x"
                        from: statusStage.foxMin
                        to: statusStage.foxMin + (statusStage.foxMax - statusStage.foxMin) * 0.34
                        duration: 2400; easing.type: Easing.InOutSine
                    }
                    PropertyAction { target: statusStage; property: "moving"; value: false }
                    PauseAnimation { duration: 600 }
                    PropertyAction { target: statusStage; property: "moving"; value: true }
                    NumberAnimation {
                        target: homeFox; property: "x"
                        to: statusStage.foxMin + (statusStage.foxMax - statusStage.foxMin) * 0.68
                        duration: 2000; easing.type: Easing.InOutSine
                    }
                    PropertyAction { target: statusStage; property: "moving"; value: false }
                    PauseAnimation { duration: 600 }
                    PropertyAction { target: statusStage; property: "moving"; value: true }
                    NumberAnimation {
                        target: homeFox; property: "x"
                        to: statusStage.foxMax
                        duration: 1400; easing.type: Easing.InOutSine
                    }
                    PropertyAction { target: statusStage; property: "moving"; value: false }
                    PropertyAction { target: homeFox; property: "facing"; value: -1 }
                    PauseAnimation { duration: 900 }
                    PropertyAction { target: statusStage; property: "moving"; value: true }
                    NumberAnimation {
                        target: homeFox; property: "x"
                        from: statusStage.foxMax
                        to: statusStage.foxMin + (statusStage.foxMax - statusStage.foxMin) * 0.4
                        duration: 2600; easing.type: Easing.InOutSine
                    }
                    PropertyAction { target: statusStage; property: "moving"; value: false }
                    PauseAnimation { duration: 500 }
                    PropertyAction { target: statusStage; property: "moving"; value: true }
                    NumberAnimation {
                        target: homeFox; property: "x"
                        to: statusStage.foxMin
                        duration: 2600; easing.type: Easing.InOutSine
                    }
                    PropertyAction { target: statusStage; property: "moving"; value: false }
                    PropertyAction { target: homeFox; property: "facing"; value: 1 }
                    PauseAnimation { duration: 1200 }
                }
            }
            GkButton {
                objectName: "homeAction"
                readonly property string slotName: root.homeViewModel?.mainAction ?? "start"
                text: slotName === "stop" ? t["home.stop"]
                    : slotName === "checkAuth" ? t["settings.signIn"] : t["home.start"]
                tone: slotName === "stop" ? "secondary" : "primary"; compact: true
                enabled: root.homeViewModel?.state !== "authenticating"
                Accessible.name: text
                onClicked: root.homeViewModel[slotName]()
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
                Layout.fillWidth: true; Layout.preferredHeight: Math.max(64, implicitHeight)
                color: theme.text; font.family: theme.mono; font.pixelSize: 12
                background: Rectangle { color: theme.inset; radius: theme.radiusSmall }
            }
            GkButton {
                objectName: "homeOpenTerminal"; text: t["home.openTerminal"]; tone: "secondary"
                compact: true
                onClicked: root.homeViewModel.openTerminal()
            }
            Label { text: t["home.thirdRetry"]; color: theme.muted; font.pixelSize: 12 }
            GkField {
                id: retryCommand
                objectName: "homeRetryCommandInput"
                property string accessibleLabel: t["home.thirdRetry"]
                Accessible.name: accessibleLabel
                placeholderText: "gh auth login"
                font.family: theme.mono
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
                id: builder
                objectName: "builderCard"
                Layout.fillWidth: true
                roleName: t["home.builder"]
                card: root.homeViewModel?.builderCard ?? ({})
                repositories: root.repositories
                motionEnabled: root.motionEnabled
                onPrimaryClicked: builderDialog.open()
                onSecondaryClicked: root.problemWanted(card.problem)
                onQueueClicked: root.queueRequested()
            }
            RoleCard {
                id: reviewer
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

        RowLayout {
            spacing: 14
            ActivityPanel {
                objectName: "homeActivityPanel"
                homeViewModel: root.homeViewModel
                Layout.fillWidth: true; Layout.fillHeight: true
                Layout.preferredWidth: 3
                Layout.minimumHeight: 180  // In a lower window the page scrolls.
                onProblemWanted: (id) => root.problemWanted(id)
                onDiagnosticsWanted: root.diagnosticsWanted()
                onQueueRequested: root.queueRequested()
            }
            QuotaPanel {
                objectName: "quotaPanel"
                homeViewModel: root.homeViewModel
                motionEnabled: root.motionEnabled
                Layout.fillWidth: true; Layout.fillHeight: true
                Layout.preferredWidth: 2
            }
        }
    }
}
