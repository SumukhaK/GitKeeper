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
    spacing: theme.space16
    Theme { id: theme }

    component Ladder: ModelList {
        required property string ladder
        Layout.fillWidth: true; Layout.fillHeight: true
        Layout.preferredWidth: 1  // Equal shares.
        Layout.alignment: Qt.AlignTop
        catalog: root.catalog
        onAddWanted: (model) => root.settingsViewModel.addModel(ladder, model)
        onMoveWanted: (index, delta) => root.settingsViewModel.moveModel(ladder, index, delta)
        onRemoveWanted: (index) => root.settingsViewModel.removeModel(ladder, index)
    }

    RowLayout {
        spacing: theme.space12
        Label {
            objectName: "settingsProviders"
            Layout.fillWidth: true
            text: t["settings.providers"].replace("{providers}",
                root.settingsViewModel?.providers || t["settings.providersNone"])
            textFormat: Text.PlainText; wrapMode: Text.Wrap
            color: theme.ink; font.family: theme.sans; font.pixelSize: 13
        }
        GkButton {
            objectName: "settingsRefreshCatalog"
            text: t["settings.refresh"]
            onClicked: root.settingsViewModel.refreshCatalog()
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
}
