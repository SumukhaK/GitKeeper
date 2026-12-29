import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

// Which models build and which review, side by side, and the key for the OpenCode Go plan.
ColumnLayout {
    id: root
    property var settingsViewModel: null
    readonly property var t: i18n.strings
    readonly property var catalog: settingsViewModel?.catalogModels ?? []
    readonly property bool usesOpencode: settingsViewModel?.connections.opencode !== ""
    spacing: theme.space16
    Theme { id: theme }

    component Ladder: ModelList {
        required property string ladder
        Layout.fillWidth: true; Layout.fillHeight: true
        Layout.preferredWidth: 1  // Equal shares.
        Layout.alignment: Qt.AlignTop
        catalog: root.catalog
        settingsViewModel: root.settingsViewModel
        onAddWanted: (opener) => {
            addModelSheet.role = ladder
            addModelSheet.opener = opener
            addModelSheet.open()
        }
        onMoveWanted: (index, delta) => root.settingsViewModel.moveModel(ladder, index, delta)
        onRemoveWanted: (index) => root.settingsViewModel.removeModel(ladder, index)
    }

    EnginesCard {
        settingsViewModel: root.settingsViewModel
    }
    SignIns {
        Layout.fillWidth: true
        settingsViewModel: root.settingsViewModel
    }
    ColumnLayout {
        objectName: "settingsAutopilotModels"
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
            visible: root.usesOpencode && root.settingsViewModel && root.settingsViewModel.catalogError !== ""
            text: (root.settingsViewModel ? root.settingsViewModel.catalogError : "")
                + t["settings.catalogHint"]
            textFormat: Text.PlainText
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
            color: theme.fail
            font.pixelSize: 11
            Accessible.name: text
        }
    }
    RowLayout {
        spacing: theme.space12
        Label {
            objectName: "settingsProviders"
            visible: root.usesOpencode
            Layout.fillWidth: true
            text: t["settings.providers"].replace("{providers}",
                root.settingsViewModel?.providers || t["settings.providersNone"])
            textFormat: Text.PlainText; wrapMode: Text.Wrap
            color: theme.ink; font.family: theme.sans; font.pixelSize: 13
        }
    }
    GridLayout {
        objectName: "settingsLadders"
        columns: root.width < 760 ? 1 : 2
        columnSpacing: theme.space16; rowSpacing: theme.space16
        Ladder {
            ladder: "worker"; name: "settingsWorker"
            title: t["settings.fixModels"]; hint: t["settings.fixModelsHint"]
            rows: root.settingsViewModel?.workerModels ?? []
        }
        Ladder {
            ladder: "review"; name: "settingsReview"
            title: t["settings.reviewModels"]; hint: t["settings.reviewModelsHint"]
            rows: root.settingsViewModel?.reviewModels ?? []
        }
    }
    GoKeyCard {
        Layout.fillWidth: true
        settingsViewModel: root.settingsViewModel
    }
    AddModelSheet {
        id: addModelSheet
        settingsViewModel: root.settingsViewModel
        catalog: root.catalog
    }
}
