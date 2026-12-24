import QtQuick

// Asks before a build starts, and says which task, models and branch it uses.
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
        facts = [
            { name: "Task", label: t["build.task"], value: homeViewModel.nextTaskTitle },
            { name: "Model", label: t["build.model"], value: homeViewModel.nextTaskModels },
            { name: "Branch", label: t["build.branch"], value: homeViewModel.nextTaskBranch, mono: true },
            { name: "Result", label: t["build.result"], value: t["build.onePr"] }
        ]
    }
    seal: "建"
    title: t["build.title"].replace("{n}", number).replace("{repository}", repository.split("/").pop())
    confirmText: t["nextTask.start"]
    cancelButton.objectName: "nextTaskDialogCancel"
    confirmButton.objectName: "nextTaskDialogStart"
    onConfirmed: startRequested(repository, number)
}
