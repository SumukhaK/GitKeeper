import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The newest model runs. A row opens to what the model answered and what OpenCode logged.
ColumnLayout {
    id: root
    property var problems: null
    readonly property var t: i18n.strings
    // The open row, by what it shows, so that a new run above it doesn't move it.
    property string opened: ""
    readonly property var texts: problems ? problems.openedRun : ({})
    readonly property string body: texts.reply === texts.log ? texts.reply || ""
        : [texts.reply, texts.log].filter(Boolean).join("\n\n")
    readonly property var columns: [
        ["time", 150], ["kind", 70], ["task", 60], ["model", 0], ["result", 120], ["tokens", 70], ["cost", 70]]

    function shownText(run, column) {
        return column === "kind" || column === "result" ? t["runs." + column + "." + run[column]] : run[column]
    }
    function spoken(run) {
        return ["kind", "task", "model", "result", "time", "tokens", "cost"]
            .map(column => shownText(run, column)).join(", ")
    }
    function toggle(run) {
        var key = keyOf(run)
        opened = opened === key ? "" : key
        if (opened) problems.openRun(run.runId)
    }
    function keyOf(run) { return [run.runId, run.time, run.kind, run.task, run.model].join(" ") }

    spacing: theme.space4
    Theme { id: theme }

    component Cell: Label {
        required property var modelData
        Layout.preferredWidth: modelData[1]
        Layout.fillWidth: modelData[1] === 0
        color: theme.ink2; elide: Text.ElideRight; textFormat: Text.PlainText
        font.family: theme.sans; font.pixelSize: theme.fontCaption
    }

    RowLayout {
        spacing: theme.space12
        Label {
            text: t["runs.title"]; Accessible.role: Accessible.Heading
            color: theme.ink
            font.family: theme.sans; font.pixelSize: theme.fontHeading; font.weight: Font.DemiBold
        }
        Label {
            Layout.fillWidth: true
            text: t["runs.hint"]; color: theme.ink2; elide: Text.ElideRight
            font.family: theme.sans; font.pixelSize: theme.fontCaption
        }
    }
    RowLayout {
        visible: table.count > 0
        Layout.leftMargin: theme.space12; Layout.rightMargin: theme.space12
        spacing: theme.space8
        Repeater {
            model: root.columns
            Cell { text: t["runs." + modelData[0]]; color: theme.ink3 }
        }
    }

    ListView {
        id: table
        objectName: "runsTable"
        Layout.fillWidth: true; Layout.fillHeight: true
        clip: true; boundsBehavior: Flickable.StopAtBounds
        model: root.problems ? root.problems.runs : []
        activeFocusOnTab: true
        Accessible.role: Accessible.List; Accessible.name: t["runs.title"]
        Keys.onReturnPressed: if (currentItem) root.toggle(currentItem.modelData)
        Keys.onEnterPressed: if (currentItem) root.toggle(currentItem.modelData)
        ScrollBar.vertical: ScrollBar {}
        Label {
            objectName: "runsEmpty"
            anchors.centerIn: parent
            visible: table.count === 0
            text: t["runs.empty"]; color: theme.ink2
            font.family: theme.sans; font.pixelSize: theme.fontCaption
        }
        delegate: Column {
            id: entry
            required property var modelData
            required property int index
            readonly property bool open: root.opened === root.keyOf(modelData)
            width: ListView.view.width
            objectName: "runRow" + index
            signal clicked()
            onClicked: { table.currentIndex = index; table.forceActiveFocus(); root.toggle(modelData) }
            Accessible.role: Accessible.ListItem
            Accessible.name: root.spoken(modelData)
            Accessible.onPressAction: clicked()

            Rectangle {
                width: parent.width; height: 32
                radius: theme.radiusSmall
                color: table.activeFocus && entry.ListView.isCurrentItem ? theme.raised : "transparent"
                TapHandler { onTapped: entry.clicked() }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: theme.space12; anchors.rightMargin: theme.space12
                    spacing: theme.space8
                    Repeater {
                        model: root.columns
                        Cell { text: root.shownText(entry.modelData, modelData[0]); color: theme.ink }
                    }
                }
            }
            Loader {
                active: entry.open
                width: parent.width
                sourceComponent: RowLayout {
                    objectName: "runDetails"
                    ScrollView {
                        Layout.fillWidth: true
                        Layout.preferredHeight: Math.min(200, implicitContentHeight + topPadding + bottomPadding)
                        TextArea {
                            id: block
                            objectName: "runText"
                            text: root.texts.runId === entry.modelData.runId ? root.body : ""
                            textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap
                            readOnly: true; selectByMouse: true
                            color: theme.text; font.family: theme.mono; font.pixelSize: 11
                            selectionColor: theme.accent; selectedTextColor: theme.accentInk
                            background: Rectangle { color: theme.surface; radius: theme.radiusSmall }
                            Accessible.name: t["runs.title"]
                        }
                    }
                    GkButton {
                        objectName: "runCopy"
                        Layout.alignment: Qt.AlignTop
                        text: copied.running ? t["reviews.copied"] : t["runs.copy"]
                        tone: "ghost"; compact: true
                        onClicked: { block.selectAll(); block.copy(); block.deselect(); copied.restart() }
                        Timer { id: copied; interval: 2000 }
                    }
                }
            }
        }
    }
}
