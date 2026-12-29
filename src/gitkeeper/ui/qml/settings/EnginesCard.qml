import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

// Which coding tools this PC has, and the one button each of them needs.
Rectangle {
    id: root
    objectName: "settingsEnginesCard"
    property var settingsViewModel: null
    readonly property var t: i18n.strings
    readonly property var stateInks: ({ ready: theme.matcha, missing: theme.ink3,
        update: theme.kincha, repair: theme.kincha })
    readonly property var stateKeys: ({ missing: "settings.engineMissing",
        update: "settings.engineUpdate", repair: "settings.engineRepair" })
    readonly property var howKeys: ({ missing: "settings.engineHowInstall",
        update: "settings.engineHowUpdate", repair: "settings.engineHowRepair" })
    Layout.fillWidth: true
    implicitHeight: column.implicitHeight + 32
    radius: theme.radiusCard; color: theme.s1
    Accessible.role: Accessible.Grouping; Accessible.name: t["settings.engines"]
    Theme { id: theme }

    function engineLine(data) {
        if (data.state === "missing") return t["settings.engineMissing"]
        if (data.state === "update" || data.state === "repair")
            return t[root.stateKeys[data.state]] + " · " + data.error
        if (data.name === "opencode")
            return (root.settingsViewModel?.providers ?? "") !== ""
                ? t["settings.engineSignedIn"].replace("{providers}",
                    root.settingsViewModel.providers).replace("{n}", data.models)
                : t["settings.engineModels"].replace("{n}", data.models)
        return (data.models === 1
            ? t["settings.engineTestedOne"] : t["settings.engineTestedMany"]).replace("{n}", data.models)
    }

    ColumnLayout {
        id: column
        x: 20; y: 16
        width: parent.width - 40
        spacing: theme.space8
        RowLayout {
            Layout.fillWidth: true
            Label { objectName: "settingsEnginesHeading"; Layout.fillWidth: true; elide: Text.ElideRight
                text: t["settings.engines"]; color: theme.ink; font.family: theme.sans
                font.pixelSize: theme.fontBody; font.weight: Font.DemiBold
                Accessible.role: Accessible.Heading; Accessible.name: text }
            GkButton { objectName: "settingsCheckEngines"; text: t["settings.checkAgain"]
                compact: true; readonly property string accessibleLabel: t["settings.engines"] + ": " + text
                Accessible.name: accessibleLabel
                onClicked: {
                    root.settingsViewModel.refreshEngines()
                    root.settingsViewModel.refreshConnections()
                } }
        }
        Label { objectName: "settingsEnginesHint"; Layout.fillWidth: true; Accessible.name: text
            text: t["settings.enginesHint"]; textFormat: Text.PlainText; wrapMode: Text.Wrap
            color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption }
        Repeater {
            model: root.settingsViewModel ? root.settingsViewModel.engines : []
            delegate: RowLayout {
                id: row
                Layout.fillWidth: true
                required property var modelData
                required property int index
                objectName: "settingsEngine" + row.index
                spacing: theme.space8
                readonly property string accessibleLabel: row.modelData.label + ", " + engineLineLabel.text
                Accessible.role: Accessible.Grouping; Accessible.name: accessibleLabel
                Rectangle { objectName: "settingsEngineDot" + row.index; width: 8; height: 8; radius: 4
                    color: root.stateInks[row.modelData.state] ?? theme.ink3; Accessible.ignored: true }
                Label { objectName: "settingsEngineLabel" + row.index; Layout.preferredWidth: 120
                    text: row.modelData.label; elide: Text.ElideRight; Accessible.ignored: true
                    color: theme.ink; font.family: theme.sans; font.pixelSize: theme.fontBody }
                Label { id: engineLineLabel; objectName: "settingsEngineLine" + row.index
                    Layout.fillWidth: true; Layout.preferredWidth: 1; text: root.engineLine(row.modelData)
                    textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
                    color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption }
                GkButton { objectName: "settingsEngineHowTo" + row.index; compact: true
                    visible: row.modelData.installUrl !== "" && row.modelData.state !== "ready"
                    text: root.howKeys[row.modelData.state] ? t[root.howKeys[row.modelData.state]] : ""
                    readonly property string accessibleLabel: text + ", " + row.modelData.label
                    Accessible.name: accessibleLabel
                    onClicked: Qt.openUrlExternally(row.modelData.installUrl) }
                GkButton { objectName: "settingsEngineSignIn" + row.index; compact: true
                    visible: row.modelData.canSignIn; text: t["settings.signIn"]
                    readonly property string accessibleLabel: text + ", " + row.modelData.label
                    Accessible.name: accessibleLabel
                    onClicked: root.settingsViewModel.signInEngine(row.modelData.name) }
                Loader {
                    active: row.modelData.state === "ready" && row.modelData.name === "opencode"
                    visible: active  // An empty item still takes the row's spacing.
                    sourceComponent: GkButton {
                        objectName: "settingsRefreshCatalog"; text: t["settings.refresh"]; compact: true
                        readonly property string accessibleLabel: text + ", " + row.modelData.label
                        Accessible.name: accessibleLabel
                        onClicked: root.settingsViewModel.refreshCatalog()
                    }
                }
            }
        }
        Label { objectName: "settingsEnginesNotice"; Layout.fillWidth: true; Accessible.name: text
            visible: text !== "" && (root.settingsViewModel?.signInEngineName ?? "") !== ""
            text: root.settingsViewModel?.signInNotice ?? ""
            color: root.settingsViewModel?.signInFailed ? theme.beni : theme.matcha
            textFormat: Text.PlainText; wrapMode: Text.Wrap
            font.family: theme.sans; font.pixelSize: theme.fontCaption }
    }
}
