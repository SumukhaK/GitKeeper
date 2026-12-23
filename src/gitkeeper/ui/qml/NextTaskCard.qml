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
    readonly property string homeState: homeViewModel ? homeViewModel.state : "idle"
    // Why no build can start from Home's state; empty when one can.
    readonly property string waitReason: homeState === "authenticating" ? t["nextTask.signingIn"]
        : homeState === "auth_needed" ? t["nextTask.signIn"]
        : homeState === "paused" || homeState === "idle" ? t["nextTask.paused"] : ""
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
        : waitReason !== "" ? waitReason
        : !promptAvailable ? t["nextTask.noPrompt"] : ""
    readonly property bool canStart: hasTask && !blocked && waitReason === "" && promptAvailable && !busy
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
            objectName: "nextTaskFootnote"
            Layout.fillWidth: true
            visible: root.hasTask && !root.activeReview
            text: root.waitReason !== "" && !root.blocked && !root.busy
                ? root.waitReason : t["nextTask.footnote"]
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
            objectName: root.state === "error" ? "nextTaskRetry" : "nextTaskRefresh"
            visible: root.state !== "ready" && !root.activeReview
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
    // The builder asks for a handscroll of its own: indigo paper, two rollers,
    // and a "build" hanko. Same craft as the merge scroll, different action.
    Dialog {
        id: dialog
        objectName: "nextTaskDialog"
        // Kept from when it opens: a refresh must not swap the task being confirmed.
        property string repository: ""
        property int number: 0
        property string body: ""
        onAboutToShow: {
            repository = root.homeViewModel.nextTaskRepository
            number = root.homeViewModel.nextTaskNumber
            body = root.dialogText
        }
        modal: true
        title: t["nextTask.dialogTitle"]
        parent: Overlay.overlay; anchors.centerIn: parent
        width: 460; standardButtons: Dialog.NoButton
        padding: 0
        palette.window: "#151C28"
        palette.windowText: "#DDE6F5"
        palette.text: "#DDE6F5"
        palette.button: "#243149"
        palette.buttonText: "#DDE6F5"
        palette.mid: "#2C3A52"
        palette.highlight: "#4F7CC9"
        palette.highlightedText: "#F4F7FD"

        background: Item {
            Rectangle {
                id: builderPaper
                anchors.fill: parent
                radius: 4
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#18202E" }
                    GradientStop { position: 0.5; color: "#151C28" }
                    GradientStop { position: 1.0; color: "#0F141D" }
                }
                border.width: 1
                border.color: "#2C3A52"
            }

            // Faint fibres in the paper. Static: nothing moves at rest.
            Canvas {
                anchors.fill: builderPaper
                renderStrategy: Canvas.Immediate
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    ctx.strokeStyle = "rgba(190, 210, 240, 0.045)"
                    ctx.lineWidth = 1
                    var seed = 29
                    function rnd() {
                        seed = (seed * 1103515245 + 12345) % 2147483648
                        return seed / 2147483648
                    }
                    for (var i = 0; i < 46; i++) {
                        var y = rnd() * height
                        var x = rnd() * width * 0.5
                        var len = width * (0.12 + rnd() * 0.5)
                        ctx.beginPath()
                        ctx.moveTo(x, y)
                        ctx.lineTo(x + len, y + rnd() * 2 - 1)
                        ctx.stroke()
                    }
                }
            }

            // Rollers down each side, with dark end caps.
            Rectangle {
                width: 8; height: parent.height + 24
                anchors.verticalCenter: parent.verticalCenter
                anchors.left: parent.left; anchors.leftMargin: -5
                radius: 3; color: "#243149"; border.width: 1; border.color: "#3C4F70"
                Rectangle {
                    width: parent.width; height: 3; radius: 1.5
                    anchors.top: parent.top; anchors.topMargin: 4
                    color: "#3C4F70"; opacity: 0.7
                }
            }
            Rectangle {
                width: 8; height: parent.height + 24
                anchors.verticalCenter: parent.verticalCenter
                anchors.right: parent.right; anchors.rightMargin: -5
                radius: 3; color: "#243149"; border.width: 1; border.color: "#3C4F70"
                Rectangle {
                    width: parent.width; height: 3; radius: 1.5
                    anchors.top: parent.top; anchors.topMargin: 4
                    color: "#3C4F70"; opacity: 0.7
                }
            }
            Rectangle {
                width: 14; height: 8; radius: 3
                anchors.left: parent.left; anchors.leftMargin: -7; anchors.top: parent.top; anchors.topMargin: -5
                color: "#2C3A52"
            }
            Rectangle {
                width: 14; height: 8; radius: 3
                anchors.right: parent.right; anchors.rightMargin: -7; anchors.top: parent.top; anchors.topMargin: -5
                color: "#2C3A52"
            }
            Rectangle {
                width: 14; height: 8; radius: 3
                anchors.left: parent.left; anchors.leftMargin: -7; anchors.bottom: parent.bottom; anchors.bottomMargin: -5
                color: "#2C3A52"
            }
            Rectangle {
                width: 14; height: 8; radius: 3
                anchors.right: parent.right; anchors.rightMargin: -7; anchors.bottom: parent.bottom; anchors.bottomMargin: -5
                color: "#2C3A52"
            }
        }

        header: Item {
            implicitHeight: 78
            Row {
                anchors.left: parent.left; anchors.leftMargin: 30
                anchors.verticalCenter: parent.verticalCenter
                spacing: 14
                Rectangle {
                    width: 40; height: 40; radius: 5
                    color: "#4F7CC9"; border.width: 1; border.color: "#EAF0FB"
                    Text {
                        objectName: "nextTaskBuilderHankoText"
                        anchors.centerIn: parent
                        text: "建"; color: "#F4F7FD"
                        font.family: "MS Gothic"; font.pixelSize: 23
                        Accessible.name: "Hanko seal"
                    }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 6
                    Text {
                        objectName: "nextTaskBuilderTitleText"
                        text: dialog.title
                        color: "#E8EEF8"
                        font.family: "Georgia"; font.pixelSize: 19; font.weight: Font.DemiBold
                    }
                    Rectangle {
                        width: 72; height: 2; radius: 1
                        color: "#4F7CC9"; opacity: 0.9
                    }
                }
            }
        }

        contentItem: Item {
            implicitHeight: dialogBody.implicitHeight + 16
            Text {
                id: dialogBody
                objectName: "nextTaskDialogText"
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                anchors.leftMargin: 30; anchors.rightMargin: 30; anchors.topMargin: 2
                text: dialog.body
                textFormat: Text.PlainText; wrapMode: Text.Wrap
                color: "#CDD8E8"
                font.family: "Georgia"; font.pixelSize: 13; lineHeight: 1.35
            }
        }

        footer: Item {
            implicitHeight: 64
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 30; anchors.rightMargin: 26
                anchors.topMargin: 6; anchors.bottomMargin: 16
                spacing: 10
                Item { Layout.fillWidth: true }
                GkButton {
                    objectName: "nextTaskDialogCancel"
                    text: t["reviews.cancel"]; tone: "ghost"; compact: true
                    foreground: "#A9B4C7"
                    onClicked: dialog.close()
                }
                GkButton {
                    objectName: "nextTaskDialogStart"
                    text: t["home.start"]; tone: "primary"; compact: true
                    fill: "#4F7CC9"; foreground: "#F4F7FD"
                    onClicked: {
                        root.startRequested(dialog.repository, dialog.number)
                        dialog.close()
                    }
                }
            }
        }
    }
}
