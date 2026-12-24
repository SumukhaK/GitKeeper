import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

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

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 20
            Layout.rightMargin: 20
            Layout.topMargin: 14
            Layout.bottomMargin: 13
            spacing: 10

            FoxMark {
                objectName: "foxLogoMark"
            }

            Text {
                objectName: "panelBrandText"
                text: "GitKeeper"
                color: theme.text
                font.family: theme.mono
                font.pixelSize: 12
                font.letterSpacing: 2.2
                font.capitalization: Font.AllUppercase
            }

            Text {
                objectName: "panelRepository"
                visible: root.queueCount > 0
                text: root.queueCount > 0 ? root.reviewsModel.items[0].repository : ""
                color: theme.dim
                font.family: theme.mono
                font.pixelSize: 11
                elide: Text.ElideRight
                Layout.maximumWidth: 280
                Accessible.name: text
            }

            Item { Layout.fillWidth: true }

            RowLayout {
                objectName: "handscrollAutopilot"
                spacing: 6

                Text {
                    text: t["settings.autopilot"]
                    color: theme.muted
                    font.family: theme.mono
                    font.pixelSize: 10
                    font.letterSpacing: 0.4
                    Accessible.name: text
                }

                Switch {
                    objectName: "handscrollAutopilotSwitch"
                    checked: root.settingsViewModel
                        ? root.settingsViewModel.autopilotEnabled : false
                    Accessible.name: t["settings.autopilot"]
                    palette.highlight: theme.accent
                    palette.text: theme.text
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

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 20
            Layout.rightMargin: 20
            spacing: 24

            Column {
                spacing: 0
                GkButton {
                    id: homeTab
                    objectName: "homeTabButton"
                    text: t["nav.home"]
                    tone: "tab"
                    font.pixelSize: 12
                    font.weight: Font.Normal
                    readonly property bool current: pageStack.currentIndex === 0 || queuePage.active
                    foreground: current ? theme.text : theme.muted
                    onClicked: pageStack.currentIndex = 0
                }
                Rectangle {
                    width: parent.width
                    height: 2
                    color: homeTab.current ? theme.accent : "transparent"
                }
            }

            Column {
                spacing: 0

                GkButton {
                    id: reviewsTab
                    objectName: "reviewsTabButton"
                    text: t["nav.reviews"]
                    tone: "tab"
                    font.pixelSize: 12
                    font.weight: Font.Normal
                    badge: root.reviewsModel && root.reviewsModel.youCount > 0
                        ? String(root.reviewsModel.youCount) : ""
                    readonly property bool current: pageStack.currentIndex === 1
                    foreground: current ? theme.text : theme.muted
                    onClicked: pageStack.currentIndex = 1
                }

                Rectangle {
                    width: parent.width
                    height: 2
                    color: reviewsTab.current ? theme.accent : "transparent"
                }
            }

            Column {
                spacing: 0

                GkButton {
                    id: settingsTab
                    objectName: "settingsTabButton"
                    text: t["nav.settings"]
                    tone: "tab"
                    font.pixelSize: 12
                    font.weight: Font.Normal
                    readonly property bool current: pageStack.currentIndex === 2
                    foreground: current ? theme.text : theme.muted
                    onClicked: pageStack.currentIndex = 2
                }

                Rectangle {
                    width: parent.width
                    height: 2
                    color: settingsTab.current ? theme.accent : "transparent"
                }
            }

            Item { Layout.fillWidth: true }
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
                color: theme.dim
                font.family: theme.mono
                font.pixelSize: 10
                font.letterSpacing: 0.4
                Accessible.name: text
            }
        }
    }
}
