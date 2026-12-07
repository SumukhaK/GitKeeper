import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property var reviewsViewModel
    property var workerPrompts: ({}); property var copyFeedback: ({}); property var mergeItem

    Theme { id: theme }

    TextEdit { id: copyBuffer; visible: false; textFormat: TextEdit.PlainText }
    function itemKey(item) { return item.repository + "#" + item.pr_number }
    function allows(item, action) { return item.allowed_actions.indexOf(action) !== -1 }
    function remember(store, key, value) {
        var updated = Object.assign({}, root[store]); updated[key] = value; root[store] = updated
    }
    function copyText(item, value) {
        copyBuffer.text = value; copyBuffer.selectAll(); copyBuffer.copy()
        remember("copyFeedback", itemKey(item), "Copied")
    }
    function copyPacket(item) {
        var packet = reviewsViewModel.review_packet(item.repository, item.pr_number)
        if (packet) {
            copyText(item, packet)
            reviewsViewModel.refresh()
        }
    }
    function recordVerdict(item, text) {
        var prompt = reviewsViewModel.submit_verdict(item.repository, item.pr_number, text)
        if (reviewsViewModel.error_message === "") {
            if (prompt) remember("workerPrompts", itemKey(item), prompt)
            reviewsViewModel.refresh()
        }
    }
    function copyCiPrompt(item) {
        var prompt = reviewsViewModel.ci_fix_prompt(item.repository, item.pr_number)
        if (prompt) { remember("workerPrompts", itemKey(item), prompt); copyText(item, prompt) }
    }
    function failed(item) {
        return item.phase === "changes_requested" || item.phase === "ci_failed" || item.phase === "blocked"
    }
    function phaseColor(item) {
        if (item.phase === "ready_to_merge") return theme.pass
        if (failed(item)) return theme.fail
        return theme.accent
    }
    function phaseFill(item) {
        if (item.phase === "ready_to_merge") return theme.chipPassFill
        if (failed(item)) return theme.chipFailFill
        return theme.chipAccentFill
    }
    function phaseStroke(item) {
        if (item.phase === "ready_to_merge") return theme.chipPassStroke
        if (failed(item)) return theme.chipFailStroke
        return theme.chipAccentStroke
    }
    function actionTone(action, item) {
        if (action === "reviewMerge") return "merge"
        if (action === "reviewVerdictRecord") return "primary"
        if (action === "reviewPacket") return item.phase === "review_needed" ? "primary" : "ghost"
        if (action === "reviewReset") return "danger"
        return "ghost"
    }

    ColumnLayout {
        id: autopilotBar
        objectName: "autopilotBar"
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        visible: !!reviewsViewModel && reviewsViewModel.autopilotEnabled
        height: visible ? implicitHeight + 8 : 0
        spacing: 2
        readonly property bool paused: !!reviewsViewModel && reviewsViewModel.autopilotPaused

        RowLayout {
            Layout.fillWidth: true
            Text {
                objectName: "autopilotStatusText"
                Layout.fillWidth: true
                text: reviewsViewModel ? "Autopilot: " + (autopilotBar.paused ? "paused" : "on") + " · " + reviewsViewModel.autopilotStatus : ""
                textFormat: Text.PlainText; wrapMode: Text.Wrap; font.bold: true; Accessible.name: text
                color: theme.text; font.pixelSize: 12
            }
            Switch {
                objectName: "autopilotPauseSwitch"
                checked: autopilotBar.paused
                text: checked ? "Resume autopilot" : "Pause autopilot"
                Accessible.name: text
                font.pixelSize: 11
                palette.window: theme.canvas
                palette.windowText: theme.text
                palette.text: theme.text
                palette.button: theme.raised
                palette.buttonText: theme.text
                palette.mid: theme.buttonLine
                palette.highlight: theme.accent
                palette.highlightedText: theme.accentInk
                onToggled: reviewsViewModel.setAutopilotPaused(checked)
            }
        }
        Text {
            objectName: "autopilotRestingText"
            Layout.fillWidth: true
            visible: !!reviewsViewModel && reviewsViewModel.restingModels !== ""
            text: reviewsViewModel ? "Resting: " + reviewsViewModel.restingModels : ""
            textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
            color: theme.dim; font.family: theme.mono; font.pixelSize: 10
        }
    }

    Text {
        id: reviewsMessage
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: autopilotBar.bottom
        height: visible ? implicitHeight : 0
        visible: !reviewsViewModel || reviewsViewModel.error_message !== ""
            || reviewsViewModel.focusNotice !== "" || reviewsViewModel.items.length === 0
        objectName: !reviewsViewModel ? "reviewsUnavailableText"
            : reviewsViewModel.error_message !== "" ? "reviewsErrorText"
            : reviewsViewModel.focusNotice !== "" ? "reviewsFocusNotice" : "reviewsEmptyText"
        text: !reviewsViewModel ? "Reviews are unavailable in this application session."
            : reviewsViewModel.error_message || reviewsViewModel.focusNotice || "No reviews waiting."
        textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
        color: reviewsViewModel && reviewsViewModel.error_message !== "" ? theme.fail
            : reviewsViewModel && reviewsViewModel.focusNotice !== "" ? theme.accent : theme.muted
        font.pixelSize: 12
        topPadding: 6
    }

    ListView {
        id: reviewList
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.top: reviewsMessage.bottom; clip: true
        spacing: 10
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {
            palette.mid: theme.buttonLine
            palette.window: theme.raised
        }
        model: reviewsViewModel ? reviewsViewModel.items : []
        delegate: Rectangle {
            id: card
            property var item: modelData; property string key: root.itemKey(item)
            property string accessibleLabel: "Review for " + item.repository + " PR #" + item.pr_number
            readonly property string prompt: root.workerPrompts[key] || item.worker_prompt || ""; readonly property string notice: root.copyFeedback[key] || ""
            objectName: "reviewsItem" + item.pr_number
            width: reviewList.width; height: content.implicitHeight + 20; radius: theme.radius
            color: theme.surface; border.color: theme.hairline; border.width: 1
            Accessible.name: accessibleLabel

            Rectangle {
                width: 2
                radius: 1
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.topMargin: 11
                anchors.bottomMargin: 11
                color: root.phaseColor(item)
            }

            ColumnLayout {
                id: content
                anchors.fill: parent
                anchors.leftMargin: 17; anchors.rightMargin: 15
                anchors.topMargin: 10; anchors.bottomMargin: 10
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Rectangle {
                        implicitWidth: phaseChip.width + 14
                        implicitHeight: 18
                        radius: 4
                        color: root.phaseFill(item)
                        border.color: root.phaseStroke(item)
                        Text {
                            id: phaseChip
                            objectName: "reviewsPhase" + item.pr_number
                            anchors.centerIn: parent
                            text: item.phase; textFormat: Text.PlainText; Accessible.name: text
                            color: root.phaseColor(item)
                            font.family: theme.mono; font.pixelSize: 9; font.letterSpacing: 1.2
                            font.capitalization: Font.AllUppercase
                        }
                    }
                    Rectangle {
                        objectName: "reviewsFocusChip" + item.pr_number
                        visible: !!reviewsViewModel
                            && reviewsViewModel.focusPr === item.repository + "#" + item.pr_number
                        implicitWidth: focusChip.width + 14
                        implicitHeight: 18
                        radius: 4
                        color: theme.chipAccentFill
                        border.color: theme.chipAccentStroke
                        Text {
                            id: focusChip
                            anchors.centerIn: parent
                            text: "focus"; Accessible.name: "Focused pull request"
                            color: theme.accent
                            font.family: theme.mono; font.pixelSize: 9
                            font.letterSpacing: 1.2
                            font.capitalization: Font.AllUppercase
                        }
                    }
                    Text {
                        objectName: "reviewsRepository" + item.pr_number
                        Layout.fillWidth: true
                        text: item.repository + " · PR #" + item.pr_number
                        textFormat: Text.PlainText; color: theme.dim
                        font.family: theme.mono; font.pixelSize: 10
                        elide: Text.ElideRight
                    }
                }
                Text {
                    objectName: "reviewsTitle" + item.pr_number; Layout.fillWidth: true
                    text: item.title; textFormat: Text.PlainText; wrapMode: Text.Wrap
                    font.pixelSize: 14; font.weight: Font.DemiBold; color: theme.textStrong
                }
                Text {
                    objectName: "reviewsLastModel" + item.pr_number; Layout.fillWidth: true
                    visible: item.last_model !== ""
                    text: "Last autopilot model: " + item.last_model
                    textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
                    color: theme.dim; font.family: theme.mono; font.pixelSize: 10
                }
                TextArea {
                    id: verdictInput
                    objectName: "reviewVerdict" + item.pr_number + "Input"; Layout.fillWidth: true
                    Layout.preferredHeight: 54; visible: root.allows(item, "submit_verdict"); textFormat: TextArea.PlainText
                    placeholderText: "Paste the reviewer's reply — the VERDICT: line is read"
                    property string accessibleLabel: "Review verdict for PR #" + item.pr_number
                    Accessible.name: accessibleLabel
                    color: theme.text
                    placeholderTextColor: theme.dim
                    font.pixelSize: 12
                    leftPadding: 11; rightPadding: 11; topPadding: 8; bottomPadding: 8
                    background: Rectangle {
                        radius: theme.radiusSmall
                        color: theme.inset
                        border.width: 1
                        border.color: verdictInput.activeFocus ? theme.accent : theme.hairlineSoft
                    }
                }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: promptColumn.implicitHeight + 18
                    visible: prompt !== ""
                    radius: theme.radiusSmall
                    color: theme.inset
                    border.width: 1
                    border.color: theme.hairlineSoft

                    Column {
                        id: promptColumn
                        x: 10; y: 9
                        width: parent.width - 20
                        spacing: 5
                        Text {
                            text: "Worker prompt"
                            color: theme.dim
                            font.family: theme.mono; font.pixelSize: 9; font.letterSpacing: 1.1
                            font.capitalization: Font.AllUppercase
                        }
                        Text {
                            id: promptLabel
                            objectName: "reviewWorkerPrompt" + item.pr_number + "Text"
                            width: parent.width
                            text: prompt; textFormat: Text.PlainText; wrapMode: Text.Wrap
                            color: theme.mutedSoft
                            font.family: theme.mono; font.pixelSize: 11
                            Accessible.name: "Worker prompt for PR #" + item.pr_number
                        }
                    }
                }
                Flow {
                    Layout.fillWidth: true; spacing: 8
                    Repeater {
                        readonly property var actions: [
                            ["reviewPacket", "Copy review packet", root.allows(item, "review_packet")],
                            ["reviewVerdictRecord", "Record verdict", root.allows(item, "submit_verdict")],
                            ["reviewCiPrompt", "Copy CI-fix prompt", root.allows(item, "ci_fix_prompt")],
                            ["reviewWorkerPrompt", "Copy worker prompt", prompt !== ""],
                            ["reviewMerge", "Merge", root.allows(item, "merge")],
                            ["reviewReset", "Reset", root.allows(item, "reset")]
                        ]
                        model: actions
                        delegate: GkButton {
                            objectName: modelData[0] + item.pr_number + "Button"; visible: modelData[2]; text: modelData[1]
                            enabled: modelData[0] !== "reviewVerdictRecord" || verdictInput.text.trim() !== ""
                            tone: root.actionTone(modelData[0], item)
                            compact: true
                            Accessible.name: text + " for PR #" + item.pr_number
                            onClicked: {
                                if (modelData[0] === "reviewPacket") root.copyPacket(item)
                                else if (modelData[0] === "reviewVerdictRecord") root.recordVerdict(item, verdictInput.text)
                                else if (modelData[0] === "reviewCiPrompt") root.copyCiPrompt(item)
                                else if (modelData[0] === "reviewWorkerPrompt") root.copyText(item, prompt)
                                else if (modelData[0] === "reviewMerge") { root.mergeItem = item; mergeDialog.open() }
                                else if (reviewsViewModel.reset(item.repository, item.pr_number)) reviewsViewModel.refresh()
                            }
                        }
                    }
                    Text {
                        objectName: "reviewCopyFeedback" + item.pr_number
                        visible: notice !== ""; text: notice; textFormat: Text.PlainText; Accessible.name: text
                        color: theme.pass; font.family: theme.mono; font.pixelSize: 10
                    }
                }
            }
        }
    }

    Dialog {
        id: mergeDialog; objectName: "reviewMergeDialog"; modal: true; title: "Confirm merge"
        width: 480; standardButtons: Dialog.NoButton
        palette.window: theme.surface
        palette.windowText: theme.text
        palette.text: theme.text
        palette.button: theme.raised
        palette.buttonText: theme.text
        palette.mid: theme.buttonLine
        palette.highlight: theme.accent
        palette.highlightedText: theme.accentInk
        contentItem: Text {
            objectName: "reviewMergeHeadShaText"
            text: root.mergeItem ? "PR #" + root.mergeItem.pr_number + " reviewed head SHA: " + root.mergeItem.reviewed_sha + ". Merge revalidates the reviewed head SHA before GitHub accepts it." : "No pull request selected."
            textFormat: Text.PlainText; wrapMode: Text.Wrap
            color: theme.text
            font.pixelSize: 12
        }
        footer: RowLayout {
            spacing: 8
            Item { Layout.fillWidth: true }
            GkButton {
                objectName: "reviewMergeCancel" + (root.mergeItem ? root.mergeItem.pr_number : "") + "Button"
                text: "Cancel"; Accessible.name: "Cancel merge"; tone: "ghost"; compact: true
                onClicked: mergeDialog.close()
            }
            GkButton {
                objectName: "reviewMergeConfirm" + (root.mergeItem ? root.mergeItem.pr_number : "") + "Button"
                text: "Confirm merge"; Accessible.name: "Confirm merge"; tone: "merge"; compact: true
                enabled: !!root.mergeItem && root.allows(root.mergeItem, "merge")
                onClicked: {
                    if (reviewsViewModel.merge(root.mergeItem.repository, root.mergeItem.pr_number)) root.mergeItem = null
                    mergeDialog.close()
                }
            }
        }
    }
}
