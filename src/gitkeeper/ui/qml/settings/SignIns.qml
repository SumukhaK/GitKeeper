import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

// Which GitHub account is signed in and whose pull requests are watched, and what stops a sign-in.
Rectangle {
    id: root
    objectName: "settingsGithub"
    property var settingsViewModel: null
    readonly property var t: i18n.strings
    readonly property var connections: settingsViewModel?.connections ?? ({})
    implicitHeight: column.implicitHeight + 32
    radius: theme.radiusCard; color: theme.s1
    Accessible.role: Accessible.Grouping; Accessible.name: heading.text
    Theme { id: theme }

    component Line: Label {
        Layout.fillWidth: true
        visible: text !== ""
        textFormat: Text.PlainText; wrapMode: Text.Wrap
        color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
        Accessible.name: text
    }

    RowLayout {
        id: column
        x: 20; y: 16
        width: parent.width - 40
        spacing: theme.space12
        ColumnLayout {
            spacing: theme.space4
            Label { id: heading; objectName: "settingsGithubHeading"; Layout.fillWidth: true
                text: "GitHub"; color: theme.ink; font.family: theme.sans
                font.pixelSize: theme.fontBody; font.weight: Font.DemiBold
                Accessible.role: Accessible.Heading; Accessible.name: text }
            Line { objectName: "settingsGithubStatus"
                text: root.connections.account
                    ? t["settings.signedInAs"].replace("{account}", root.connections.account)
                    : t["settings.github"] + (root.connections.github ?? "") }
            Line { objectName: "settingsConfigOwner"
                readonly property string owner: root.settingsViewModel?.configOwner ?? ""
                text: (root.settingsViewModel?.ownerNotice ?? "")
                    || (owner ? t["settings.configOwner"].replace("{owner}", owner) : "") }
            Line { objectName: "settingsGithubError"; color: theme.beni
                text: root.settingsViewModel?.connectionsError || root.connections.github_error || "" }
            Line { objectName: "settingsOpencodeStatus"; visible: root.connections.opencode_out ?? false
                text: t["settings.opencode"] + (root.connections.opencode ?? "") }
            // The model notices below already show an error of the model list.
            Line { objectName: "settingsOpencodeError"; color: theme.beni
                visible: text !== "" && !root.settingsViewModel?.catalogError
                text: root.connections.opencode_error || "" }
            Line { objectName: "settingsSignInNotice"
                visible: text !== "" && !root.settingsViewModel?.signInEngineName
                text: root.settingsViewModel?.signInNotice ?? ""
                color: root.settingsViewModel?.signInFailed ? theme.beni : theme.matcha }
        }
        GkButton {
            objectName: "settingsSignIn"; text: t["settings.signIn"]
            visible: (root.connections.github_out || root.connections.opencode_out) ?? false
            tone: "primary"; compact: true
            onClicked: root.settingsViewModel.signIn()
        }
    }
}
