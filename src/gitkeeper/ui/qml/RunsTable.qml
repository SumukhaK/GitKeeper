import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The newest model runs. A row opens to what the model answered and what OpenCode logged.
ColumnLayout {
    id: root
    property var problems: null
    readonly property var t: i18n.strings
    property int opened: 0  // The open row's id; 0 is none.
    readonly property var texts: problems ? problems.openedRun : ({})
    readonly property string body: texts.reply === texts.log ? texts.reply || ""
        : [texts.reply, texts.log].filter(Boolean).join("\n\n")
    // The model gets what the others leave: in a narrow window these take no more than they need.
    readonly property var columns: [
        ["time", 150], ["kind", 70], ["task", 60], ["model", 0], ["result", 150], ["tokens", 70], ["cost", 70]
    ].map(([name, wide]) => [name, width < 800 && wide ? widest(name) : wide])

    function shownText(run, column) {
        return column === "kind" || column === "result" ? t["runs." + column + "." + run[column]] : run[column]
    }
    function widest(column) {
        const key = "runs." + column
        const words = Object.keys(t).filter(k => k === key || k.startsWith(key + ".")).map(k => t[k])
        const shown = table.rows.map(run => shownText(run, column))
        return theme.space8 + Math.ceil(Math.max(...words.concat(shown).map(text => metrics.advanceWidth(text))))
    }
    function spoken(run) {
        return ["kind", "task", "model", "result", "time", "tokens", "cost"]
            .map(column => shownText(run, column)).join(", ")
    }
    function toggle(run) {
        opened = opened === run.id ? 0 : run.id
        if (opened) problems.openRun(run.runId)
    }

    spacing: theme.space4
    Theme { id: theme }
    FontMetrics { id: metrics; font.family: theme.sans; font.pixelSize: theme.fontCaption }

    component Cell: Label {
        required property var modelData
        Layout.preferredWidth: modelData[1]
        Layout.fillWidth: modelData[1] === 0
        color: theme.ink2; textFormat: Text.PlainText
        elide: modelData[0] === "model" ? Text.ElideMiddle : Text.ElideRight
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
            Cell {
                objectName: "runHeading_" + modelData[0]
                text: t["runs." + modelData[0]]; color: theme.ink3
            }
        }
    }

    KeyedList {
        id: table
        objectName: "runsTable"
        Layout.fillWidth: true; Layout.fillHeight: true
        rows: root.problems ? root.problems.runs : []
        Accessible.name: t["runs.title"]
        Keys.onReturnPressed: if (currentItem) root.toggle(currentItem.modelData)
        Keys.onEnterPressed: if (currentItem) root.toggle(currentItem.modelData)
        Label {
            objectName: "runsEmpty"
            anchors.centerIn: parent
            visible: table.count === 0
            text: t["runs.empty"]; color: theme.ink2
            font.family: theme.sans; font.pixelSize: theme.fontCaption
        }
        delegate: Column {
            id: entry
            required property int key
            required property int index
            readonly property var modelData: table.byId[key] || ({})
            readonly property bool open: root.opened === key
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
                        Cell {
                            objectName: "runCell_" + modelData[0]
                            text: root.shownText(entry.modelData, modelData[0]); color: theme.ink
                        }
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
                            readOnly: true; selectByMouse: true; persistentSelection: true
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
