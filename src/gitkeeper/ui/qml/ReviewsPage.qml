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
                textFormat: Text.PlainText; wrapMode: Text.Wrap; font.bold: true; Accessible.name: text; color: theme.text
            }
            Switch {
                objectName: "autopilotPauseSwitch"
                checked: autopilotBar.paused
                text: checked ? "Resume autopilot" : "Pause autopilot"
                Accessible.name: text
                palette.button: theme.raised; palette.buttonText: theme.text
                palette.window: theme.canvas; palette.windowText: theme.text
                palette.mid: theme.buttonLine; palette.highlight: theme.accent
                onToggled: reviewsViewModel.setAutopilotPaused(checked)
            }
        }
        Text {
            objectName: "autopilotRestingText"
            Layout.fillWidth: true
            visible: !!reviewsViewModel && reviewsViewModel.restingModels !== ""
            text: reviewsViewModel ? "Resting: " + reviewsViewModel.restingModels : ""
            color: theme.dim
            textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
        }
    }

    Text {
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: autopilotBar.bottom
        visible: !reviewsViewModel || reviewsViewModel.error_message !== "" || reviewsViewModel.items.length === 0
        objectName: !reviewsViewModel ? "reviewsUnavailableText" : reviewsViewModel.error_message !== "" ? "reviewsErrorText" : "reviewsEmptyText"
        text: !reviewsViewModel ? "Reviews are unavailable in this application session." : reviewsViewModel.error_message || "No reviews waiting."
        color: theme.muted
        textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
    }

    ListView {
        id: reviewList
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.top: autopilotBar.bottom; clip: true
        model: reviewsViewModel ? reviewsViewModel.items : []
        delegate: Rectangle {
            property var item: modelData; property string key: root.itemKey(item)
            property string accessibleLabel: "Review for " + item.repository + " PR #" + item.pr_number
            readonly property string prompt: root.workerPrompts[key] || item.worker_prompt || ""; readonly property string notice: root.copyFeedback[key] || ""
            objectName: "reviewsItem" + item.pr_number
            width: reviewList.width; height: content.implicitHeight + 20; radius: 6
            color: theme.surface; border.color: theme.hairline; Accessible.name: accessibleLabel

            ColumnLayout {
                id: content
                anchors.fill: parent; anchors.margins: 10; spacing: 4
                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        objectName: "reviewsRepository" + item.pr_number; text: item.repository + " - PR #" + item.pr_number
                        textFormat: Text.PlainText; color: theme.dim
                    }
                    Text {
                        objectName: "reviewsPhase" + item.pr_number
                        text: item.phase; textFormat: Text.PlainText; color: theme.accent; Accessible.name: text
                    }
                }
                Text {
                    objectName: "reviewsTitle" + item.pr_number; Layout.fillWidth: true
                    text: item.title; textFormat: Text.PlainText; wrapMode: Text.Wrap; font.pixelSize: 15; font.weight: Font.DemiBold
                }
                Text {
                    objectName: "reviewsLastModel" + item.pr_number; Layout.fillWidth: true
                    visible: item.last_model !== ""
                    text: "Last autopilot model: " + item.last_model
                    textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
                }
                TextArea {
                    id: verdictInput
                    objectName: "reviewVerdict" + item.pr_number + "Input"; Layout.fillWidth: true
                    Layout.preferredHeight: 58; visible: root.allows(item, "submit_verdict"); textFormat: TextArea.PlainText
                    placeholderText: "Paste CHANGES_REQUESTED feedback"
                    property string accessibleLabel: "Review verdict for PR #" + item.pr_number
                    Accessible.name: accessibleLabel
                    palette.base: theme.inset; palette.text: theme.text
                    palette.button: theme.inset; palette.buttonText: theme.text
                    palette.mid: theme.hairlineSoft; palette.placeholderText: theme.dim
                }
                Text {
                    objectName: "reviewWorkerPrompt" + item.pr_number + "Text"; Layout.fillWidth: true
                    visible: prompt !== ""; text: prompt; textFormat: Text.PlainText; wrapMode: Text.Wrap
                    width: Math.min(implicitWidth, content.width)
                    Accessible.name: "Worker prompt for PR #" + item.pr_number
                }
                Flow {
                    Layout.fillWidth: true; spacing: 6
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
                            tone: modelData[0] === "reviewMerge" ? "merge" : "secondary"
                            objectName: modelData[0] + item.pr_number + "Button"; visible: modelData[2]; text: modelData[1]
                            enabled: modelData[0] !== "reviewVerdictRecord" || verdictInput.text.trim() !== ""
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
                        visible: notice !== ""; text: notice; textFormat: Text.PlainText; color: theme.pass; Accessible.name: text
                    }
                }
            }
        }
    }

    Dialog {
        id: mergeDialog; objectName: "reviewMergeDialog"; modal: true; title: "Confirm merge"
        width: 480; standardButtons: Dialog.NoButton
        palette.window: theme.surface; palette.windowText: theme.text
        palette.text: theme.text; palette.button: theme.raised
        palette.buttonText: theme.text; palette.mid: theme.buttonLine
        palette.highlight: theme.accent; palette.highlightedText: theme.accentInk
        contentItem: Text {
            objectName: "reviewMergeHeadShaText"
            text: root.mergeItem ? "PR #" + root.mergeItem.pr_number + " reviewed head SHA: " + root.mergeItem.reviewed_sha + ". Merge revalidates the reviewed head SHA before GitHub accepts it." : "No pull request selected."
            textFormat: Text.PlainText; wrapMode: Text.Wrap; color: theme.text
        }
        footer: RowLayout {
            GkButton {
                objectName: "reviewMergeCancel" + (root.mergeItem ? root.mergeItem.pr_number : "") + "Button"
                text: "Cancel"; Accessible.name: "Cancel merge"; onClicked: mergeDialog.close()
            }
            GkButton {
                tone: "merge"
                objectName: "reviewMergeConfirm" + (root.mergeItem ? root.mergeItem.pr_number : "") + "Button"
                text: "Confirm merge"; Accessible.name: "Confirm merge"
                enabled: !!root.mergeItem && root.allows(root.mergeItem, "merge")
                onClicked: {
                    if (reviewsViewModel.merge(root.mergeItem.repository, root.mergeItem.pr_number)) root.mergeItem = null
                    mergeDialog.close()
                }
            }
        }
    }
}
