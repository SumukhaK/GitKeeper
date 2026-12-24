import QtQuick

// Asks before a build starts, and says which task, branch and model it uses.
ConfirmDialog {
    id: dialog
    objectName: "nextTaskDialog"
    property var homeViewModel: null
    signal startRequested(string repository, int number)
    readonly property var t: i18n.strings
    // Kept from when it opens: a refresh must not swap the task being confirmed.
    property string repository: ""
    property int number: 0
    onAboutToShow: {
        repository = homeViewModel.nextTaskRepository
        number = homeViewModel.nextTaskNumber
        body = t["nextTask.dialogBody"].replace("{repo}", repository).replace("{n}", number)
            .replace("{branch}", homeViewModel.nextTaskBranch)
            .replace("{model}", homeViewModel.nextTaskModel)
    }
    seal: "建"
    title: t["nextTask.dialogTitle"]
    confirmText: t["nextTask.start"]
    cancelButton.objectName: "nextTaskDialogCancel"
    confirmButton.objectName: "nextTaskDialogStart"
    onConfirmed: startRequested(repository, number)
}
