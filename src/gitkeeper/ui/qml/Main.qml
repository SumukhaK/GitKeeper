import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window

    objectName: "companionWindow"
    width: 900
    height: 680
    minimumWidth: 720
    minimumHeight: 500 + strip
    readonly property bool ownTitleBar: typeof appOwnTitleBar === "undefined" || appOwnTitleBar
    flags: !ownTitleBar ? Qt.Window
        : Qt.Window | Qt.ExpandedClientAreaHint | Qt.NoTitleBarBackgroundHint | Qt.CustomizeWindowHint
        | Qt.WindowSystemMenuHint | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint | Qt.WindowCloseButtonHint
    // The height of the title bar that Windows leaves to GitKeeper.
    readonly property real strip: ownTitleBar ? SafeArea.margins.top : 0
    property real stripBefore: 0
    onStripChanged: {
        // Not a binding on the height: the owner may have resized the window.
        // While it is maximised or minimised the strip can differ, but not the height it returns to.
        if ([Window.Maximized, Window.FullScreen, Window.Minimized].includes(visibility)) return
        height += strip - stripBefore
        stripBefore = strip
    }
    visible: true
    title: "GitKeeper"
    color: theme.canvas
    // For every control in the window: what isn't named here comes from Windows, in light or dark.
    palette {
        text: theme.text; highlight: theme.accent; highlightedText: theme.accentInk
        mid: theme.controlLine; dark: theme.controlLine  // scroll bars
        toolTipBase: theme.surface; toolTipText: theme.text
    }
    property bool panelVisible: false
    property string motionPreference: "reduced"
    readonly property var t: i18n.strings
    readonly property string account: typeof appHomeViewModel !== "undefined" && appHomeViewModel ? appHomeViewModel.githubAccount : ""
    readonly property bool offline: typeof appHomeViewModel !== "undefined" && appHomeViewModel ? appHomeViewModel.githubOffline : false
    // Only a new look can tell that GitHub answers again.
    Timer { objectName: "launchRetry"; interval: 30000; repeat: true; running: window.offline; onTriggered: appHomeViewModel.refreshConnections() }
    Timer { interval: 50; running: true; repeat: false; onTriggered: if (typeof appHomeViewModel !== "undefined" && appHomeViewModel) appHomeViewModel.refreshConnections() }

    Theme { id: theme }

    ColumnLayout {
        anchors.centerIn: parent
        spacing: 0
        visible: !handscrollPanel.visible && !setupPage.visible  // Both cover it completely.

        FoxPet {
            Layout.alignment: Qt.AlignHCenter
            motionPreference: window.motionPreference
            onClicked: window.panelVisible = true
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 24
            text: "gitkeeper"
            color: theme.text
            font.family: theme.mono
            font.pixelSize: 23
            font.letterSpacing: 5
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 10
            text: t["app.tagline"]
            color: theme.muted
            font.pixelSize: 13
        }

        Rectangle {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 30
            implicitWidth: statusPill.width + 30
            implicitHeight: 30
            radius: 15
            color: theme.surface
            border.color: theme.hairline
            border.width: 1

            Row {
                id: statusPill
                anchors.centerIn: parent
                spacing: 9

                Rectangle {
                    visible: !window.offline
                    width: 6
                    height: 6
                    radius: 3
                    anchors.verticalCenter: parent.verticalCenter
                    color: theme.pass
                }

                Text {
                    objectName: "idleStatusText"
                    text: {
                        if (typeof appReviewsViewModel === "undefined" || !appReviewsViewModel) {
                            return t["reviews.unavailable"]
                        }
                        var waiting = appReviewsViewModel.items.length
                        if (waiting === 0) {
                            return window.offline ? t["reviews.offline"] : t["reviews.none"]
                        }
                        return (waiting === 1 ? t["reviews.one"] : t["reviews.many"])
                            .replace("{n}", waiting)
                    }
                    color: theme.muted
                    font.family: theme.mono
                    font.pixelSize: 11
                    Accessible.name: text
                }
            }
        }

        RowLayout {
            Layout.alignment: Qt.AlignHCenter; Layout.topMargin: 10; spacing: 8

            Text {
                objectName: "launchGithubStatus"; visible: text !== ""
                text: window.offline ? t["headline.offline"]
                    : window.account ? "GitHub: @" + window.account : ""
                color: window.offline ? theme.waiting : theme.muted
                font.family: theme.mono; font.pixelSize: 11
                Accessible.name: text
            }
            GkButton {
                objectName: "launchGithubButton"
                visible: !window.offline
                text: window.account ? t["app.switchAccount"] : t["settings.github"] + t["settings.signIn"]
                tone: "ghost"; compact: true
                implicitHeight: 32; activeFocusOnTab: true
                onClicked: if (typeof appHomeViewModel !== "undefined" && appHomeViewModel) appHomeViewModel.signInToGithub()
            }
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 16
            text: t["home.hint"]
            color: theme.dim
            font.pixelSize: 12
        }
    }

    HandscrollPanel {
        id: handscrollPanel
        settingsViewModel: appSettingsViewModel
        panelVisible: window.panelVisible
        onCloseRequested: window.panelVisible = false
        onOpenRequested: window.panelVisible = true
    }

    SetupPage {
        id: setupPage
        anchors.fill: parent
        setupViewModel: typeof appSetupViewModel !== "undefined" ? appSetupViewModel : null
    }
}
