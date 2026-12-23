import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One problem in plain words, on the right of the window. It never moves, so it needs no
// setting for reduced motion.
Popup {
    id: sheet
    objectName: "problemSheet"
    property var problems: null
    readonly property var t: i18n.strings
    // Kept after the problem is closed, so that no text empties while the sheet goes away.
    property var problem: ({})
    property Item opener: null
    readonly property var labels: ({
        "start": t["details.start"], "sign_in": t["details.signIn"],
        "open_models": t["details.models"], "reset": t["reviews.action.reset"],
        "open_pr": problem.source === "build" ? t["nextTask.open"] : t["details.openPr"],
        "open_logs": t["details.logs"]
    })
    readonly property var tabs: ["error", "output", "log"]
    readonly property string proof: !problems ? "" : problems.tab === "error" ? problem.detail || ""
        : problems.tab === "output" ? problems.output : problems.logExcerpt || t["details.noLog"]
    readonly property string proofName: problems ? t["details.tab." + problems.tab] : ""
    readonly property string severity: problem.severity !== "stopped" ? problem.severity || "info"
        : ["build", "review", "fix"].includes(problem.source) ? problem.source : "app"
    signal modelsWanted()

    Theme { id: theme }

    Connections {
        target: sheet.problems
        function onChanged() {
            var current = sheet.problems.current
            if (current.id === undefined) return sheet.close()
            sheet.problem = current
            if (!sheet.opened) sheet.open()
        }
        function onModelsWanted() { sheet.modelsWanted() }
        function onLinkWanted(link) { Qt.openUrlExternally(link) }
    }

    parent: Overlay.overlay
    x: parent ? parent.width - width : 0
    width: !parent || parent.width < 600 ? (parent ? parent.width : 430) : 430
    height: parent ? parent.height : 0
    modal: true
    focus: true
    padding: 22
    enter: null
    exit: null
    onAboutToShow: opener = parent.Window.activeFocusItem
    onOpened: title.forceActiveFocus()
    onClosed: {
        if (problems.current.id !== undefined) problems.close()
        if (opener) opener.forceActiveFocus()
    }

    component Heading: Text {
        Layout.topMargin: 8
        color: theme.muted
        font.pixelSize: 12; font.weight: Font.DemiBold
        Accessible.role: Accessible.Heading; Accessible.name: text
    }
    component Body: Text {
        Layout.fillWidth: true
        color: theme.text
        textFormat: Text.PlainText; wrapMode: Text.Wrap
        font.pixelSize: 13; lineHeight: 1.3
        Accessible.name: text
    }

    background: Rectangle {
        color: theme.raised
        Rectangle { width: 1; height: parent.height; color: theme.buttonLine }
    }

    contentItem: Flickable {
        contentHeight: column.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        ColumnLayout {
            id: column
            width: parent.width
            spacing: 8

            RowLayout {
                spacing: 8
                Rectangle {
                    width: 9; height: 9; radius: 4.5
                    color: word.color
                }
                Text {
                    id: word
                    objectName: "problemSeverity"
                    Layout.fillWidth: true
                    text: t["details.severity." + sheet.severity]
                    color: sheet.problem.severity === "stopped" ? theme.fail : theme.accent
                    font.pixelSize: 12; font.weight: Font.DemiBold
                    Accessible.name: text
                }
                GkButton {
                    objectName: "problemClose"
                    text: t["panel.close"]; tone: "ghost"; compact: true
                    onClicked: sheet.close()
                }
            }
            Body {
                id: title
                objectName: "problemTitle"
                text: sheet.problem.title || ""
                color: theme.textStrong
                font.pixelSize: 16; font.weight: Font.DemiBold
                Accessible.role: Accessible.Heading
            }
            Body {
                objectName: "problemMeta"
                color: theme.muted
                font.pixelSize: 11
                text: {
                    var p = sheet.problem
                    var place = p.repository ? p.repository.split("/").pop() + " #" + p.number : ""
                    var seen = p.count > 1 ? t["details.seen"].replace("{n}", p.count) : ""
                    return [p.time, place, p.models, seen].filter(Boolean).join(" · ")
                }
            }
            Heading { text: t["details.happened"] }
            Body {
                objectName: "problemCause"
                text: (sheet.problem.detail || "").trim().split("\n").pop()
            }
            Heading { text: t["details.next"] }
            Body { objectName: "problemStep"; text: sheet.problem.step || "" }
            RowLayout {
                Layout.topMargin: 8
                spacing: 8
                GkButton {
                    objectName: "problemAction"
                    visible: text !== ""
                    text: sheet.labels[sheet.problem.action] || ""
                    tone: "primary"
                    onClicked: { sheet.problems.runAction(); sheet.close() }
                }
                GkButton {
                    objectName: "problemSolve"
                    text: t["details.solve"]; tone: "ghost"
                    onClicked: sheet.problems.solve()
                }
            }
            RowLayout {
                Layout.topMargin: 8
                spacing: 4
                Repeater {
                    id: tabButtons
                    model: sheet.tabs
                    GkButton {
                        required property string modelData
                        required property int index
                        readonly property bool chosen: !!sheet.problems && sheet.problems.tab === modelData
                        function step(by) {
                            var next = tabButtons.itemAt((index + by + sheet.tabs.length) % sheet.tabs.length)
                            next.forceActiveFocus(Qt.TabFocusReason)
                            sheet.problems.tab = next.modelData
                        }
                        objectName: "problemTab_" + modelData
                        text: t["details.tab." + modelData]
                        tone: chosen ? "secondary" : "ghost"; compact: true
                        focusPolicy: chosen ? Qt.StrongFocus : Qt.ClickFocus
                        Accessible.role: Accessible.PageTab
                        Accessible.selected: chosen
                        onClicked: sheet.problems.tab = modelData
                        Keys.onLeftPressed: step(-1)
                        Keys.onRightPressed: step(1)
                    }
                }
                Item { Layout.fillWidth: true }
                GkButton {
                    objectName: "problemCopy"
                    text: copied.running ? t["reviews.copied"] : t["details.copy"]
                    tone: "ghost"; compact: true
                    onClicked: { sheet.problems.copyReport(); copied.restart() }
                    Timer { id: copied; interval: 2000 }
                }
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: block.implicitHeight + 20
                radius: theme.radiusSmall
                color: theme.surface
                TextEdit {
                    id: block
                    objectName: "problemText"
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 10 }
                    text: sheet.proof
                    color: theme.text
                    textFormat: TextEdit.PlainText; wrapMode: TextEdit.WrapAnywhere
                    font.family: theme.mono; font.pixelSize: 11
                    readOnly: true; selectByMouse: true; selectByKeyboard: true
                    activeFocusOnTab: true
                    selectionColor: theme.accent; selectedTextColor: theme.accentInk
                    Accessible.role: Accessible.EditableText
                    Accessible.name: sheet.proofName
                    Accessible.readOnly: true
                }
            }
        }
    }
}
