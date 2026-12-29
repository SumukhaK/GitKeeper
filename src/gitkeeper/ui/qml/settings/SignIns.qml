import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

// Which GitHub account is signed in, and OpenCode when a list uses it, and whose pull requests are watched.
ColumnLayout {
    id: root
    objectName: "settingsConnections"
    property var settingsViewModel: null
    readonly property var t: i18n.strings
    readonly property bool usesOpencode: settingsViewModel?.connections.opencode !== ""
    spacing: 6
    Theme { id: theme }

    Label {
        text: t["settings.connections"]; Accessible.name: text
        color: theme.text; font.pixelSize: 12; font.weight: Font.DemiBold
    }
    Label {
        objectName: "settingsGithubStatus"; Accessible.name: text; color: theme.muted; font.family: theme.mono; font.pixelSize: 10
        text: t["settings.github"] + (root.settingsViewModel ? root.settingsViewModel.connections.github : "") + (root.settingsViewModel && root.settingsViewModel.connections.account ? " · @" + root.settingsViewModel.connections.account : "")
            + (root.usesOpencode ? "\n" + t["settings.opencode"] + (root.settingsViewModel ? root.settingsViewModel.connections.opencode : "") : "")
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
        visible: text !== ""; text: root.settingsViewModel?.signInNotice ?? ""
        color: root.settingsViewModel?.signInFailed ? theme.fail : theme.pass }
    Label { objectName: "settingsProvidersHint"; visible: root.usesOpencode; text: t["settings.providersHint"]
        textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true
        Accessible.name: text; color: theme.muted; font.pixelSize: 10 }
}
