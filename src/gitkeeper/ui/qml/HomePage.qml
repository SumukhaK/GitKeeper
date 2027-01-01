import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "settings"

Flickable {
    id: root
    objectName: "homePage"
    contentHeight: page.height; clip: interactive || kitsune.activity !== "peek"; boundsBehavior: Flickable.StopAtBounds
    interactive: contentHeight > height
    ScrollBar.vertical: ScrollBar {}
    signal problemWanted(int id)
    signal diagnosticsWanted()
    signal queueRequested()
    property var homeViewModel: null
    property bool active: true
    property string motionPreference: ""
    readonly property bool motionEnabled: motionPreference !== "reduced" && motionPreference !== "disabled"
    readonly property bool needsOwner: ["ready", "blocked"].some(state => reviewer.rows[0]?.state === state || reviewer.rows[1]?.state === state)
    // The card under Kitsune's paws. While she climbs, it is the one whose text she steps on.
    readonly property Item litCard: {
        if (kitsune.card) return kitsune.card
        if (["butterfly", "crouch", "pounce", "nap", "stretch", "teapot"].includes(kitsune.activity)) return activityPanel
        var under = kitsune.routeStep ? kitsune.lineById(kitsune.routeStep.lineId)?.item : null
        while (under && ![builder, reviewer, activityPanel, quotaPanel].includes(under)) under = under.parent
        return under ?? null
    }
    // Settings' repositories in their order, which gives each seal its colour.
    property var repositories: []
    property Item footerItem: null
    readonly property bool building: ["starting", "running"].includes(homeViewModel?.builderState)
    readonly property string mood: {
        var moods = [...builder.moods, ...reviewer.moods, homeViewModel?.headlineMood]
        if (["auth_needed", "error"].includes(homeViewModel?.state)) moods.push("problem")
        return ["working", "problem", "needsYou", "ready", "waiting"].find(mood => moods.includes(mood)) ?? "none"
    }
    readonly property var t: i18n.strings
    // The buttons of a row act on that row's own pull request and problem.
    function act(job) {
        if (job.state === "stoppedByYou") homeViewModel.start()
        else homeViewModel.openReviewsFor(job.repository, job.number)
    }
    function explain(job) {
        if (job.problem) problemWanted(job.problem)
        else diagnosticsWanted()
    }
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
                        property real kitsuneDip: 0; transform: Translate { y: homeStatus.kitsuneDip }
                        objectName: "homeStatus"; color: theme.ink; font.pixelSize: theme.fontTitle
                        font.weight: Font.DemiBold
                        width: Math.min(implicitWidth, Math.max(0, statusContent.width - 20))
                        wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight
                        text: root.homeViewModel ? root.homeViewModel.headline : "Idle"
                    }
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
                roleName: t["home.builders"]; summary: root.homeViewModel?.buildersSummary ?? ""
                rows: root.homeViewModel?.buildersRows ?? []
                start: rows[0]?.primary || ""
                repositories: root.repositories
                motionEnabled: root.motionEnabled; lit: root.litCard === this
                onStartClicked: builderDialog.open()
                onPrimaryClicked: job => root.act(job)
                onSecondaryClicked: job => root.explain(job)
                onQueueClicked: root.queueRequested()
            }
            RoleCard {
                id: reviewer
                objectName: "reviewerCard"
                Layout.fillWidth: true
                roleName: t["home.reviewer"]; summary: root.homeViewModel?.reviewerSummary ?? ""
                rows: root.homeViewModel?.reviewerRows ?? []
                repositories: root.repositories
                motionEnabled: root.motionEnabled; lit: root.litCard === this || root.needsOwner
                onPrimaryClicked: job => root.act(job)
                onSecondaryClicked: job => root.explain(job)
            }
        }

        RowLayout {
            spacing: 14
            ActivityPanel {
                id: activityPanel
                objectName: "homeActivityPanel"
                motionEnabled: root.motionEnabled; lit: root.litCard === this
                homeViewModel: root.homeViewModel
                Layout.fillWidth: true; Layout.fillHeight: true
                Layout.preferredWidth: 3
                Layout.minimumHeight: 180  // In a lower window the page scrolls.
                onProblemWanted: (id) => root.problemWanted(id)
                onDiagnosticsWanted: root.diagnosticsWanted()
                onQueueRequested: root.queueRequested()
            }
            QuotaPanel {
                id: quotaPanel
                objectName: "quotaPanel"
                homeViewModel: root.homeViewModel
                motionEnabled: root.motionEnabled; lit: root.litCard === this
                Layout.fillWidth: true; Layout.fillHeight: true
                Layout.preferredWidth: 2
            }
        }
    }

    KitsuneLayer {
        id: kitsune
        objectName: "kitsuneLayer"
        x: page.x
        y: page.y
        width: page.width
        height: clip ? footerTop : page.height
        z: 5
        builderCard: builder
        reviewerCard: reviewer
        activityPanel: activityPanel
        headlineText: homeStatus
        usageCard: quotaPanel
        obstacleRoot: page
        // She can't hide where the page scrolls, nor in Qt's software drawing, which doesn't clip shapes.
        footerItem: root.interactive || GraphicsInfo.api === GraphicsInfo.Software ? null : root.footerItem
        active: root.active
        motionEnabled: root.motionEnabled
        needsOwner: root.needsOwner
        merges: root.homeViewModel?.merges ?? 0
        kitsunes: root.homeViewModel?.kitsunes ?? []
        repository: root.homeViewModel?.kitsuneRepository ?? ""
        repositoryTails: root.homeViewModel?.kitsuneTails ?? ({})
    }
    KitsunePack {
        objectName: "kitsunePack"
        x: page.x; y: page.y; z: 5; width: page.width; height: page.height
        host: kitsune
    }
}
