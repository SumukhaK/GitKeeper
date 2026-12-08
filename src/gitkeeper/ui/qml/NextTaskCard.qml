import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
Item {
    id: root
    objectName: "nextTaskCard"
    property var homeViewModel: null
    signal startRequested(string repository, int number)
    readonly property var t: i18n.strings
    readonly property string state: homeViewModel ? homeViewModel.nextTaskState : "none"
    readonly property bool hasTask: homeViewModel ? homeViewModel.hasNextTask : false
    readonly property bool activeReview: homeViewModel ? homeViewModel.hasCurrentReview : false
    readonly property bool paused: homeViewModel
        ? (homeViewModel.state === "paused" || homeViewModel.state === "idle") : true
    readonly property bool blocked: state === "blocked"
    readonly property bool stacked: width < 760
    readonly property bool promptAvailable: homeViewModel
        ? homeViewModel.nextTaskPromptAvailable : false
    readonly property string builderState: homeViewModel ? homeViewModel.builderState : "idle"
    readonly property string builderMessage: homeViewModel ? homeViewModel.builderMessage : ""
    readonly property bool busy: builderState === "starting" || builderState === "running"
    readonly property string ticket: homeViewModel ? "#" + homeViewModel.nextTaskNumber : ""
    readonly property string blockers: homeViewModel
        ? homeViewModel.nextTaskBlockedBy.map(function(n) { return "#" + n }).join(", ") : ""
    readonly property string startReason: !hasTask ? t["nextTask.none"]
        : blocked ? t["nextTask.waitingOn"].replace("{n}", blockers)
        : busy ? t["nextTask.busy"]
        : paused ? t["nextTask.paused"]
        : !promptAvailable ? t["nextTask.noPrompt"] : ""
    readonly property bool canStart: hasTask && !blocked && !paused && promptAvailable && !busy
    readonly property string meta: !hasTask ? ""
        : blocked ? t["nextTask.waitingOn"].replace("{n}", blockers)
        : (homeViewModel ? homeViewModel.nextTaskBranch : "")
    readonly property string afterText: t["nextTask.after"]
        .replace("{title}", homeViewModel ? homeViewModel.nextTaskTitle : "")
        .replace("{n}", homeViewModel ? homeViewModel.nextTaskNumber : "")
    readonly property string dialogText: homeViewModel
        ? t["nextTask.dialogBody"].replace("{repo}", homeViewModel.nextTaskRepository)
            .replace("{n}", homeViewModel.nextTaskNumber)
            .replace("{branch}", homeViewModel.nextTaskBranch)
            .replace("{model}", homeViewModel.nextTaskModel)
        : ""
    implicitHeight: content.implicitHeight + 24
    visible: homeViewModel !== null && !homeViewModel.nextTaskLoading
        && (activeReview ? hasTask : true)
    Theme { id: theme }
    Rectangle {
        anchors.fill: parent
        radius: theme.radius
        color: theme.surface
        border.width: 1
        border.color: theme.hairline
    }
    ColumnLayout {
        id: content
        anchors.fill: parent
        anchors.margins: 12
        spacing: 6
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Label {
                Layout.fillWidth: true
                text: t["nextTask.eyebrow"].replace("{repo}",
                    root.homeViewModel ? root.homeViewModel.nextTaskRepository : "")
                color: theme.dim
                font.family: theme.mono; font.pixelSize: 9; font.letterSpacing: 1.1
                font.capitalization: Font.AllUppercase
                elide: Text.ElideRight
            }
            GkButton {
                id: openButton
                objectName: "nextTaskOpen"
                text: t["nextTask.open"]; tone: "ghost"; compact: true
                visible: root.hasTask
                Accessible.name: text + " " + root.ticket
                KeyNavigation.tab: startButton
                onClicked: Qt.openUrlExternally(root.homeViewModel.nextTaskUrl)
            }
        }
        Label {
            objectName: root.activeReview ? "nextTaskAfter" : "nextTaskTitle"
            Layout.fillWidth: true
            visible: root.hasTask
            text: root.activeReview ? root.afterText
                : (root.homeViewModel ? root.homeViewModel.nextTaskTitle : "")
            color: root.activeReview || root.blocked ? theme.muted : theme.textStrong
            font.pixelSize: root.activeReview ? 11 : 15
            font.weight: root.activeReview ? Font.Normal : Font.DemiBold
            wrapMode: Text.Wrap; maximumLineCount: root.activeReview ? 1 : 2
            elide: Text.ElideRight
        }
        Label {
            objectName: "nextTaskMeta"; Layout.fillWidth: true
            visible: root.hasTask && !root.activeReview
            text: root.meta
            color: theme.dim; font.family: theme.mono; font.pixelSize: 10
            elide: Text.ElideRight
            Accessible.name: text
        }
        Label {
            objectName: "nextTaskBuilderStatus"
            Layout.fillWidth: true
            visible: root.busy || root.builderState === "failed" || root.builderState === "done"
            text: root.builderState === "starting" ? t["nextTask.starting"] : root.builderMessage
            color: root.builderState === "failed" ? theme.fail : theme.muted
            font.pixelSize: 11; wrapMode: Text.Wrap; elide: Text.ElideRight
            Accessible.name: text
        }

        GridLayout {
            Layout.fillWidth: true
            visible: root.hasTask && !root.activeReview
            columns: root.stacked ? 1 : 2
            columnSpacing: 8; rowSpacing: 6
            GkButton {
                id: startButton
                objectName: "nextTaskStart"
                Layout.fillWidth: root.stacked
                text: t["nextTask.start"]; tone: "primary"; compact: true
                enabled: root.canStart
                property string accessibleLabel: text
                    + (root.startReason === "" ? "" : " — " + root.startReason)
                Accessible.name: accessibleLabel
                KeyNavigation.tab: copyButton
                onClicked: dialog.open()
            }
            GkButton {
                id: copyButton
                objectName: "nextTaskCopy"
                Layout.fillWidth: root.stacked
                text: t["reviews.action.workerPrompt"]; tone: "secondary"; compact: true
                enabled: root.promptAvailable
                Accessible.name: text + " " + root.ticket
                KeyNavigation.tab: openButton
                onClicked: root.copyPrompt()
            }
        }
        Label {
            Layout.fillWidth: true
            visible: root.hasTask && !root.activeReview
            text: t["nextTask.footnote"]
            color: theme.dim; font.pixelSize: 10; elide: Text.ElideRight
        }
        Label {
            objectName: root.state === "none" ? "nextTaskNone" : "nextTaskError"
            Layout.fillWidth: true
            visible: (root.state === "none" || root.state === "error") && !root.activeReview
            text: root.state === "none" ? t["nextTask.none"]
                : (root.homeViewModel ? root.homeViewModel.nextTaskError : "")
            color: root.state === "error" ? theme.fail : theme.muted
            font.pixelSize: 11; wrapMode: Text.Wrap
        }
        GkButton {
            objectName: root.state === "none" ? "nextTaskRefresh" : "nextTaskRetry"
            visible: (root.state === "none" || root.state === "error") && !root.activeReview
            text: t["quota.refresh"]
            tone: "ghost"; compact: true
            onClicked: root.homeViewModel.reloadNextTask()
        }
        Text {
            id: copyFeedback
            objectName: "nextTaskCopied"
            visible: false
            text: t["reviews.copied"]; color: theme.pass; font.pixelSize: 10
        }
    }
    Timer {
        interval: 2000
        running: copyFeedback.visible
        onTriggered: copyFeedback.visible = false
    }

    TextEdit {
        id: copyBuffer
        visible: false
        textFormat: TextEdit.PlainText
    }
    function copyPrompt() {
        copyBuffer.text = root.homeViewModel ? root.homeViewModel.nextTaskPrompt : ""
        copyBuffer.selectAll(); copyBuffer.copy()
        copyFeedback.visible = true
    }
    Dialog {
        id: dialog
        objectName: "nextTaskDialog"
        modal: true
        title: t["nextTask.dialogTitle"]
        width: 420
        standardButtons: Dialog.NoButton
        contentItem: Label {
            objectName: "nextTaskDialogText"
            text: root.dialogText
            textFormat: Text.PlainText; wrapMode: Text.Wrap
            color: theme.text; font.pixelSize: 12
        }
        footer: RowLayout {
            spacing: 8
            Item { Layout.fillWidth: true }
            GkButton {
                objectName: "nextTaskDialogCancel"
                text: t["reviews.cancel"]; tone: "ghost"; compact: true
                onClicked: dialog.close()
            }
            GkButton {
                objectName: "nextTaskDialogStart"
                text: t["home.start"]; tone: "primary"; compact: true
                onClicked: {
                    root.startRequested(root.homeViewModel.nextTaskRepository,
                        root.homeViewModel.nextTaskNumber)
                    dialog.close()
                }
            }
        }
    }
}
