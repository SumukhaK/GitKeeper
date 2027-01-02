import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "titlebar"

Rectangle {
    id: root

    objectName: "handscrollPanel"
    anchors.fill: parent
    color: theme.canvas
    visible: panelVisible
    z: 10
    property bool panelVisible: false
    property var settingsViewModel
    readonly property var reviewsModel: typeof appReviewsViewModel !== "undefined" ? appReviewsViewModel : null
    readonly property var homeModel: typeof appHomeViewModel !== "undefined" ? appHomeViewModel : null
    readonly property var queueModel: typeof appQueueViewModel !== "undefined" ? appQueueViewModel : null
    readonly property var repositories: (settingsViewModel?.repositories ?? []).map(
        function(entry) { return entry.name })
    readonly property var problemsModel: typeof appProblemsViewModel !== "undefined" ? appProblemsViewModel : null
    readonly property int problemCount: problemsModel ? problemsModel.openCount : 0
    // Below this width the title bar has no room for the account in every language.
    readonly property bool roomy: width >= 900
    readonly property int queueCount: reviewsModel ? reviewsModel.items.length : 0
    readonly property var t: i18n.strings
    readonly property var notifier: typeof appNotifier !== "undefined" ? appNotifier : null
    signal closeRequested()
    signal openRequested()

    Theme { id: theme }

    function openReviews(repository, number) {
        if (root.reviewsModel) root.reviewsModel.focusOn(repository, number)
        pageStack.currentIndex = 1
    }

    component PageTab: GkButton {
        id: tab
        property bool current: false
        tone: "tab"; implicitHeight: 48
        font.pixelSize: 14; font.weight: current ? Font.DemiBold : Font.Normal
        foreground: current ? tabTheme.ink : tabTheme.ink2
        Theme { id: tabTheme }
        Rectangle {
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            anchors { leftMargin: tab.leftPadding; rightMargin: tab.rightPadding }
            height: 2; visible: tab.current; color: tab.foreground
        }
    }

    Connections {
        target: root.notifier
        function onOpened(repository, number) {
            root.openRequested()
            if (number) root.openReviews(repository, number)
            else pageStack.currentIndex = 0
        }
    }

    // What the owner is looking at needs no notification.
    Binding {
        target: root.notifier; when: root.notifier !== null
        property: "seenPage"
        value: root.panelVisible && root.Window.active && root.Window.visibility !== Window.Hidden
            ? pageStack.currentIndex : -1
    }

    Connections {
        target: root.homeModel
        function onOpenReviews(repository, number) { root.openReviews(repository, number) }
    }

    ProblemSheet {
        id: problemSheet
        problems: root.problemsModel
        onModelsWanted: { settingsPage.section = "models"; pageStack.currentIndex = 2 }
    }

    ExportDialog { id: exportDialog; settingsViewModel: root.settingsViewModel }

    // Clearing solves every problem, so the counts and lists follow.
    readonly property bool diagnosticsBusy: settingsViewModel?.diagnosticsBusy ?? false
    onDiagnosticsBusyChanged: if (!diagnosticsBusy) problemsModel?.refresh()

    onPanelVisibleChanged: if (panelVisible) pageStack.currentIndex = 0

    property int pageBefore: 0
    function showDiagnostics() {
        if (diagnosticsPage.active) return
        pageBefore = pageStack.currentIndex
        pageStack.currentIndex = diagnosticsPage.StackLayout.index
    }
    Shortcut {
        sequence: "Ctrl+Shift+L"
        enabled: root.panelVisible && !!root.problemsModel
        onActivated: root.showDiagnostics()
    }
    Shortcut {
        sequence: "Esc"
        enabled: diagnosticsPage.active && !problemSheet.opened
        onActivated: diagnosticsPage.backRequested()
    }
    Shortcut {
        sequence: "Ctrl+Shift+Q"
        enabled: root.panelVisible && !!root.queueModel
        onActivated: pageStack.currentIndex = 3
    }
    Shortcut {
        sequence: "Esc"
        enabled: queuePage.active && !queuePage.usesEsc && !problemSheet.opened
        onActivated: queuePage.backRequested()
    }

    // Home has a clock of its own; under the other tabs this one follows a run.
    Timer {
        interval: 1000; repeat: true
        running: root.panelVisible && pageStack.currentIndex !== 0
        onTriggered: root.homeModel?.followRun()
    }

    TitleBand {
        objectName: "titleBand"
        readonly property real strip: root.Window.window?.strip ?? 0
        y: -strip; width: parent.width; height: strip + 48
        style: strip > 0 ? root.settingsViewModel?.titleBar ?? "turns" : ""
        styles: root.settingsViewModel?.titleStyles ?? []
        page: theme.canvas
        motionEnabled: homePage.motionEnabled && (root.settingsViewModel?.titleBarMotion ?? true)
        active: root.panelVisible
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 20
            Layout.rightMargin: 20
            spacing: root.roomy ? theme.space12 : theme.space8

            FoxMark {
                objectName: "foxLogoMark"
                implicitWidth: 24; implicitHeight: 24
            }

            Text {
                objectName: "panelBrandText"
                text: "GitKeeper"
                color: theme.ink
                font.family: theme.sans
                font.pixelSize: theme.fontBody
                font.weight: Font.DemiBold
                Layout.rightMargin: root.roomy ? theme.space12 : 0
                Layout.fillWidth: !root.roomy; Layout.maximumWidth: Layout.preferredWidth
                Layout.preferredWidth: Math.ceil(implicitWidth)  // Half a pixel less would cut it off.
                elide: Text.ElideRight
            }

            PageTab {
                objectName: "homeTabButton"
                text: t["nav.home"]
                current: pageStack.currentIndex === 0 || queuePage.active
                onClicked: pageStack.currentIndex = 0
            }
            PageTab {
                objectName: "reviewsTabButton"
                text: t["nav.reviews"]
                badge: root.reviewsModel && root.reviewsModel.youCount > 0
                    ? String(root.reviewsModel.youCount) : ""
                current: pageStack.currentIndex === 1
                onClicked: pageStack.currentIndex = 1
            }
            PageTab {
                objectName: "settingsTabButton"
                text: t["nav.settings"]
                current: pageStack.currentIndex === 2
                onClicked: pageStack.currentIndex = 2
            }

            Item { Layout.fillWidth: true }

            Rectangle {
                visible: root.roomy && panelAccount.text !== ""
                implicitWidth: 8; implicitHeight: 8; radius: 4
                color: theme.pass
            }
            Label {
                id: panelAccount
                objectName: "panelAccount"
                Layout.fillWidth: true; Layout.maximumWidth: Layout.preferredWidth
                Layout.preferredWidth: Math.min(Math.ceil(implicitWidth), 120)
                text: root.homeModel?.authStatus === "signed_out" ? "" : root.homeModel?.githubAccount ?? ""
                visible: root.roomy && text !== ""; elide: Text.ElideRight
                color: theme.ink2; font.family: theme.sans; font.pixelSize: 13
            }

            RowLayout {
                objectName: "handscrollAutopilot"
                spacing: 6

                Text {
                    text: t["settings.autopilot"]
                    color: theme.ink2
                    font.family: theme.sans
                    font.pixelSize: 13
                    Accessible.name: text
                }

                GkSwitch {
                    objectName: "handscrollAutopilotSwitch"
                    checked: root.settingsViewModel
                        ? root.settingsViewModel.autopilotEnabled : false
                    Accessible.name: t["settings.autopilot"]
                    onToggled: {
                        if (root.settingsViewModel) {
                            root.settingsViewModel.setAutopilotEnabled(checked)
                        }
                    }
                }
            }

            GkButton {
                objectName: "handscrollCloseButton"
                text: t["panel.close"]
                tone: "ghost"
                compact: true
                onClicked: root.closeRequested()
            }
        }

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 1
            color: theme.hairline
        }

        StackLayout {
            id: pageStack
            objectName: "handscrollPages"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.leftMargin: 20
            Layout.rightMargin: 20
            Layout.topMargin: 16
            Layout.bottomMargin: 16

            HomePage {
                id: homePage
                onQueueRequested: if (root.queueModel) pageStack.currentIndex = 3
                homeViewModel: root.homeModel
                active: root.panelVisible && pageStack.currentIndex === 0
                onProblemWanted: (id) => root.problemsModel.open(id)
                onDiagnosticsWanted: root.showDiagnostics()
                motionPreference: root.settingsViewModel
                    ? root.settingsViewModel.motion_preference : ""
                repositories: root.repositories
                footerItem: footerLine
            }

            ReviewsPage {
                reviewsViewModel: typeof appReviewsViewModel !== "undefined" ? appReviewsViewModel : null
                onItsWay: root.homeModel?.onItsWay ?? ({})
                motionEnabled: homePage.motionEnabled
                onStartWanted: root.homeModel.start()
                onWhyWanted: (id) => id ? root.problemsModel.open(id) : root.showDiagnostics()
                repositories: root.repositories
            }

            SettingsPage {
                id: settingsPage
                settingsViewModel: root.settingsViewModel
                onFolderWanted: root.problemsModel?.openLogs()
                onExportWanted: exportDialog.open()
                active: root.panelVisible && pageStack.currentIndex === 2
            }

            QueuePage {
                id: queuePage
                queueViewModel: root.queueModel
                builderCard: root.homeModel ? root.homeModel.builderCard : ({})
                active: root.panelVisible && pageStack.currentIndex === 3
                onBackRequested: pageStack.currentIndex = 0
                // However the owner leaves, Home shows the task that is first now.
                onActiveChanged: if (!active) root.homeModel?.reloadNextTask()
            }

            DiagnosticsPage {
                id: diagnosticsPage
                problems: root.problemsModel
                active: root.panelVisible && StackLayout.isCurrentItem
                onBackRequested: pageStack.currentIndex = root.pageBefore
                onExportWanted: exportDialog.open()
            }
        }

        Rectangle {
            id: footerLine
            Layout.fillWidth: true
            implicitHeight: 1
            color: theme.hairline
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 20
            Layout.rightMargin: 20
            Layout.topMargin: 9
            Layout.bottomMargin: 9
            spacing: 10

            Text {
                objectName: "panelAutopilotStatus"
                Layout.fillWidth: true
                text: root.homeModel ? root.homeModel.footer : ""
                color: theme.muted
                font.pixelSize: 12
                maximumLineCount: 1
                elide: Text.ElideRight
                Accessible.name: text
            }

            GkButton {
                objectName: "panelProblemCount"
                // No part of the row's height: the page must not move when a problem comes.
                Layout.topMargin: -theme.space12; Layout.bottomMargin: -theme.space12
                visible: root.problemCount > 0
                text: root.problemCount === 1 ? t["details.one"]
                    : t["details.many"].replace("{n}", root.problemCount)
                tone: "ghost"; compact: true
                foreground: theme.fail
                onClicked: root.showDiagnostics()
            }

            Text {
                objectName: "panelQueueCount"
                text: root.queueCount === 0 ? t["queue.empty"]
                    : root.queueCount === 1 ? t["queue.one"]
                    : t["queue.many"].replace("{n}", root.queueCount)
                color: theme.ink2
                font.family: theme.sans
                font.pixelSize: 12
                Accessible.name: text
            }
        }
    }
}
