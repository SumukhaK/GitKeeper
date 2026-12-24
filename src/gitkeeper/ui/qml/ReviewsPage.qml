import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    // Why a pull request is stuck: its problem's id, or 0 when none is stored.
    signal whyWanted(int id)
    property var reviewsViewModel
    property var onItsWay: ({})
    property var repositories: []
    property bool motionEnabled: true
    property var workerPrompts: ({}); property var copyFeedback: ({}); property var mergeItem
    property var workerPromptExpanded: ({})
    property var byHand: ({})
    readonly property var t: i18n.strings

    Theme { id: theme }

    TextEdit { id: copyBuffer; visible: false; textFormat: TextEdit.PlainText }
    Timer {
        id: copyFeedbackTimer; objectName: "reviewCopyFeedbackTimer"
        interval: 3000
        onTriggered: root.copyFeedback = ({})
    }
    Connections {
        target: reviewsViewModel
        function onItemsChanged() { root.pruneByHand() }
        function onPrOpened() {
            const at = reviewList.rows.findIndex(row => row.id === reviewsViewModel.focusPr)
            if (at >= 0) reviewList.positionViewAtIndex(at, ListView.Beginning)
        }
        function onActionCompleted(action, repository, prNumber, result) {
            var item = { repository: repository, pr_number: prNumber }
            var text = result ? result : ""
            root.copyFeedback = ({})
            if (action === "review_packet") {
                if (text) {
                    root.copyText(item, text)
                    reviewsViewModel.refresh()
                }
            } else if (action === "submit_verdict") {
                if (reviewsViewModel.error_message === "") {
                    if (text) root.remember("workerPrompts", root.itemKey(item), text)
                    reviewsViewModel.refresh()
                }
            } else if (action === "ci_fix_prompt") {
                if (text) {
                    root.remember("workerPrompts", root.itemKey(item), text)
                    root.copyText(item, text)
                }
            } else if (reviewsViewModel.error_message === "") {
                reviewsViewModel.refresh()
            }
        }
    }
    function itemKey(item) { return item.repository + "#" + item.pr_number }
    function promptIsOpen(item) {
        return root.workerPromptExpanded[root.itemKey(item)] === true
    }
    function forPr(label, item) {
        return t["reviews.forPr"].replace("{label}", label).replace("{n}", item.pr_number)
    }
    function togglePrompt(item) {
        var key = root.itemKey(item)
        var next = {}
        for (var existing in root.workerPromptExpanded) next[existing] = root.workerPromptExpanded[existing]
        next[key] = !root.promptIsOpen(item)
        root.workerPromptExpanded = next
    }
    function allows(item, action) { return item.allowed_actions.indexOf(action) !== -1 }
    function remember(store, key, value) {
        var updated = Object.assign({}, root[store]); updated[key] = value; root[store] = updated
    }
    function copyText(item, value) {
        copyBuffer.text = value; copyBuffer.selectAll(); copyBuffer.copy()
        remember("copyFeedback", itemKey(item), root.t["reviews.copied"])
        copyFeedbackTimer.restart()
    }
    function copyPacket(item) {
        reviewsViewModel.review_packet(item.repository, item.pr_number)
    }
    function recordVerdict(item, text) {
        reviewsViewModel.submit_verdict(item.repository, item.pr_number, text)
    }
    function copyCiPrompt(item) {
        reviewsViewModel.ci_fix_prompt(item.repository, item.pr_number)
    }
    function reReview(item) {
        reviewsViewModel.re_review(item.repository, item.pr_number)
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
    function byHandOpen(item) { return root.byHand[root.itemKey(item)] === item.phase }
    function openByHand(item) { root.remember("byHand", root.itemKey(item), item.phase) }
    function pruneByHand() {
        var eligible = {}
        var items = reviewsViewModel ? reviewsViewModel.items : []
        for (var i = 0; i < items.length; i++) {
            var entry = items[i]
            if (entry.owner === "gitkeeper" && entry.phase !== "ci_pending")
                eligible[root.itemKey(entry)] = entry.phase
        }
        var next = {}
        for (var key in root.byHand) {
            if (eligible[key] === root.byHand[key]) next[key] = root.byHand[key]
        }
        root.byHand = next
    }
    function ownerColor(item) {
        if (item.owner === "running") return theme.pass
        if (item.owner === "gitkeeper") return theme.hairline
        if (item.phase === "blocked") return theme.fail
        return theme.accent
    }
    function chipText(item) {
        if (item.owner === "you") return t["phase." + item.phase]
        if (item.owner === "running")
            return reviewsViewModel.liveReviewer.kind === "fix"
                ? t["reviews.chip.fixing"] : t["reviews.chip.reviewing"]
        if (item.phase === "ci_pending") return t["reviews.chip.ciRunning"]
        return t["reviews.chip.upNext"]
    }
    function accessibleName(item) {
        var line = item.ownerLine
        if (item.owner === "running") {
            var live = reviewsViewModel.liveReviewer
            var minutes = Math.max(0, Math.floor((Date.now() - Date.parse(live.startedAt)) / 60000))
            var key = live.kind === "fix" ? "reviews.owner.runningFix" : "reviews.owner.runningReview"
            var duration = t[minutes === 1 ? "reviews.owner.minute" : "reviews.owner.minutes"]
            line = t[key].replace("{model}", live.model).replace("{time}", duration.replace("{n}", minutes))
        }
        if (line === "") line = t["reviews.owner.youTurn"]
        return t["reviews.owner.accessible"].replace("{pr}", item.pr_number)
            .replace("{chip}", chipText(item).toLowerCase())
            .replace("{line}", line.replace(" · ", ", "))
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
                text: reviewsViewModel ? t["reviews.autopilotState"].replace("{state}",
                    autopilotBar.paused ? t["reviews.statePaused"] : t["reviews.stateOn"])
                    + " · " + reviewsViewModel.autopilotStatus : ""
                textFormat: Text.PlainText; wrapMode: Text.Wrap; font.bold: true; Accessible.name: text
                color: theme.text; font.pixelSize: 12
            }
        }
        Text {
            objectName: "autopilotRestingText"
            Layout.fillWidth: true
            visible: !!reviewsViewModel && reviewsViewModel.restingModels !== ""
            text: reviewsViewModel
                ? t["reviews.resting"].replace("{models}", reviewsViewModel.restingModels) : ""
            textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
            color: theme.dim; font.family: theme.mono; font.pixelSize: 10
        }
    }

    Text {
        id: reviewsMessage
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: autopilotBar.bottom
        visible: !reviewsViewModel || reviewsViewModel.error_message !== ""
            || reviewsViewModel.focusNotice !== "" || reviewsViewModel.items.length === 0
        objectName: !reviewsViewModel ? "reviewsUnavailableText"
            : reviewsViewModel.error_message !== "" ? "reviewsErrorText"
            : reviewsViewModel.focusNotice !== "" ? "reviewsFocusNotice" : "reviewsEmptyText"
        text: !reviewsViewModel ? t["reviews.sessionUnavailable"]
            : reviewsViewModel.error_message || reviewsViewModel.focusNotice || t["reviews.empty"]
        textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
        color: reviewsViewModel && reviewsViewModel.error_message !== "" ? theme.fail
            : reviewsViewModel && reviewsViewModel.focusNotice !== "" ? theme.accent : theme.muted
        font.pixelSize: 12
        topPadding: 6
    }

    KeyedList {
        id: reviewList
        objectName: "reviewsList"
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.top: reviewsMessage.visible ? reviewsMessage.bottom : autopilotBar.bottom
        spacing: 10
        activeFocusOnTab: false
        ScrollBar.vertical: ScrollBar {
            palette.mid: theme.buttonLine
            palette.window: theme.raised
        }
        rows: reviewsViewModel ? reviewsViewModel.items : []
        footer: Column {
            readonly property var finished: reviewsViewModel ? reviewsViewModel.finished : []
            width: reviewList.width
            topPadding: 14
            spacing: 14
            OnItsWay {
                objectName: "onItsWay"
                width: parent.width
                build: root.onItsWay
                repositories: root.repositories
                motionEnabled: root.motionEnabled
            }
            Column {
                objectName: "reviewsFinished"
                visible: parent.finished.length > 0
                width: parent.width
                spacing: 7
                GroupHeading {
                    objectName: "reviewsFinishedHeading"
                    title: t["reviews.group.finished"]; count: parent.parent.finished.length
                }
                Repeater {
                    model: parent.parent.finished
                    delegate: RowLayout {
                        objectName: "reviewsFinished" + modelData.pr_number
                        readonly property string accessibleLabel:
                            ["#" + modelData.pr_number, modelData.title, modelData.statusLine].join(", ")
                        x: 17
                        width: parent.width - 34
                        spacing: 16
                        Accessible.role: Accessible.StaticText
                        Accessible.name: accessibleLabel
                        Label {
                            text: "#" + modelData.pr_number
                            color: theme.muted; font.family: theme.mono; font.pixelSize: 12
                        }
                        Label {
                            Layout.fillWidth: true
                            text: modelData.title
                            textFormat: Text.PlainText; elide: Text.ElideRight
                            color: theme.muted; font.pixelSize: 13
                        }
                        Label {
                            text: modelData.statusLine
                            color: theme.muted; font.pixelSize: 12
                        }
                    }
                }
            }
        }
        section.property: "group"
        section.delegate: GroupHeading {
            required property string section
            objectName: "reviews" + section + "Heading"
            topPadding: 6; bottomPadding: 8
            title: t["reviews.group." + section]
            count: reviewList.rows.filter(row => row.group === section).length
        }
        delegate: Rectangle {
            id: card
            required property string key
            readonly property var item: reviewList.byId[key]
            readonly property bool byHandExpanded: item.owner === "gitkeeper" && root.byHandOpen(item)
            readonly property bool buttonsVisible: item.owner === "you" || card.byHandExpanded
            readonly property string accessibleLabel: root.accessibleName(item)
            readonly property string prompt: item.worker_prompt !== ""
                ? (root.workerPrompts[key] || item.worker_prompt) : ""; readonly property string notice: root.copyFeedback[key] || ""
            readonly property bool promptOpen: root.promptIsOpen(item)
            readonly property string busyAction: reviewsViewModel ? (reviewsViewModel.busyActions[key] || "") : ""
            objectName: "reviewsItem" + item.pr_number
            width: reviewList.width; height: content.implicitHeight + 20; radius: theme.radius
            color: theme.surface; border.color: theme.hairline; border.width: 1
            enabled: busyAction === ""; opacity: enabled ? 1 : 0.6
            Accessible.name: accessibleLabel

            Rectangle {
                objectName: "reviewsEdge" + item.pr_number
                width: 2
                radius: 1
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.topMargin: 11
                anchors.bottomMargin: 11
                color: root.ownerColor(item)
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
                            text: card.busyAction === "merge" ? t["reviews.action.merging"] : root.chipText(item)
                            textFormat: Text.PlainText; Accessible.name: text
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
                            text: t["reviews.focus"]; Accessible.name: text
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
                    objectName: "reviewsOwnerLine" + item.pr_number; Layout.fillWidth: true
                    visible: item.ownerLine !== "" && item.phase !== "blocked"
                    text: item.ownerLine
                    textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
                    color: theme.text; font.pixelSize: 11
                }
                RowLayout {
                    visible: item.phase === "blocked" || item.problem > 0
                    spacing: 8
                    Text {
                        objectName: "reviewsBlockedReason" + item.pr_number; Layout.fillWidth: true
                        text: item.reason
                        textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
                        color: theme.text; font.pixelSize: 11
                    }
                    GkButton {
                        objectName: "reviewsWhy" + item.pr_number + "Button"
                        text: t["reviews.why"]; compact: true
                        property string accessibleLabel: item.phase === "blocked"
                            ? t["reviews.whyBlocked"].replace("{n}", item.pr_number)
                            : t["details.about"].replace("{what}", item.reason)
                        Accessible.name: accessibleLabel
                        onClicked: root.whyWanted(item.problem)
                    }
                }
                Text {
                    objectName: "reviewsLastModel" + item.pr_number; Layout.fillWidth: true
                    visible: item.last_model !== "" && item.owner !== "running"
                    text: t["reviews.lastModel"].replace("{model}", item.last_model)
                    textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
                    color: theme.dim; font.family: theme.mono; font.pixelSize: 10
                }
                Text {
                    objectName: "reviewsHead" + item.pr_number; Layout.fillWidth: true
                    property string accessibleLabel: t["reviews.headAccessible"].replace("{sha}", item.head_sha)
                    text: "HEAD " + item.head_sha.substring(0, 7)
                    color: theme.dim; font.family: theme.mono; font.pixelSize: 10
                    Accessible.name: accessibleLabel
                }
                ScrollView {
                    id: verdictScroll
                    objectName: "reviewVerdict" + item.pr_number + "Scroll"; Layout.fillWidth: true
                    // Grows with the text up to about eight lines, then scrolls.
                    Layout.preferredHeight: Math.max(54, Math.min(verdictInput.implicitHeight, 140))
                    visible: root.allows(item, "submit_verdict") && card.buttonsVisible
                    ScrollBar.vertical: ScrollBar {
                        objectName: "reviewVerdict" + item.pr_number + "ScrollBar"
                        parent: verdictScroll
                        anchors.top: parent.top; anchors.right: parent.right; anchors.bottom: parent.bottom
                        policy: ScrollBar.AlwaysOn
                        visible: size < 1
                        palette.mid: theme.buttonLine
                        palette.window: theme.raised
                    }
                    background: Rectangle {
                        radius: theme.radiusSmall
                        color: theme.inset
                        border.width: 1
                        border.color: verdictInput.activeFocus ? theme.accent : theme.hairlineSoft
                    }
                    TextArea {
                        id: verdictInput
                        objectName: "reviewVerdict" + item.pr_number + "Input"
                        textFormat: TextArea.PlainText; wrapMode: TextArea.Wrap
                        placeholderText: t["reviews.verdictPlaceholder"]
                        property string accessibleLabel: root.forPr(t["reviews.verdict"], item)
                        Accessible.name: accessibleLabel
                        color: theme.text
                        placeholderTextColor: theme.dim
                        font.pixelSize: 12
                        leftPadding: 11; rightPadding: 18; topPadding: 8; bottomPadding: 8
                        background: null
                    }
                }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: promptOpen ? promptColumn.implicitHeight + 18 : 42
                    visible: prompt !== "" && card.buttonsVisible
                    radius: theme.radiusSmall
                    color: theme.inset
                    border.width: 1
                    border.color: theme.hairlineSoft

                    Column {
                        id: promptColumn
                        x: 10; y: 9
                        width: parent.width - 20
                        spacing: 5
                        RowLayout {
                            width: parent.width
                            spacing: 6
                            Text {
                                Layout.fillWidth: true
                                text: t["reviews.workerPrompt"]
                                color: theme.dim
                                font.family: theme.mono; font.pixelSize: 9; font.letterSpacing: 1.1
                                font.capitalization: Font.AllUppercase
                            }
                            GkButton {
                                objectName: "reviewWorkerPromptToggle" + item.pr_number + "Button"
                                text: promptOpen ? "▾" : "▸"
                                Accessible.name: root.forPr(promptOpen
                                    ? t["reviews.promptCollapse"] : t["reviews.promptExpand"], item)
                                tone: "ghost"; compact: true
                                implicitWidth: 24; implicitHeight: 20
                                onClicked: root.togglePrompt(item)
                            }
                        }
                        Text {
                            objectName: "reviewWorkerPrompt" + item.pr_number + "Text"
                            visible: promptOpen
                            height: promptOpen ? implicitHeight : 0
                            width: parent.width
                            text: prompt; textFormat: Text.PlainText; wrapMode: Text.Wrap
                            color: theme.mutedSoft
                            font.family: theme.mono; font.pixelSize: 11
                            Accessible.name: root.forPr(t["reviews.workerPrompt"], item)
                        }
                    }
                }
                Text {
                    objectName: "reviewByHandWarning" + item.pr_number; Layout.fillWidth: true
                    visible: card.byHandExpanded
                    text: t["reviews.byHandWarning"]
                    textFormat: Text.PlainText; wrapMode: Text.Wrap; Accessible.name: text
                    color: theme.dim; font.pixelSize: 10
                }
                Flow {
                    Layout.fillWidth: true; spacing: 8
                    Repeater {
                        readonly property var actions: [
                            ["reviewPacket", t["reviews.action.packet"],
                                root.allows(item, "review_packet")],
                            ["reviewVerdictRecord", t["reviews.action.verdict"],
                                root.allows(item, "submit_verdict")],
                            ["reviewReReview", t["reviews.action.reReview"],
                                root.allows(item, "re_review")],
                            ["reviewCiPrompt", t["reviews.action.ciPrompt"],
                                root.allows(item, "ci_fix_prompt")],
                            ["reviewWorkerPrompt", t["reviews.action.workerPrompt"], prompt !== ""],
                            ["reviewMerge", t["reviews.action.merge"], root.allows(item, "merge")],
                            ["reviewReset", t["reviews.action.reset"], root.allows(item, "reset")]
                        ]
                        model: actions
                        delegate: GkButton {
                            objectName: modelData[0] + item.pr_number + "Button"
                            visible: modelData[2] && card.buttonsVisible
                            readonly property bool merging: modelData[0] === "reviewMerge" && card.busyAction === "merge"
                            property string accessibleLabel: root.forPr(text, item)
                            text: merging ? t["reviews.action.merging"] : modelData[1]
                            opacity: enabled || merging ? 1 : 0.45
                            enabled: modelData[0] !== "reviewVerdictRecord" || verdictInput.text.trim() !== ""
                            tone: root.actionTone(modelData[0], item)
                            compact: true
                            Accessible.name: accessibleLabel
                            onClicked: {
                                if (modelData[0] === "reviewPacket") root.copyPacket(item)
                                else if (modelData[0] === "reviewVerdictRecord") root.recordVerdict(item, verdictInput.text)
                                else if (modelData[0] === "reviewReReview") root.reReview(item)
                                else if (modelData[0] === "reviewCiPrompt") root.copyCiPrompt(item)
                                else if (modelData[0] === "reviewWorkerPrompt") root.copyText(item, prompt)
                                else if (modelData[0] === "reviewMerge") { root.mergeItem = item; mergeDialog.open() }
                                else if (modelData[0] === "reviewReset") reviewsViewModel.reset(item.repository, item.pr_number)
                            }
                        }
                    }
                    GkButton {
                        objectName: "reviewByHand" + item.pr_number + "Button"
                        visible: item.owner === "gitkeeper" && item.phase !== "ci_pending"
                            && !card.byHandExpanded
                        text: t["reviews.action.byHand"]
                        property string accessibleLabel: text + " #" + item.pr_number
                        Accessible.name: accessibleLabel
                        tone: "ghost"; compact: true
                        onClicked: root.openByHand(item)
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

    // A handscroll: ink-washi paper between two rollers, closed with a hanko.
    Dialog {
        id: mergeDialog; objectName: "reviewMergeDialog"; modal: true; title: t["reviews.mergeTitle"]
        parent: Overlay.overlay; anchors.centerIn: parent
        width: 460; standardButtons: Dialog.NoButton
        padding: 0
        palette.window: "#17120D"
        palette.windowText: "#E8DCC8"
        palette.text: "#E8DCC8"
        palette.button: "#2B2118"
        palette.buttonText: "#E8DCC8"
        palette.mid: "#3A2B1E"
        palette.highlight: "#E0432F"
        palette.highlightedText: "#F8F4EC"

        background: Item {
            Rectangle {
                id: mergePaper
                anchors.fill: parent
                radius: 4
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#1C1610" }
                    GradientStop { position: 0.5; color: "#17120D" }
                    GradientStop { position: 1.0; color: "#120E0A" }
                }
                border.width: 1
                border.color: "#3A2B1E"
            }

            // Faint fibres in the paper. Static: nothing moves at rest.
            Canvas {
                anchors.fill: mergePaper
                renderStrategy: Canvas.Immediate
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    ctx.strokeStyle = "rgba(240, 225, 200, 0.045)"
                    ctx.lineWidth = 1
                    var seed = 17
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
                radius: 3; color: "#2B2118"; border.width: 1; border.color: "#4A3828"
                Rectangle {
                    width: parent.width; height: 3; radius: 1.5
                    anchors.top: parent.top; anchors.topMargin: 4
                    color: "#4A3828"; opacity: 0.7
                }
            }
            Rectangle {
                width: 8; height: parent.height + 24
                anchors.verticalCenter: parent.verticalCenter
                anchors.right: parent.right; anchors.rightMargin: -5
                radius: 3; color: "#2B2118"; border.width: 1; border.color: "#4A3828"
                Rectangle {
                    width: parent.width; height: 3; radius: 1.5
                    anchors.top: parent.top; anchors.topMargin: 4
                    color: "#4A3828"; opacity: 0.7
                }
            }
            Rectangle {
                width: 14; height: 8; radius: 3
                anchors.left: parent.left; anchors.leftMargin: -7; anchors.top: parent.top; anchors.topMargin: -5
                color: "#3A2B1E"
            }
            Rectangle {
                width: 14; height: 8; radius: 3
                anchors.right: parent.right; anchors.rightMargin: -7; anchors.top: parent.top; anchors.topMargin: -5
                color: "#3A2B1E"
            }
            Rectangle {
                width: 14; height: 8; radius: 3
                anchors.left: parent.left; anchors.leftMargin: -7; anchors.bottom: parent.bottom; anchors.bottomMargin: -5
                color: "#3A2B1E"
            }
            Rectangle {
                width: 14; height: 8; radius: 3
                anchors.right: parent.right; anchors.rightMargin: -7; anchors.bottom: parent.bottom; anchors.bottomMargin: -5
                color: "#3A2B1E"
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
                    color: "#E0432F"; border.width: 1; border.color: "#F8F4EC"
                    Text {
                        objectName: "reviewMergeHankoText"
                        anchors.centerIn: parent
                        text: "忍"; color: "#F8F4EC"
                        font.family: "MS Gothic"; font.pixelSize: 23
                        Accessible.ignored: true
                    }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 6
                    Text {
                        objectName: "reviewMergeTitleText"
                        text: mergeDialog.title
                        color: "#F1E7D6"
                        font.family: "Georgia"; font.pixelSize: 19; font.weight: Font.DemiBold
                    }
                    Rectangle {
                        width: 72; height: 2; radius: 1
                        color: "#E0432F"; opacity: 0.9
                    }
                }
            }
        }

        contentItem: Item {
            implicitHeight: mergeBody.implicitHeight + 16
            Text {
                id: mergeBody
                objectName: "reviewMergeHeadShaText"
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                anchors.leftMargin: 30; anchors.rightMargin: 30; anchors.topMargin: 2
                text: root.mergeItem
                    ? t["reviews.mergeBody"].replace("{pr}", root.mergeItem.pr_number)
                        .replace("{sha}", root.mergeItem.reviewed_sha)
                    : t["reviews.mergeNone"]
                textFormat: Text.PlainText; wrapMode: Text.Wrap
                color: "#D9CDB6"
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
                    objectName: "reviewMergeCancel" + (root.mergeItem ? root.mergeItem.pr_number : "") + "Button"
                    text: t["reviews.cancel"]; tone: "ghost"; compact: true
                    foreground: "#B7A88F"
                    onClicked: mergeDialog.close()
                }
                GkButton {
                    objectName: "reviewMergeConfirm" + (root.mergeItem ? root.mergeItem.pr_number : "") + "Button"
                    text: t["reviews.mergeConfirm"]; tone: "merge"; compact: true
                    fill: "#E0432F"; foreground: "#F8F4EC"
                    enabled: !!root.mergeItem && root.allows(root.mergeItem, "merge")
                    onClicked: {
                        var item = root.mergeItem
                        mergeDialog.close()
                        root.mergeItem = null
                        if (item) reviewsViewModel.merge(item.repository, item.pr_number)
                    }
                }
            }
        }
    }
}
