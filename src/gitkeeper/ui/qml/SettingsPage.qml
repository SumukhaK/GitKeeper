import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "settings"

Item {
    id: root
    objectName: "settingsPage"
    property string section: "models"
    onSectionChanged: settingsScroll.contentY = 0
    signal folderWanted()
    signal exportWanted()
    property var settingsViewModel: null
    property bool active: false
    readonly property var t: i18n.strings
    onActiveChanged: if (active && root.settingsViewModel) root.settingsViewModel.refreshConnections()

    Theme { id: theme }

    Column {
        id: menu
        objectName: "settingsMenu"
        property int currentIndex: 0
        readonly property var entries: [["models", t["settings.models"]], ["repositories", t["settings.repositories"]],
            ["notifications", t["settings.notifications"]], ["general", t["settings.general"]],
            ["diagnostics", t["diagnostics.title"]]]
        width: 160
        spacing: theme.space4
        activeFocusOnTab: true
        Accessible.role: Accessible.PageTabList; Accessible.name: t["nav.settings"]
        Keys.onUpPressed: currentIndex = Math.max(0, currentIndex - 1)
        Keys.onDownPressed: currentIndex = Math.min(entries.length - 1, currentIndex + 1)
        Keys.onReturnPressed: root.section = entries[currentIndex][0]
        Keys.onEnterPressed: root.section = entries[currentIndex][0]
        Repeater {
            model: menu.entries
            delegate: Rectangle {
                id: entry
                required property var modelData
                required property int index
                readonly property bool current: root.section === modelData[0]
                objectName: "settingsMenu_" + modelData[0]
                width: menu.width; height: 34; radius: theme.radiusControl
                color: current ? theme.s2 : "transparent"
                border.width: menu.activeFocus && menu.currentIndex === index ? 2 : 0
                border.color: theme.accent
                Accessible.role: Accessible.PageTab; Accessible.name: modelData[1]
                Accessible.selected: current
                Accessible.onPressAction: choose()
                function choose() { menu.currentIndex = index; root.section = modelData[0] }
                TapHandler { onTapped: entry.choose() }
                Label {
                    anchors.fill: parent; leftPadding: theme.space12; rightPadding: theme.space8
                    verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
                    text: entry.modelData[1]
                    color: entry.current ? theme.ink : theme.ink2
                    font.family: theme.sans; font.pixelSize: theme.fontBody
                }
            }
        }
    }

    Flickable {
        id: settingsScroll
        objectName: "settingsScroll"
        anchors.fill: parent; anchors.leftMargin: menu.width + theme.space24
        anchors.bottomMargin: unsaved.visible ? unsaved.height + theme.space12 : 0
        clip: true
        contentWidth: width
        contentHeight: settingsColumn.implicitHeight + 24
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {
            palette.mid: theme.buttonLine
            palette.window: theme.raised
        }

        ColumnLayout {
            id: settingsColumn
            x: 2
            y: 2
            width: settingsScroll.width - 12
            spacing: 14

            GeneralSection {
                objectName: "settingsGeneral"
                visible: root.section === "general"
                Layout.fillWidth: true
                settingsViewModel: root.settingsViewModel
            }

            RepositoriesSection {
                objectName: "settingsRepositories"
                visible: root.section === "repositories"
                Layout.fillWidth: true
                settingsViewModel: root.settingsViewModel
            }

            ColumnLayout {
                id: connections
                objectName: "settingsConnections"
                visible: root.section === "models"
                Layout.fillWidth: true; spacing: 6

                Label {
                    text: t["settings.connections"]; Accessible.name: text
                    color: theme.text; font.pixelSize: 12; font.weight: Font.DemiBold
                }
                Label {
                    objectName: "settingsGithubStatus"; Accessible.name: text; color: theme.muted; font.family: theme.mono; font.pixelSize: 10
                    text: t["settings.github"] + (root.settingsViewModel ? root.settingsViewModel.connections.github : "") + (root.settingsViewModel && root.settingsViewModel.connections.account ? " · @" + root.settingsViewModel.connections.account : "") + "\n" + t["settings.opencode"] + (root.settingsViewModel ? root.settingsViewModel.connections.opencode : "")
                }
                Label { objectName: "settingsConfigOwner"; Accessible.name: text; color: theme.dim; font.family: theme.mono; font.pixelSize: 10; visible: root.settingsViewModel && root.settingsViewModel.configOwner !== ""
                    text: t["settings.configOwner"].replace("{owner}", root.settingsViewModel ? root.settingsViewModel.configOwner : "") }
                Label { objectName: "settingsOwnerHint"; Accessible.name: text; wrapMode: Text.Wrap; Layout.fillWidth: true; color: theme.dim; font.pixelSize: 10
                    visible: root.settingsViewModel && root.settingsViewModel.configOwner !== ""
                    text: t["settings.ownerHint"] }
                Label { objectName: "settingsOwnerNotice"; Accessible.name: text; wrapMode: Text.Wrap; Layout.fillWidth: true; color: theme.pass; font.pixelSize: 10
                    visible: text !== ""
                    text: root.settingsViewModel ? root.settingsViewModel.ownerNotice : "" }
                Label { objectName: "settingsGithubError"; Accessible.name: text; wrapMode: Text.Wrap; Layout.fillWidth: true; color: theme.fail; font.pixelSize: 10
                    visible: root.settingsViewModel && (root.settingsViewModel.connectionsError !== "" || root.settingsViewModel.connections.github_error)
                    text: root.settingsViewModel ? (root.settingsViewModel.connectionsError || root.settingsViewModel.connections.github_error || "") : "" }
                Label { objectName: "settingsOpencodeError"; Accessible.name: text; wrapMode: Text.Wrap; Layout.fillWidth: true; color: theme.fail; font.pixelSize: 10
                    visible: root.settingsViewModel && root.settingsViewModel.connections.opencode_error
                    text: root.settingsViewModel ? (root.settingsViewModel.connections.opencode_error || "") : "" }
                RowLayout {
                    spacing: 6
                    GkButton {
                        objectName: "settingsRefreshConnections"; text: t["settings.checkAgain"]
                        property string accessibleLabel: t["settings.connections"] + ": " + text
                        Accessible.name: accessibleLabel; tone: "secondary"; compact: true
                        onClicked: root.settingsViewModel.refreshConnections()
                    }
                    GkButton {
                        objectName: "settingsSignIn"; text: t["settings.signIn"]
                        tone: "primary"; compact: true
                        onClicked: root.settingsViewModel.signIn()
                    }
                }
                Label { objectName: "settingsSignInNotice"; Accessible.name: text; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: 10
                    visible: text !== ""; text: root.settingsViewModel?.signInNotice ?? ""; color: theme.pass }
                Label { objectName: "settingsProvidersHint"; text: t["settings.providersHint"]
                    textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true
                    Accessible.name: text; color: theme.muted; font.pixelSize: 10 }
            }

            DiagnosticsSettings {
                visible: root.section === "diagnostics"
                Layout.fillWidth: true
                settingsViewModel: root.settingsViewModel
                onFolderWanted: root.folderWanted()
                onExportWanted: root.exportWanted()
            }

            NotificationSettings {
                objectName: "settingsNotifications"
                visible: root.section === "notifications"
                Layout.fillWidth: true
                settingsViewModel: root.settingsViewModel
            }

            ColumnLayout {
                id: autopilot
                objectName: "settingsAutopilot"
                Layout.fillWidth: true
                spacing: 6

                Label {
                    objectName: "settingsAutopilotError"
                    visible: root.settingsViewModel
                        && root.settingsViewModel.autopilotError !== ""
                    text: root.settingsViewModel ? root.settingsViewModel.autopilotError : ""
                    textFormat: Text.PlainText
                    color: theme.fail
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                    Accessible.name: text
                }
            }

            ColumnLayout {
                id: autopilotModels
                objectName: "settingsAutopilotModels"
                visible: root.section === "models" && root.settingsViewModel !== null
                Layout.fillWidth: true
                spacing: 10

                Label {
                    text: t["settings.autopilotModels"]
                    color: theme.text
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    Accessible.name: text
                }
                RowLayout {
                    Label {
                        objectName: "settingsLadderSource"
                        Layout.fillWidth: true; elide: Text.ElideRight
                        text: t["settings.ladders"].replace("{source}",
                            root.settingsViewModel ? root.settingsViewModel.ladderSource : "")
                        textFormat: Text.PlainText
                        color: theme.dim
                        font.family: theme.mono
                        font.pixelSize: 10
                        Accessible.name: text
                    }
                    GkButton {
                        objectName: "settingsResetLadders"
                        text: t["settings.reset"]
                        tone: "ghost"
                        compact: true
                        onClicked: root.settingsViewModel.resetToConfig()
                    }
                }
                Repeater {
                    model: root.settingsViewModel ? root.settingsViewModel.modelNotices : []
                    delegate: Label {
                        required property var modelData
                        required property int index
                        objectName: "settingsModelNotice" + index
                        text: t[modelData.key].replace("{models}", modelData.models)
                        textFormat: Text.PlainText
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                        color: modelData.key === "settings.skippedModels" ? theme.dim : theme.fail
                        font.pixelSize: 11
                        Accessible.name: text
                    }
                }
                Label {
                    objectName: "settingsCatalogError"
                    visible: root.settingsViewModel && root.settingsViewModel.catalogError !== ""
                    text: (root.settingsViewModel ? root.settingsViewModel.catalogError : "")
                        + t["settings.catalogHint"]
                    textFormat: Text.PlainText
                    color: theme.fail
                    font.pixelSize: 11
                    Accessible.name: text
                }
                ModelsSection {
                    Layout.fillWidth: true
                    settingsViewModel: root.settingsViewModel
                }
            }
        }
    }

    UnsavedBar {
        id: unsaved
        anchors { left: settingsScroll.left; right: parent.right; bottom: parent.bottom; rightMargin: 12 }
        visible: root.section === "models" && count > 0
        settingsViewModel: root.settingsViewModel
    }
}
