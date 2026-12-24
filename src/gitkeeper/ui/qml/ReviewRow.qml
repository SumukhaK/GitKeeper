import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One open pull request in Reviews: what it is, what goes on with it, and what to press.
Rectangle {
    id: root
    property var item: ({})
    property bool merging: false
    property bool focused: false
    property bool motionEnabled: true
    property var repositories: []
    // From the data, never from the tools themselves: they count as hidden while the slot is.
    property bool toolsVisible: false
    property bool hasMore: false
    property bool open: false
    default property alias tools: toolSlot.data
    signal mergeWanted()
    signal whyWanted()
    signal resetWanted()
    signal startWanted()
    signal moreWanted()

    readonly property var t: i18n.strings
    readonly property string number: item.pr_number || ""
    readonly property bool ready: item.phase === "ready_to_merge"
    readonly property bool blocked: item.phase === "blocked"
    readonly property bool running: item.owner === "running"
    readonly property color mark: ready ? theme.needsYou : blocked ? theme.problem
        : running ? theme.working : theme.waiting
    readonly property color edge: ready || blocked ? mark : running ? theme.workingEdge : theme.hairline

    function forPr(label) {
        return t["reviews.forPr"].replace("{label}", label).replace("{n}", root.number)
    }

    implicitHeight: column.implicitHeight + 24
    radius: theme.radiusCard
    color: theme.surface; border.color: edge; border.width: 1
    Accessible.role: Accessible.Grouping
    Theme { id: theme }

    ColumnLayout {
        id: column
        anchors.fill: parent
        anchors.leftMargin: 18; anchors.rightMargin: 18
        anchors.topMargin: 12; anchors.bottomMargin: 12
        spacing: 10

        GridLayout {
            Layout.fillWidth: true
            columns: root.width < 760 ? 1 : 2
            columnSpacing: 12; rowSpacing: 8
            RowLayout {
                spacing: 12
                StateMark {
                    name: "reviewsMark" + root.number
                    mood: root.ready ? "needsYou" : root.blocked ? "problem"
                        : root.running ? "working" : "waiting"
                    motionEnabled: root.motionEnabled
                }
                Seal {
                    objectName: "reviewsSeal" + root.number
                    letters: root.item.seal || ""; repository: root.item.repository || ""
                    repositories: root.repositories
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    RowLayout {
                        spacing: 8
                        Label {
                            objectName: "reviewsTitle" + root.number
                            Layout.fillWidth: true
                            Layout.maximumWidth: Math.ceil(implicitWidth)
                            text: "#" + root.number + " · " + (root.item.title || "")
                            textFormat: Text.PlainText; elide: Text.ElideRight
                            color: theme.textStrong; font.pixelSize: 14; font.weight: Font.DemiBold
                        }
                        Label {
                            objectName: "reviewsFocus" + root.number
                            visible: root.focused
                            text: t["reviews.focus"]
                            color: theme.needsYou; font.pixelSize: 12
                        }
                    }
                    Label {
                        objectName: "reviewsStatusLine" + root.number
                        Layout.fillWidth: true
                        text: root.item.statusLine || ""
                        textFormat: Text.PlainText; wrapMode: Text.Wrap
                        color: theme.muted; font.pixelSize: 13
                    }
                }
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 12
                StepStrip {
                    objectName: "reviewsSteps" + root.number
                    name: objectName
                    visible: !root.blocked
                    step: root.item.step || "review"; mark: root.mark
                }
                Label {
                    objectName: "reviewsTimer" + root.number
                    visible: text !== ""
                    text: root.item.timer || ""
                    color: theme.text; font.family: theme.mono; font.pixelSize: 13
                }
                GkButton {
                    objectName: "reviewMerge" + root.number + "Button"
                    visible: root.ready
                    text: root.merging ? t["reviews.action.merging"] : t["reviewer.merge"]
                    opacity: enabled || root.merging ? 1 : 0.45
                    tone: "primary"; fill: theme.needsYou
                    Accessible.name: accessibleLabel
                    readonly property string accessibleLabel: root.forPr(text)
                    onClicked: root.mergeWanted()
                }
                GkButton {
                    objectName: "reviewsWhy" + root.number + "Button"
                    visible: root.blocked || root.item.problem > 0
                    text: t["reviews.why"]
                    Accessible.name: accessibleLabel
                    readonly property string accessibleLabel: root.blocked
                        ? t["reviews.whyBlocked"].replace("{n}", root.number)
                        : t["details.about"].replace("{what}", root.item.reason || "")
                    onClicked: root.whyWanted()
                }
                GkButton {
                    objectName: "reviewReset" + root.number + "Button"
                    visible: root.blocked
                    text: t["reviews.action.reset"]; tone: "ghost"
                    Accessible.name: accessibleLabel
                    readonly property string accessibleLabel: root.forPr(text)
                    onClicked: root.resetWanted()
                }
                GkButton {
                    objectName: "reviewStart" + root.number + "Button"
                    visible: root.item.stopped === true
                    text: t["home.start"]
                    Accessible.name: accessibleLabel
                    readonly property string accessibleLabel: root.forPr(text)
                    onClicked: root.startWanted()
                }
                GkButton {
                    objectName: "reviewMore" + root.number + "Button"
                    visible: root.hasMore
                    text: t[root.open ? "reviews.less" : "queuePage.more"]; tone: "ghost"
                    Accessible.name: accessibleLabel
                    readonly property string accessibleLabel: root.forPr(text)
                    onClicked: root.moreWanted()
                }
            }
        }
        ColumnLayout {
            id: toolSlot
            Layout.fillWidth: true
            visible: root.toolsVisible
            spacing: 8
        }
    }
}
