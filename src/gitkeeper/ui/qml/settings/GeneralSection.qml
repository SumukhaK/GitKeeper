import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

// Language, motion, updates and the GitHub account.
Rectangle {
    id: root
    property var settingsViewModel: null
    readonly property var t: i18n.strings
    readonly property string account: settingsViewModel?.connections.account ?? ""
    readonly property string signOutError: settingsViewModel?.signOutError ?? ""
    readonly property string updateState: settingsViewModel?.updateState ?? ""
    readonly property var updateInks: ({ current: theme.matcha, updated: theme.matcha,
        behind: theme.accent, dirty: theme.beni, error: theme.beni })
    implicitHeight: column.implicitHeight + 32
    radius: theme.radiusCard; color: theme.s1
    Accessible.role: Accessible.Grouping; Accessible.name: t["settings.general"]
    Theme { id: theme }

    // A name with its details on the left, and what changes it on the right.
    component Entry: RowLayout {
        id: entry
        property string name
        property string details: ""
        property string detailsName: ""
        property color detailsInk: theme.ink2
        spacing: theme.space12
        ColumnLayout {
            spacing: 2
            Label {
                Layout.fillWidth: true; elide: Text.ElideRight
                text: entry.name
                color: theme.ink; font.family: theme.sans; font.pixelSize: theme.fontBody
                Accessible.name: text
            }
            Label {
                objectName: entry.detailsName
                Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText
                visible: text !== ""
                text: entry.details
                color: entry.detailsInk; font.family: theme.sans; font.pixelSize: theme.fontCaption
                Accessible.name: text
            }
        }
    }

    ColumnLayout {
        id: column
        x: 20; y: 16
        width: parent.width - 40
        spacing: theme.space16
        Label {
            Layout.fillWidth: true
            text: t["settings.general"]; elide: Text.ElideRight
            color: theme.ink; font.family: theme.sans
            font.pixelSize: theme.fontBody; font.weight: Font.DemiBold
            Accessible.role: Accessible.Heading; Accessible.name: text
        }
        Entry {
            name: t["settings.language"]
            GkComboBox {
                objectName: "settingsLanguage"
                implicitContentWidthPolicy: ComboBox.WidestText
                model: i18n.languageLabels
                currentIndex: i18n.languageIndex
                Accessible.name: t["settings.language"]
                onActivated: i18n.select_language(currentIndex)
            }
        }
        Entry {
            name: t["settings.motion"]
            GkComboBox {
                objectName: "settingsMotionPreference"
                readonly property var values: ["system", "reduced", "disabled"]
                function saved() {
                    return Math.max(0, values.indexOf(root.settingsViewModel?.motion_preference ?? ""))
                }
                implicitContentWidthPolicy: ComboBox.WidestText
                model: [t["settings.motionSystem"], t["settings.motionReduced"],
                    t["settings.motionDisabled"]]
                currentIndex: saved()
                onModelChanged: currentIndex = Qt.binding(saved)  // Another language starts the list anew.
                Accessible.name: t["settings.motion"]
                onActivated: {
                    root.settingsViewModel.set_motion_preference(values[currentIndex])
                    currentIndex = Qt.binding(saved)  // Goes back when it could not be saved.
                }
            }
        }
        Entry {
            name: t["settings.titleBar"]
            GkComboBox {
                objectName: "settingsTitleBar"
                readonly property var values: ["turns"].concat(root.settingsViewModel?.titleStyles ?? [])
                function saved() { return values.indexOf(root.settingsViewModel?.titleBar ?? "turns") }
                implicitContentWidthPolicy: ComboBox.WidestText
                model: values.map(value => t["settings.titleBar" + (value === "turns" ? "Turns" : value)])
                currentIndex: saved()
                onModelChanged: currentIndex = Qt.binding(saved)  // Another language starts the list anew.
                enabled: root.settingsViewModel?.titleBarMotion ?? true
                opacity: enabled ? 1 : 0.45
                Accessible.name: t["settings.titleBar"]
                onActivated: {
                    root.settingsViewModel.setTitleBar(values[currentIndex])
                    currentIndex = Qt.binding(saved)  // Goes back when it could not be saved.
                }
            }
        }
        Entry {
            name: t["settings.titleBarMotion"]
            details: t["settings.titleBarMotionHint"]
            GkSwitch {
                objectName: "settingsTitleBarMotion"
                function saved() { return root.settingsViewModel?.titleBarMotion ?? true }
                checked: saved()
                Accessible.name: t["settings.titleBarMotion"]
                Accessible.description: t["settings.titleBarMotionHint"]
                onToggled: {
                    root.settingsViewModel.setTitleBarMotion(checked)
                    checked = Qt.binding(saved)  // Goes back when it could not be saved.
                }
            }
        }
        Entry {
            objectName: "settingsUpdates"
            readonly property string version: root.settingsViewModel?.version ?? ""
            name: t["settings.updates"]
            details: (version ? "v" + version + " · " : "")
                + (root.settingsViewModel?.updateMessage ?? "")
            detailsName: "settingsUpdateStatus"
            detailsInk: root.updateInks[root.updateState] ?? theme.ink2
            GkButton {
                objectName: "settingsUpdateNow"
                text: t["settings.updateNow"]; tone: "primary"
                visible: root.settingsViewModel?.updateAvailable === true
                    && root.updateState !== "updating" && root.settingsViewModel.updateMode === "source"
                enabled: !root.settingsViewModel?.updateBusy
                onClicked: root.settingsViewModel.applyUpdate()
            }
            GkButton {
                objectName: "settingsOpenRelease"
                text: t["settings.openRelease"]; tone: "primary"
                visible: root.settingsViewModel?.updateAvailable === true
                    && root.settingsViewModel.updateMode === "packaged"
                onClicked: Qt.openUrlExternally(root.settingsViewModel.updateUrl)
            }
            GkButton {
                objectName: "settingsCheckUpdates"
                text: t["settings.check"]
                readonly property string accessibleLabel: t["settings.checkForUpdates"]
                Accessible.name: accessibleLabel
                enabled: !root.settingsViewModel?.updateBusy && root.updateState !== "unavailable"
                onClicked: root.settingsViewModel.checkForUpdates()
            }
        }
        Label {
            objectName: "settingsUpdateDetail"
            Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText
            visible: text !== ""
            text: root.settingsViewModel?.updateDetail ?? ""
            color: theme.muted; font.family: theme.mono; font.pixelSize: theme.fontCaption
            Accessible.name: text
        }
        Entry {
            name: "GitHub"
            details: root.account ? t["settings.signedInAs"].replace("{account}", root.account)
                : root.settingsViewModel?.connections.github ?? ""
            detailsName: "settingsAccount"
            GkButton {
                objectName: "settingsSignOut"
                text: t["settings.signOut"]; tone: "danger"
                onClicked: signOutDialog.open()
            }
        }
        Label {
            objectName: "settingsSignOutFeedback"
            Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText
            visible: text !== ""
            text: root.signOutError || (root.settingsViewModel?.signOutNotice ?? "")
            color: root.signOutError ? theme.beni : theme.matcha
            font.family: theme.sans; font.pixelSize: theme.fontCaption
            Accessible.name: text
        }
    }

    GkDialog {
        id: signOutDialog; objectName: "settingsSignOutDialog"; title: t["settings.signOutTitle"]
        contentItem: Text {
            objectName: "settingsSignOutWarning"; Accessible.name: text; textFormat: Text.PlainText; wrapMode: Text.Wrap
            text: t["settings.signOutWarning"]; color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
        }
        actions: [
            GkButton { objectName: "settingsSignOutCancel"; text: t["reviews.cancel"]; tone: "secondary"; onClicked: signOutDialog.close() },
            GkButton { objectName: "settingsSignOutConfirm"; text: t["settings.signOut"]; tone: "danger"; onClicked: { if (root.settingsViewModel) root.settingsViewModel.signOut(); signOutDialog.close() } }
        ]
    }
}
