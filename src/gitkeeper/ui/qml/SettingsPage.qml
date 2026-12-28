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
    onActiveChanged: if (active && root.settingsViewModel) {
        root.settingsViewModel.refreshConnections()
        root.settingsViewModel.refreshEngines()
    }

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

            ModelsSection {
                visible: root.section === "models"
                Layout.fillWidth: true
                settingsViewModel: root.settingsViewModel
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
        }
    }

    UnsavedBar {
        id: unsaved
        anchors { left: settingsScroll.left; right: parent.right; bottom: parent.bottom; rightMargin: 12 }
        visible: root.section === "models" && count > 0
        settingsViewModel: root.settingsViewModel
    }
}
