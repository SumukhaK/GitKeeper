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
    readonly property bool catalogFailed: usesOpencode && (settingsViewModel?.catalogError ?? "") !== ""
    readonly property bool canReset: settingsViewModel?.ladderSource === "set in the app"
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

    component Notice: Label {
        Layout.fillWidth: true
        textFormat: Text.PlainText; wrapMode: Text.Wrap
        color: theme.beni; font.family: theme.sans; font.pixelSize: theme.fontCaption
        Accessible.name: text
    }

    EnginesCard {
        settingsViewModel: root.settingsViewModel
    }
    SignIns {
        Layout.fillWidth: true
        settingsViewModel: root.settingsViewModel
    }
    RowLayout {
        objectName: "settingsModelNotices"
        visible: notices.count > 0 || root.catalogFailed || root.canReset
        spacing: theme.space12
        ColumnLayout {
            spacing: theme.space8
            Repeater {
                id: notices
                model: root.settingsViewModel ? root.settingsViewModel.modelNotices : []
                delegate: Notice {
                    required property var modelData
                    required property int index
                    objectName: "settingsModelNotice" + index
                    text: t[modelData.key].replace("{models}", modelData.models)
                    color: modelData.key === "settings.skippedModels" ? theme.ink2 : theme.beni
                }
            }
            Notice {
                objectName: "settingsCatalogError"
                visible: root.catalogFailed
                text: (root.settingsViewModel?.catalogError ?? "") + t["settings.catalogHint"]
            }
        }
        GkButton {
            objectName: "settingsResetLadders"
            visible: root.canReset
            text: t["settings.reset"]
            tone: "ghost"; compact: true
            onClicked: root.settingsViewModel.resetToConfig()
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
