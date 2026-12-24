import QtQuick
import QtQuick.Layouts
import ".."

// Which models review.
ColumnLayout {
    id: root
    property var settingsViewModel: null
    readonly property var t: i18n.strings
    Theme { id: theme }
    spacing: theme.space16

    ModelList {
        Layout.fillWidth: true
        name: "settingsReview"
        title: t["settings.reviewModels"]
        hint: t["settings.reviewModelsHint"]
        rows: root.settingsViewModel?.reviewModels ?? []
        catalog: root.settingsViewModel?.catalogModels ?? []
        onAddWanted: (model) => root.settingsViewModel.addModel("review", model)
        onMoveWanted: (index, delta) => root.settingsViewModel.moveModel("review", index, delta)
        onRemoveWanted: (index) => root.settingsViewModel.removeModel("review", index)
    }
}
